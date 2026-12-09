"""Plot preserved target-level observations without fitting a fidelity rule."""

import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np

PARTITIONS = (
    (
        "Calibration",
        "study-20261204/calibration-complete.json.gz",
        "study-20261204/calibration-summary.json",
    ),
    (
        "Original holdout",
        "validation-20261204/original.json.gz",
        "validation-20261204/original-summary.json",
    ),
    (
        "Independent panel",
        "validation-20261204/independent.json.gz",
        "validation-20261204/independent-summary.json",
    ),
)


def load(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def csv_file(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def save(figure, root, name):
    figure.savefig(root / (name + ".png"), dpi=180, facecolor="white", bbox_inches="tight")
    figure.savefig(root / (name + ".svg"), metadata={"Date": None}, bbox_inches="tight")
    svg = root / (name + ".svg")
    svg.write_text("\n".join(line.rstrip() for line in svg.read_text().splitlines()) + "\n")
    plt.close(figure)


def boxes(axis, values, labels, colors):
    artists = axis.boxplot(values, tick_labels=labels, whis=(0, 100), widths=0.5, patch_artist=True)
    for patch, color in zip(artists["boxes"], colors, strict=True):
        patch.set(facecolor=color, alpha=0.18, edgecolor=color)
    for median in artists["medians"]:
        median.set(color="#14283f", linewidth=2)
    for i, (points, color) in enumerate(zip(values, colors, strict=True), 1):
        jitter = np.linspace(-0.17, 0.17, len(points))
        axis.scatter(i + jitter, points, color=color, s=15, alpha=0.8, zorder=3)
    axis.grid(axis="y", color="#e1e7ec", linewidth=0.7)
    axis.spines[["top", "right"]].set_visible(False)
    axis.set_axisbelow(True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmarks", type=Path, default=Path("benchmarks"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {"font.size": 10, "axes.titlesize": 12, "svg.hashsalt": "opendde-validation-20261204"}
    )
    reports = [
        (name, load(args.benchmarks / raw), load(args.benchmarks / summary))
        for name, raw, summary in PARTITIONS
    ]
    groups = (
        "stock_same_seed_within_process",
        "stock_same_seed_across_process",
        "deterministic_same_seed_within_process",
        "deterministic_same_seed_across_process",
    )
    labels = (
        "Stock\nwithin",
        "Stock\nfresh process",
        "Deterministic\nwithin",
        "Deterministic\nfresh process",
    )
    colors = ("#b66016", "#b66016", "#2570a5", "#2570a5")
    rows = []
    figure, axes = plt.subplots(1, 3, figsize=(15, 5.8), sharey=True)
    maximum = 0
    for axis, (name, report, summary) in zip(axes, reports, strict=True):
        values = []
        for group in groups:
            selected = sorted(
                (r for r in report["comparisons"] if r["group"] == group), key=lambda r: r["case"]
            )
            observed = [
                float(np.median([m["ligand_rmsd"] for m in r["matches"]])) for r in selected
            ]
            if len(observed) != summary["targets"]:
                raise ValueError("Expected one comparison per target")
            maximum = max(maximum, *observed)
            values.append(observed)
            rows.extend(
                {
                    "partition": name,
                    "group": group,
                    "case": row["case"],
                    "median_ligand_rmsd_angstrom": value,
                    "all_arrays_exact": row["all_arrays_exact"],
                }
                for row, value in zip(selected, observed, strict=True)
            )
        boxes(axis, values, labels, colors)
        axis.set_title(f"{name} · {summary['targets']} complexes")
        axis.tick_params(axis="x", labelsize=9)
    axes[0].set_ylabel("Receptor-aligned ligand RMSD (Å)")
    axes[0].set_ylim(-0.7, maximum * 1.08)
    figure.suptitle(
        "Same-seed reproducibility on the tested A100", fontsize=17, fontweight="bold", y=0.99
    )
    figure.text(
        0.5,
        0.90,
        "One dot per complex: median over five symmetry-aware, one-to-one matched samples.",
        ha="center",
    )
    figure.text(
        0.5,
        0.02,
        "Boxes: quartiles and median; whiskers: full range. Agreement with model outputs, not experimental accuracy. No fidelity rule approved.",
        ha="center",
        fontsize=9,
    )
    figure.subplots_adjust(top=0.79, bottom=0.17, wspace=0.14)
    save(figure, args.output, "repeatability")
    csv_file(args.output / "repeatability.csv", rows)

    rows = []
    figure, axes = plt.subplots(1, 3, figsize=(15, 5.8), sharey=True)
    modes = ("deterministic", "steps-100", "steps-20")
    for axis, (name, _report, summary) in zip(axes, reports, strict=True):
        stock = summary["native"]["stock"]["target_means"]
        values = []
        for mode in modes:
            other = summary["native"][mode]["target_means"]
            cases = sorted(set(stock) & set(other))
            changes = [other[case]["ligand_rmsd"] - stock[case]["ligand_rmsd"] for case in cases]
            expected = summary["paired_native_changes"][mode]["ligand_rmsd"][
                "median_change_angstrom"
            ]
            if not np.isclose(np.median(changes), expected, atol=1e-12):
                raise ValueError("Paired native aggregation differs from the preserved summary")
            values.append(changes)
            rows.extend(
                {
                    "partition": name,
                    "mode": mode,
                    "case": case,
                    "common_seeds": ",".join(map(str, summary["native_common_seeds"])),
                    "ligand_rmsd_change_angstrom": value,
                }
                for case, value in zip(cases, changes, strict=True)
            )
        boxes(
            axis,
            values,
            ("Deterministic\n200 steps", "Deterministic\n100 steps", "Deterministic\n20 steps"),
            ("#2570a5", "#75549a", "#b66016"),
        )
        axis.axhline(0, color="#28394e", linewidth=1, linestyle="--")
        axis.set_title(f"{name} · {summary['targets']} complexes")
        axis.tick_params(axis="x", labelsize=9)
    axes[0].set_ylabel("Change in native ligand RMSD versus stock (Å)")
    figure.suptitle(
        "Experimental ligand error: paired changes from stock",
        fontsize=17,
        fontweight="bold",
        y=0.99,
    )
    figure.text(
        0.5,
        0.90,
        "Each dot is a target's mean over common seeds and five samples per seed. Positive = worse; negative = better.",
        ha="center",
    )
    figure.text(
        0.5,
        0.02,
        "Calibration/original: seeds 101 and 203; independent: seed 101. Receptor alignment with ligand symmetry. Descriptive, not an equivalence test.",
        ha="center",
        fontsize=9,
    )
    figure.subplots_adjust(top=0.79, bottom=0.17, wspace=0.14)
    save(figure, args.output, "native-changes")
    csv_file(args.output / "native-changes.csv", rows)

    scales_path = args.benchmarks / "study-20261204/perturbation-analysis.json"
    scales = load(scales_path)["confidence_scales"] | {"has_clash": [1, 0, 1]}
    endpoints = sorted(scales)
    native = np.asarray(
        [
            [
                summary["reference_agreement"]["stock_same_seed_across_process"][
                    "per_pair_maximum_model_endpoint_error"
                ][endpoint]["median"]
                for _, _, summary in reports
            ]
            for endpoint in endpoints
        ]
    )
    normalized = native / np.asarray([scales[e][0] for e in endpoints])[:, None]
    figure, axis = plt.subplots(figsize=(10.5, 9.2))
    heat = axis.imshow(
        normalized, cmap="YlOrBr", vmin=0, vmax=max(float(normalized.max()), 0.01), aspect="auto"
    )
    axis.set_yticks(range(len(endpoints)), endpoints)
    axis.set_xticks(
        range(3), [f"{name}\nn={summary['targets']} targets" for name, _, summary in reports]
    )
    axis.xaxis.tick_top()
    for i in range(len(endpoints)):
        for j in range(3):
            axis.text(
                j,
                i,
                f"{native[i, j]:.3g}",
                ha="center",
                va="center",
                color="white" if normalized[i, j] > normalized.max() * 0.65 else "#172d43",
            )
    figure.colorbar(heat, ax=axis, label="Absolute error / frozen perturbation scale", shrink=0.7)
    figure.suptitle(
        "All 19 endpoints: stock versus stock, same seed", fontsize=16, fontweight="bold", y=0.98
    )
    figure.text(
        0.5,
        0.90,
        "Cell: median across targets of the largest matched-sample/element error, in that endpoint's native units.",
        ha="center",
        fontsize=9,
    )
    figure.text(
        0.5,
        0.025,
        "Fresh processes, same A100. Color uses the recorded corruption-study scale, not probability or an acceptance threshold.\nThe ranking-score scale excludes its fixed clash penalty; zero observed differences do not imply a universally constant endpoint.",
        ha="center",
        fontsize=9,
    )
    figure.subplots_adjust(left=0.26, right=0.94, top=0.82, bottom=0.11)
    save(figure, args.output, "model-endpoints")
    csv_file(
        args.output / "model-endpoints.csv",
        [
            {
                "endpoint": endpoint,
                "partition": name,
                "targets": summary["targets"],
                "median_max_absolute_error": float(native[i, j]),
                "perturbation_scale": scales[endpoint][0],
                "normalized_error": float(normalized[i, j]),
            }
            for i, endpoint in enumerate(endpoints)
            for j, (name, _, summary) in enumerate(reports)
        ],
    )
    sources = [
        path
        for _, raw, summary in PARTITIONS
        for path in (args.benchmarks / raw, args.benchmarks / summary)
    ] + [scales_path, Path("scripts/plot_validation.py")]
    manifest = {
        "schema": 1,
        "matplotlib": matplotlib.__version__,
        "numpy": np.__version__,
        "inference_runs_added": 0,
        "thresholds_fitted": False,
        "input_sha256": {
            str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in sources
        },
        "output_sha256": {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(args.output.iterdir())
            if path.stem in {"repeatability", "native-changes", "model-endpoints"}
            and path.suffix in {".png", ".svg", ".csv"}
        },
    }
    (args.output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    main()
