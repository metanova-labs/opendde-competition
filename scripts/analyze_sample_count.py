"""Compare one-sample answers with the stock-ranked answer from five samples."""

import argparse
import gzip
import itertools
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from analyze_msa_probe import native_agreement
from analyze_single_calibration import checksum, native_subset

from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import atomic_json, digest
from opendde_competition.fidelity import validate_output
from opendde_competition.single import SinglePolicy, calibrate, chemistry, pair


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "native", "policy", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--chemical-ranking", action="store_true")
    args = parser.parse_args()
    plan = json.loads((args.root / "plan.json").read_text())
    if (
        json.loads((args.root / "complete.json").read_text())
        != {
            "runs": len(plan["runs"]),
            "plan_sha256": digest(plan),
        }
        or checksum(args.root / "cases.json") != plan["cases_sha256"]
    ):
        raise ValueError("Complete, unchanged collection required")
    cases = {c["id"]: Case.from_dict(c) for c in json.loads((args.root / "cases.json").read_text())}
    truth = native_subset(args.native, set(cases))
    policy = SinglePolicy(**json.loads(args.policy.read_text())["policy"])
    counts = sorted({task["samples"] for task in plan["runs"]})
    predictions, observations, timings = {}, [], []
    for task in plan["runs"]:
        folder = args.root / "calls" / task["id"]
        receipt = json.loads((folder / "receipt.json").read_text())
        path = folder / "output.json.gz"
        if checksum(path) != receipt["output_sha256"] or any(
            receipt[key] != value for key, value in task.items()
        ):
            raise ValueError("Output or receipt changed")
        batch = Challenge(
            tuple(cases[c] for c in task["cases"]),
            task["samples"],
            (task["seed"],) * len(task["cases"]),
            digest(task),
            schema=2,
        )
        output = validate_output(json.loads(gzip.decompress(path.read_bytes())), batch)
        timings.append(
            task | {key: receipt[key] for key in ("setup_seconds", "prediction_seconds")}
        )
        for key, samples in output.items():
            errors = [chemistry(s, cases[key], policy) for s in samples]
            ranked = max(range(len(samples)), key=lambda i: float(samples[i][1]["ranking_score"]))
            candidates = [i for i, e in enumerate(errors) if not e] if args.chemical_ranking else []
            index = (
                max(candidates, key=lambda i: float(samples[i][1]["ranking_score"]))
                if candidates
                else ranked
            )
            predictions.setdefault((key, task["samples"]), []).append(samples[index])
            observations.append(
                {
                    "case": key,
                    "samples": task["samples"],
                    "repeat": task["repeat"],
                    "selected_index": index,
                    "stock_ranked_index": ranked,
                    "ranking_scores": [float(s[1]["ranking_score"]) for s in samples],
                    "selected_geometry_errors": errors[index],
                    "selected_native": native_agreement(samples[index], cases[key], truth[key]),
                    "all_geometry_errors": errors,
                    "output_sha256": receipt["output_sha256"],
                }
            )
    pairs = [
        {
            "case": key,
            "samples": count,
            "calibration": calibrate(samples, cases[key], policy),
            "pairs": [
                pair(a, b, cases[key], policy) for a, b in itertools.combinations(samples, 2)
            ],
        }
        for (key, count), samples in predictions.items()
    ]
    report = {
        "approved": False,
        "scope": "Previously observed diagnostic targets, not untouched validation or a competitor ensemble requirement. Highest stock ranking_score selects one answer, with original sample order breaking ties. Native coordinates never select the answer. With chemical ranking enabled, choose from chemically admissible answers; if none exist, retain the original invalid answer and failure.",
        "chemical_ranking": args.chemical_ranking,
        "plan_sha256": digest(plan),
        "policy_sha256": checksum(args.policy),
        "native_sha256": checksum(args.native),
        "analysis_sha256": checksum(Path(__file__)),
        "observations": observations,
        "comparisons": pairs,
        "timings": timings,
        "summary": {
            str(count): {
                "geometry_valid": sum(
                    not row["selected_geometry_errors"]
                    for row in observations
                    if row["samples"] == count
                ),
                "outputs": sum(row["samples"] == count for row in observations),
                "initial_eligible": sum(
                    row["calibration"]["status"] == "eligible"
                    for row in pairs
                    if row["samples"] == count
                ),
            }
            for count in counts
        },
    }
    args.output.mkdir(parents=True, exist_ok=True)
    atomic_json(args.output / "report.json", report)
    fig, axes = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
    identities = sorted(cases)
    for ax, key, label in zip(
        axes,
        ("protein_rmsd", "pocket_aligned_ligand_rmsd"),
        ("Protein after protein alignment", "Ligand after pocket alignment"),
        strict=True,
    ):
        for i, identity in enumerate(identities):
            for count, offset, color in ((1, -0.16, "#3571b7"), (5, 0.16, "#df8925")):
                if count not in counts:
                    continue
                rows = [r for r in observations if r["case"] == identity and r["samples"] == count]
                values = [r["selected_native"][key] for r in rows]
                ax.scatter(
                    i + offset + np.linspace(-0.04, 0.04, len(rows)),
                    values,
                    c=color,
                    s=30,
                    label=f"Best of {count}" if i == 0 else None,
                )
                ax.plot(
                    [i + offset - 0.08, i + offset + 0.08], [np.median(values)] * 2, c=color, lw=3
                )
        ax.set(ylabel="Native heavy-atom RMSD (Å)", title=label, ylim=(0, None))
        ax.grid(axis="y", alpha=0.2)
        ax.legend()
    axes[1].axhline(2, color="#a74545", ls="--", lw=1)
    axes[1].set_xticks(range(len(identities)), [i.split("__")[0].upper() for i in identities])
    fig.suptitle("Stock ranking changes the answer; stability alone does not establish accuracy")
    fig.text(
        0.5,
        0.015,
        f"{len(cases)} deliberately selected prior targets • three independent calls per condition • dots: answers; bars: medians\nChemical validity used for ranking: {args.chemical_ranking}. Native coordinates never select answers. Geometry failures remain plotted.",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.07, 1, 0.95))
    fig.savefig(args.output / "ranked-native-comparison.png", dpi=170)
    plt.close(fig)
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
