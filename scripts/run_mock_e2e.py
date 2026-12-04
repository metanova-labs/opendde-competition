"""Exercise the real Docker evaluator with deliberately synthetic submissions."""

import json
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, replace
from pathlib import Path

from opendde_competition.artifacts import ArtifactStore
from opendde_competition.challenge import Case
from opendde_competition.cli import pack
from opendde_competition.codec import atomic_json
from opendde_competition.engine import Evaluator, Policy, ingest_inbox
from opendde_competition.runner import DockerConfig, DockerRunner, Limits
from opendde_competition.store import Store


def main():
    root = Path(tempfile.mkdtemp(prefix="mock-e2e-", dir="/workspace/contest-evidence"))
    store = Store(root / "state")
    artifacts = ArtifactStore(store.root / "artifacts")
    inbox = root / "inbox"
    inbox.mkdir()
    case = Case(
        "fixture",
        "small",
        {"synthetic": True},
        ("A:1:C", "A:2:C", "A:3:C", "A:4:C", "L:1:C", "L:2:O", "L:3:O"),
        ("C", "C", "C", "C", "C", "O", "O"),
        (0, 1, 2, 3),
        (4, 5, 6),
        (0, 1, 2, 3),
        (tuple(range(7)), (0, 1, 2, 3, 4, 6, 5)),
        {"confidence": ()},
        ((4, 5, 0.8, 1.8), (4, 6, 0.8, 1.8)),
    )
    shas = {}
    for name, seconds, error in (
        ("reference", 0.8, 0),
        ("fast", 0.15, 0),
        ("wrong", 0.01, 12),
        ("slow", 1.0, 0),
    ):
        source = root / name
        source.mkdir()
        shutil.copyfile("examples/mock_submission/main.py", source / "main.py")
        atomic_json(
            source / "submission.json",
            {"schema": 1, "entrypoint": ["/usr/local/bin/python", "/submission/main.py"]},
        )
        atomic_json(
            source / "settings.json",
            {"setup_seconds": 0.1, "prediction_seconds": seconds, "pose_error": error},
        )
        archive = inbox / f"{name}.tar.gz"
        shas[name] = pack(source, archive)
        artifacts.ingest(archive, shas[name])
    image = subprocess.check_output(
        ["docker", "image", "inspect", "python:3.12-slim", "--format", "{{.Id}}"], text=True
    ).strip()
    runner = DockerRunner(
        DockerConfig(image, Limits(memory_bytes=128 * 1024**2, tmp_bytes=8 * 1024**2)),
        root / "worker",
    )
    evaluator = Evaluator(
        store,
        artifacts,
        runner,
        shas["reference"],
        [case],
        samples=3,
        policy=Policy(repeats=3, maximum_timing_cv=0.3),
    )
    # Explicit synthetic approval exercises promotion mechanics only; no production approval is emitted.
    evaluator.policy = replace(
        evaluator.policy,
        approval={
            "schema": 1,
            "approved": True,
            "contract_digest": evaluator.contract_digest,
            "reviewer": "synthetic-integration-test",
            "validation_report_sha256": "0" * 64,
        },
    )
    reports = []
    for index, name in enumerate(("fast", "wrong", "slow")):
        atomic_json(
            inbox / f"{name}.event.json",
            {
                "schema": 1,
                "event_id": name,
                "owner": "fixture",
                "archive": f"{name}.tar.gz",
                "sha256": shas[name],
            },
        )
        ingest_inbox(inbox, store, artifacts)
        result = evaluator.serve_once()
        expected = ["promoted", "challenger_fidelity_failed", "not_faster"][index]
        if result["outcome"] != expected:
            raise AssertionError(json.dumps(result))
        reports.append(result)
        assert store.champion()["artifact"] == shas["fast"]
    atomic_json(root / "cases.json", [asdict(case)])
    atomic_json(
        root / "config.json",
        {
            "schema": 1,
            "state": str(store.root),
            "inbox": str(inbox),
            "reference": shas["reference"],
            "cases": str(root / "cases.json"),
            "docker": {"image": image},
            "batch": {"minimum": 1, "maximum": 1, "samples": 3},
        },
    )
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "opendde_competition.cli",
            "serve",
            "--config",
            str(root / "config.json"),
            "--poll-seconds",
            "0.1",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    try:
        atomic_json(
            inbox / "daemon.event.json",
            {
                "schema": 1,
                "event_id": "daemon-event",
                "owner": "daemon-fixture",
                "archive": "fast.tar.gz",
                "sha256": shas["fast"],
            },
        )
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            jobs = store.jobs()
            if len(jobs) == 4 and jobs[-1]["state"] == "finished":
                break
            if process.poll() is not None:
                raise RuntimeError(process.stderr.read().decode()[-2000:])
            time.sleep(0.1)
        else:
            raise TimeoutError("Daemon did not evaluate the new upload")
    finally:
        process.terminate()
        process.wait(timeout=10)
        process.stderr.close()
    atomic_json(
        Path("/workspace/contest-evidence/mock-e2e.json"),
        {"synthetic": True, "root": str(root), "reports": reports, "daemon_upload_evaluated": True},
    )
    print(json.dumps({"passed": True, "outcomes": [r["outcome"] for r in reports]}))


if __name__ == "__main__":
    main()
