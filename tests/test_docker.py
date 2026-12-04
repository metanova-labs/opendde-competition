import os
import subprocess
from dataclasses import replace

import pytest

from opendde_competition.artifacts import Artifact
from opendde_competition.runner import DockerConfig, DockerRunner, Limits, RunFailure

pytestmark = pytest.mark.docker


@pytest.fixture
def docker_runner(tmp_path):
    image = os.environ.get("CONTEST_DOCKER_IMAGE")
    if not image:
        pytest.skip("Set CONTEST_DOCKER_IMAGE on a disposable Docker test worker")
    return DockerRunner(
        DockerConfig(
            image,
            Limits(
                setup_seconds=20,
                prediction_seconds=5,
                memory_bytes=128 * 1024**2,
                tmp_bytes=8 * 1024**2,
                pids=32,
            ),
        ),
        tmp_path / "worker",
    )


def script(tmp_path, code):
    path = tmp_path / "submission"
    path.mkdir()
    (path / "main.py").write_text(code)
    path.chmod(0o755)
    return Artifact("a" * 64, path, ("/usr/local/bin/python", "/submission/main.py"))


def test_actual_isolation(docker_runner, tmp_path):
    code = """
import os,socket,json,sys
from pathlib import Path
checks={"uid":os.getuid(),"secret_absent":"LIUM_API_KEY" not in os.environ,
"no_docker_socket":not Path("/var/run/docker.sock").exists()}
for key,path in [("root_readonly","/host-write"),("source_readonly","/submission/write")]:
    try:
        Path(path).write_text("bad")
        checks[key]=False
    except OSError:
        checks[key]=True
s=socket.socket();s.settimeout(0.2)
checks["no_network"]=s.connect_ex(("1.1.1.1",443)) != 0
status=Path("/proc/self/status").read_text()
checks["no_caps"]="CapEff:\\t0000000000000000" in status
checks["no_new_privileges"]="NoNewPrivs:\\t1" in status
print(json.dumps({"type":"ready","schema":1}),flush=True)
payload=json.loads(sys.stdin.readline())
checks["hidden_received"]=payload["hidden"]=="only-after-ready"
print(json.dumps({"type":"result","output":checks}),flush=True)
"""
    docker_runner.recover()
    result = docker_runner.run(script(tmp_path, code), {"hidden": "only-after-ready"})
    assert result.output.pop("uid") == 10001
    assert all(result.output.values()), result.output
    assert not docker_runner.marker.exists()


def test_timeout_kills_descendants_and_next_run_is_clean(docker_runner, tmp_path):
    code = """
import os,time,json,sys
print(json.dumps({"type":"ready","schema":1}),flush=True)
sys.stdin.readline()
if os.fork()==0:
    while True: time.sleep(1)
while True: time.sleep(1)
"""
    docker_runner.config = replace(
        docker_runner.config, limits=replace(docker_runner.config.limits, prediction_seconds=0.2)
    )
    with pytest.raises(RunFailure, match="watchdog"):
        docker_runner.run(script(tmp_path, code), {})
    remaining = subprocess.check_output(
        ["docker", "ps", "-aq", "--filter", "label=opendde.contest=worker"], text=True
    )
    assert not remaining.strip()
    docker_runner.recover()


def test_tmpfs_limit_and_log_limit(docker_runner, tmp_path):
    code = """
import json,sys
print(json.dumps({"type":"ready","schema":1}),flush=True)
sys.stdin.readline()
try:
    with open("/tmp/full","wb") as f: f.write(b"a"*16000000)
    bounded=False
except OSError:
    bounded=True
print(json.dumps({"type":"result","output":{"bounded":bounded}}),flush=True)
"""
    result = docker_runner.run(script(tmp_path, code), {})
    assert result.output["bounded"]


@pytest.mark.parametrize("failure", ["memory", "logs", "processes"])
def test_resource_abuse_is_contained(docker_runner, tmp_path, failure):
    actions = {
        "memory": "data=bytearray(512*1024**2)",
        "logs": "sys.stderr.write('x'*100000);sys.stderr.flush()",
        "processes": """
children=[]
try:
    for _ in range(80):
        pid=os.fork()
        if pid==0:
            time.sleep(5);os._exit(0)
        children.append(pid)
    bounded=False
except OSError:
    bounded=True
finally:
    for pid in children: os.kill(pid,9)
    for pid in children: os.waitpid(pid,0)
print(json.dumps({'type':'result','output':{'bounded':bounded}}),flush=True)
""",
    }
    docker_runner.config = replace(
        docker_runner.config, limits=replace(docker_runner.config.limits, stderr_bytes=4096)
    )
    code = (
        "import os,time,json,sys\nprint(json.dumps({'type':'ready','schema':1}),flush=True)\nsys.stdin.readline()\n"
        + actions[failure]
    )
    artifact = script(tmp_path, code)
    if failure == "processes":
        assert docker_runner.run(artifact, {}).output["bounded"]
    else:
        with pytest.raises(RunFailure):
            docker_runner.run(artifact, {})
    docker_runner.recover()
    assert not docker_runner.marker.exists()
