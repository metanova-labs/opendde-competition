"""Saved-data diagnostic: retain valid default answers outside the calibration core."""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

from analyze_single_calibration import checksum, controls, native_subset

from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import atomic_json, digest
from opendde_competition.experimental import ExperimentalReference, reference_document
from opendde_competition.fidelity import validate_output
from opendde_competition.single import SinglePolicy, assess


def read(path):
    return json.loads(path.read_text())


def run(args):
    previous, plan = read(args.previous), read(args.root / "plan.json")
    assert previous["plan_sha256"] == digest(plan)
    assert previous["native_sha256"] == checksum(args.native)
    assert checksum(args.root / "cases.json") == plan["cases_sha256"]
    assert read(args.root / "complete.json") == {
        "runs": len(plan["runs"]),
        "plan_sha256": digest(plan),
    }
    raw = {r["id"]: r for r in read(args.root / "cases.json")}
    cases = {key: Case.from_dict(row) for key, row in raw.items()}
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
    policy = SinglePolicy(**previous["policy"])
    assert policy.reference_mode == "consensus"
    truths = native_subset(args.native, set(cases))
    rows, totals, methods = [], Counter(), Counter()
    assert not args.output.exists()
    with args.output.with_suffix(".partial.jsonl").open("x") as partial:
        for saved in previous["rows"]:
            key, calibration = saved["case"], saved["calibration"]
            checks, additions = {}, []
            if calibration["status"] == "eligible":
                case, samples = cases[key], predictions[key]
                reference = [samples[i] for i in range(calibration["calls"])]
                for i, sample in enumerate(reference):
                    if i in calibration["reference_indices"]:
                        continue
                    result = assess(
                        sample, reference, calibration, case, policy, weighted_contacts=True
                    )
                    if result["passed"]:
                        additions.append(i)
                native = ExperimentalReference.from_dict(
                    reference_document(case, digest(raw[key]), truths[key]), case, digest(raw[key])
                )
                damaged = None
                for name, old in saved["checks"].items():
                    passed, method = old["passed"], "unchanged_existing_witness"
                    item = dict(old)
                    if additions and not passed and old["chemically_valid"]:
                        if name.startswith("replay:"):
                            value = samples[int(name.split(":")[1])]
                        else:
                            if damaged is None:
                                base = reference[calibration["reference_indices"][0]]
                                damaged = dict(controls(base, case, policy, interface=True))
                            value = damaged[name]
                        result = assess(
                            value,
                            reference,
                            calibration | {"reference_indices": additions},
                            case,
                            policy,
                            native,
                            interface=True,
                        )
                        passed, method = result["passed"], "additional_reference_assessment"
                        item["assessment"] = result
                    item |= {"passed": passed, "method": method}
                    checks[name] = item
                    group = "replay" if name.startswith("replay:") else name
                    totals[group + ":total"] += 1
                    totals[group + ":passed"] += passed
                    totals[group + ":chemically_valid"] += old["chemically_valid"]
                    methods[method] += 1
            row = {
                "case": key,
                "stratum": saved["stratum"],
                "additional_references": additions,
                "checks": checks,
            }
            rows.append(row)
            partial.write(json.dumps(row, sort_keys=True) + "\n")
            partial.flush()
    report = {
        "scope": "Exploratory saved-data check, not untouched confirmation or adopted policy. "
        "Keep eligibility, limits and existing accepted witnesses unchanged. A chemically "
        "valid default outside the calibration core can additionally witness acceptance "
        "only if it itself passes the core's existing default-only acceptance checks. "
        "No recursive expansion, extra model calls or discarded failures.",
        "source_sha256": checksum(Path(__file__)),
        "previous_report_sha256": checksum(args.previous),
        "plan_sha256": digest(plan),
        "policy": previous["policy"],
        "cases": len(rows),
        "cases_with_additions": sum(bool(r["additional_references"]) for r in rows),
        "checks": dict(totals),
        "methods": dict(methods),
        "rows": rows,
    }
    atomic_json(args.output, report)
    print(
        json.dumps({k: report[k] for k in ("cases", "cases_with_additions", "checks", "methods")})
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "previous", "native", "output"):
        parser.add_argument(name, type=Path)
    run(parser.parse_args())
