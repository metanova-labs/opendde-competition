"""Explore an experimental-accuracy alternative using preserved predictions only."""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

import numpy as np
from analyze_single_calibration import checksum, controls, native_subset

from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import atomic_json, digest
from opendde_competition.fidelity import aligned, rmsd, validate_output
from opendde_competition.single import SinglePolicy, assess, pair


def native_errors(sample, case, truth):
    observed = set(truth["indices"])
    if not set(case.ligand) <= observed:
        raise ValueError("Experimental ligand atoms must be complete")
    target = np.zeros_like(sample[0])
    target[truth["indices"]] = truth["coordinates"]
    protein = [i for i in case.receptor if i in observed]
    pocket = [i for i in case.pocket if i in observed]
    if len(pocket) < 3 or np.linalg.matrix_rank(target[pocket] - target[pocket].mean(0)) < 2:
        raise ValueError("Experimental pocket needs three noncollinear observed anchors")
    values = []
    for permutation in case.permutations:
        moving = sample[0][list(permutation)]
        whole = aligned(moving, target, protein)
        local = aligned(moving, target, pocket)
        values.append(
            {
                "protein_rmsd": rmsd(whole[protein], target[protein]),
                "ligand_rmsd": rmsd(local[list(case.ligand)], target[list(case.ligand)]),
            }
        )
    return values, len(protein) == len(case.receptor)


def compare(sample, reference, calibration, case, policy, truth):
    original = assess(sample, reference, calibration, case, policy)
    observations, complete_protein = native_errors(sample, case, truth)
    alternatives = {}
    for symmetry, native in enumerate(observations):
        accepted = frozenset(
            key
            for key, value in native.items()
            if value <= policy.bounds[key][0] and (key != "protein_rmsd" or complete_protein)
        )
        alternatives.setdefault(accepted, (symmetry, native))
    best = None
    for accepted, (symmetry, native) in alternatives.items():
        if any(accepted < other for other in alternatives):
            continue
        alternative = {key: key in accepted for key in native}
        limits = calibration["limits"] | {
            key: 1e300 for key, passed in alternative.items() if passed
        }
        for index in calibration["reference_indices"]:
            measured = pair(sample, reference[index], case, policy, limits)
            candidate = {
                "normalized": measured["normalized"],
                "reference": index,
                "native_symmetry": symmetry,
                "native": native,
                "native_alternative": alternative,
                "distances": measured["distances"],
            }
            if best is None or candidate["normalized"] < best["normalized"]:
                best = candidate
    return {
        "original_passed": original["passed"],
        "original_failures": original["failures"],
        "passed": not original["geometry_errors"] and best["normalized"] <= 1,
        "geometry_errors": original["geometry_errors"],
        "complete_experimental_protein": complete_protein,
        "experimental_pocket_atoms": len(set(case.pocket) & set(truth["indices"])),
        "pocket_atoms": len(case.pocket),
        "match": best,
    }


def study(root, all_calls=False):
    plan = json.loads((root / "plan.json").read_text())
    report = json.loads((root / "report.json").read_text())
    if (
        report["plan_sha256"] != digest(plan)
        or checksum(root / "cases.json") != plan["cases_sha256"]
        or json.loads((root / "complete.json").read_text())
        != {"runs": len(plan["runs"]), "plan_sha256": digest(plan)}
    ):
        raise ValueError("Use a complete preserved study with unchanged inputs")
    cases = {c["id"]: Case.from_dict(c) for c in json.loads((root / "cases.json").read_text())}
    samples = {key: {} for key in cases}
    for task in plan["runs"]:
        folder = root / "calls" / task["id"]
        receipt = json.loads((folder / "receipt.json").read_text())
        path = folder / "output.json.gz"
        if checksum(path) != receipt["output_sha256"]:
            raise ValueError("Saved prediction checksum mismatch")
        challenge = Challenge(
            tuple(cases[key] for key in task["cases"]),
            1,
            (task["seed"],) * len(task["cases"]),
            digest(task),
            schema=2,
        )
        decoded = validate_output(json.loads(gzip.decompress(path.read_bytes())), challenge)
        for key, values in decoded.items():
            samples[key][task["repeat"]] = values[0]
    policy = SinglePolicy(**json.loads((root / "gate.json").read_text())["policy"])
    for row in report["cases"]:
        calibration = row["calibration"]
        if calibration["status"] != "eligible":
            continue
        key = row["case"]
        refs = [samples[key][i] for i in range(5 if all_calls else calibration["calls"])]
        base = refs[calibration["reference_indices"][0]]
        yield (
            cases[key],
            policy,
            refs,
            calibration,
            (
                [(f"replay:{i}", samples[key][i]) for i in (5, 6)]
                + list(controls(base, cases[key], policy))
            ),
        )


