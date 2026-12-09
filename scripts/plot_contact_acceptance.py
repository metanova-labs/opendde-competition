"""Compare contact-policy revisions on the same preserved stock outputs."""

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
    for name in ("before", "after", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    rows, sources = [], {}
    for label in ("v1", "v2", "v3"):
        a, b = [folder / (label + ".json") for folder in (args.before, args.after)]
        before, after = json.loads(a.read_text()), json.loads(b.read_text())
        for p in (a, b):
            sources[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
        original = {r["case"]: r for r in before["cases"]}
        retained = [r for r in after["cases"] if r["checks"]]
        row = {
            "panel": label,
            "total_cases": after["coverage"]["total"],
            "eligible_before": len(original),
            "eligible_after": len(retained),
            "paired_outputs": len(retained) * 2,
        }
        for group, prefix in (("stock", "replay:"), ("erasure", "interface:zero:replay:")):
            pairs = [
                (original[r["case"]]["checks"][name], check)
                for r in retained
                for name, check in r["checks"].items()
                if name.startswith(prefix)
            ]
            assert len(pairs) == row["paired_outputs"]
            row[group + "_before"] = sum(a["original_passed"] for a, _ in pairs)
            row[group + "_after"] = sum(b["passed"] for _, b in pairs)
        rows.append(row)
    args.output.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.7), layout="constrained")
    x, width = np.arange(3), 0.34
    panels = ["Study 1", "Study 2", "Study 3"]
    for ax, key, title, denominator in (
        (axes[0], "eligible", "Default-only reference coverage", "total_cases"),
        (axes[1], "stock", "Stock replay acceptance", "paired_outputs"),
        (axes[2], "erasure", "Erased interface outputs accepted", "paired_outputs"),
    ):
        for side, offset, color in (
            ("before", -width / 2, "#8b9299"),
            ("after", width / 2, "#167c72"),
        ):
            values = [100 * r[key + "_" + side] / r[denominator] for r in rows]
            bars = ax.bar(x + offset, values, width, color=color, label=side.capitalize())
            for bar, row in zip(bars, rows, strict=True):
                ax.text(
                    bar.get_x() + bar.get_width() / 2,
                    bar.get_height() + (1.1 if key != "erasure" else 0.3),
                    f"{row[key + '_' + side]}/{row[denominator]}",
                    ha="center",
                    fontsize=8,
                )
        ax.set(title=title, xticks=x, xticklabels=panels, ylabel="Percent")
        ax.set_ylim(0, 110 if key != "erasure" else 25)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].legend(loc="upper left")
    axes[2].text(0.03, 0.94, "Lower is better", transform=axes[2].transAxes, va="top")
    fig.suptitle("Saved-data contact-policy comparison — exploratory", fontsize=15)
    fig.supxlabel(
        "Replay and erasure comparisons use only cases eligible under both rules; coverage includes all 72 cases per study.\n"
        "Before: experimental structural alternative. After: weighted contacts plus experimental interface alternative.\n"
        "Two correlated stock outputs per retained complex; studies have different reference adapters. No independent validation claim.",
        fontsize=9,
    )
    fig.savefig(args.output / "contact-policy-comparison.png", dpi=170)
    plt.close(fig)
    (args.output / "contact-policy-comparison.json").write_text(
        json.dumps(
            {
                "sources": sources,
                "plot_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "rows": rows,
                "scope": "Paired saved-output exploration. Default-only exclusions change coverage; replay and erasure denominators exclude those lost cases from both sides. The before decisions use original_passed from the unweighted diagnostic, without its experimental interface alternative. This is not untouched validation or a population estimate.",
            },
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
