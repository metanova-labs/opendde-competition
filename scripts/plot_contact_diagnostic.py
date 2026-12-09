"""Plot saved contact and structure errors for one diagnostic complex."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from analyze_single_calibration import checksum


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("diagnostic", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = json.loads(args.diagnostic.read_text())
    samples = sorted(report["samples"], key=lambda row: row["repeat"])
    labels = [
        "Default 1",
        "Default 2",
        "Default 3",
        "Extra default 4",
        "Extra default 5",
        "Stock replay 1",
        "Stock replay 2",
    ]
    colors = ["#607d8b"] * 3 + ["#b0bec5"] * 2 + ["#168a80", "#168a80"]
    fig, axes = plt.subplots(1, 3, figsize=(15, 5.8), constrained_layout=True)
    values = [
        [row["native_rmsd"]["ligand"] for row in samples],
        [row["contact_metrics"]["interface"]["positive"]["mae"] for row in samples],
        [row["contact_metrics"]["interface"]["negative"]["mae"] for row in samples],
    ]
    titles = [
        "Ligand placement error (Å)",
        "Mean error on observed contacts",
        "Mean error on observed non-contacts",
    ]
    for axis, data, title in zip(axes, values, titles, strict=True):
        axis.bar(range(7), data, color=colors)
        axis.set_xticks(range(7), labels, rotation=55, ha="right")
        axis.set_title(title)
        axis.set_ylim(0, max(data) * 1.2)
        for x, value in enumerate(data):
            axis.text(x, value + max(data) * 0.025, f"{value:.3f}", ha="center", fontsize=9)
        axis.grid(axis="y", alpha=0.2)
        axis.set_axisbelow(True)
    axes[0].axhline(2, linestyle="--", color="#444444", label="Experimental acceptance floor")
    axes[0].legend(fontsize=8)
    fig.suptitle(
        "4Q5M: better experimental structure and interface probabilities still fail default-output agreement\n"
        "Seven saved calls; defaults 1–3 qualified. Extra defaults were research-only. Lower is better.",
        fontsize=13,
    )
    fig.savefig(args.output, dpi=180)
    plt.close(fig)
    args.output.with_suffix(".json").write_text(
        json.dumps(
            {
                "diagnostic_sha256": checksum(args.diagnostic),
                "plot_source_sha256": checksum(Path(__file__)),
                "case": report["case"],
                "calls": len(samples),
                "contact_pairs": 515,
                "noncontact_pairs": 9187,
                "metric": "Mean absolute probability error versus the observed experimental CB/CA-to-ligand <8 A contact labels; missing representative atoms excluded.",
                "alignment": "Ligand heavy-atom RMSD after observed-pocket alignment with one shared protein/ligand symmetry witness, as recorded in the diagnostic.",
                "scope": "One selected counterexample, no population estimate or newly fitted cutoff.",
            },
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
