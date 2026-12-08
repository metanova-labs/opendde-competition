"""Separate repeatability, confidence and experimental agreement in the MSA probe."""

import argparse
import gzip
import hashlib
import itertools
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import digest
from opendde_competition.fidelity import aligned, rmsd, validate_output
from opendde_competition.single import SinglePolicy, calibrate, chemistry, pair


def native_agreement(sample, case, truth):
    target = np.zeros_like(sample[0])
    target[truth["indices"]] = truth["coordinates"]
    observed = set(truth["indices"])
    protein = [i for i in case.receptor if i in observed]
    pocket = [i for i in case.pocket if i in observed]
    values = []
    for permutation in case.permutations:
        moving = sample[0][list(permutation)]
        whole = aligned(moving, target, protein)
        local = aligned(moving, target, pocket)
        values.append(
            {
                "protein_rmsd": rmsd(whole[protein], target[protein]),
                "ligand_rmsd": rmsd(whole[list(case.ligand)], target[list(case.ligand)]),
                "pocket_aligned_ligand_rmsd": rmsd(
                    local[list(case.ligand)], target[list(case.ligand)]
                ),
            }
        )
    return min(values, key=lambda row: row["ligand_rmsd"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("native", type=Path)
    parser.add_argument("policy", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    plan = json.loads((args.root / "plan.json").read_text())
    complete = json.loads((args.root / "complete.json").read_text())
    if complete != {"runs": 18, "plan_sha256": digest(plan)}:
        raise ValueError("The complete frozen 18-run probe is required")
    source = args.root / "cases.json"
    if hashlib.sha256(source.read_bytes()).hexdigest() != plan["cases_sha256"]:
        raise ValueError("Prepared probe inputs changed")
    cases = {c["id"]: Case.from_dict(c) for c in json.loads(source.read_text())}
    native = json.loads(args.native.read_text())
    truths = {c["id"]: c for c in native["cases"]}
    configuration = json.loads(args.policy.read_text())
    policy = SinglePolicy(**configuration["policy"])
    observations, samples = [], {}
    for task in plan["runs"]:
        folder = args.root / "calls" / task["id"]
        receipt = json.loads((folder / "receipt.json").read_text())
        raw = (folder / "output.json.gz").read_bytes()
        if hashlib.sha256(raw).hexdigest() != receipt["output_sha256"]:
            raise ValueError("Prediction output changed")
        if any(receipt[key] != value for key, value in task.items()):
            raise ValueError("Run receipt differs from frozen schedule")
        case = cases[task["case"]]
        challenge = Challenge((case,), 1, (task["seed"],), digest(task), schema=2)
        sample = validate_output(json.loads(gzip.decompress(raw)), challenge)[case.id][0]
        samples.setdefault((case.id, task["condition"]), []).append(sample)
        observations.append(
            task
            | {
                "plddt": float(sample[1]["plddt"]),
                "iptm": float(sample[1]["iptm"]),
                "native_agreement": native_agreement(sample, case, truths[case.id]),
                "geometry_errors": chemistry(sample, case, policy),
                "setup_seconds": receipt["setup_seconds"],
                "prediction_seconds": receipt["prediction_seconds"],
                "output_sha256": receipt["output_sha256"],
            }
        )
    comparisons = []
    for (case_id, condition), values in samples.items():
        case = cases[case_id]
        comparisons.append(
            {
                "case": case_id,
                "condition": condition,
                "pairs": [pair(a, b, case, policy) for a, b in itertools.combinations(values, 2)],
                "exploratory_calibration": calibrate(values, case, policy),
            }
        )
    args.output.mkdir(parents=True, exist_ok=True)
    report = {
        "approved": False,
        "scope": "Three deliberately selected prior calibration cases; three seeds per condition; one structure per actual inference call. No untouched cases. Higher confidence, repeatability and native accuracy are distinct findings.",
        "native_source": native["source_archive_sha256"],
        "native_coverage": {
            c: {
                k: truths[c][k]
                for k in (
                    "source_sha256",
                    "protein_atoms",
                    "observed_protein_atoms",
                    "ligand_atoms",
                )
            }
            for c in cases
        },
        "plan_sha256": digest(plan),
        "observations": observations,
        "comparisons": comparisons,
    }
    (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.8))
    for ax, metric, title, unit in zip(
        axes,
        ("plddt", "protein_rmsd", "pocket_aligned_ligand_rmsd"),
        (
            "Reported protein confidence",
            "Protein agreement with experiment",
            "Ligand placement against experiment",
        ),
        ("pLDDT points", "Heavy-atom RMSD (Å)", "Pocket-aligned ligand RMSD (Å)"),
        strict=True,
    ):
        for index, case_id in enumerate(cases):
            for condition, offset, color in (
                ("no_msa", -0.12, "#b97534"),
                ("msa", 0.12, "#286db8"),
            ):
                rows = [
                    r for r in observations if r["case"] == case_id and r["condition"] == condition
                ]
                values = [
                    r[metric] if metric == "plddt" else r["native_agreement"][metric] for r in rows
                ]
                ax.scatter(
                    index + offset + np.linspace(-0.035, 0.035, 3),
                    values,
                    color=color,
                    label=condition if index == 0 else None,
                )
                ax.plot(
                    [index + offset - 0.08, index + offset + 0.08],
                    [np.median(values)] * 2,
                    color=color,
                    lw=2,
                )
        ax.set_xticks(range(len(cases)), [c.split("__")[0].upper() for c in cases])
        ax.set_title(title, fontsize=11)
        ax.set_ylabel(unit)
        ax.set_ylim(bottom=0)
        ax.grid(axis="y", alpha=0.2)
        ax.legend(fontsize=8)
    fig.suptitle(
        "Controlled MSA probe: same inputs, seeds, weights and execution path", fontsize=14
    )
    fig.text(
        0.5,
        0.015,
        "3 seeds × 3 complexes × 2 conditions = 18 predictions • dots: individual runs; bars: medians • exploratory subjects, no general accuracy claim",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.06, 1, 0.93))
    fig.savefig(args.output / "msa-comparison.png", dpi=180)
    plt.close(fig)
    print(json.dumps(observations, indent=2))


if __name__ == "__main__":
    main()
