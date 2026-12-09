"""Explore experimental interface-contact agreement on preserved predictions."""

import argparse
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

import numpy as np
from analyze_single_calibration import checksum, native_subset
from diagnose_native_acceptance import study

from opendde_competition.codec import atomic_json, digest
from opendde_competition.experimental import ExperimentalReference, reference_document
from opendde_competition.fidelity import aligned, rmsd
from opendde_competition.single import assess, metric_error, pair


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


def compare(sample, reference, calibration, case, policy, native):
    original = assess(sample, reference, calibration, case, policy, native)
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
    for accepted, witness in native.alternatives(sample, case, policy):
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
                measured = pair(
                    mapped_sample(sample, case, permutation), ref, single, policy, selection
                )
                value = contact_value(sample, case, si)
                target = ref[1]["contact_probs"]
                remaining = metric_error(
                    np.where(known, target, value), target, "contact_probs", case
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
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("Do not overwrite a diagnostic")
    groups = list(study(args.root))
    truths = native_subset(args.native, {case.id for case, *_ in groups})
    summary, rows = {}, []
    for case, policy, reference, calibration, candidates in groups:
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
        checks = {
            name: compare(sample, reference, calibration, case, policy, native)
            for name, sample in candidates + extra
        }
        row = {"case": case.id, "checks": checks}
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
            "scope": "Exploratory saved-data analysis only. Eligible references and original results unchanged. Native ligand acceptance may use interface contact errors no worse for both observed-contact classes than one eligible default; other contacts and outputs retain default checks. No numerical tolerances are widened.",
            "source_sha256": checksum(Path(__file__)),
            "input_report_sha256": checksum(args.root / "report.json"),
            "native_sha256": checksum(args.native),
            "summary": summary,
            "cases": rows,
        },
    )


if __name__ == "__main__":
    main()
