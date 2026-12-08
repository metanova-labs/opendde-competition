"""Retain all five stock samples to diagnose ranking-related chemistry failures."""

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
    report = json.loads((args.validation / "report.json").read_text())
    original = json.loads((args.validation / "plan.json").read_text())
    if report["accepted"] or report["plan_sha256"] != digest(original):
        raise ValueError("This diagnostic must follow the preserved failed validation")
    selected = {
        row["case"]
        for row in report["cases"]
        if row["calibration"]["status"] == "excluded"
        and sum(not errors for errors in row["calibration"]["geometry_errors"]) < 4
    }
    for stratum in ("small", "medium", "large"):
        eligible = sorted(
            (
                r["case"]
                for r in report["cases"]
                if r["stratum"] == stratum and r["calibration"]["status"] == "eligible"
            ),
            key=digest,
        )
        selected.update(eligible[:2])
    cases = [
        row
        for row in json.loads((args.validation / "cases.json").read_text())
        if row["id"] in selected
    ]
    if len(selected) != 22 or len(cases) != len(selected):
        raise ValueError("Expected all sixteen chemical exclusions and six eligible controls")
    args.root.mkdir(parents=True, exist_ok=False)
    atomic_json(args.root / "cases.json", cases)
    with tempfile.TemporaryDirectory() as temporary:
        source = Path(temporary)
        for name in ("main.py", "submission.json"):
            (source / name).write_bytes((CODE / "examples/default_opendde" / name).read_bytes())
        settings = json.loads((CODE / "examples/default_opendde/settings.json").read_text())
        atomic_json(
            source / "settings.json",
            settings
            | {
                "sample": 5,
                "output_samples": 5,
                "warmup_samples": 0,
                "use_msa": True,
            },
        )
        package = pack(source, args.root / "reference.tar.gz")
    runs = []
    ordered = sorted(selected, key=digest)
    for repeat in range(3):
        order = ordered[repeat:] + ordered[:repeat]
        for batch, start in enumerate(range(0, len(order), 4)):
            runs.append(
                {
                    "id": f"call-{repeat}-batch-{batch}",
                    "repeat": repeat,
                    "samples": 5,
                    "cases": order[start : start + 4],
                    "seed": int(digest(["valid-ranking-diagnostic-v1", repeat])[:8], 16) % 2**31,
                }
            )
    limits = replace(
        LIMITS,
        input_bytes=256 * 1024**2,
        stdout_bytes=256 * 1024**2,
        setup_seconds=600,
        prediction_seconds=1800,
    )
    definitions = {r["id"]: Case.from_dict(r) for r in cases}
    for task in runs:
        challenge = Challenge(
            tuple(definitions[key] for key in task["cases"]),
            5,
            (task["seed"],) * len(task["cases"]),
            digest(task),
            schema=2,
        )
        if len(dumps(challenge.payload())) > limits.input_bytes:
            raise ValueError("Diagnostic exceeds its input envelope")
    atomic_json(
        args.root / "plan.json",
        {
            "schema": 1,
            "collection": "known-case-chemical-ranking-diagnostic-v1",
            "purpose": "Post-failure diagnostic, not untouched validation. The default model is unchanged; all five outputs are retained for analysis.",
            "selection": "All sixteen reference exclusions with fewer than four valid default calls, plus the first two eligible controls per stratum ordered by canonical ID digest. No unobserved cases.",
            "source_report_sha256": sha(args.validation / "report.json"),
            "source_cases_sha256": original["cases_sha256"],
            "cases_sha256": sha(args.root / "cases.json"),
            "package": package,
            "image": original["image"],
            "limits": asdict(limits),
            "runs": runs,
            "sources": {
                name: sha(CODE / name)
                for name in (
                    "scripts/probe_valid_ranking.py",
                    "scripts/collect_single_calibration.py",
                    "examples/default_opendde/main.py",
                )
            },
            "analysis": "Compare highest stock ranking with highest ranking among chemically admissible stock answers. When no valid answer exists, preserve the failure. Retain per-sample geometry, native agreement and confidence. Never select by experimental coordinates. Do not authorize a new gate or reference from this selected diagnostic alone.",
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("root", type=Path)
    prep.add_argument("--validation", type=Path, required=True)
    run = commands.add_parser("collect")
    run.add_argument("root", type=Path)
    run.add_argument("--assets", type=Path, required=True)
    run.add_argument("--deadline", required=True)
    args = parser.parse_args()
    (prepare if args.command == "prepare" else collect)(args)


if __name__ == "__main__":
    main()
