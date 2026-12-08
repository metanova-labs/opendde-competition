"""Compare stock one-sample and five-sample calls on known calibration subjects."""

import argparse
import json
import tempfile
from dataclasses import asdict, replace
from pathlib import Path

from collect_single_calibration import collect
from measure_warmup import CODE, LIMITS, sha

from opendde_competition.challenge import Case, Challenge
from opendde_competition.cli import pack
from opendde_competition.codec import atomic_json, digest, dumps


def prepare(args):
    prefixes = ("8chj", "6sj8", "4i9h", "4j93", "4dvw", "5am6")
    cases = [c for c in json.loads(args.cases.read_text()) if c["id"].split("__")[0] in prefixes]
    if len(cases) != len(prefixes) or any(
        not c["model_input"]["sequences"][0]["proteinChain"].get("unpairedMsa") for c in cases
    ):
        raise ValueError("Use all six declared prior subjects with frozen MSAs")
    args.root.mkdir(parents=True, exist_ok=False)
    atomic_json(args.root / "cases.json", cases)
    packages = {}
    for count in (1, 5):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            for name in ("main.py", "submission.json"):
                (source / name).write_bytes((CODE / "examples/default_opendde" / name).read_bytes())
            settings = json.loads((CODE / "examples/default_opendde/settings.json").read_text())
            atomic_json(
                source / "settings.json",
                settings
                | {"sample": count, "output_samples": count, "use_msa": True, "warmup_samples": 0},
            )
            packages[str(count)] = pack(source, args.root / f"{count}.tar.gz")
    runs = []
    for repeat in range(3):
        ordered = cases[repeat:] + cases[:repeat]
        for count in (1, 5) if repeat % 2 == 0 else (5, 1):
            runs.append(
                {
                    "id": f"{repeat}-samples-{count}",
                    "repeat": repeat,
                    "samples": count,
                    "package": str(count),
                    "cases": [c["id"] for c in ordered],
                    "seed": 20261208 + repeat,
                }
            )
    limits = replace(LIMITS, input_bytes=64 * 1024**2, stdout_bytes=256 * 1024**2)
    definitions = {c["id"]: Case.from_dict(c) for c in cases}
    for task in runs:
        batch = Challenge(
            tuple(definitions[c] for c in task["cases"]),
            task["samples"],
            (task["seed"],) * len(cases),
            digest(task),
            schema=2,
        )
        if len(dumps(batch.payload())) > limits.input_bytes:
            raise ValueError("Frozen sample-count probe exceeds its input bound")
    atomic_json(
        args.root / "plan.json",
        {
            "schema": 1,
            "purpose": "Exploratory reference-quality diagnostic, not untouched validation or a competitor ensemble requirement",
            "selection": "Six previously observed cases spanning recurring ligand chemistry failures, pose variation and stable experimental disagreement; deliberate diagnostic selection",
            "cases_sha256": sha(args.root / "cases.json"),
            "source_cases_sha256": sha(args.cases),
            "sources": {
                name: sha(CODE / name)
                for name in (
                    "scripts/probe_sample_count.py",
                    "scripts/collect_single_calibration.py",
                    "examples/default_opendde/main.py",
                )
            },
            "image": args.image,
            "packages": packages,
            "limits": asdict(limits),
            "runs": runs,
            "analysis": "Retain all outputs. Select exactly one answer per call by the stock ranking_score, with original sample index breaking ties. Compare chemistry, native agreement, reference variability and paired elapsed costs. Do not select by native accuracy or custom chemistry filtering. N_sample=5 is the upstream CLI default; no competitor is required to emit five answers. Six targets and three calls per condition do not validate a final gate.",
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("root", type=Path)
    prep.add_argument("--cases", type=Path, required=True)
    prep.add_argument("--image", required=True)
    run = commands.add_parser("collect")
    run.add_argument("root", type=Path)
    run.add_argument("--assets", type=Path, required=True)
    run.add_argument("--deadline", required=True)
    args = parser.parse_args()
    (prepare if args.command == "prepare" else collect)(args)


if __name__ == "__main__":
    main()
