"""Frozen MSA-enabled calibration panel; reuse the completed three-case probe."""

import argparse
import gzip
import json
import subprocess
import tempfile
import threading
import time
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path

from measure_warmup import CODE, LIMITS, sha

from opendde_competition.artifacts import ArtifactStore
from opendde_competition.challenge import Case, Challenge
from opendde_competition.cli import pack
from opendde_competition.codec import atomic_json, digest, dumps
from opendde_competition.fidelity import validate_output
from opendde_competition.runner import DockerConfig, DockerRunner, Limits


def prepare(args):
    cases = json.loads(args.cases.read_text())
    alignments, receipts = {}, []
    for folder in args.alignments:
        receipt = json.loads((folder / "receipt.json").read_text())
        receipts.append(receipt)
        for row in receipt["cases"]:
            text = (folder / row["case"] / "non_pairing.a3m").read_text()
            if sha(folder / row["case"] / "non_pairing.a3m") != row["a3m_sha256"]:
                raise ValueError("Alignment changed")
            alignments[row["case"]] = text
    for case in cases:
        protein = case["model_input"]["sequences"][0]["proteinChain"]
        unpaired = alignments[case["id"]]
        lines = unpaired.splitlines()
        if lines[1] != protein["sequence"] or sum(s.startswith(">") for s in lines) < 2:
            raise ValueError("Alignment query differs from the case or has no homologues")
        protein |= {"unpairedMsa": unpaired, "pairedMsa": f">query\n{protein['sequence']}\n"}
    probe = json.loads((args.probe / "plan.json").read_text())
    probe_cases = {c["id"]: c for c in json.loads((args.probe / "cases.json").read_text())}
    reused = []
    for task in probe["runs"]:
        if task["condition"] != "msa":
            continue
        case = next(c for c in cases if c["id"] == task["case"])
        if case != probe_cases[case["id"]]:
            raise ValueError("Probe input differs; cannot silently reuse it")
        folder = args.probe / "calls" / task["id"]
        receipt = json.loads((folder / "receipt.json").read_text())
        if sha(folder / "output.json.gz") != receipt["output_sha256"]:
            raise ValueError("Reused prediction changed")
        reused.append(task | {"output_sha256": receipt["output_sha256"]})
    args.root.mkdir(parents=True, exist_ok=False)
    atomic_json(args.root / "cases.json", cases)
    with tempfile.TemporaryDirectory() as temporary:
        source = Path(temporary)
        for name in ("main.py", "submission.json"):
            (source / name).write_bytes((CODE / "examples/default_opendde" / name).read_bytes())
        settings = json.loads((CODE / "examples/default_opendde/settings.json").read_text())
        atomic_json(
            source / "settings.json", settings | {"sample": 1, "warmup_samples": 0, "use_msa": True}
        )
        package = pack(source, args.root / "reference.tar.gz")
    if package != probe["packages"]["msa"] or args.image != probe["image"]:
        raise ValueError("Reused model package or image differs")
    runs = []
    for repeat in range(7):
        remaining = [c["id"] for c in cases if repeat >= 3 or c["id"] not in probe_cases]
        remaining = remaining[repeat:] + remaining[:repeat]
        for start in range(0, len(remaining), 4):
            runs.append(
                {
                    "id": f"{repeat}-{start // 4}",
                    "repeat": repeat,
                    "cases": remaining[start : start + 4],
                    "seed": 20261208 + repeat,
                }
            )
    limits = replace(LIMITS, input_bytes=64 * 1024**2, stdout_bytes=256 * 1024**2)
    definitions = {c["id"]: Case.from_dict(c) for c in cases}
    for task in runs:
        batch = Challenge(
            tuple(definitions[c] for c in task["cases"]),
            1,
            tuple(task["seed"] for _ in task["cases"]),
            digest(task),
            schema=2,
        )
        if len(dumps(batch.payload())) > limits.input_bytes:
            raise ValueError("Prepared batch exceeds its explicit input limit")
    atomic_json(
        args.root / "plan.json",
        {
            "schema": 1,
            "purpose": "Exploratory MSA-enabled calibration, not untouched validation",
            "selection": "All 24 previously observed calibration cases; no new target cherry-picking",
            "cases_sha256": sha(args.root / "cases.json"),
            "source_cases_sha256": sha(args.cases),
            "sources": {
                name: sha(CODE / name)
                for name in (
                    "scripts/collect_single_calibration.py",
                    "examples/default_opendde/main.py",
                )
            },
            "image": args.image,
            "package": package,
            "limits": asdict(limits),
            "alignments": receipts,
            "reused_probe_plan_sha256": digest(probe),
            "reused": reused,
            "runs": runs,
            "target_samples": 1,
            "analysis": "First three or five calls calibrate eligibility under the frozen candidate policy. Calls six and seven are independent replay controls on previously observed targets. Retain per-endpoint variation, chemistry, native agreement, exclusions and corruption controls. Do not describe this exploratory panel as untouched validation.",
        },
    )


