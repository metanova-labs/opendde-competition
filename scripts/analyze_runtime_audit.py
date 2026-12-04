import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment

from opendde_competition.challenge import Case
from opendde_competition.fidelity import Thresholds, aligned, geometry_errors, rmsd


def records(path):
    marker = "AUDIT_JSON="
    lines = [
        line[len(marker) :] for line in path.read_text().splitlines() if line.startswith(marker)
    ]
    if len(lines) != 1:
        raise ValueError(f"Expected one completed audit in {path}")
    return json.loads(lines[0])


def compare(candidate, reference, case):
    moving, target = np.asarray(candidate["coordinates"]), np.asarray(reference["coordinates"])
    matrix, details = [], []
    for x in moving:
        row = []
        for y in target:
            alternatives = []
            for permutation in case.permutations:
                rotated = aligned(x[list(permutation)], y, case.receptor)
                alternatives.append(
                    {
                        "complex_rmsd": rmsd(rotated, y),
                        "protein_rmsd": rmsd(rotated[list(case.receptor)], y[list(case.receptor)]),
                        "ligand_rmsd": rmsd(rotated[list(case.ligand)], y[list(case.ligand)]),
                    }
                )
            row.append(min(alternatives, key=lambda value: value["complex_rmsd"]))
        details.append(row)
        matrix.append([value["complex_rmsd"] for value in row])
    rows, columns = linear_sum_assignment(matrix)
    matches = []
    for i, j in zip(rows, columns, strict=True):
        a, b = candidate["summary_confidence"][i], reference["summary_confidence"][j]
        deltas = {
            key: float(
                np.max(np.abs(np.asarray(a[key], dtype=float) - np.asarray(b[key], dtype=float)))
            )
            for key in a
        }
        matches.append(
            details[i][j]
            | {"sample": int(i), "reference_sample": int(j), "summary_max_absolute": deltas}
        )
    keys = set(candidate["features"]) | set(reference["features"])
    result = {
        "case": case.id,
        "repeat": candidate["repeat"],
        "seed": candidate["seed"],
        "feature_differences": sorted(
            k for k in keys if candidate["features"].get(k) != reference["features"].get(k)
        ),
        "cpu_rng_matches": candidate["cpu_rng"] == reference["cpu_rng"],
        "cuda_rng_matches": candidate["cuda_rng"] == reference["cuda_rng"],
        "coordinates_exact": bool(np.array_equal(moving, target)),
        "output_fingerprints_equal": candidate["output_fingerprints"]
        == reference["output_fingerprints"],
        "matches": matches,
        "chemical_errors": [geometry_errors(x, case, Thresholds()) for x in moving],
    }
    for key in ("random_draws", "rotation_draws", "sampler_inputs"):
        if key in candidate and key in reference:
            result[f"{key}_match"] = candidate[key] == reference[key]
            if isinstance(candidate[key], list):
                result[f"{key}_lengths"] = [len(candidate[key]), len(reference[key])]
                result[f"{key}_first_difference"] = next(
                    (
                        i
                        for i, (a, b) in enumerate(
                            zip(candidate[key], reference[key], strict=False)
                        )
                        if a != b
                    ),
                    None,
                )
            else:
                result[f"{key}_differences"] = [
                    k
                    for k in sorted(set(candidate[key]) | set(reference[key]))
                    if candidate[key].get(k) != reference[key].get(k)
                ]
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root
    cases = {c.id: c for c in map(Case.from_dict, json.loads((root / "cases.json").read_text()))}
    report = {"comparisons": [], "summary": [], "thresholds_approved": False}
    for mode in sorted(p for p in root.iterdir() if p.is_dir() and (p / "run-1.log").exists()):
        runs = [records(mode / f"run-{process}.log") for process in (1, 2)]
        for case in cases.values():
            reference = next(r for r in runs[0] if r["case"] == case.id and r["repeat"] == 0)
            comparisons = []
            for process, run in enumerate(runs, 1):
                for row in run:
                    if row["case"] != case.id:
                        continue
                    result = compare(row, reference, case) | {
                        "process": process,
                        "mode": mode.name,
                        "self_comparison": process == 1 and row["repeat"] == 0,
                    }
                    report["comparisons"].append(result)
                    if not result["self_comparison"]:
                        comparisons.append(result)
            values = [match for c in comparisons for match in c["matches"]]
            report["summary"].append(
                {
                    "mode": mode.name,
                    "case": case.id,
                    "compared_ensembles": len(comparisons),
                    "matched_samples": len(values),
                    "all_features_equal": all(not c["feature_differences"] for c in comparisons),
                    "all_default_rng_states_equal": all(
                        c["cpu_rng_matches"] and c["cuda_rng_matches"] for c in comparisons
                    ),
                    **{
                        metric: {
                            "median": float(np.median([r[metric] for r in values])),
                            "maximum": max(r[metric] for r in values),
                        }
                        for metric in ("complex_rmsd", "protein_rmsd", "ligand_rmsd")
                    },
                }
            )
    (root / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
