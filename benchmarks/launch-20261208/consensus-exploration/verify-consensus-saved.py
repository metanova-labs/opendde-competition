"""Verify a stricter contact bound using saved witnesses and targeted recomputation."""

import argparse
import ast
import gzip
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path

from analyze_single_calibration import checksum, controls, native_subset

from opendde_competition import single
from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import atomic_json, digest
from opendde_competition.experimental import ExperimentalReference, reference_document
from opendde_competition.fidelity import validate_output


def read(path):
    return json.loads(path.read_text())


def definitions(path):
    source = path.read_text()
    return {
        node.name: ast.get_source_segment(source, node)
        for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef)
    }


def run(args):
    old, new = definitions(Path(single.__file__)), definitions(args.candidate)
    unchanged = ("assess", "pair", "pair_matches", "chemistry", "metric_error")
    assert all(old[key] == new[key] for key in unchanged)
    spec = importlib.util.spec_from_file_location("opendde_competition.candidate", args.candidate)
    candidate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = candidate
    spec.loader.exec_module(candidate)
    previous, plan, gate = (
        read(args.previous),
        read(args.root / "plan.json"),
        read(args.root / "gate.json"),
    )
    assert previous["plan_sha256"] == digest(plan)
    assert previous["native_sha256"] == checksum(args.native)
    assert previous["policy"] == gate["policy"]
    assert read(args.root / "complete.json") == {
        "runs": len(plan["runs"]),
        "plan_sha256": digest(plan),
    }
    assert checksum(args.root / "cases.json") == plan["cases_sha256"]
    definitions_by_id = {r["id"]: r for r in read(args.root / "cases.json")}
    cases = {key: Case.from_dict(row) for key, row in definitions_by_id.items()}
    predictions = {key: {} for key in cases}
    for task in plan["runs"]:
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
    truths = native_subset(args.native, set(cases))
    policy = candidate.SinglePolicy(**(gate["policy"] | {"reference_mode": "consensus"}))
    rows, totals, methods = [], Counter(), Counter()
    assert not args.output.exists()
    with args.output.with_suffix(".partial.jsonl").open("x") as partial:
        for saved in previous["rows"]:
            key, checks = saved["case"], {}
            case, samples = cases[key], predictions[key]
            reference = [samples[i] for i in range(5)]
            calibration = candidate.calibrate(reference[:3], case, policy, weighted_contacts=True)
            if calibration["status"] != "eligible":
                calibration = candidate.calibrate(reference, case, policy, weighted_contacts=True)
            assert calibration["status"] == saved["proposal"]
            if calibration["status"] == "eligible":
                before = saved["calibration"]
                assert list(calibration["reference_indices"]) == before["reference_indices"]
                assert digest(calibration["pairs"]) == digest(before["pairs"])
                assert calibration["geometry_errors"] == before["geometry_errors"]
                assert all(calibration["limits"][k] <= before["limits"][k] for k in policy.bounds)
                assert all(
                    calibration["limits"][k] == before["limits"][k]
                    for k in policy.bounds
                    if k != "model:contact_probs"
                )
                document = reference_document(case, digest(definitions_by_id[key]), truths[key])
                native = ExperimentalReference.from_dict(
                    document, case, digest(definitions_by_id[key])
                )
                control_samples = None
                for name, result in saved["checks"].items():
                    contact_ok = (
                        result["match"]["distances"]["model:contact_probs"]
                        <= calibration["limits"]["model:contact_probs"]
                    )
                    if not result["passed"]:
                        method, passed = "stricter_bounds_preserve_rejection", False
                    elif contact_ok:
                        method, passed = "existing_valid_witness", True
                    else:
                        method = "production_assess_recomputed"
                        if name.startswith("replay:"):
                            value = samples[int(name.split(":")[1])]
                        else:
                            if control_samples is None:
                                base = reference[calibration["reference_indices"][0]]
                                control_samples = dict(controls(base, case, policy, interface=True))
                            value = control_samples[name]
                        result = candidate.assess(
                            value, reference, calibration, case, policy, native, interface=True
                        )
                        passed = result["passed"]
                    item = {
                        "passed": passed,
                        "chemically_valid": not result["geometry_errors"],
                        "method": method,
                    }
                    if method == "production_assess_recomputed":
                        item["assessment"] = result
                    checks[name] = item
                    group = "replay" if name.startswith("replay:") else name
                    totals[group + ":total"] += 1
                    totals[group + ":passed"] += passed
                    totals[group + ":chemically_valid"] += item["chemically_valid"]
                    methods[method] += 1
            row = {
                "case": key,
                "stratum": case.stratum,
                "calibration": calibration,
                "checks": checks,
            }
            rows.append(row)
            partial.write(json.dumps(row, sort_keys=True) + "\n")
            partial.flush()
    report = {
        "scope": "Exploratory verification on previously observed predictions; not untouched acceptance. Recompute every default calibration with candidate production code. Unchanged assessment functions and unchanged reference groups make tighter contact bounds monotonic: existing failures remain failures, and an existing passing witness within the tighter bound remains valid. Only uncertain witnesses need assessment recomputation. No model inference.",
        "source_sha256": checksum(Path(__file__)),
        "candidate_sha256": checksum(args.candidate),
        "previous_report_sha256": checksum(args.previous),
        "unchanged_assessment_functions": list(unchanged),
        "plan_sha256": digest(plan),
        "native_sha256": checksum(args.native),
        "policy": gate["policy"] | {"reference_mode": "consensus"},
        "cases": len(rows),
        "eligible": sum(r["calibration"]["status"] == "eligible" for r in rows),
        "checks": dict(totals),
        "verification_methods": dict(methods),
        "rows": rows,
    }
    atomic_json(args.output, report)
    print(
        json.dumps({k: report[k] for k in ("cases", "eligible", "checks", "verification_methods")})
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "previous", "candidate", "native", "output"):
        parser.add_argument(name, type=Path)
    run(parser.parse_args())
