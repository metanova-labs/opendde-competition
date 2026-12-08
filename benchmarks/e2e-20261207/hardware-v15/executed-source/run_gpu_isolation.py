"""Bounded CUDA cleanup probes on the dedicated development GPU."""

import statistics
import subprocess
import tempfile
from dataclasses import asdict, replace
from pathlib import Path

from run_study import IMAGE

from opendde_competition.artifacts import Artifact
from opendde_competition.codec import atomic_json
from opendde_competition.runner import DockerConfig, DockerRunner, Limits, RunFailure

PREPARE = """
import json, sys, time, torch
torch.set_num_threads(4)
x=torch.ones((4096,4096),device='cuda',dtype=torch.bfloat16)
for _ in range(8): y=x@x
torch.cuda.synchronize()
print(json.dumps({'type':'ready','schema':1}),flush=True)
payload=json.loads(sys.stdin.readline())
"""

CONTROL = (
    PREPARE
    + """
for _ in range(512): y=x@x
torch.cuda.synchronize()
print(json.dumps({'type':'result','output':{'nonce':payload['nonce'],'value':y[0,0].item()}}),flush=True)
"""
)

BACKLOG = (
    PREPARE
    + """
for _ in range(128): torch.cuda._sleep(100_000_000)
while True: time.sleep(1)
"""
)

DESCENDANT = """
import subprocess, sys, time, json
from pathlib import Path
child = '''
import torch,time
from pathlib import Path
x=torch.ones(1,device='cuda');torch.cuda.synchronize()
Path('/tmp/child-ready').touch()
while not Path('/tmp/go').exists(): time.sleep(0.01)
for _ in range(128): torch.cuda._sleep(100_000_000)
while True: time.sleep(1)
'''
subprocess.Popen([sys.executable,'-c',child],start_new_session=True)
while not Path('/tmp/child-ready').exists(): time.sleep(0.01)
print(json.dumps({'type':'ready','schema':1}),flush=True)
sys.stdin.readline()
Path('/tmp/go').touch()
while True: time.sleep(1)
"""

OOM = (
    PREPARE
    + """
torch.empty(torch.cuda.get_device_properties(0).total_memory*2,device='cuda',dtype=torch.uint8)
"""
)

MEMORY = """
import json,sys,torch
torch.set_num_threads(4)
buffer=torch.empty(2**29,device='cuda',dtype=torch.int64)
print(json.dumps({'type':'ready','schema':1}),flush=True)
payload=json.loads(sys.stdin.readline())
"""
MEMORY_WRITE = (
    MEMORY
    + """
buffer.fill_(0x52A731C96B048DEF)
torch.cuda.synchronize()
print(json.dumps({'type':'result','output':{'nonce':payload['nonce'],'value':4096.0}}),flush=True)
"""
)
MEMORY_READ = (
    MEMORY
    + """
matches=(buffer==0x52A731C96B048DEF).sum().item()
assert matches==0, f'Previous-context GPU canary visible in {matches} words'
print(json.dumps({'type':'result','output':{'nonce':payload['nonce'],'value':4096.0}}),flush=True)
"""
)


def main():
    root = Path(tempfile.mkdtemp(prefix="gpu-isolation-", dir="/workspace/contest-evidence"))
    image = subprocess.check_output(
        ["docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"],
        text=True,
    ).strip()
    gpu = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True
    ).strip()
    config = DockerConfig(
        image,
        Limits(memory_bytes=8 * 1024**3, setup_seconds=60, prediction_seconds=60),
        gpu_uuid=gpu,
    )
    runner = DockerRunner(config, root / "worker")
    runner.recover()
    records = []

    def execute(name, code, watchdog=60, expected_failure=None):
        directory = root / name
        directory.mkdir(mode=0o755)
        (directory / "main.py").write_text(code)
        artifact = Artifact(
            "0" * 64, directory, ("/opt/python/current/bin/python", "/submission/main.py")
        )
        runner.config = replace(config, limits=replace(config.limits, prediction_seconds=watchdog))
        try:
            result = runner.run(artifact, {"nonce": name})
            if expected_failure:
                raise AssertionError("Controlled abuse unexpectedly succeeded")
            assert result.output == {"nonce": name, "value": 4096.0}
            record = {"name": name, "run": asdict(result)}
        except RunFailure as error:
            if not expected_failure:
                raise
            if expected_failure.lower() not in (str(error) + "\n" + error.stderr).lower():
                raise AssertionError("Probe failed for an unrelated reason") from error
            record = {"name": name, "expected_failure": str(error), "stderr": error.stderr}
        record["cleanup"] = runner.last_cleanup
        if (
            not record["cleanup"]
            or not record["cleanup"]["absence_verified"]
            or not record["cleanup"]["gpu_idle_verified"]
        ):
            raise AssertionError("Probe has no confirmed GPU cleanup receipt")
        runner.recover()
        record["gpu_after"] = subprocess.check_output(
            ["nvidia-smi", "-i", gpu, "--query-gpu=memory.used", "--format=csv,noheader"], text=True
        ).strip()
        records.append(record)
        atomic_json(root / "progress.json", records)
        print({"completed": name}, flush=True)

    for index in range(3):
        execute(f"before-{index}", CONTROL)
    execute("cuda-backlog", BACKLOG, watchdog=0.5, expected_failure="Prediction watchdog")
    execute("cuda-descendant", DESCENDANT, watchdog=0.5, expected_failure="Prediction watchdog")
    execute("cuda-oom", OOM, expected_failure="OutOfMemoryError")
    execute("gpu-memory-write", MEMORY_WRITE)
    execute("gpu-memory-read", MEMORY_READ)
    for index in range(3):
        execute(f"after-{index}", CONTROL)
    before = [r["run"]["prediction_seconds"] for r in records if r["name"].startswith("before")]
    after = [r["run"]["prediction_seconds"] for r in records if r["name"].startswith("after")]
    ratio = statistics.median(after) / statistics.median(before)
    report = {
        "root": str(root),
        "records": records,
        "after_before_ratio": ratio,
        "broad_cleanup_check_passed": ratio < 1.5,
        "cross_context_canary_bytes": 4 * 1024**3,
        "limitation": "Six controls detect large carryover; they do not calibrate competitive timing noise.",
    }
    atomic_json(Path("/workspace/contest-evidence/gpu-isolation.json"), report)
    if ratio >= 1.5:
        raise AssertionError("Post-abuse control slowed materially")
    print({"passed": True, "after_before_ratio": ratio})


if __name__ == "__main__":
    main()
