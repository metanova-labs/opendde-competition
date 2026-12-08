"""Exercise an explicit exploratory single-output policy on preserved stock predictions."""

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from opendde_competition.challenge import Case
from opendde_competition.single import SinglePolicy, assess, calibrate, chemistry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("policy", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    configuration = json.loads(args.policy.read_text())
    if configuration.get("approved") is not False:
        raise ValueError("This script is exploratory, not an approval tool")
    policy = SinglePolicy(**configuration["policy"])
    index = json.loads((args.data / "index.json").read_text())
    reports = []
    for definition in json.loads((args.data / "cases.json").read_text()):
        case = Case.from_dict(definition)
        rows = sorted(
            (r for r in index["records"] if r["case"] == case.id), key=lambda r: r["round"]
        )
        calls = []
        for row in rows:
            path = args.data / row["file"]
            if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
                raise ValueError("Saved prediction changed")
            with np.load(path, allow_pickle=False) as data:
                calls.append(
                    (
                        data["coordinates"].astype(float),
                        {key: data[key].astype(float) for key in case.metric_shapes},
                    )
                )
        calibration = calibrate(calls[:3], case, policy)
        if calibration["status"] != "eligible":
            calibration = calibrate(calls[:5], case, policy)
        checks = []
        if calibration["status"] == "eligible":
            checks = [
                assess(c, calls[: calibration["calls"]], calibration, case, policy)
                for c in calls[5:]
            ]
        control_reference = next((c for c in calls[:5] if not chemistry(c, case, policy)), None)
        controls = {}
        if control_reference is not None:
            reference = [control_reference] * 3
            fixed = calibrate(reference, case, policy)
            controls["identical"] = assess(control_reference, reference, fixed, case, policy)
            for distance in (1, 2, 5):
                shifted = control_reference[0].copy()
                shifted[list(case.ligand)] += [distance, 0, 0]
                controls[f"ligand_shift_{distance}A"] = assess(
                    (shifted, control_reference[1]), reference, fixed, case, policy
                )
            distorted = control_reference[0].copy()
            distorted[list(case.receptor)[::2]] += [0, 5, 0]
            controls["protein_distortion"] = assess(
                (distorted, control_reference[1]), reference, fixed, case, policy
            )
            metrics = {
                key: value + 2 * policy.metric_mae[key][1]
                for key, value in control_reference[1].items()
            }
            controls["incorrect_metrics"] = assess(
                (control_reference[0], metrics), reference, fixed, case, policy
            )
            collapsed = control_reference[0].copy()
            collapsed[list(case.ligand)] = collapsed[case.ligand[0]]
            controls["collapsed_ligand"] = assess(
                (collapsed, control_reference[1]), reference, fixed, case, policy
            )
        reports.append(
            {
                "case": case.id,
                "stratum": case.stratum,
                "calibration": calibration,
                "validation": checks,
                "controlled_errors": controls,
                "control_scope": "Sensitivity around one chemically admissible saved answer with identical reference copies; not independently inferred reference runs and not a false-positive estimate",
                "stock_geometry_valid": [not chemistry(c, case, policy) for c in calls],
            }
        )
        print(
            json.dumps(
                {
                    "case": case.id,
                    "eligibility": calibration["status"],
                    "passed": sum(c["passed"] for c in checks),
                    "tested": len(checks),
                }
            ),
            flush=True,
        )
    args.output.mkdir(parents=True, exist_ok=True)
    report = {
        "approved": False,
        "data_scope": index["scope"],
        "index_sha256": hashlib.sha256((args.data / "index.json").read_bytes()).hexdigest(),
        "policy": configuration,
        "cases": reports,
    }
    (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    labels = [r["case"].split("__")[0].upper() for r in reports]
    fig, axes = plt.subplots(3, 1, figsize=(13, 10), sharex=True)
    for ax, key, title in zip(
        axes,
        ("protein_rmsd", "ligand_rmsd", "model:plddt"),
        (
            "Protein heavy-atom RMSD after whole-protein alignment",
            "Ligand heavy-atom RMSD after pocket alignment",
            "Absolute mean-confidence difference (pLDDT)",
        ),
        strict=True,
    ):
        values = [[p["distances"][key] for p in r["calibration"]["pairs"]] for r in reports]
        ax.boxplot(values, tick_labels=labels, showfliers=True)
        ax.axhline(
            policy.bounds[key][1] / 2,
            color="#bc4242",
            linestyle="--",
            label="Reference pair cap (exploratory)",
        )
        ax.set_ylabel("pLDDT points" if key == "model:plddt" else "Å")
        ax.set_title(title, fontsize=11)
        ax.grid(axis="y", alpha=0.2)
        ax.legend(loc="upper right", fontsize=8)
    axes[-1].tick_params(axis="x", rotation=60)
    fig.suptitle(
        "Default variability differs strongly by complex — saved no-MSA predictions", fontsize=14
    )
    fig.text(
        0.5,
        0.015,
        "Highest stock-ranked answer from each five-sample call. First 3 or 5 calls; pairwise observations are dependent. Calibration subjects only.",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.045, 1, 0.95))
    fig.savefig(args.output / "reference-variation.png", dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    main()
