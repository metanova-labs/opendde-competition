"""Plot reference variation, independent replay outcomes and measured timing."""

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LogNorm

from opendde_competition.single import SinglePolicy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "gate", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text())
    confirmation = report["collection"] == "single-answer-confirmation-v1"
    gate = json.loads(args.gate.read_text())
    experimental = gate.get("evaluator") in {"single-structure-v2", "single-structure-v3"}
    policy = SinglePolicy(**gate["policy"])
    args.output.mkdir(parents=True, exist_ok=True)
    groups = [
        sorted((r for r in report["cases"] if r["stratum"] == s), key=lambda r: r["case"])
        for s in ("small", "medium", "large")
    ]
    endpoints = list(policy.bounds)
    fig, axes = plt.subplots(1, 3, figsize=(20, 9), sharey=True, layout="constrained")
    for ax, rows, stratum in zip(axes, groups, ("Small", "Medium", "Large"), strict=True):
        values = np.array(
            [
                [
                    max(p["distances"][key] for p in r["calibration"]["pairs"])
                    / (policy.bounds[key][1] / 2)
                    for r in rows
                ]
                for key in endpoints
            ]
        )
        im = ax.imshow(
            np.maximum(values, 0.001), aspect="auto", norm=LogNorm(0.01, 10), cmap="RdYlBu_r"
        )
        ax.set_xticks(range(len(rows)), [r["case"].upper() for r in rows], rotation=90, fontsize=7)
        eligible = [r for r in rows if r["calibration"]["status"] == "eligible"]
        passed = sum(v["passed"] for r in eligible for v in r["replays"])
        ax.set_title(
            f"{stratum}: {len(eligible)}/{len(rows)} eligible; {passed}/{sum(len(r['replays']) for r in eligible)} replays pass"
        )
        ax.set_yticks(
            range(len(endpoints)), [k.removeprefix("model:") for k in endpoints], fontsize=9
        )
    fig.colorbar(
        im,
        ax=axes,
        label="Maximum default pair discrepancy / half-cap (1 = eligibility bound)",
        shrink=0.7,
        extend="both",
    )
    fig.suptitle(
        "Default variation by complex and endpoint\nAll 3 or 5 calibration calls shown; eligibility may use a compatible 4-of-5 subset",
        fontsize=15,
    )
    fig.savefig(args.output / "endpoint-variation.png", dpi=160)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(13, 5.7), layout="constrained")
    for eligible, color in ((True, "#167c72"), (False, "#bf5b42")):
        rows = [
            r for r in report["cases"] if (r["calibration"]["status"] == "eligible") == eligible
        ]
        x = [max(p["distances"]["ligand_rmsd"] for p in r["calibration"]["pairs"]) for r in rows]
        y = [
            np.median(
                [
                    n["pocket_aligned_ligand_rmsd"]
                    for n in r["native_agreement"][: r["calibration"]["calls"]]
                ]
            )
            for r in rows
        ]
        axes[0].scatter(
            x,
            y,
            c=color,
            label=f"{'Eligible' if eligible else 'Excluded'} ({len(rows)})",
            alpha=0.8,
        )
        for row, a, b in zip(rows, x, y, strict=True):
            if eligible and b > 2:
                axes[0].annotate(
                    row["case"][:4].upper(),
                    (a, b),
                    xytext=(4, 3),
                    textcoords="offset points",
                    fontsize=8,
                )
    axes[0].set(
        xscale="symlog",
        yscale="symlog",
        xlabel="Largest default ligand disagreement (Å)",
        ylabel="Median ligand distance from experimental pose (Å)",
        title="Repeatability does not establish accuracy",
    )
    axes[0].legend()
    eligible = [r for r in report["cases"] if r["calibration"]["status"] == "eligible"]
    bins = {
        "Both pass": 0,
        "One passes": 0,
        "Neither passes": 0,
        "Reference excluded": len(report["cases"]) - len(eligible),
    }
    for row in eligible:
        bins[
            ("Neither passes", "One passes", "Both pass")[sum(r["passed"] for r in row["replays"])]
        ] += 1
    if confirmation:
        bins = {
            "Replay passes": sum(r["replays"][0]["passed"] for r in eligible),
            "Replay fails": sum(not r["replays"][0]["passed"] for r in eligible),
            "Reference excluded": len(report["cases"]) - len(eligible),
        }
    bars = axes[1].barh(
        list(bins),
        list(bins.values()),
        color=["#167c72", "#bf5b42", "#8b9299"]
        if confirmation
        else ["#167c72", "#e1ac49", "#bf5b42", "#8b9299"],
    )
    axes[1].bar_label(bars, padding=4)
    axes[1].set(
        xlabel="Distinct complexes",
        title=("One" if confirmation else "Two")
        + " independent stock replay answers per eligible complex",
    )
    fig.suptitle(
        "Symmetry-aware heavy-atom ligand RMSD after protein-pocket alignment\n"
        + (
            "Native scatter is diagnostic; replay acceptance includes the frozen experimental alternative"
            if experimental
            else "Native structures are diagnostics; they never select or exclude replay answers"
        ),
        fontsize=12,
    )
    fig.savefig(args.output / "structure-and-replays.png", dpi=160)
    plt.close(fig)

    if report.get("timing"):
        fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), layout="constrained")
        timing = report["timing"]
        health = report.get("current_reference_timing_health", timing)
        batches = np.arange(1, len(health) + 1)
        axes[0].plot(
            batches, [100 * r["reference_timing_cv"] for r in health], "o-", color="#167c72"
        )
        axes[0].axhline(
            100 * gate["timing"]["maximum_cv"],
            color="#bf5b42",
            linestyle="--",
            label="Frozen timing-health limit",
        )
        axes[0].set(
            xlabel="Six-complex batch", ylabel="Default timing coefficient of variation (%)"
        )
        axes[0].legend()
        axes[1].scatter(
            [r["incumbent_seconds"] for r in timing],
            [r["challenger_seconds"] for r in timing],
            c=["#bf5b42" if r["faster"] else "#167c72" for r in timing],
        )
        bounds = [
            min(min(r["incumbent_seconds"], r["challenger_seconds"]) for r in timing),
            max(max(r["incumbent_seconds"], r["challenger_seconds"]) for r in timing),
        ]
        axes[1].plot(bounds, bounds, "--", color="#8b9299")
        axes[1].set(
            xlabel="Unchanged stock replay 1 (seconds)", ylabel="Unchanged stock replay 2 (seconds)"
        )
        fig.suptitle(
            (
                "Current default timing health (left); reused prior paired-stock timing (right)\n"
                if confirmation
                else "External elapsed time: input delivery through complete output and exit\n"
            )
            + "Three default calls per timing-health estimate; one execution per replay",
            fontsize=12,
        )
        fig.savefig(args.output / "timing.png", dpi=160)
        plt.close(fig)
    (args.output / "plot-provenance.json").write_text(
        json.dumps(
            {
                "inputs": {
                    str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in (args.report, args.gate)
                },
                "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "evaluator": gate["evaluator"],
                "experimental_acceptance": experimental,
                "reused_timing_report_sha256": report.get("reused_timing_report_sha256"),
                "interpretation": "Pairwise RMSD and absolute confidence discrepancy are variation measures, not variances or independent statistical samples. Heatmap includes all calibration calls, including invalid or excluded calls; eligibility also requires chemistry. Replay rates must be interpreted per complex. The native scatter uses the separate mapping documented here; versions 2 and 3 replay acceptance include their explicitly recorded experimental alternatives. Version 3 uses probability-weighted per-molecular-block contact errors.",
                "native_symmetry": "The saved native diagnostic selects one permitted atom mapping by minimum ligand RMSD after whole-protein alignment, then reports both whole-protein and pocket-aligned distances under that same mapping. The plotted pocket distance is not independently minimized over mappings.",
            },
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
