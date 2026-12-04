"""Measure unchanged stock controls through the real, externally timed protocol."""

import argparse
import gzip
import hashlib
import json
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

from opendde_competition.artifacts import ArtifactStore
from opendde_competition.challenge import Case, Challenge
from opendde_competition.cli import pack
from opendde_competition.codec import atomic_json, dumps
from opendde_competition.engine import Policy, speed_decision
from opendde_competition.runner import DockerConfig, DockerRunner, Limits


def telemetry():
    fields = "name,uuid,driver_version,temperature.gpu,power.draw,clocks.sm,clocks.mem,memory.used,utilization.gpu"
    return subprocess.check_output(
        ["nvidia-smi", "--query-gpu=" + fields, "--format=csv,noheader,nounits"], text=True
    ).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--panel", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--deadline", required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_bytes())
    panel = json.loads((args.panel / "protocol.json").read_bytes())
    raw = (args.panel / "cases.json.gz").read_bytes()
    if hashlib.sha256(raw).hexdigest() != panel["cases_compressed_sha256"]:
        raise ValueError("Input panel differs from its frozen digest")
    if (
        hashlib.sha256((args.panel / "protocol.json").read_bytes()).hexdigest()
        != plan["panel_protocol_sha256"]
    ):
        raise ValueError("Timing study uses a different model protocol")
    for name, expected in panel["reference_source_sha256"].items():
        if hashlib.sha256((args.source / name).read_bytes()).hexdigest() != expected:
            raise ValueError("Stock control source changed")
    deadline = datetime.fromisoformat(args.deadline).timestamp()
    if deadline <= time.time():
        raise ValueError("Timing study deadline already elapsed")
    active = subprocess.check_output(
        ["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader"], text=True
    ).strip()
    if active:
        raise RuntimeError("Timing controls need an exclusively idle GPU")
    gpu = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True
    ).strip()
    if "\n" in gpu:
        raise ValueError("Use one dedicated GPU")
    args.root.mkdir(parents=True, mode=0o700, exist_ok=False)
    atomic_json(args.root / "plan.json", plan)
    atomic_json(
        args.root / "environment.json", {"telemetry": telemetry(), "deadline": args.deadline}
    )
    archive = args.root / "stock.tar.gz"
    pack(args.source, archive)
    artifact = ArtifactStore(args.root / "packages").ingest(
        archive, hashlib.sha256(archive.read_bytes()).hexdigest()
    )
    cases = tuple(Case.from_dict(row) for row in json.loads(gzip.decompress(raw)))
    runner = DockerRunner(
        DockerConfig(
            panel["image_id"],
            Limits(**plan["limits"]),
            gpu_uuid=gpu,
            assets=((args.assets, "/assets/opendde"),),
        ),
        args.root / "runtime",
    )
    cancelled = threading.Event()
    timer = threading.Timer(deadline - time.time(), cancelled.set)
    timer.daemon = True
    timer.start()
    try:
        for trial in range(plan["trials"]):
            directory = args.root / f"trial-{trial:02d}"
            directory.mkdir()
            seeds = tuple(
                int.from_bytes(
                    hashlib.sha256(f"opendde-timing-v1:{trial}:{case.id}".encode()).digest()[:4],
                    "big",
                )
                for case in cases
            )
            challenge = Challenge(
                cases, 5, seeds, hashlib.sha256(f"timing:{trial}".encode()).hexdigest(), schema=2
            )
            atomic_json(directory / "challenge.json", challenge.payload())
            runs = {role: [] for role in ("reference", "incumbent", "challenger")}
            sequence = 0
            for repeat in range(plan["repeats"]):
                pair = ["incumbent", "challenger"]
                if (trial + repeat) % 2:
                    pair.reverse()
                order = ["reference", *pair] if repeat % 2 == 0 else [*pair, "reference"]
                for role in order:
                    before = telemetry()
                    run = runner.run(artifact, challenge.payload(), cancelled=cancelled)
                    after = telemetry()
                    name = f"{sequence:02d}-{repeat}-{role}"
                    output = gzip.compress(dumps(run.output), mtime=0)
                    (directory / (name + ".output.json.gz")).write_bytes(output)
                    atomic_json(
                        directory / (name + ".json"),
                        {
                            "role": role,
                            "repeat": repeat,
                            "sequence": sequence,
                            "setup_seconds": run.setup_seconds,
                            "prediction_seconds": run.prediction_seconds,
                            "provenance": run.provenance,
                            "stderr": run.stderr,
                            "before": before,
                            "after": after,
                            "cleanup": runner.last_cleanup,
                            "output_sha256": hashlib.sha256(output).hexdigest(),
                            "output_bytes": len(output),
                        },
                    )
                    runs[role].append(run)
                    sequence += 1
                    print(
                        json.dumps(
                            {
                                "trial": trial,
                                "completed": sequence,
                                "prediction_seconds": run.prediction_seconds,
                            }
                        ),
                        flush=True,
                    )
            decision = speed_decision(
                runs["challenger"], runs["incumbent"], Policy(**plan["provisional_policy"])
            )
            atomic_json(
                directory / "complete.json",
                {
                    "executions": sequence,
                    "provisional_timing_decision": decision,
                    "policy_approved": False,
                },
            )
        atomic_json(
            args.root / "complete.json",
            {"trials": plan["trials"], "executions": plan["trials"] * 9},
        )
    except BaseException as error:
        atomic_json(
            args.root / "interruption.json",
            {
                "error_type": type(error).__name__,
                "reason": str(error),
                "cleanup": runner.last_cleanup,
            },
        )
        raise
    finally:
        timer.cancel()


if __name__ == "__main__":
    main()
