"""Plot observed stock controls; no fixture timing or unapproved tolerance is a model result."""

import csv
import json
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1] / "benchmarks/e2e-20261207"


def main():
    runs = json.loads((ROOT / "model-history.json").read_text())[0]["attempts"][0]["runs"]
    figures = ROOT / "figures"
    figures.mkdir(exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    labels = [f"{r['role']}\n{r['repeat'] + 1}" for r in runs]
    setup = [r["setup_seconds"] for r in runs]
    prediction = [r["prediction_seconds"] for r in runs]
    fig, ax = plt.subplots(figsize=(11, 4.5), layout="constrained")
    ax.bar(labels, setup, color="#c8d7e6", label="Setup, excluded from score")
    ax.bar(labels, prediction, bottom=setup, color="#245d87", label="Externally timed prediction")
    ax.set(
        ylabel="Seconds per three-complex batch",
        title="Same stock model in all three roles · one A100 · nine fresh containers",
    )
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.12), ncols=2, frameon=False)
    fig.savefig(figures / "actual-timing.png", dpi=170)
    plt.close(fig)

    values, rows = defaultdict(list), []
    for run in runs[1:]:
        per_call = defaultdict(list)
        for row in run["measurements"]:
            per_call[row["case_id"], row["endpoint"]].append(row["value"])
        for (case, endpoint), samples in per_call.items():
            median = float(np.median(samples))
            values[case, endpoint].append(median)
            rows.append(
                {
                    "case": case,
                    "endpoint": endpoint,
                    "role": run["role"],
                    "repeat": run["repeat"],
                    "median_matched_sample_error": median,
                    "matched_samples": len(samples),
                }
            )
    with (ROOT / "actual-matched-errors.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    cases = sorted({case for case, _ in values})
    names = [case.split("__")[0].upper() for case in cases]
    fig, axes = plt.subplots(1, 3, figsize=(11, 4.5), layout="constrained")
    for ax, endpoint, title in zip(
        axes,
        ["protein_rmsd", "ligand_rmsd", "interface_rmse"],
        ["Protein RMSD", "Ligand placement RMSD", "Interface distance RMSE"],
        strict=True,
    ):
        arrays = [values[case, endpoint] for case in cases]
        ax.boxplot(arrays, tick_labels=names, showfliers=False)
        for i, array in enumerate(arrays, 1):
            ax.scatter(np.linspace(i - 0.12, i + 0.12, len(array)), array, color="#245d87", s=18)
        ax.set(title=title, ylabel="Å versus first stock ensemble")
    fig.suptitle(
        "Stock repeat variation · same seeds · eight compared calls per complex\nEach dot is the median of five matched samples; receptor alignment and ligand symmetry applied",
        fontsize=11,
    )
    fig.savefig(figures / "actual-structural-repeatability.png", dpi=170)
    plt.close(fig)

    endpoints = sorted({endpoint for _, endpoint in values if endpoint.startswith("model_rmse:")})
    matrix = np.array(
        [[np.median(values[case, endpoint]) for case in cases] for endpoint in endpoints]
    )
    relative = matrix / np.maximum(matrix.max(axis=1, keepdims=True), 1e-12)
    units = [
        "points"
        if e.endswith(":plddt")
        else "Å"
        if "pde" in e or "pae" in e
        else "fraction / score"
        for e in endpoints
    ]
    fig, ax = plt.subplots(figsize=(8, 9), layout="constrained")
    ax.imshow(relative, cmap="Blues", vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(len(cases)), names)
    ax.set_yticks(
        range(len(endpoints)),
        [
            e.removeprefix("model_rmse:") + f" ({unit})"
            for e, unit in zip(endpoints, units, strict=True)
        ],
    )
    for i, row in enumerate(matrix):
        for j, value in enumerate(row):
            ax.text(
                j,
                i,
                f"{value:.3g}",
                ha="center",
                va="center",
                color="white" if relative[i, j] > 0.65 else "black",
            )
    fig.suptitle(
        "19 model endpoints: median matched RMSE versus first stock ensemble\nEight call medians per complex, five matched samples per call\nValues use original units; colors scale separately within each row",
        fontsize=11,
    )
    fig.savefig(figures / "actual-model-endpoints.png", dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    main()
