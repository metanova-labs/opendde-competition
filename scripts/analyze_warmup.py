"""Summarize externally timed warm-up measurements and trusted adapter diagnostics."""

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    source = json.loads((args.root / "summary-raw.json").read_text())
    plan, rows = source["plan"], source["runs"]
    internal_samples = plan.get("internal_samples", plan["target_samples"])
    if len(rows) != 18 or {r["id"] for r in rows} != {r["id"] for r in plan["runs"]}:
        raise ValueError("Expected all 18 planned executions")
    records = []
    for row in rows:
        raw = args.root / "calls" / (row["id"] + ".json.gz")
        if hashlib.sha256(raw.read_bytes()).hexdigest() != row["output_sha256"]:
            raise ValueError("Prediction archive changed")
        diagnostics = row["diagnostics"]
        prepared = [r for r in diagnostics if r["event"] == "opendde_prepare"]
        jobs = [r for r in diagnostics if r["event"] == "opendde_job"]
        if len(prepared) != 1 or len(jobs) != 3:
            raise ValueError("Incomplete trusted adapter breakdown")
        records.append(
            {
                k: row[k]
                for k in (
                    "id",
                    "block",
                    "warmup",
                    "cases",
                    "seed",
                    "output_sha256",
                    "setup_seconds",
                    "prediction_seconds",
                    "run_total_seconds",
                )
            }
            | {
                k: prepared[0][k]
                for k in ("checkpoint_seconds", "loading_seconds", "warmup_seconds")
            }
            | {"first_case_seconds": jobs[0]["seconds"], "case_times": jobs}
        )
    keys = (
        "setup_seconds",
        "prediction_seconds",
        "run_total_seconds",
        "checkpoint_seconds",
        "loading_seconds",
        "warmup_seconds",
        "first_case_seconds",
    )
    summaries = {}
    for condition in (0, 1, 5):
        values = [r for r in records if r["warmup"] == condition]
        if len(values) != 6:
            raise ValueError("Each condition needs six matched blocks")
        summaries[str(condition)] = {
            key: {
                "median": float(np.median(v)),
                "minimum": min(v),
                "maximum": max(v),
                "mean": float(np.mean(v)),
                "sample_cv": float(np.std(v, ddof=1) / np.mean(v)),
            }
            for key in keys
            for v in [[r[key] for r in values]]
        }
    comparisons = {}
    for condition in (1, 5):
        by_block = {(r["block"], r["warmup"]): r for r in records}
        comparisons[str(condition)] = {
            key: [by_block[b, condition][key] - by_block[b, 0][key] for b in range(6)]
            for key in (
                "setup_seconds",
                "prediction_seconds",
                "run_total_seconds",
                "first_case_seconds",
            )
        }
    args.output.mkdir(parents=True, exist_ok=True)
    report = {
        "executions": 18,
        "target_structures": 54,
        "internal_target_proposals": 54 * internal_samples,
        "public_warmup_structures": 36,
        "source_sha256": hashlib.sha256((args.root / "summary-raw.json").read_bytes()).hexdigest(),
        "scope": f"{internal_samples} internal diffusion samples per target, one retained answer; three previously observed complexes; six blocks per condition on one A100. Full case order and warm-up order permutations. Descriptive ranges are not confidence intervals. This study does not validate fidelity or all alternative models.",
        "summaries": summaries,
        "paired_differences_vs_zero": comparisons,
        "records": records,
    }
    (args.output / "measurements.json").write_text(json.dumps(report, indent=2) + "\n")
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.4))
    colors = {0: "#3468b2", 1: "#d78824", 5: "#638e43"}
    for ax, key, title in zip(
        axes,
        ("setup_seconds", "prediction_seconds", "run_total_seconds"),
        ("Preparation to READY", "Hidden input to output + exit", "Full runner wall time"),
        strict=True,
    ):
        for position, condition in enumerate((0, 1, 5)):
            values = [r[key] for r in records if r["warmup"] == condition]
            ax.scatter(
                position + np.linspace(-0.08, 0.08, 6), values, color=colors[condition], alpha=0.8
            )
            ax.plot(
                [position - 0.18, position + 0.18],
                [np.median(values)] * 2,
                color=colors[condition],
                lw=3,
            )
        ax.set_xticks(range(3), ["0", "1", "5"])
        ax.set_xlabel("Public warm-up structures")
        ax.set_ylabel("Seconds per 3-complex batch")
        ax.set_title(title, fontsize=11)
        ax.set_ylim(bottom=0)
        ax.grid(axis="y", alpha=0.2)
    fig.suptitle("Optional warm-up: six fresh-container runs per condition", fontsize=14)
    fig.text(
        0.5,
        0.01,
        f"A100 80 GB • N{internal_samples} internal → one answer • 8CHJ, 4IB2, 4DVW • dots: runs; bars: medians",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.055, 1, 0.93))
    fig.savefig(args.output / "warmup-timing.png", dpi=180)
    plt.close(fig)
    for condition, summary in summaries.items():
        print(
            json.dumps(
                {"warmup": condition, **{key: round(summary[key]["median"], 3) for key in keys}}
            )
        )


if __name__ == "__main__":
    main()