def collect(args):
    plan = json.loads((args.root / "plan.json").read_text())
    if sha(args.root / "cases.json") != plan["cases_sha256"] or any(
        sha(CODE / name) != value for name, value in plan["sources"].items()
    ):
        raise ValueError("Frozen study source or inputs changed")
    deadline = datetime.fromisoformat(args.deadline)
    if deadline.tzinfo is None or deadline.timestamp() <= time.time():
        raise ValueError("A future aware deadline is required")
    gpu = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True
    ).strip()
    if not gpu or "\n" in gpu:
        raise ValueError("Use one exclusive GPU")
    runner = DockerRunner(
        DockerConfig(
            plan["image"],
            Limits(**plan["limits"]),
            gpu_uuid=gpu,
            assets=((args.assets, "/assets/opendde"),),
        ),
        args.root / "runtime",
    )
    runner.recover()
    environment = args.root / "environment.json"
    profile = runner.profile
    if environment.exists() and json.loads(environment.read_text()) != profile:
        raise ValueError("Research runtime changed during recovery")
    atomic_json(environment, profile)
    store = ArtifactStore(args.root / "packages")
    packages = plan["packages"] if "packages" in plan else {"reference": plan["package"]}
    for name, checksum in packages.items():
        store.ingest(args.root / f"{name}.tar.gz", checksum)
    cases = {c["id"]: Case.from_dict(c) for c in json.loads((args.root / "cases.json").read_text())}
    cancelled = threading.Event()
    timer = threading.Timer(deadline.timestamp() - time.time(), cancelled.set)
    timer.daemon = True
    timer.start()
    try:
        for task in plan["runs"]:
            folder = args.root / "calls" / task["id"]
            if (folder / "receipt.json").exists():
                if (
                    sha(folder / "output.json.gz")
                    != json.loads((folder / "receipt.json").read_text())["output_sha256"]
                ):
                    raise ValueError("Saved prediction changed")
                continue
            folder.mkdir(parents=True, exist_ok=False)
            batch = Challenge(
                tuple(cases[c] for c in task["cases"]),
                task.get("samples", 1),
                tuple(task["seed"] for _ in task["cases"]),
                digest(task),
                schema=2,
            )
            atomic_json(folder / "started.json", task | {"started": time.time()})
            with tempfile.TemporaryDirectory(dir=args.root) as temporary:
                artifact = store.materialize(
                    packages[task.get("package", "reference")], Path(temporary) / "source"
                )
                run = runner.run(artifact, batch.payload(), cancelled=cancelled)
            validate_output(run.output, batch)
            (folder / "output.json.gz").write_bytes(gzip.compress(dumps(run.output), mtime=0))
            atomic_json(
                folder / "receipt.json",
                task
                | {
                    "setup_seconds": run.setup_seconds,
                    "prediction_seconds": run.prediction_seconds,
                    "output_sha256": sha(folder / "output.json.gz"),
                    "stderr": run.stderr,
                    "provenance": run.provenance,
                    "cleanup": runner.last_cleanup,
                },
            )
            print(
                json.dumps(task | {"completed": True, "seconds": run.prediction_seconds}),
                flush=True,
            )
        atomic_json(
            args.root / "complete.json", {"runs": len(plan["runs"]), "plan_sha256": digest(plan)}
        )
    except BaseException as error:
        atomic_json(
            args.root / "failure.json",
            {
                "reason": str(error),
                "stderr": getattr(error, "stderr", ""),
                "cleanup": runner.last_cleanup,
            },
        )
        raise
    finally:
        timer.cancel()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("root", type=Path)
    prep.add_argument("--cases", type=Path, required=True)
    prep.add_argument("--alignments", type=Path, nargs="+", required=True)
    prep.add_argument("--probe", type=Path, required=True)
    prep.add_argument("--image", required=True)
    run = sub.add_parser("collect")
    run.add_argument("root", type=Path)
    run.add_argument("--assets", type=Path, required=True)
    run.add_argument("--deadline", required=True)
    args = parser.parse_args()
    (prepare if args.command == "prepare" else collect)(args)


if __name__ == "__main__":
    main()
