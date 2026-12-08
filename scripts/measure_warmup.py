"""Compare public warm-up counts on the real isolated submission path."""

import argparse
import gzip
import hashlib
import itertools
import json
import subprocess
import tempfile
import threading
import time
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path

from opendde_competition.artifacts import ArtifactStore
from opendde_competition.challenge import Case, Challenge
from opendde_competition.cli import pack
from opendde_competition.codec import atomic_json, digest, dumps
from opendde_competition.fidelity import validate_output
from opendde_competition.runner import DockerConfig, DockerRunner, Limits

CODE = Path(__file__).resolve().parents[1]
LIMITS = Limits(
    cpus=6, memory_bytes=32 * 1024**3, tmp_bytes=8 * 1024**3, stdout_bytes=192 * 1024**2
)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def sources():
    names = ["scripts/measure_warmup.py", "examples/default_opendde/main.py"] + [
        "src/opendde_competition/" + name + ".py"
        for name in ("runner", "challenge", "fidelity", "artifacts", "codec")
    ]
    return {name: sha(CODE / name) for name in names}


def prepare(args):
    cases = json.loads(args.cases.read_text())
    selected = []
    for stratum in ("small", "medium", "large"):
        group = sorted(
            (c for c in cases if c["stratum"] == stratum),
            key=lambda c: (len(set(c["atom_to_token"])), c["id"]),
        )
        selected.append(group[len(group) // 2])
    if args.msa and any(
        not case["model_input"]["sequences"][0]["proteinChain"].get("unpairedMsa")
        for case in selected
    ):
        raise ValueError("MSA timing requires frozen alignments in every selected input")
    limits = replace(LIMITS, input_bytes=64 * 1024**2) if args.msa else LIMITS
    if args.internal_samples == 5:
        limits = replace(limits, input_bytes=256 * 1024**2, stdout_bytes=256 * 1024**2)
    args.root.mkdir(parents=True, exist_ok=False)
    atomic_json(args.root / "cases.json", selected)
    packages = {}
    for count in (0, 1, 5):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            for name in ("main.py", "submission.json"):
                (source / name).write_bytes((CODE / "examples/default_opendde" / name).read_bytes())
            settings = json.loads((CODE / "examples/default_opendde/settings.json").read_text())
            atomic_json(
                source / "settings.json",
                settings
                | {
                    "sample": args.internal_samples,
                    "output_samples": 1,
                    "warmup_samples": count,
                    "use_msa": args.msa,
                },
            )
            packages[str(count)] = pack(source, args.root / f"warmup-{count}.tar.gz")
    orders = list(itertools.permutations((0, 1, 5)))
    case_orders = list(itertools.permutations([c["id"] for c in selected]))
    runs = [
        {
            "id": f"block-{block}-warmup-{count}",
            "block": block,
            "warmup": count,
            "cases": case_orders[block],
            "seed": 20261208 + block,
        }
        for block, order in enumerate(orders)
        for count in order
    ]
    atomic_json(
        args.root / "plan.json",
        {
            "schema": 1,
            "purpose": "Warm-up timing, not fidelity validation",
            "selection": "Median token count within each of the 24-case calibration strata; previously observed targets only",
            "cases_sha256": sha(args.root / "cases.json"),
            "source_cases_sha256": sha(args.cases),
            "sources": sources(),
            "packages": packages,
            "limits": asdict(limits),
            "use_msa": args.msa,
            "image": args.image,
            "runs": runs,
            "target_samples": 1,
            "internal_samples": args.internal_samples,
            "analysis": "Six matched blocks, every condition order once and every case order once. Report all runs, external setup/prediction/total times, trusted-adapter load/warm-up and per-case diagnostics. No automatic timing-policy acceptance.",
        },
    )


def collect(args):
    plan = json.loads((args.root / "plan.json").read_text())
    if plan["sources"] != sources() or plan["cases_sha256"] != sha(args.root / "cases.json"):
        raise ValueError("Frozen warm-up study source or inputs changed")
    limits = Limits(**plan["limits"])
    deadline = datetime.fromisoformat(args.deadline)
    if deadline.tzinfo is None or deadline.timestamp() <= time.time():
        raise ValueError("Use a future timezone-aware collection deadline")
    cases = {c["id"]: Case.from_dict(c) for c in json.loads((args.root / "cases.json").read_text())}
    gpu = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True
    ).strip()
    if not gpu or "\n" in gpu:
        raise ValueError("Study requires a single exclusive GPU")
    runner = DockerRunner(
        DockerConfig(
            plan["image"], limits, gpu_uuid=gpu, assets=((args.assets, "/assets/opendde"),)
        ),
        args.root / "runtime",
    )
    runner.recover()
    atomic_json(
        args.root / "environment.json", {"runtime": runner.profile, "plan_sha256": digest(plan)}
    )
    store = ArtifactStore(args.root / "packages")
    for count, expected in plan["packages"].items():
        store.ingest(args.root / f"warmup-{count}.tar.gz", expected)
    output = args.root / "calls"
    output.mkdir(exist_ok=True)
    cancelled = threading.Event()
    timer = threading.Timer(deadline.timestamp() - time.time(), cancelled.set)
    timer.daemon = True
    timer.start()
    try:
        for index, task in enumerate(plan["runs"]):
            name = task["id"]
            receipt, started = output / (name + ".json"), output / (name + ".started.json")
            raw = output / (name + ".json.gz")
            if receipt.exists():
                if sha(raw) != json.loads(receipt.read_text())["output_sha256"]:
                    raise ValueError("Saved output changed")
                continue
            if started.exists():
                raise ValueError("Interrupted study execution requires adjudication")
            challenge = Challenge(
                tuple(cases[c] for c in task["cases"]),
                1,
                (task["seed"],) * len(cases),
                digest([digest(plan), name]),
                schema=2,
            )
            atomic_json(
                started,
                {"task": task, "challenge": challenge.evidence(), "started_at": time.time()},
            )
            try:
                with tempfile.TemporaryDirectory(dir=args.root, prefix="run-") as temporary:
                    artifact = store.materialize(
                        plan["packages"][str(task["warmup"])], Path(temporary) / "source"
                    )
                    wall = time.perf_counter()
                    run = runner.run(artifact, challenge.payload(), cancelled=cancelled)
                    total = time.perf_counter() - wall
                validate_output(run.output, challenge)
                diagnostics = []
                for line in run.stderr.splitlines():
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(row, dict) and row.get("event") in {
                        "opendde_prepare",
                        "opendde_job",
                    }:
                        diagnostics.append(row)
                preparation = [r for r in diagnostics if r["event"] == "opendde_prepare"]
                if (
                    len(preparation) != 1
                    or preparation[0]["warmup_samples"] != task["warmup"]
                    or preparation[0]["target_samples"]
                    != plan.get("internal_samples", plan["target_samples"])
                    or preparation[0].get("output_samples", 1) != 1
                ):
                    raise ValueError("Preparation evidence differs from plan")
                raw.write_bytes(gzip.compress(dumps(run.output), mtime=0))
                atomic_json(
                    receipt,
                    task
                    | {
                        "output_sha256": sha(raw),
                        "setup_seconds": run.setup_seconds,
                        "prediction_seconds": run.prediction_seconds,
                        "run_total_seconds": total,
                        "diagnostics": diagnostics,
                        "provenance": run.provenance,
                        "cleanup": runner.last_cleanup,
                        "stderr": run.stderr,
                    },
                )
            except BaseException as error:
                atomic_json(
                    output / (name + ".failure.json"),
                    {
                        "reason": str(error),
                        "stderr": getattr(error, "stderr", ""),
                        "cleanup": runner.last_cleanup,
                    },
                )
                raise
            atomic_json(args.root / "progress.json", {"executions": index + 1, "last": name})
            print(
                json.dumps(
                    {
                        "completed": index + 1,
                        "warmup": task["warmup"],
                        "setup": run.setup_seconds,
                        "prediction": run.prediction_seconds,
                    }
                ),
                flush=True,
            )
        atomic_json(
            args.root / "complete.json",
            {"executions": len(plan["runs"]), "plan_sha256": digest(plan)},
        )
    finally:
        timer.cancel()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("root", type=Path)
    prep.add_argument("--cases", type=Path, required=True)
    prep.add_argument("--image", required=True)
    prep.add_argument("--msa", action="store_true")
    prep.add_argument("--internal-samples", type=int, choices=(1, 5), default=1)
    run = commands.add_parser("collect")
    run.add_argument("root", type=Path)
    run.add_argument("--assets", type=Path, required=True)
    run.add_argument("--deadline", required=True)
    args = parser.parse_args()
    (prepare if args.command == "prepare" else collect)(args)


if __name__ == "__main__":
    main()
