"""Render the stop-time review from preserved results; no inference or policy fitting."""

import csv
import gzip
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FIGURES = HERE / "figures"
SOURCES = (
    ("Calibration", "study-20261204/calibration-complete.json.gz"),
    ("Original holdout", "validation-20261204/original.json.gz"),
    ("Independent panel", "validation-20261204/independent.json.gz"),
)


def table(name, rows):
    with (HERE / name).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def save(figure, name):
    for extension in ("png", "svg"):
        options = {"metadata": {"Date": None}} if extension == "svg" else {}
        figure.savefig(FIGURES / f"{name}.{extension}", dpi=180, bbox_inches="tight", facecolor="white", **options)
    svg = FIGURES / f"{name}.svg"
    svg.write_text("\n".join(line.rstrip() for line in svg.read_text().splitlines()) + "\n")
    plt.close(figure)


def main():
    plt.rcParams.update({"font.size": 10, "svg.hashsalt": "opendde-stop-review"})
    structural, endpoints = [], []
    for partition, relative in SOURCES:
        report = json.loads(gzip.decompress((ROOT / "benchmarks" / relative).read_bytes()))
        for row in report["comparisons"]:
            if row["group"] != "stock_same_seed_across_process":
                continue
            record = {"partition": partition, "case": row["case"], "diversity_error": row["diversity_error"]}
            for metric in ("complex_rmsd", "protein_rmsd", "ligand_rmsd", "pocket_rmsd", "pocket_aligned_ligand_rmsd", "interface_rmse", "contact_disagreement"):
                record[metric] = float(np.median([m[metric] for m in row["matches"] if m[metric] is not None]))
            structural.append(record)
            for endpoint in sorted(row["matches"][0]["model_outputs"]):
                values = [m["model_outputs"][endpoint] for m in row["matches"]]
                endpoints.append({
                    "partition": partition, "case": row["case"], "endpoint": endpoint,
                    "peak_absolute_difference": max(m["max_absolute"] for m in values),
                    "median_sample_rmse": float(np.median([m["rmse"] for m in values])),
                    "median_sample_mae": float(np.median([m["mean_absolute"] for m in values])),
                })
    table("structure-spread.csv", structural)
    table("all-endpoint-errors.csv", endpoints)
    summary = []
    for partition, _ in SOURCES:
        for endpoint in sorted({r["endpoint"] for r in endpoints}):
            selected = [r for r in endpoints if r["partition"] == partition and r["endpoint"] == endpoint]
            summary.append({"partition": partition, "endpoint": endpoint, "targets": len(selected)} | {
                f"median_{key}": float(np.median([r[key] for r in selected]))
                for key in ("peak_absolute_difference", "median_sample_rmse", "median_sample_mae")
            })
    table("all-endpoint-errors-summary.csv", summary)
    panels = (
        ("complex_rmsd", "Whole complex RMSD (Å)"), ("protein_rmsd", "Protein RMSD (Å)"),
        ("ligand_rmsd", "Ligand RMSD (Å)"), ("pocket_rmsd", "Pocket RMSD (Å)"),
        ("pocket_aligned_ligand_rmsd", "Pocket-aligned ligand RMSD (Å)"),
        ("interface_rmse", "Interface distance RMSE (Å)"),
        ("contact_disagreement", "Contact disagreement (0–1)"),
        ("diversity_error", "Ensemble diversity discrepancy (Å)"),
    )
    figure, axes = plt.subplots(2, 4, figsize=(15, 8))
    for axis, (metric, label) in zip(axes.flat, panels, strict=True):
        values = [[r[metric] for r in structural if r["partition"] == name] for name, _ in SOURCES]
        axis.boxplot(values, tick_labels=("Cal\nn=29", "Original\nn=27", "Independent\nn=12"), whis=(0, 100), widths=0.5)
        for i, (points, color) in enumerate(zip(values, ("#2570a5", "#b66016", "#398472"), strict=True), 1):
            axis.scatter(i + np.linspace(-0.16, 0.16, len(points)), points, s=14, alpha=0.75, color=color)
        axis.set_title(label, fontsize=10)
        axis.grid(axis="y", alpha=0.2)
        axis.spines[["top", "right"]].set_visible(False)
    figure.suptitle("Structural variation depends on both complex and endpoint", fontsize=17, fontweight="bold", y=0.99)
    figure.text(0.5, 0.93, "Stock versus stock, identical seed, fresh A100 processes. One dot per complex; five matched samples.", ha="center")
    figure.text(0.5, 0.02, "Medians over matched samples, except diversity (one ensemble statistic). Quartiles, median and full range.\nEmpty interface/contact sets can score zero; these metrics must be read together with ligand placement. No acceptance rule is fitted.", ha="center", fontsize=9)
    figure.subplots_adjust(top=0.85, bottom=0.13, hspace=0.45, wspace=0.3)
    save(figure, "structure-spread")

    timing_path = ROOT / "benchmarks/timing-20261204/complete/summary.json"
    timing = json.loads(timing_path.read_text())
    figure, axis = plt.subplots(figsize=(10.5, 5.1))
    trials = timing["trials"]
    ratios = [t["challenger_incumbent_median_ratio"] for t in trials]
    axis.axvspan(4.5, 6.5, color="#e1eee8", alpha=0.7, label="Held-out timing trials")
    axis.axhline(1, color="#415167", linestyle="--", label="Equal elapsed time")
    axis.axhline(0.95, color="#b66016", linestyle=":", label="Provisional 5% improvement boundary")
    axis.scatter(range(1, 7), ratios, color="#2570a5", s=75, zorder=4)
    for i, ratio in enumerate(ratios, 1):
        axis.annotate(f"{ratio:.4f}", (i, ratio), xytext=(0, 10), textcoords="offset points", ha="center")
    axis.set(xlim=(0.5, 6.5), ylim=(0.94, 1.025), xticks=range(1, 7), xlabel="Trial (unchanged stock code in both roles)", ylabel="Challenger / incumbent median elapsed time")
    axis.spines[["top", "right"]].set_visible(False)
    axis.legend(loc="lower center", fontsize=9)
    axis.grid(axis="y", alpha=0.15)
    figure.suptitle("No unchanged-code challenger qualified in six timing trials", fontsize=15, fontweight="bold")
    figure.text(0.5, 0.01, "Three repetitions per role; one A100; three complexes; 54 executions. The full rule also requires every pair faster,\n>10 ms improvement and CV ≤10%. Setup excluded; input handling, output serialization and transfer included. No production approval.", ha="center", fontsize=9)
    figure.subplots_adjust(bottom=0.23, top=0.87)
    save(figure, "timing-controls")
    paths = [ROOT / "benchmarks" / r for _, r in SOURCES] + [timing_path, Path(__file__).resolve()]
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(), "inference_runs_added": 0, "thresholds_fitted": False,
        "input_sha256": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        "output_sha256": {str(p.relative_to(HERE)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(HERE.rglob("*")) if p.suffix in {".csv", ".png", ".svg"}},
    }
    (HERE / "review-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
