"""Verify production calibration against saved diagnostic outcomes, without inference."""

import argparse
import ast
import gzip
import importlib.util
import json
import sys
from pathlib import Path

from analyze_single_calibration import checksum

from opendde_competition import single
from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import atomic_json, digest
from opendde_competition.fidelity import validate_output


def read(path):
    return json.loads(path.read_text())


def functions(path):
    source = path.read_text()
    return {
        node.name: ast.dump(node, include_attributes=False)
        for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef)
    }


def run(args):
    old, new = functions(Path(single.__file__)), functions(args.candidate)
    unchanged = ("assess", "pair", "pair_matches", "chemistry", "metric_error")
    assert all(old[key] == new[key] for key in unchanged)
    spec = importlib.util.spec_from_file_location("opendde_competition.candidate", args.candidate)
    candidate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = candidate
    spec.loader.exec_module(candidate)
    baseline, diagnostic, plan = (
        read(args.baseline),
        read(args.diagnostic),
        read(args.root / "plan.json"),
    )
    assert diagnostic["previous_report_sha256"] == checksum(args.baseline)
    assert baseline["plan_sha256"] == diagnostic["plan_sha256"] == digest(plan)
    assert baseline["policy"] == diagnostic["policy"]
    assert checksum(args.root / "cases.json") == plan["cases_sha256"]
    cases = {row["id"]: Case.from_dict(row) for row in read(args.root / "cases.json")}
    predictions = {key: {} for key in cases}
    for task in plan["runs"]:
        if task["repeat"] >= 5:
            continue
        folder = args.root / "calls" / task["id"]
        receipt = read(folder / "receipt.json")
        assert all(receipt[key] == value for key, value in task.items())
        assert checksum(folder / "output.json.gz") == receipt["output_sha256"]
        challenge = Challenge(
            tuple(cases[key] for key in task["cases"]),
            1,
            (task["seed"],) * len(task["cases"]),
            digest(task),
            schema=2,
        )
        parsed = validate_output(
            json.loads(gzip.decompress((folder / "output.json.gz").read_bytes())), challenge
        )
        for key, samples in parsed.items():
            assert task["repeat"] not in predictions[key]
            predictions[key][task["repeat"]] = samples[0]
    policy = candidate.SinglePolicy(**(baseline["policy"] | {"reference_mode": "supported"}))
    previous = {row["case"]: row for row in baseline["rows"]}
    verified = []
    for row in diagnostic["rows"]:
        key = row["case"]
        calibration = previous[key]["calibration"]
        reference = [predictions[key][i] for i in range(calibration["calls"])]
        measured = candidate.calibrate(reference, cases[key], policy, weighted_contacts=True)
        expected = calibration.copy()
        if calibration["status"] == "eligible":
            expected |= {
                "core_reference_indices": calibration["reference_indices"],
                "reference_indices": calibration["reference_indices"]
                + row["additional_references"],
            }
        assert digest(measured) == digest(expected), key
        verified.append(key)
    report = {
        "scope": "Every production calibration is recomputed from verified saved default outputs. "
        "Exact equality to the explored calibration, including core, extra references and "
        "limits, plus unchanged assessment functions establishes the saved diagnostic "
        "outcomes for this code. No model execution or untouched-validation claim.",
        "source_sha256": checksum(Path(__file__)),
        "candidate_sha256": checksum(args.candidate),
        "baseline_sha256": checksum(args.baseline),
        "diagnostic_sha256": checksum(args.diagnostic),
        "unchanged_assessment_functions": list(unchanged),
        "verified_cases": verified,
        "complete": True,
    }
    assert not args.output.exists()
    atomic_json(args.output, report)
    print(json.dumps({"verified_cases": len(verified), "complete": True}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "baseline", "diagnostic", "candidate", "output"):
        parser.add_argument(name, type=Path)
    run(parser.parse_args())
