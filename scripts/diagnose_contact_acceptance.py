"""Explore experimental interface-contact agreement on preserved predictions."""

import argparse
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

import numpy as np
from analyze_single_calibration import checksum, controls, native_subset
from diagnose_native_acceptance import study

from opendde_competition.codec import atomic_json, digest
from opendde_competition.experimental import ExperimentalReference, reference_document
from opendde_competition.fidelity import aligned, rmsd
from opendde_competition.single import assess, calibrate, metric_error, pair


def interface(case, native):
    representatives = []
    for token in range(max(case.atom_to_token) + 1):
        atoms = [i for i, value in enumerate(case.atom_to_token) if value == token]
        if len(atoms) == 1:
            representatives.append(atoms[0])
        else:
            names = {case.atoms[i].rsplit(":", 1)[-1]: i for i in atoms}
            representatives.append(names.get("CB", names["CA"]))
    receptor = np.array([i in case.receptor for i in representatives])
    observed = np.array([i in native.observed for i in representatives])
    cross = receptor[:, None] != receptor[None, :]
    known = cross & observed[:, None] & observed[None, :]
    coordinates = native.target[representatives]
    contacts = np.linalg.norm(coordinates[:, None] - coordinates[None, :], axis=-1) < 8
    return known, cross & ~known, contacts


def native_mapping(sample, case, native):
    pocket = sorted(set(case.pocket) & native.observed)
    errors = []
    for permutation in case.permutations:
        fitted = aligned(sample[0][list(permutation)], native.target, pocket)
        errors.append(rmsd(fitted[list(case.ligand)], native.target[list(case.ligand)]))
    return int(np.argmin(errors))


def contact_value(sample, case, symmetry):
    mapping = case.token_permutation(case.permutations[symmetry])
    return sample[1]["contact_probs"][np.ix_(mapping, mapping)]


def mapped_sample(sample, case, permutation):
    if any(
        case.atoms[i].split(":")[0] != case.atoms[j].split(":")[0]
        for i, j in enumerate(permutation)
    ):
        raise ValueError("This diagnostic supports the single-protein, single-ligand pool")
    metrics = {}
    for key, value in sample[1].items():
        for axes, mapping in (
            (case.metric_atom_axes.get(key, ()), permutation),
            (case.metric_token_axes.get(key, ()), case.token_permutation(permutation)),
        ):
            for axis in axes:
                value = np.take(value, mapping, axis=axis)
        metrics[key] = value
    return sample[0][list(permutation)], metrics


def errors(value, known, contacts):
    return {
        name: float(np.abs(value[mask] - contacts[mask]).mean())
        for name, mask in (("positive", known & contacts), ("negative", known & ~contacts))
        if mask.any()
    }