def campaign(root):
    history = json.loads((root / "history.json").read_text())
    policy = SinglePolicy(**json.loads((root / "gate.json").read_text())["policy"])
    for record in history:
        attempt = record["attempts"][-1]
        qualification = attempt["decision"]["result"]["reference_qualification"]
        if not qualification["selected"]:
            continue
        report = root / "results" / (qualification["report"] + ".json")
        if checksum(report) != qualification["report"]:
            raise ValueError("Saved eligibility report checksum mismatch")
        calibrations = json.loads(report.read_text())["cases"]
        cases = {}
        for row in attempt["challenge"]["manifest"]["case_refs"]:
            if row["id"] not in qualification["selected"]:
                continue
            sha = row["artifact"]
            path = root / "backup/objects/opendde-staging-results/sha256" / sha[:2] / sha
            if checksum(path) != sha:
                raise ValueError("Saved case checksum mismatch")
            cases[row["id"]] = Case.from_dict(json.loads(path.read_text()))
        samples = {key: {} for key in cases}
        for run in attempt["runs"]:
            path = root / "results" / (run["output"] + ".json")
            if checksum(path) != run["output"]:
                raise ValueError("Saved prediction checksum mismatch")
            value = json.loads(path.read_text())
            selected = {key: val for key, val in value["predictions"].items() if key in cases}
            challenge = Challenge(
                tuple(cases[key] for key in selected),
                1,
                (0,) * len(selected),
                value["nonce"],
                schema=value["schema"],
            )
            decoded = validate_output(value | {"predictions": selected}, challenge)
            for key, values in decoded.items():
                samples[key][run["role"], run["repeat"]] = values[0]
        for key, case in cases.items():
            calibration = calibrations[key]
            refs = [samples[key]["reference", i] for i in range(calibration["calls"])]
            yield (
                case,
                policy,
                refs,
                calibration,
                [(role, samples[key][role, 0]) for role in ("incumbent", "challenger")],
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("native", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--campaign", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("Do not overwrite a diagnostic")
    groups = list((campaign if args.campaign else study)(args.root))
    truths = native_subset(args.native, {case.id for case, *_ in groups})
    results = []
    for case, policy, reference, calibration, candidates in groups:
        checks = {
            name: compare(sample, reference, calibration, case, policy, truths[case.id])
            for name, sample in candidates
        }
        results.append({"case": case.id, "stratum": case.stratum, "checks": checks})
        with args.output.with_suffix(".partial.jsonl").open("a") as stream:
            stream.write(json.dumps(results[-1], allow_nan=False) + "\n")
        print(json.dumps({"completed_cases": len(results), "case": case.id}), flush=True)
    counts = {}
    for row in results:
        for name, check in row["checks"].items():
            group = "replay" if name.startswith("replay:") else name
            count = counts.setdefault(group, Counter())
            count.update(
                total=1, original_passed=int(check["original_passed"]), passed=int(check["passed"])
            )
    result = {
        "scope": "Exploratory saved-data analysis. Original eligibility, chemistry, model-output limits and results remain unchanged. A structural endpoint may alternatively meet the existing tolerance floor against experiment: protein 1 A (only with complete experimental protein) or ligand 2 A. One native atom permutation and one default atom permutation are used for their respective references. No policy approval or untouched-validation claim.",
        "source_sha256": checksum(Path(__file__)),
        "input_report_sha256": checksum(
            args.root / ("history.json" if args.campaign else "report.json")
        ),
        "native_sha256": checksum(args.native),
        "summary": counts,
        "cases": results,
    }
    atomic_json(args.output, result)
    print(json.dumps({"output": str(args.output), "cases": len(results), "summary": counts}))


if __name__ == "__main__":
    main()
