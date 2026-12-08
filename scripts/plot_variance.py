"""Render descriptive call-level variance; never infer acceptance from these plots."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def unit(endpoint):
    if endpoint == "model:plddt":
        return "0–100 points"
    if endpoint.startswith("model:"):
        if "pde" in endpoint or "pae" in endpoint:
            return "Å"
        return "score" if endpoint.endswith("ranking_score") else "fraction / indicator"
    if endpoint == "chemistry":
        return "indicators + relative violation"
    if endpoint.endswith("_chirality"):
        return "signed normalized volume"
    return "fraction" if endpoint == "contacts" else "Å"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text())
    order = {"small": 0, "medium": 1, "large": 2}
    cases = sorted(report["cases"], key=lambda r: (order[r["stratum"]], r["id"]))
    counts = {len(c["calls"]) for c in cases}
    if len(counts) != 1:
        raise ValueError("Plot requires the same completed call count per complex")
    n = counts.pop()
    labels = [c["id"].split("__")[0].upper() + " · " + c["stratum"][0].upper() for c in cases]
    endpoints = sorted(cases[0]["endpoints"])
    args.output.mkdir(parents=True, exist_ok=True)
    context = f"{len(cases)} calibration complexes · {n} calls × 5 samples each · {report['coordinate_scope']}"
    fig, ax = plt.subplots(figsize=(14, 5.5), layout="constrained")
    x = np.arange(len(cases))
    for offset, endpoint, color in [(-0.18, "protein", "#2877a8"), (0.18, "ligand", "#e39635")]:
        values = [c["endpoints"][endpoint]["pooled_rms_sd"] * np.sqrt(3) for c in cases]
        ax.bar(x + offset, values, width=0.35, label=endpoint.capitalize(), color=color)
    ax.set(
        xticks=x,
        xticklabels=labels,
        ylabel="Positional RMSF (Å)",
        title="Stock structural variability depends strongly on the complex\n" + context,
    )
    ax.tick_params(axis="x", labelrotation=65)
    ax.legend()
    ax.text(
        0,
        -0.40,
        "Receptor alignment and valid atom symmetries; fluctuation around each atom's pooled mean. S/M/L: ≤150 / 151–300 / >300 residues.\nReference: first stock sample for alignment. This is repeatability, not error against an experimental structure.",
        transform=ax.transAxes,
        fontsize=9,
    )
    fig.savefig(args.output / "structural-variance.png", dpi=160, bbox_inches="tight")
    plt.close(fig)

    matrix = np.asarray([[c["endpoints"][e]["pooled_rms_sd"] for c in cases] for e in endpoints])
    normalized = matrix / np.maximum(matrix.max(axis=1, keepdims=True), 1e-12)
    fig, ax = plt.subplots(figsize=(17, 11), layout="constrained")
    shown = ax.imshow(normalized, cmap="YlGnBu", vmin=0, vmax=1, aspect="auto")
    ax.set(
        xticks=x,
        xticklabels=labels,
        yticks=range(len(endpoints)),
        yticklabels=[e.removeprefix("model:") + " [" + unit(e) + "]" for e in endpoints],
        title="All structural and model endpoints: pooled RMS standard deviation\n" + context,
    )
    ax.tick_params(axis="x", labelrotation=65)
    for i in range(len(endpoints)):
        for j in range(len(cases)):
            ax.text(
                j,
                i,
                f"{matrix[i, j]:.2g}",
                ha="center",
                va="center",
                fontsize=6,
                color="white" if normalized[i, j] > 0.6 else "black",
            )
    fig.colorbar(
        shown,
        ax=ax,
        label="Color relative to the largest SD in the same row; numbers retain native units",
        shrink=0.7,
    )
    fig.savefig(args.output / "all-endpoint-variance.png", dpi=160, bbox_inches="tight")
    plt.close(fig)

    ratio = np.asarray(
        [
            [
                c["endpoints"][e]["between_call_mean_rms_sd"] ** 2
                / max(c["endpoints"][e]["pooled_rms_sd"] ** 2, 1e-24)
                for c in cases
            ]
            for e in endpoints
        ]
    )
    fig, ax = plt.subplots(figsize=(15, 10), layout="constrained")
    shown = ax.imshow(ratio, vmin=0, vmax=1, cmap="magma", aspect="auto")
    ax.set(
        xticks=x,
        xticklabels=labels,
        yticks=range(len(endpoints)),
        yticklabels=[e.removeprefix("model:") for e in endpoints],
        title="Between-call mean variance as a share of pooled variance\n" + context,
    )
    ax.tick_params(axis="x", labelrotation=65)
    fig.colorbar(
        shown,
        ax=ax,
        label="Between-call / (within-call + between-call); zero also includes constant outputs",
        shrink=0.7,
    )
    fig.savefig(args.output / "variance-decomposition.png", dpi=160, bbox_inches="tight")
    plt.close(fig)

    rows = [
        {
            "case": c["id"],
            "stratum": c["stratum"],
            "atoms": c["atoms"],
            "ligand_atoms": c["ligand_atoms"],
            "tokens": c["tokens"],
            "endpoint": e,
            "unit": unit(e),
            **c["endpoints"][e],
        }
        for c in cases
        for e in endpoints
    ]
    with (args.output / "variance.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    metadata = {
        "report_sha256": hashlib.sha256(args.report.read_bytes()).hexdigest(),
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cases": len(cases),
        "calls_per_case": n,
        "structures": len(cases) * n * 5,
        "alignment": "all receptor atoms and valid chemical symmetries relative to first stock sample",
        "aggregation": "population variance decomposition, then RMS across endpoint elements; positional RMSF equals sqrt(3) times scalar coordinate RMS SD",
        "uncertainty": "descriptive figures, not confidence intervals or fidelity acceptance limits",
        "coordinate_scope": report["coordinate_scope"],
        "feature_version": report.get("feature_version", 1),
        "inputs": "one protein chain plus CCD ligand; stock v2 bf16, 10 cycles, 200 steps; no MSA, templates or site guidance",
    }
    (args.output / "provenance.json").write_text(json.dumps(metadata, indent=2) + "\n")


if __name__ == "__main__":
    main()
