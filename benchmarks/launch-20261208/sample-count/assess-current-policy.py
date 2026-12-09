"""Assess saved reduced-sampling predictions without buying new inference."""

import argparse
import gzip
import json
from pathlib import Path

from analyze_single_calibration import checksum
from validate_single import sources

from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import atomic_json, digest
from opendde_competition.experimental import ExperimentalReference, reference_document
from opendde_competition.fidelity import validate_output
from opendde_competition.single import SinglePolicy, assess, calibrate, chemistry


def read(path):
    return json.loads(path.read_text())


parser = argparse.ArgumentParser(description=__doc__)
for name in ("root", "native", "gate", "output"):
    parser.add_argument(name, type=Path)
args = parser.parse_args()
assert not args.output.exists()
plan, gate = read(args.root / "plan.json"), read(args.gate)
assert read(args.root / "complete.json") == {
    "runs": len(plan["runs"]),
    "plan_sha256": digest(plan),
}
assert checksum(args.root / "cases.json") == plan["cases_sha256"]
definitions = {r["id"]: r for r in read(args.root / "cases.json")}
cases = {key: Case.from_dict(row) for key, row in definitions.items()}
native_source = read(args.native)
native = {r["id"]: r for r in native_source["cases"]}
policy = SinglePolicy(**gate["policy"])
predictions, receipts, selection = {}, [], []
for task in plan["runs"]:
    folder = args.root / "calls" / task["id"]
    receipt = read(folder / "receipt.json")
    path = folder / "output.json.gz"
    assert checksum(path) == receipt["output_sha256"]
    assert all(receipt[k] == v for k, v in task.items())
    batch = Challenge(
        tuple(cases[key] for key in task["cases"]),
        task["samples"],
        (task["seed"],) * len(task["cases"]),
        digest(task),
        schema=2,
    )
    output = validate_output(json.loads(gzip.decompress(path.read_bytes())), batch)
    receipts.append(receipt)
    for key, samples in output.items():
        valid = [i for i, sample in enumerate(samples) if not chemistry(sample, cases[key], policy)]
        chosen = max(
            valid or range(len(samples)), key=lambda i: float(samples[i][1]["ranking_score"])
        )
        predictions.setdefault((key, task["samples"]), {})[task["repeat"]] = samples[chosen]
        selection.append(
            {"case": key, "call": task["id"], "selected_index": chosen, "valid_candidates": valid}
        )
rows = []
for key, case in cases.items():
    assert set(predictions[key, 5]) == set(predictions[key, 1]) == {0, 1, 2}
    reference = [predictions[key, 5][i] for i in range(3)]
    qualification = calibrate(reference, case, policy, weighted_contacts=True)
    document = reference_document(case, digest(definitions[key]), native[key])
    truth = ExperimentalReference.from_dict(document, case, digest(definitions[key]))
    assessments = []
    if qualification["status"] == "eligible":
        assessments = [
            assess(
                predictions[key, 1][i],
                reference,
                qualification,
                case,
                policy,
                truth,
                interface=True,
            )
            for i in range(3)
        ]
    rows.append({"case": key, "calibration": qualification, "reduced_sampling": assessments})
report = {
    "scope": "Saved real changed-compute diagnostic, not an untouched validation or promotion trial. Six deliberately selected historical cases; three calls per condition. Default selects the highest-ranked chemically valid answer from five saved candidates. Reduced compute uses one generated candidate. Both conditions originally returned every generated sample, so historical batch times do not isolate the launch one-output protocol. Seed-matched conditions are not independent. No additional calibration calls or inference were run; unresolved references remain unresolved. This does not amend the frozen confirmation policy.",
    "approved": False,
    "plan_sha256": digest(plan),
    "gate_sha256": digest(gate),
    "native_source_sha256": checksum(args.native),
    "sources": sources(),
    "analysis_sha256": checksum(Path(__file__)),
    "cases": rows,
    "selection": selection,
    "receipts": receipts,
    "summary": {
        "cases": len(cases),
        "eligible": sum(row["calibration"]["status"] == "eligible" for row in rows),
        "assessed": sum(len(row["reduced_sampling"]) for row in rows),
        "passed": sum(r["passed"] for row in rows for r in row["reduced_sampling"]),
    },
}
atomic_json(args.output, report)
print(json.dumps(report["summary"]))
