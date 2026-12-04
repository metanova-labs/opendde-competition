"""Summarize preserved structural comparisons without treating samples as independent targets."""

import argparse
import gzip
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from opendde_competition.codec import atomic_json


def quantiles(values):
    return dict(
        zip(
            ("minimum", "median", "p95", "maximum"),
            map(float, np.quantile(values, [0, 0.5, 0.95, 1])),
            strict=True,
        )
    )


def summarize(report, seeds):
    result = {
        "partition": report["partition"],
        "completed_jobs": report["completed_jobs"],
        "completed_structures": report["completed_structures"],
        "targets": report["completed_targets"],
        "reference_agreement": {},
        "native_common_seeds": list(seeds),
        "native": {},
        "paired_native_changes": {},
        "policy_approved": False,
    }
    groups = defaultdict(list)
    for row in report["comparisons"]:
        groups[row["group"]].append(row)
    for group, rows in groups.items():
        structure = {}
        for key in (
            "complex_rmsd",
            "protein_rmsd",
            "ligand_rmsd",
            "pocket_aligned_ligand_rmsd",
            "interface_rmse",
            "contact_disagreement",
        ):
            structure[key] = quantiles(
                [np.median([m[key] for m in row["matches"]]) for row in rows]
            )
        endpoints = {}
        for key in rows[0]["matches"][0]["model_outputs"]:
            endpoints[key] = quantiles(
                [
                    max(m["model_outputs"][key]["max_absolute"] for m in row["matches"])
                    for row in rows
                ]
            )
        result["reference_agreement"][group] = {
            "pairs": len(rows),
            "distinct_targets": len({row["case"] for row in rows}),
            "exact_all_arrays": sum(row["all_arrays_exact"] for row in rows),
            "per_pair_median_matched_structure": structure,
            "per_pair_maximum_model_endpoint_error": endpoints,
        }
    modes = ("stock", "deterministic", "steps-100", "steps-20")
    keys = ("observed_protein_rmsd", "ligand_rmsd", "pocket_aligned_ligand_rmsd")
    for mode in modes:
        chosen = {}
        for row in sorted(report["runs"], key=lambda x: (x["session"], x["round"])):
            if row["session"].startswith(mode) and row["seed"] in seeds:
                chosen.setdefault((row["case"], row["seed"]), row)
        if not chosen:
            continue
        targets = defaultdict(list)
        for (case, _seed), row in chosen.items():
            targets[case].extend(row["experimental"])
        means = {
            case: {key: float(np.mean([sample[key] for sample in samples])) for key in keys}
            for case, samples in targets.items()
        }
        result["native"][mode] = {
            "unique_case_seed_jobs": len(chosen),
            "structures": sum(len(row["experimental"]) for row in chosen.values()),
            "chemistry_flagged_structures": sum(
                bool(errors) for row in chosen.values() for errors in row["chemical_errors"]
            ),
            "target_means": means,
            "median_target_means": {
                key: float(np.median([row[key] for row in means.values()])) for key in keys
            },
        }
    for mode in modes[1:]:
        if mode not in result["native"] or "stock" not in result["native"]:
            continue
        a, b = result["native"][mode]["target_means"], result["native"]["stock"]["target_means"]
        common = sorted(set(a) & set(b))
        result["paired_native_changes"][mode] = {}
        for key in keys:
            changes = [a[case][key] - b[case][key] for case in common]
            result["paired_native_changes"][mode][key] = {
                "targets": len(common),
                "median_change_angstrom": float(np.median(changes)),
                "targets_better": sum(v < 0 for v in changes),
                "targets_worse": sum(v > 0 for v in changes),
            }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, action="append", required=True)
    args = parser.parse_args()
    raw = args.report.read_bytes()
    report = json.loads(gzip.decompress(raw) if args.report.suffix == ".gz" else raw)
    result = summarize(report, tuple(args.seed))
    result["source_sha256"] = hashlib.sha256(raw).hexdigest()
    atomic_json(args.output, result)
    print(
        json.dumps(
            {
                "targets": result["targets"],
                "jobs": result["completed_jobs"],
                "groups": len(result["reference_agreement"]),
            }
        )
    )


if __name__ == "__main__":
    main()
