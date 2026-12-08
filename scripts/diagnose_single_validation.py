"""Explain a completed validation failure without changing its frozen result."""

import argparse
import gzip
import itertools
import json
from collections import Counter
from pathlib import Path

import numpy as np
from analyze_single_calibration import checksum, native_subset

from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import atomic_json, digest
from opendde_competition.fidelity import validate_output
from opendde_competition.single import SinglePolicy, assess


def signed_volume(coordinates, center):
    a, b, c, d, sign = center
    return float(sign * np.linalg.det(coordinates[[b, c, d]] - coordinates[a]))


def clusters(calibration, minimum):
    pairs = {(p["a"], p["b"]): p for p in calibration["pairs"]}
    valid = [i for i, errors in enumerate(calibration["geometry_errors"]) if not errors]
    for count in range(len(valid), minimum - 1, -1):
        found = []
        for indices in itertools.combinations(valid, count):
            edges = [pairs[a, b] for a, b in itertools.combinations(indices, 2)]
            scale = max(edge["normalized"] for edge in edges)
            if scale <= 0.5:
                found.append((scale, indices, edges))
        if found:
            return min(found)
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "native", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    report_path = args.root / "report.json"
    report = json.loads(report_path.read_text())
    plan = json.loads((args.root / "plan.json").read_text())
    if report["plan_sha256"] != digest(plan):
        raise ValueError("Diagnostic must bind the completed validation")
    policy = SinglePolicy(**json.loads((args.root / "gate.json").read_text())["policy"])
    cases = {r["id"]: Case.from_dict(r) for r in json.loads((args.root / "cases.json").read_text())}
    truth = native_subset(args.native, set(cases))
    samples = {key: {} for key in cases}
    for task in plan["runs"]:
        folder = args.root / "calls" / task["id"]
        receipt = json.loads((folder / "receipt.json").read_text())
        output = folder / "output.json.gz"
        if checksum(output) != receipt["output_sha256"]:
            raise ValueError("Prediction changed since collection")
        challenge = Challenge(
            tuple(cases[key] for key in task["cases"]),
            1,
            (task["seed"],) * len(task["cases"]),
            digest(task),
            schema=2,
        )
        parsed = validate_output(json.loads(gzip.decompress(output.read_bytes())), challenge)
        for key, values in parsed.items():
            samples[key][task["repeat"]] = values[0]
    results = []
    for row in report["cases"]:
        case, calibration = cases[row["case"]], row["calibration"]
        native = np.zeros_like(samples[case.id][0][0])
        native[truth[case.id]["indices"]] = truth[case.id]["coordinates"]
        centers = []
        for center in case.chirality:
            a, b, c, d, sign = center
            centers.append(
                {
                    "atoms": [case.atoms[i] for i in (a, b, c, d)],
                    "expected_sign": sign,
                    "native_signed_volume": signed_volume(native, center),
                    "prediction_signed_volumes": [
                        signed_volume(samples[case.id][i][0], center) for i in range(7)
                    ],
                }
            )
        compatible = clusters(calibration, 3)
        trial = None
        if compatible:
            _, indices, edges = compatible
            trial_calibration = calibration | {
                "status": "eligible",
                "reference_indices": indices,
                "limits": {
                    key: max(floor, 2 * max(edge["distances"][key] for edge in edges))
                    for key, (floor, _) in policy.bounds.items()
                },
            }
            trial = [
                assess(
                    samples[case.id][i],
                    [samples[case.id][j] for j in range(calibration["calls"])],
                    trial_calibration,
                    case,
                    policy,
                )
                for i in (5, 6)
            ]
        valid = [i for i, errors in enumerate(calibration["geometry_errors"]) if not errors]
        blockers = []
        if calibration["status"] != "eligible" and len(valid) >= 4:
            pairs = {(p["a"], p["b"]): p for p in calibration["pairs"]}
            choices = []
            for subset in itertools.combinations(valid, 4):
                edges = [pairs[a, b] for a, b in itertools.combinations(subset, 2)]
                scaled = {
                    key: max(e["distances"][key] for e in edges) / (cap / 2)
                    for key, (_, cap) in policy.bounds.items()
                }
                choices.append((max(scaled.values()), subset, scaled))
            blockers = [key for key, scale in min(choices)[2].items() if scale > 1]
        results.append(
            {
                "case": case.id,
                "stratum": case.stratum,
                "eligible": calibration["status"] == "eligible",
                "valid_default_calls": len(valid),
                "calls": calibration["calls"],
                "eligibility_blockers": blockers,
                "native_invalid_stereocenters": sum(
                    c["native_signed_volume"] <= 1e-6 for c in centers
                ),
                "stereocenters": centers,
                "exploratory_three_support_replays": trial,
            }
        )
    summary = {}
    for stratum in ("small", "medium", "large"):
        rows = [r for r in results if r["stratum"] == stratum]
        excluded = [r for r in rows if not r["eligible"]]
        trials = [r for r in rows if r["exploratory_three_support_replays"] is not None]
        replays = [v for r in trials for v in r["exploratory_three_support_replays"]]
        summary[stratum] = {
            "cases": len(rows),
            "eligible": len(rows) - len(excluded),
            "excluded_insufficient_valid_chemistry": sum(
                r["valid_default_calls"] < 4 for r in excluded
            ),
            "excluded_endpoint_blockers": dict(
                Counter(k for r in excluded for k in r["eligibility_blockers"])
            ),
            "native_invalid_stereocenters": sum(r["native_invalid_stereocenters"] for r in rows),
            "exploratory_three_support_eligible": len(trials),
            "exploratory_three_support_replays": len(replays),
            "exploratory_three_support_passes": sum(r["passed"] for r in replays),
        }
    result = {
        "scope": "Post-validation diagnosis, not release approval or independent validation. Three-support comparison retains all candidate accuracy caps and chemistry checks; it changes default cluster support only. The original failure remains unchanged. Signed tetrahedral volumes compare mapped input stereocenters with native and predicted coordinates; positive is the required handedness, not an accuracy score.",
        "report_sha256": checksum(report_path),
        "source_sha256": checksum(Path(__file__)),
        "summary": summary,
        "cases": results,
    }
    atomic_json(args.output, result)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
