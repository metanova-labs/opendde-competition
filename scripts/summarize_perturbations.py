import argparse
import gzip
import hashlib
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path


def median_error(rows, endpoint):
    return statistics.median(
        statistics.median(match[endpoint] for match in row["matches"]) for row in rows
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with gzip.open(args.input, "rt") as stream:
        metadata = json.loads(next(stream))
        rows = [json.loads(line) for line in stream]
    index = {
        (r["case"], r["session"], r["operation"], r["amplitude"], r["endpoint"]): r for r in rows
    }
    if len(index) != len(rows):
        raise ValueError("Duplicate perturbation comparison")
    groups = defaultdict(list)
    invariant_error = 0.0
    for row in rows:
        groups[row["session"], row["operation"], row["amplitude"], row["endpoint"]].append(row)
        if row["operation"] not in {"rigid_transform", "reverse_samples"}:
            continue
        null = index[row["case"], row["session"], "null", 0, ""]
        for endpoint in (
            "complex_rmsd",
            "protein_rmsd",
            "ligand_rmsd",
            "pocket_rmsd",
            "pocket_aligned_ligand_rmsd",
            "interface_rmse",
            "contact_disagreement",
        ):
            a = sorted(m[endpoint] for m in row["matches"])
            b = sorted(m[endpoint] for m in null["matches"])
            invariant_error = max(
                invariant_error, max(abs(x - y) for x, y in zip(a, b, strict=True))
            )
        invariant_error = max(
            invariant_error, abs(row["diversity_error"] - null["diversity_error"])
        )
        for endpoint in row["matches"][0]["model_outputs"]:
            for metric in ("max_absolute", "rmse", "mean_absolute"):
                a = sorted(m["model_outputs"][endpoint][metric] for m in row["matches"])
                b = sorted(m["model_outputs"][endpoint][metric] for m in null["matches"])
                invariant_error = max(
                    invariant_error, max(abs(x - y) for x, y in zip(a, b, strict=True))
                )
    if invariant_error > 1e-8:
        raise ValueError("A real-output invariance control failed")
    summaries = []
    for (session, operation, amplitude, endpoint), values in sorted(groups.items()):
        if len(values) != metadata["calibration_targets"]:
            raise ValueError("Incomplete target coverage")
        record = {
            "session": session,
            "operation": operation,
            "amplitude": amplitude,
            "endpoint": endpoint,
            "targets": len(values),
            "median_complex_rmsd": median_error(values, "complex_rmsd"),
            "median_ligand_rmsd": median_error(values, "ligand_rmsd"),
            "median_diversity_error": statistics.median(v["diversity_error"] for v in values),
            "chemical_flagged_samples": sum(bool(e) for v in values for e in v["chemical_errors"]),
            "chemical_flags": dict(
                Counter(e for v in values for errors in v["chemical_errors"] for e in errors)
            ),
            "model_outputs": {},
        }
        for name in values[0]["matches"][0]["model_outputs"]:
            record["model_outputs"][name] = {
                metric: statistics.median(
                    statistics.median(m["model_outputs"][name][metric] for m in v["matches"])
                    for v in values
                )
                for metric in ("max_absolute", "rmse", "mean_absolute")
            }
        summaries.append(record)
    report = {
        "schema": 1,
        "comparisons": len(rows),
        "thresholds_approved": False,
        "input_sha256": hashlib.sha256(args.input.read_bytes()).hexdigest(),
        "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "aggregation": "Median across targets of each target median across five matched samples. Diversity is one value per target. Chemical counts count samples and are not independent target counts.",
        "maximum_invariance_error": invariant_error,
        "groups": summaries,
    }
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "comparisons": len(rows),
                "groups": len(summaries),
                "maximum_invariance_error": invariant_error,
            }
        )
    )


if __name__ == "__main__":
    main()
