"""Controlled CUDA failure probes, each on a separate disposable GPU instance."""

import argparse
import hashlib
import json
import signal
import statistics
import threading
import uuid
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path

import boto3
from run_gpu_isolation import BACKLOG, CONTROL, DESCENDANT, OOM

from opendde_competition.artifacts import ArtifactStore
from opendde_competition.cli import pack
from opendde_competition.codec import atomic_json, loads
from opendde_competition.ec2_instances import EC2Instances, InstanceConfig
from opendde_competition.ec2_runner import EC2Runner
from opendde_competition.runner import Limits, RunFailure


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--deadline", required=True)
    args = parser.parse_args()
    deadline = datetime.fromisoformat(args.deadline)
    if deadline.tzinfo is None:
        parser.error("Deadline must include its UTC offset")
    config = loads(args.config.read_bytes())
    session = boto3.Session(region_name=config["instance"]["region"])
    if session.client("sts").get_caller_identity()["Account"] != config["account"]:
        raise ValueError("Cloud account differs from the authorized test campaign")
    instance = InstanceConfig(
        **(
            config["instance"]
            | {"private_key": Path(config["instance"]["private_key"]), "lifetime_seconds": 1800}
        )
    )
    instances = EC2Instances(instance, config["leases"], client=session.client("ec2"))
    limits = Limits(memory_bytes=8 * 1024**3, setup_seconds=120, prediction_seconds=60)
    runner = EC2Runner(
        instances,
        **config["runtime"],
        limits=limits,
        clients={name: session.client(name) for name in ("events", "lambda")},
    )
    root = args.output.resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    cancelled = threading.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: cancelled.set())
    store = ArtifactStore(root / "packages")
    artifacts = {}
    for name, code in {
        "control": CONTROL,
        "backlog": BACKLOG,
        "descendant": DESCENDANT,
        "oom": OOM,
    }.items():
        directory = root / name
        directory.mkdir()
        (directory / "main.py").write_text(code)
        atomic_json(
            directory / "submission.json",
            {"schema": 1, "entrypoint": ["/opt/python/current/bin/python", "/submission/main.py"]},
        )
        archive = root / (name + ".tar.gz")
        sha = pack(directory, archive)
        artifacts[name] = store.ingest(archive, sha)
    sequence = [(f"before-{i}", "control") for i in range(3)]
    sequence += [(name, name) for name in ("backlog", "descendant", "oom")]
    sequence += [(f"after-{i}", "control") for i in range(3)]
    report = {
        "schema": 1,
        "status": "running",
        "started_at": datetime.now(UTC).isoformat(),
        "profile": runner.profile,
        "packages": {name: artifact.sha256 for name, artifact in artifacts.items()},
        "sequence": sequence,
        "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "records": [],
        "limitation": "Controlled failures and provider cleanup; not a proof against every exploit or a competitive timing calibration",
    }
    atomic_json(root / "report.json", report)
    try:
        for name, kind in sequence:
            if cancelled.is_set() or datetime.now(UTC) >= deadline:
                raise RunFailure("Isolation campaign stopped at its declared deadline")
            runner.limits = replace(
                limits, prediction_seconds=0.5 if kind in {"backlog", "descendant"} else 60
            )
            execution = str(uuid.uuid4())
            runner.last_cleanup = None
            record = {
                "name": name,
                "execution": execution,
                "expected_failure": kind != "control",
                "limits": asdict(runner.limits),
            }
            try:
                result = runner.run(
                    artifacts[kind], {"nonce": name}, execution_id=execution, cancelled=cancelled
                )
                record["run"] = asdict(result)
                if kind != "control" or result.output != {"nonce": name, "value": 4096.0}:
                    raise AssertionError("GPU probe did not produce its declared outcome")
            except RunFailure as error:
                record["error"] = str(error)
                record["stderr"] = error.stderr
                if kind == "control":
                    raise
                required = (
                    "Prediction watchdog"
                    if kind in {"backlog", "descendant"}
                    else "OutOfMemoryError"
                )
                if required.lower() not in (str(error) + "\n" + error.stderr).lower():
                    raise AssertionError("GPU probe failed for an unexpected reason") from error
            finally:
                record["cleanup"] = runner.last_cleanup
                report["records"].append(record)
                atomic_json(root / "report.json", report)
            if (
                not record["cleanup"]
                or not record["cleanup"]["absence_verified"]
                or record["cleanup"]["execution"] != execution
            ):
                raise AssertionError("Provider did not confirm cleanup")
            print(json.dumps({"completed": name, "execution": execution}), flush=True)
        controls = {
            group: [
                r["run"]["prediction_seconds"]
                for r in report["records"]
                if r["name"].startswith(group)
            ]
            for group in ("before", "after")
        }
        identities = {r["cleanup"]["instance"] for r in report["records"]}
        if None in identities or len(identities) != len(sequence):
            raise AssertionError("Every probe requires a different disposable instance")
        report["distinct_instances"] = len(identities)
        report["after_before_median_ratio"] = statistics.median(
            controls["after"]
        ) / statistics.median(controls["before"])
        report["status"] = "passed"
    except BaseException as error:
        report.update(
            status="interrupted_or_failed", error_type=type(error).__name__, error=str(error)
        )
        raise
    finally:
        report["finished_at"] = datetime.now(UTC).isoformat()
        atomic_json(root / "report.json", report)


if __name__ == "__main__":
    main()
