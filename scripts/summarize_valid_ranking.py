"""Audit paired stock and chemistry-filtered selections from the same saved calls."""

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from analyze_single_calibration import checksum

from opendde_competition.codec import atomic_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "chemical", "cases", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    original, chemical = [json.loads(p.read_text()) for p in (args.original, args.chemical)]
    if original["chemical_ranking"] or not chemical["chemical_ranking"]:
        raise ValueError("Expected unfiltered then chemistry-filtered analyses")
    for field in ("plan_sha256", "policy_sha256", "native_sha256", "timings"):
        if original[field] != chemical[field]:
            raise ValueError(f"Unmatched {field}")
    cases = {row["id"]: row for row in json.loads(args.cases.read_text())}

    def keys(row):
        return row["case"], row["samples"], row["repeat"]

    before, after = [{keys(row): row for row in r["observations"]} for r in (original, chemical)]
    if (
        set(before) != set(after)
        or set(before) != {(key, 5, repeat) for key in cases for repeat in range(3)}
        or len(original["observations"]) != len(before)
        or len(chemical["observations"]) != len(after)
    ):
        raise ValueError("Expected paired five-sample calls")
    rows = []
    for key, a in sorted(before.items()):
        b = after[key]
        for field in (
            "output_sha256",
            "ranking_scores",
            "all_geometry_errors",
            "stock_ranked_index",
        ):
            if a[field] != b[field]:
                raise ValueError(f"Prediction mismatch: {key} {field}")
        valid = [i for i, errors in enumerate(a["all_geometry_errors"]) if not errors]
        expected = max(valid, key=a["ranking_scores"].__getitem__) if valid else a["selected_index"]
        if b["selected_index"] != expected or a["selected_index"] != a["stock_ranked_index"]:
            raise ValueError("Selection does not match the declared rule")
        rows.append(
            {
                "case": key[0],
                "repeat": key[2],
                "stratum": cases[key[0]]["stratum"],
                "changed": a["selected_index"] != b["selected_index"],
                "valid_candidates": len(valid),
                "original_errors": a["selected_geometry_errors"],
                "chemical_errors": b["selected_geometry_errors"],
                "original_native": a["selected_native"],
                "chemical_native": b["selected_native"],
            }
        )
    eligibility = [
        {r["case"]: r["calibration"]["status"] == "eligible" for r in p["comparisons"]}
        for p in (original, chemical)
    ]
    if any(set(e) != set(cases) for e in eligibility):
        raise ValueError("Every studied case needs an eligibility result")
    summary = {}
    for stratum in ("all", "small", "medium", "large"):
        selected = [r for r in rows if stratum == "all" or r["stratum"] == stratum]
        ids = {r["case"] for r in selected}
        changed = [r for r in selected if r["changed"]]
        summary[stratum] = {
            "cases": len(ids),
            "calls": len(selected),
            "changed_selections": len(changed),
            "original_valid": sum(not r["original_errors"] for r in selected),
            "chemical_valid": sum(not r["chemical_errors"] for r in selected),
            "no_valid_candidates": sum(not r["valid_candidates"] for r in selected),
            "original_initial_eligible": sum(eligibility[0][key] for key in ids),
            "chemical_initial_eligible": sum(eligibility[1][key] for key in ids),
            "changed_native_ligand_improved": sum(
                r["chemical_native"]["pocket_aligned_ligand_rmsd"]
                < r["original_native"]["pocket_aligned_ligand_rmsd"]
                for r in changed
            ),
            "changed_native_ligand_worsened": sum(
                r["chemical_native"]["pocket_aligned_ligand_rmsd"]
                > r["original_native"]["pocket_aligned_ligand_rmsd"]
                for r in changed
            ),
        }
    args.output.mkdir(parents=True, exist_ok=False)
    result = {
        "scope": "Paired post-failure diagnostic on previously observed targets; not population coverage or release approval. Three calls per case; five stock candidates per call. Native structures never select the answer.",
        "native_alignment": "Observed protein heavy atoms aligned to experiment; ligand measured after pocket alignment under the permutation minimizing whole-protein-aligned ligand RMSD. The pocket metric is not independently symmetry minimized.",
        "plan_sha256": original["plan_sha256"],
        "sources": {
            name: checksum(getattr(args, name)) for name in ("original", "chemical", "cases")
        },
        "analysis_sha256": checksum(Path(__file__)),
        "summary": summary,
        "observations": rows,
        "eligibility": {
            key: {"original": eligibility[0][key], "chemical": eligibility[1][key]}
            for key in sorted(eligibility[0])
        },
    }
    atomic_json(args.output / "report.json", result)
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.8))
    for ax, metric, label in zip(
        axes[:2],
        ("protein_rmsd", "pocket_aligned_ligand_rmsd"),
        ("Protein", "Pocket-aligned ligand"),
        strict=True,
    ):
        for stratum, color in (("small", "#3571b7"), ("medium", "#df8925"), ("large", "#9560a4")):
            selected = [r for r in rows if r["stratum"] == stratum]
            ax.scatter(
                [r["original_native"][metric] for r in selected],
                [r["chemical_native"][metric] for r in selected],
                label=stratum,
                color=color,
                alpha=0.7,
                s=25,
            )
        upper = max(ax.get_xlim()[1], ax.get_ylim()[1])
        ax.plot([0, upper], [0, upper], color="gray", ls="--", lw=1)
        ax.set(
            xlim=(0, upper),
            ylim=(0, upper),
            title=label,
            xlabel="Stock-ranked native RMSD (Å)",
            ylabel="Chemistry-filtered native RMSD (Å)",
        )
        ax.legend(fontsize=8)
    positions = np.arange(3)
    for label, offset, color, key in (
        ("Stock", -0.18, "#3571b7", "original_valid"),
        ("Filtered", 0.18, "#df8925", "chemical_valid"),
    ):
        heights = [
            summary[s][key] / summary[s]["calls"] if summary[s]["calls"] else np.nan
            for s in ("small", "medium", "large")
        ]
        axes[2].bar(positions + offset, heights, 0.36, label=label, color=color)
    axes[2].set(
        xticks=positions,
        xticklabels=[f"{s}\n{summary[s]['cases']} cases" for s in ("small", "medium", "large")],
        ylim=(0, 1.05),
        ylabel="Fraction of selected answers chemically valid",
        title="Validity by size stratum",
    )
    axes[2].legend(fontsize=8)
    fig.suptitle("Filtering existing stock candidates: validity and experimental agreement")
    fig.text(
        0.5,
        0.01,
        f"{len(cases)} selected prior cases × 3 calls × 5 candidates • dots: paired calls • below diagonal: closer to experiment\nNo inference or tolerance changes. This selected diagnostic is not an independent accuracy estimate.",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.08, 1, 0.94))
    fig.savefig(args.output / "paired-selection.png", dpi=170)
    plt.close(fig)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
