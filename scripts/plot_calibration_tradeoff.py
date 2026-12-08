"""Show empirical calibration feasibility without labeling it held-out acceptance."""

import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from select_equivalence import SAMPLE_RATIOS, score, separation

from opendde_competition.codec import atomic_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("reports", nargs="+", type=Path)
    args = parser.parse_args()
    inputs, trials, table, identities, designs, versions = [], [], [], [], set(), set()
    grid = []
    extras = {"ligand_2", "ligand_5", "confidence_shuffle"}
    for path in args.reports:
        raw = path.read_bytes()
        report = json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)
        rows = [r for r in report.values() if isinstance(r, dict) and "comparisons" in r]
        scope = report["scope"]
        version = scope["feature_version"]
        expected = 32 if version == 4 else 29
        if len(rows) != 24 or any(len(r["comparisons"]) != expected for r in rows):
            raise ValueError("Use complete calibration analyses")
        if scope["approved"] or version not in (3, 4) or scope["partition"] != "calibration":
            raise ValueError("Use unapproved calibration diagnostics")
        identities.append({r["case"] for r in rows})
        designs.add(scope["seed_design"])
        versions.add(version)
        n = scope["calls_per_group"]
        if any(r["calls"] != n for r in rows):
            raise ValueError("Mismatched call counts")
        candidates = [
            separation(rows, set(rows[0]["comparisons"]) - extras, ratio)
            | {"calls": n, "minimum_sample_separation_ratio": ratio}
            for ratio in (SAMPLE_RATIOS if version == 4 else (None,))
        ]
        grid.extend(candidates)
        trial = next((t for t in candidates if t["margin"] is not None), candidates[-1])
        ratio = trial["minimum_sample_separation_ratio"]
        trials.append(trial)
        inputs.append({"name": path.name, "sha256": hashlib.sha256(raw).hexdigest()})
        if trial["margin"] is not None:
            for kind in sorted(rows[0]["comparisons"]):
                passes = sum(score(r["comparisons"][kind], ratio) < trial["margin"] for r in rows)
                table.append(
                    {
                        "calls": n,
                        "control": kind,
                        "passes": passes,
                        "total": len(rows),
                        "minimum_sample_separation_ratio": ratio,
                    }
                )
    if len(designs) != 1 or len(versions) != 1 or any(ids != identities[0] for ids in identities):
        raise ValueError(
            "Compare one feature version and seed design on the same calibration cases"
        )
    trials.sort(key=lambda r: r["calls"])
    if len({r["calls"] for r in trials}) != len(trials):
        raise ValueError("Duplicate repeat count")
    design = designs.pop()
    version = versions.pop()
    fig, axes = plt.subplots(1, 2, figsize=(14, 6), layout="constrained")
    for trial in trials:
        n, lower, upper, margin = (
            trial[k] for k in ("calls", "stock_boundary", "damage_boundary", "margin")
        )
        axes[0].scatter(n, upper, marker="v", color="#cf7436")
        if lower is None:
            axes[0].text(n, 0.1, "Too few eligible\nstock cases", ha="center", fontsize=9)
        else:
            axes[0].scatter(n, lower, marker="^", color="#2877a8")
            axes[0].plot(
                [n, n],
                [lower, upper],
                color="#359365" if margin is not None else "#be4646",
                lw=5,
                alpha=0.5,
            )
        if margin is not None:
            axes[0].scatter(n, margin, color="#359365", zorder=3)
        if version == 4:
            axes[0].text(
                n,
                0.03,
                f"floor {trial['minimum_sample_separation_ratio']:g}",
                ha="center",
                fontsize=8,
            )
    axes[0].scatter([], [], marker="^", color="#2877a8", label="Stock acceptance boundary")
    axes[0].scatter([], [], marker="v", color="#cf7436", label="Required damage-blocking boundary")
    axes[0].scatter([], [], color="#359365", label="Midpoint when a feasible interval exists")
    axes[0].set(
        title="One common margin after default-only scaling",
        ylabel="Call-distribution distance (unitless)",
        ylim=(0, 1.2),
    )
    axes[0].legend(loc="upper right", fontsize=8)
    for control, label, color in (
        ("stock", "Unchanged stock accepted", "#2877a8"),
        ("ligand_2", "2 Å ligand shift blocked", "#d6a336"),
        ("ligand_5", "5 Å ligand shift blocked", "#cf7436"),
        ("confidence_shuffle", "Confidence reassignment blocked", "#8e669e"),
    ):
        values = sorted((r for r in table if r["control"] == control), key=lambda r: r["calls"])
        axes[1].plot(
            [r["calls"] for r in values],
            [
                (r["passes"] if control == "stock" else r["total"] - r["passes"]) / r["total"]
                for r in values
            ],
            "o-",
            label=label,
            color=color,
        )
    axes[1].axhline(0.95, color="#666666", linestyle="--", alpha=0.7)
    axes[1].set(
        title="Additional controls expose practical limits",
        ylabel="Fraction of the 24 calibration complexes",
        ylim=(-0.03, 1.06),
    )
    axes[1].legend(loc="center left", fontsize=8)
    for ax in axes:
        ax.set(
            xticks=[t["calls"] for t in trials],
            xlim=(trials[0]["calls"] - 2, trials[-1]["calls"] + 2),
            xlabel="Calls per compared group; five samples per call",
        )
        ax.grid(alpha=0.2)
    fig.suptitle(
        "Calibration tradeoff · "
        + design
        + f"\nFeature version {version} · fitted fidelity only; timing and held-out acceptance are separate",
        fontsize=14,
    )
    fig.text(
        0.02,
        -0.065,
        "Feasibility requires ≥95% stock acceptance and ≥95% blocking for each declared damage control; unsupported/spread-inconclusive cases remain counted.\nSmaller pose shifts and confidence reassignment are descriptive, not the declared gross-damage acceptance criteria. Counts share predictions and are not independent trials.\nDistinct-seed group membership changes with repeat count; same-seed analyses use nested matched pairs. These are fitted calibration rates, not held-out error estimates.",
        fontsize=9,
    )
    args.output.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output / "repeat-count-tradeoff.png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    with (args.output / "control-rates.csv").open("w") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=["calls", "control", "passes", "total", "minimum_sample_separation_ratio"],
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(table)
    atomic_json(
        args.output / "provenance.json",
        {
            "approved": False,
            "inputs": inputs,
            "seed_design": design,
            "feature_version": version,
            "ratio_grid": grid,
            "trials": trials,
            "plot_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "selection_source_sha256": hashlib.sha256(
                Path(__file__).with_name("select_equivalence.py").read_bytes()
            ).hexdigest(),
        },
    )


if __name__ == "__main__":
    main()
