"""Reuse a stopped study in a bounded, outcome-blind launch confirmation."""

import argparse
import json
import shutil
from collections import Counter
from pathlib import Path

from analyze_single_calibration import checksum

from opendde_competition.codec import atomic_json, digest

TIMING_SOURCES = (
    "examples/default_opendde/main.py",
    "scripts/package_reference.py",
    *(
        f"src/opendde_competition/{name}.py"
        for name in ("runner", "artifacts", "challenge", "codec", "fidelity")
    ),
)


def read(path):
    return json.loads(path.read_text())


def timing_evidence(root, plan, gate):
    report = read(root / "prior-timing-report.json")
    previous = read(root / "prior-timing-plan.json")
    previous_gate = read(root / "prior-timing-gate.json")
    if (
        checksum(root / "prior-timing-report.json") != plan["timing_report_sha256"]
        or digest(previous) != report["plan_sha256"]
        or digest(previous_gate) != report["gate_sha256"]
        or not report["accepted"]
        or previous_gate["timing"] != gate["timing"]
        or previous["packages"] != plan["packages"]
        or previous["image"] != plan["image"]
        or previous["limits"] != plan["limits"]
        or report["runtime"] != read(root / "environment.json")
        or any(previous["sources"][name] != plan["sources"][name] for name in TIMING_SOURCES)
        or len(report["timing"]) != 12
    ):
        raise ValueError("Reused timing must bind the same model, packages, runtime and limits")
    return report


def prepare(parent, root, timing_root):
    from validate_single import CRITERIA, sources

    original = read(parent / "plan.json")
    stopped = read(parent / "administrative-stop.json")
    current_sources = sources()
    if (
        original["collection"] != "single-answer-untouched-v1"
        or stopped["plan_sha256"] != digest(original)
        or stopped["status"] != "administratively_stopped_at_completed_execution_boundary"
        or not stopped["gpu_idle"]
        or not stopped["worker_containers_removed"]
        or original["criteria"] != CRITERIA
        or any(
            current_sources[name] != value
            for name, value in original["sources"].items()
            if name != "scripts/validate_single.py"
        )
    ):
        raise ValueError("Confirmation requires a verified stopped study and unchanged evaluator")
    runs = [r for r in original["runs"] if r["batch"] < 4 and r["repeat"] < 6]
    identities = {key for r in runs for key in r["cases"]}
    rows = [r for r in read(parent / "cases.json") if r["id"] in identities]
    if len(runs) != 24 or Counter(r["stratum"] for r in rows) != dict.fromkeys(
        ("small", "medium", "large"), 8
    ):
        raise ValueError("Use exactly the first four frozen batches, without case substitutions")
    if (
        any(
            checksum(parent / f"{name}.json") != original[f"{name}_sha256"]
            for name in ("cases", "selection")
        )
        or digest(read(parent / "gate.json")) != original["gate_sha256"]
    ):
        raise ValueError("Parent inputs changed")
    root.mkdir(parents=True, exist_ok=False)
    for name in ("gate.json", "environment.json", "reference.tar.gz", "replay.tar.gz"):
        shutil.copyfile(parent / name, root / name)
    for name in ("report", "plan", "gate"):
        shutil.copyfile(timing_root / f"{name}.json", root / f"prior-timing-{name}.json")
    atomic_json(root / "cases.json", rows)
    selection = read(parent / "selection.json")
    atomic_json(
        root / "selection.json",
        {
            "parent_selection_sha256": checksum(parent / "selection.json"),
            "pool_sha256": original["pool_sha256"],
            "selection": "First four batches in the previously frozen order; no outcomes inspected",
            "cases": [r for r in selection["cases"] if r["system_id"] in identities],
        },
    )
    reused = []
    for task in runs:
        folder = parent / "calls" / task["id"]
        if not (folder / "receipt.json").exists():
            continue
        receipt = read(folder / "receipt.json")
        if (
            any(receipt[k] != v for k, v in task.items())
            or checksum(folder / "output.json.gz") != receipt["output_sha256"]
        ):
            raise ValueError("Reused output or receipt changed")
        target = root / "calls" / task["id"]
        target.mkdir(parents=True)
        for name in ("started.json", "receipt.json", "output.json.gz"):
            shutil.copyfile(folder / name, target / name)
        reused.append({"id": task["id"], "output_sha256": receipt["output_sha256"]})
    plan = original | {
        "collection": "single-answer-confirmation-v1",
        "purpose": "User-requested bounded confirmation with preserved prior evidence. This does not complete or replace the original 72-case study. Freeze before outcome inspection; no threshold fitting.",
        "parent_plan_sha256": digest(original),
        "cases_sha256": checksum(root / "cases.json"),
        "selection_sha256": checksum(root / "selection.json"),
        "sources": current_sources,
        "runs": runs,
        "reused": reused,
        "timing_report_sha256": checksum(root / "prior-timing-report.json"),
        "analysis": "24 complexes, eight per stratum, with five default calls and one stock replay each. Eligibility uses three defaults, or four compatible answers out of five. Extra defaults on early qualifiers are retained diagnostics. Reuse prior paired timing only under identical packages, runtime and limits, and independently check current default timing health. All original fidelity and corruption criteria remain unchanged; smaller sample size reduces precision. All completed parent predictions remain preserved, including the unused second replay. Final real upload-to-result acceptance is still required.",
    }
    timing_evidence(root, plan, read(root / "gate.json"))
    atomic_json(root / "plan.json", plan)
    print(
        json.dumps(
            {
                "plan_sha256": digest(plan),
                "cases": len(rows),
                "planned_executions": len(runs),
                "reused_executions": len(reused),
                "new_executions": len(runs) - len(reused),
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("parent", "root", "timing_root"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    prepare(args.parent, args.root, args.timing_root)
