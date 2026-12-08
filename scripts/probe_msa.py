"""Bounded matched-input MSA diagnostic; never approves a reference policy."""

import argparse
import gzip
import hashlib
import json
import subprocess
import tempfile
import threading
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from measure_warmup import CODE, LIMITS, sha

from opendde_competition.artifacts import ArtifactStore
from opendde_competition.challenge import Case, Challenge
from opendde_competition.cli import pack
from opendde_competition.codec import atomic_json, digest, dumps
from opendde_competition.fidelity import validate_output
from opendde_competition.runner import DockerConfig, DockerRunner


def prepare(args):
    source = json.loads(args.cases.read_text())
    receipt = json.loads((args.alignments / "receipt.json").read_text())
    cases = []
    for row in receipt["cases"]:
        case = next(c for c in source if c["id"] == row["case"])
        protein = case["model_input"]["sequences"][0]["proteinChain"]
        if hashlib.sha256(protein["sequence"].encode()).hexdigest() != row["sequence_sha256"]:
            raise ValueError("Alignment query differs from the prepared protein")
        unpaired = (args.alignments / row["case"] / "non_pairing.a3m").read_text()
        if hashlib.sha256(unpaired.encode()).hexdigest() != row["a3m_sha256"]:
            raise ValueError("Alignment changed")
        if row["alignment_rows"] < 2:
            raise ValueError("A query-only alignment cannot test the MSA hypothesis")
        protein |= {"unpairedMsa": unpaired, "pairedMsa": f">query\n{protein['sequence']}\n"}
        cases.append(case)
    args.root.mkdir(parents=True, exist_ok=False)
    atomic_json(args.root / "cases.json", cases)
    packages = {}
    for condition in ("msa", "no_msa"):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            for name in ("main.py", "submission.json"):
                (folder / name).write_bytes((CODE / "examples/default_opendde" / name).read_bytes())
            settings = json.loads((CODE / "examples/default_opendde/settings.json").read_text())
            atomic_json(
                folder / "settings.json",
                settings | {"sample": 1, "warmup_samples": 0, "use_msa": condition == "msa"},
            )
            packages[condition] = pack(folder, args.root / f"{condition}.tar.gz")
    runs = []
    for repeat in range(3):
        for index in range(3):
            case = cases[(index + repeat) % 3]
            order = ("msa", "no_msa") if (index + repeat) % 2 else ("no_msa", "msa")
            for condition in order:
                runs.append(
                    {
                        "id": f"{repeat}-{case['id']}-{condition}",
                        "case": case["id"],
                        "repeat": repeat,
                        "condition": condition,
                        "seed": 20261208 + repeat,
                    }
                )
    atomic_json(
        args.root / "plan.json",
        {
            "schema": 1,
            "purpose": "Exploratory matched MSA/no-MSA comparison, not untouched validation",
            "selection": "Previously observed 5WID and 5NZO variable targets plus 4DVW stable-protein control; not a random panel",
            "cases_sha256": sha(args.root / "cases.json"),
            "alignment_receipt": receipt,
            "sources": {
                name: sha(CODE / name)
                for name in ("scripts/probe_msa.py", "examples/default_opendde/main.py")
            },
            "packages": packages,
            "limits": asdict(LIMITS),
            "image": args.image,
            "runs": runs,
            "samples": 1,
            "analysis": "Compare repeatability, native structure agreement, confidence, chemistry and cost across both conditions. Three seeds per condition and complex cannot establish generality. The only model-setting difference between conditions is use_msa.",
        },
    )


def collect(args):
    plan = json.loads((args.root / "plan.json").read_text())
    if any(sha(CODE / name) != value for name, value in plan["sources"].items()):
        raise ValueError("Study source changed")
    if sha(args.root / "cases.json") != plan["cases_sha256"]:
        raise ValueError("Study inputs changed")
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
            plan["image"], LIMITS, gpu_uuid=gpu, assets=((args.assets, "/assets/opendde"),)
        ),
        args.root / "runtime",
    )
    runner.recover()
    atomic_json(args.root / "environment.json", runner.profile)
    store = ArtifactStore(args.root / "packages")
    for condition, value in plan["packages"].items():
        store.ingest(args.root / f"{condition}.tar.gz", value)
    cases = {c["id"]: Case.from_dict(c) for c in json.loads((args.root / "cases.json").read_text())}
    cancelled = threading.Event()
    timer = threading.Timer(deadline.timestamp() - time.time(), cancelled.set)
    timer.daemon = True
    timer.start()
    try:
        for task in plan["runs"]:
            directory = args.root / "calls" / task["id"]
            receipt, raw = directory / "receipt.json", directory / "output.json.gz"
            if receipt.exists():
                if sha(raw) != json.loads(receipt.read_text())["output_sha256"]:
                    raise ValueError("Saved prediction changed")
                continue
            directory.mkdir(parents=True, exist_ok=False)
            challenge = Challenge(
                (cases[task["case"]],), 1, (task["seed"],), digest(task), schema=2
            )
            atomic_json(directory / "started.json", task | {"started": time.time()})
            with tempfile.TemporaryDirectory(dir=args.root) as temporary:
                artifact = store.materialize(
                    plan["packages"][task["condition"]], Path(temporary) / "source"
                )
                run = runner.run(artifact, challenge.payload(), cancelled=cancelled)
            validate_output(run.output, challenge)
            raw.write_bytes(gzip.compress(dumps(run.output), mtime=0))
            atomic_json(
                receipt,
                task
                | {
                    "setup_seconds": run.setup_seconds,
                    "prediction_seconds": run.prediction_seconds,
                    "output_sha256": sha(raw),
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
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("root", type=Path)
    prep.add_argument("--cases", type=Path, required=True)
    prep.add_argument("--alignments", type=Path, required=True)
    prep.add_argument("--image", required=True)
    run = commands.add_parser("collect")
    run.add_argument("root", type=Path)
    run.add_argument("--assets", type=Path, required=True)
    run.add_argument("--deadline", required=True)
    args = parser.parse_args()
    (prepare if args.command == "prepare" else collect)(args)


if __name__ == "__main__":
    main()