def compare(sample, reference, calibration, case, policy, native, weighted=False):
    original = assess(
        sample, reference, calibration, case, policy, native, weighted_contacts=weighted
    )
    result = {
        "original_passed": original["passed"],
        "passed": original["passed"],
        "original_failures": original["failures"],
        "alternative": None,
    }
    if original["passed"] or original["geometry_errors"]:
        return result
    known, unknown, contacts = interface(case, native)
    if not known.any():
        return result
    values = sample[1]["contact_probs"]
    if values.min() < -1e-6 or values.max() > 1 + 1e-6:
        return result
    limits = calibration["limits"]
    comparisons, remaining_errors = {}, {}
    for accepted, witness in native.alternatives(sample, case, policy, all_symmetries=weighted):
        if "ligand_rmsd" not in accepted:
            continue
        candidate_errors = errors(contact_value(sample, case, witness["symmetry"]), known, contacts)
        for index in calibration["reference_indices"]:
            ref = reference[index]
            ref_symmetry = native_mapping(ref, case, native)
            bounds = errors(contact_value(ref, case, ref_symmetry), known, contacts)
            if any(candidate_errors[key] > bounds[key] for key in candidate_errors):
                continue
            for si, permutation in enumerate(case.permutations):
                single = replace(case, permutations=(tuple(range(len(case.atoms))),))
                selection = limits | dict.fromkeys(accepted | {"model:contact_probs"}, 1e300)
                cache_key = index, accepted, si
                if cache_key not in comparisons:
                    comparisons[cache_key] = pair(
                        mapped_sample(sample, case, permutation),
                        ref,
                        single,
                        policy,
                        selection,
                        weighted,
                    )
                measured = comparisons[cache_key]
                value = contact_value(sample, case, si)
                target = ref[1]["contact_probs"]
                remaining_key = index, si
                if remaining_key not in remaining_errors:
                    remaining = metric_error(
                        np.where(known, target, value), target, "contact_probs", case, weighted
                    )
                    if unknown.any():
                        remaining = max(
                            remaining, float(np.abs(value[unknown] - target[unknown]).mean())
                        )
                        active = unknown & (np.maximum(value, target) >= 0.5)
                        if active.any():
                            remaining = max(
                                remaining, float(np.abs(value[active] - target[active]).mean())
                            )
                        if weighted:
                            for mask in (unknown, active):
                                weights = np.clip(np.maximum(value[mask], target[mask]), 0, 1)
                                if weights.sum() > 0:
                                    remaining = max(
                                        remaining,
                                        float(
                                            np.sum(np.abs(value[mask] - target[mask]) * weights)
                                            / weights.sum()
                                        ),
                                    )
                    remaining_errors[remaining_key] = remaining
                remaining = remaining_errors[remaining_key]
                if measured["normalized"] <= 1 and remaining <= limits["model:contact_probs"]:
                    return result | {
                        "passed": True,
                        "alternative": {
                            "reference": index,
                            "native_reference_symmetry": ref_symmetry,
                            "native_candidate_symmetry": witness["symmetry"],
                            "default_symmetry": si,
                            "native_errors": candidate_errors,
                            "native_bounds": bounds,
                            "remaining_contact_error": remaining,
                            "remaining_contact_limit": limits["model:contact_probs"],
                            "observed_interface_pairs": int(known.sum()),
                            "unobserved_interface_pairs": int(unknown.sum()),
                        },
                    }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("native", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--weighted", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("Do not overwrite a diagnostic")
    groups = list(study(args.root, all_calls=args.weighted))
    truths = native_subset(args.native, {case.id for case, *_ in groups})
    summary, rows = {}, []
    for case, policy, reference, calibration, candidates in groups:
        if args.weighted:
            calibration = calibrate(reference[:3], case, policy, weighted_contacts=True)
            if calibration["status"] != "eligible":
                calibration = calibrate(reference, case, policy, weighted_contacts=True)
            if calibration["status"] != "eligible":
                rows.append({"case": case.id, "calibration": calibration, "checks": {}})
                continue
            reference = reference[: calibration["calls"]]
            base = reference[calibration["reference_indices"][0]]
            candidates = candidates[:2] + list(controls(base, case, policy))
        native = ExperimentalReference.from_dict(
            reference_document(case, digest(case.id), truths[case.id]), case, digest(case.id)
        )
        known, _, _ = interface(case, native)
        extra = []
        for name, sample in candidates[:2]:
            value = sample[1]["contact_probs"]
            for label, corrupted in (
                ("zero", np.zeros_like(value)),
                ("one", np.ones_like(value)),
                ("half", np.full_like(value, 0.5)),
                ("flipped", 1 - value),
            ):
                extra.append(
                    (
                        f"interface:{label}:{name}",
                        (
                            sample[0],
                            sample[1] | {"contact_probs": np.where(known, corrupted, value)},
                        ),
                    )
                )
        checks = {}
        for name, sample in candidates + extra:
            check = compare(sample, reference, calibration, case, policy, native, args.weighted)
            if args.weighted:
                production = assess(
                    sample, reference, calibration, case, policy, native, interface=True
                )
                if production["passed"] != check["passed"]:
                    raise ValueError(f"Production and exploration differ: {case.id}: {name}")
                if production["passed"] != (
                    not production["failures"] and not production["geometry_errors"]
                ):
                    raise ValueError("Production decision contradicts its recorded endpoints")
                check["production_equal"] = True
            checks[name] = check
        row = {"case": case.id, "calibration": calibration, "checks": checks}
        rows.append(row)
        with args.output.with_suffix(".partial.jsonl").open("a") as stream:
            stream.write(json.dumps(row, allow_nan=False) + "\n")
        for name, check in checks.items():
            group = "replay" if name.startswith("replay:") else name.split(":replay:")[0]
            count = summary.setdefault(group, Counter())
            count.update(
                total=1, original_passed=int(check["original_passed"]), passed=int(check["passed"])
            )
        print(json.dumps({"completed": len(rows), "case": case.id}), flush=True)
    atomic_json(
        args.output,
        {
            "scope": "Exploratory saved-data analysis only; original reports unchanged. Native ligand acceptance may use interface contact errors no worse for both observed-contact classes than one eligible default; other contacts and outputs retain default checks. No numerical tolerances are widened. Weighted mode additionally recalibrates with probability-weighted contact disagreement per molecular block, and verifies the production implementation against every exploratory decision.",
            "weighted_contacts": args.weighted,
            "recalibration_scope": "Weighted mode recalibrates all five saved default calls on formerly eligible cases. Added nonnegative discrepancy checks cannot make a previously excluded case eligible. Original reports remain unchanged.",
            "coverage": {
                "total": len(json.loads((args.root / "report.json").read_text())["cases"]),
                "original_eligible": len(groups),
                "eligible": sum(bool(r["checks"]) for r in rows),
            },
            "source_sha256": checksum(Path(__file__)),
            "input_report_sha256": checksum(args.root / "report.json"),
            "native_sha256": checksum(args.native),
            "summary": summary,
            "cases": rows,
        },
    )


if __name__ == "__main__":
    main()
