"""Plot observed same-seed differences, keeping each paired call as one observation."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from plot_variance import unit


def heatmap(values, labels, endpoints, title, path, *, correlation=False):
    values = np.asarray(values, dtype=float)
    colors = (
        values if correlation else values / np.maximum(values.max(axis=1, keepdims=True), 1e-12)
    )
    fig, ax = plt.subplots(figsize=(17, max(7, len(endpoints) * 0.32)), layout="constrained")
    shown = ax.imshow(
        colors,
        vmin=-1 if correlation else 0,
        vmax=1,
        cmap="RdBu_r" if correlation else "YlGnBu",
        aspect="auto",
    )
    ax.set(
        xticks=range(len(labels)),
        xticklabels=labels,
        yticks=range(len(endpoints)),
        yticklabels=endpoints,
        title=title,
    )
    ax.tick_params(axis="x", labelrotation=65)
    for i, row in enumerate(values):
        for j, value in enumerate(row):
            ax.text(
                j,
                i,
                "—" if np.isnan(value) else f"{value:.2g}",
                ha="center",
                va="center",
                fontsize=6,
                color="white" if abs(colors[i, j]) > 0.65 else "black",
            )
    fig.colorbar(
        shown,
        ax=ax,
        shrink=0.7,
        label="Seed-paired call-mean correlation; — means constant"
        if correlation
        else "Color relative to row maximum; printed numbers retain native units",
    )
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text())
    order = {"small": 0, "medium": 1, "large": 2}
    cases = sorted(report["cases"], key=lambda r: (order[r["stratum"]], r["id"]))
    counts = {len(c["matched_pairs"]) for c in cases}
    if len(counts) != 1:
        raise ValueError("Plot requires equal completed pair counts")
    n = counts.pop()
    labels = [c["id"].split("__")[0].upper() + " · " + c["stratum"][0].upper() for c in cases]
    context = (
        f"{len(cases)} calibration complexes · {n} seed pairs × 5 samples per call\n"
        "Models reused within research sessions; S/M/L: ≤150 / 151–300 / >300 residues"
    )
    args.output.mkdir(parents=True, exist_ok=True)
    endpoints = sorted(cases[0]["endpoints"])
    heatmap(
        [[c["endpoints"][e]["paired_correlation"] for c in cases] for e in endpoints],
        labels,
        [e.removeprefix("model:") for e in endpoints],
        "How strongly the same seed predicts the next process's output\n" + context,
        args.output / "seed-correlation.png",
        correlation=True,
    )
    structural = (
        "complex_rmsd",
        "protein_rmsd",
        "ligand_rmsd",
        "pocket_rmsd",
        "interface_rmse",
        "contact_disagreement",
    )
    metrics = sorted(cases[0]["matched_pairs"][0]["matches"][0]["model_outputs"])
    rows, values = [], {}
    for case in cases:
        for endpoint in [*structural, *["model:" + m for m in metrics]]:
            per_call = [
                np.median(
                    [
                        match["model_outputs"][endpoint.removeprefix("model:")]["rmse"]
                        if endpoint.startswith("model:")
                        else match[endpoint]
                        for match in pair["matches"]
                    ]
                )
                for pair in case["matched_pairs"]
            ]
            low, median, high = np.quantile(per_call, [0.05, 0.5, 0.95])
            values[case["id"], endpoint] = median
            rows.append(
                {
                    "case": case["id"],
                    "stratum": case["stratum"],
                    "endpoint": endpoint,
                    "call_pairs": n,
                    "p05_call_median": low,
                    "median_call_median": median,
                    "p95_call_median": high,
                }
            )
    heatmap(
        [[values[c["id"], "model:" + e] for c in cases] for e in metrics],
        labels,
        [e + " [" + unit("model:" + e) + "]" for e in metrics],
        "Same-seed model-output RMSE after structure-based sample matching\nMedian of five matched errors per call, then median across calls\n"
        + context,
        args.output / "paired-model-errors.png",
    )
    fig, ax = plt.subplots(figsize=(14, 6), layout="constrained")
    x = np.arange(len(cases))
    for offset, endpoint, color in (
        (-0.18, "protein_rmsd", "#2877a8"),
        (0.18, "ligand_rmsd", "#e39635"),
    ):
        selected = [
            r for c in cases for r in rows if r["case"] == c["id"] and r["endpoint"] == endpoint
        ]
        median = np.array([r["median_call_median"] for r in selected])
        errors = [
            median - [r["p05_call_median"] for r in selected],
            np.array([r["p95_call_median"] for r in selected]) - median,
        ]
        ax.errorbar(
            x + offset,
            median,
            yerr=errors,
            fmt="o",
            capsize=3,
            color=color,
            label=endpoint.removesuffix("_rmsd").capitalize(),
        )
    ax.set(
        xticks=x,
        xticklabels=labels,
        ylabel="Matched RMSD (Å)",
        title="Same-seed structural differences across stock processes\n" + context,
    )
    ax.tick_params(axis="x", labelrotation=65)
    ax.legend()
    ax.text(
        0,
        -0.4,
        "Points: median call-median RMSD. Whiskers: 5th–95th percentile of call medians, not confidence intervals.\nReceptor alignment, allowed atom symmetries and Hungarian matching by protein/ligand geometry. Stock is the reference, not experiment.",
        transform=ax.transAxes,
        fontsize=9,
    )
    fig.savefig(args.output / "paired-structural-errors.png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    with (args.output / "paired-errors.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    descriptions = [
        {"case": c["id"], "stratum": c["stratum"], "endpoint": key, **values}
        for c in cases
        for key, values in sorted(c["endpoints"].items())
    ]
    with (args.output / "paired-variance.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(descriptions[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(descriptions)
    metadata = {
        "report_sha256": hashlib.sha256(args.report.read_bytes()).hexdigest(),
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cases": len(cases),
        "pairs_per_case": n,
        "feature_version": report["feature_version"],
        "matched_pair_scope": report["matched_pair_scope"],
        "execution_scope": "One newly loaded candidate process compared with matching seeds from two reference processes; models reused within sessions",
        "input_fingerprints": {
            k: sum(r[k] for c in cases for r in c["inputs"])
            for k in ("features_equal", "cpu_rng_equal", "cuda_rng_equal")
        },
        "scope": "Descriptive stock repeatability; not experimental accuracy, acceptance limits or attribution to GPU arithmetic alone",
    }
    (args.output / "provenance.json").write_text(json.dumps(metadata, indent=2) + "\n")


if __name__ == "__main__":
    main()
