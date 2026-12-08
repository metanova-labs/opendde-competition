"""Estimate finite-pool answer-cache cost from actual isolated stock executions."""

import argparse
import base64
import gzip
import hashlib
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from opendde_competition.codec import atomic_json, digest, dumps


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("preparation", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--hourly-rate", type=float, required=True)
    args = parser.parse_args()
    if not 0 < args.hourly_rate < 100:
        parser.error("Supply the recorded hourly GPU rental rate")
    plan = json.loads((args.root / "plan.json").read_text())
    pool = json.loads(args.preparation.read_text())
    if (
        plan["collection"] != "single-answer-untouched-v1"
        or json.loads((args.root / "complete.json").read_text())
        != {"runs": len(plan["runs"]), "plan_sha256": digest(plan)}
        or pool["definitions_sha256"] != plan["pool_sha256"]
        or sha(args.root / "cases.json") != plan["cases_sha256"]
    ):
        raise ValueError("Use the completed validation and its exact prepared pool")
    cases = {c["id"]: c for c in json.loads((args.root / "cases.json").read_text())}
    times, payloads, setup, prediction = defaultdict(list), {}, [], []
    for task in plan["runs"]:
        folder = args.root / "calls" / task["id"]
        receipt = json.loads((folder / "receipt.json").read_text())
        if any(receipt[k] != v for k, v in task.items()):
            raise ValueError("Receipt differs from the frozen run plan")
        events = {}
        for line in receipt["stderr"].splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and row.get("event") == "opendde_job":
                if row["case"] in events or row["seconds"] <= 0:
                    raise ValueError("Duplicate or invalid trusted-adapter timing")
                events[row["case"]] = row["seconds"]
        if set(events) != set(task["cases"]):
            raise ValueError("Missing trusted-adapter case timings")
        residual = receipt["prediction_seconds"] - sum(events.values())
        if residual < -0.01:
            raise ValueError("Adapter intervals exceed external batch timing")
        for key, seconds in events.items():
            times[key].append(seconds + max(0, residual) / len(events))
        setup.append(receipt["setup_seconds"])
        prediction.append(receipt["prediction_seconds"])
        if task["repeat"] == 0:
            output = folder / "output.json.gz"
            if sha(output) != receipt["output_sha256"]:
                raise ValueError("Saved prediction changed")
            samples = json.loads(gzip.decompress(output.read_bytes()))["predictions"]
            if set(samples) != set(task["cases"]) or any(len(v) != 1 for v in samples.values()):
                raise ValueError("Expected one complete answer per case")
            for key, (sample,) in samples.items():
                coordinates = sample["coordinates"]
                if coordinates["encoding"] != "base64" or coordinates["dtype"] != "<f4":
                    raise ValueError("Expected recorded float32 coordinate payloads")
                raw = base64.b64decode(coordinates["data"], validate=True)
                payloads[key] = {
                    "full_answer_gzip_bytes": len(gzip.compress(dumps(sample), mtime=0)),
                    "coordinates_only_gzip_bytes": len(gzip.compress(raw, mtime=0)),
                }
    if set(times) != set(cases) or set(payloads) != set(cases):
        raise ValueError("Incomplete case inventory")
    rows = [
        {
            "case": key,
            "stratum": cases[key]["stratum"],
            "observations": len(times[key]),
            "median_amortized_prediction_seconds": statistics.median(times[key]),
            **payloads[key],
        }
        for key in sorted(cases)
    ]
    measured_counts = Counter(row["stratum"] for row in rows)
    if measured_counts != dict.fromkeys(pool["strata"], 24):
        raise ValueError("Expected all 24 independent selected cases per stratum")
    fields = (
        "median_amortized_prediction_seconds",
        "full_answer_gzip_bytes",
        "coordinates_only_gzip_bytes",
    )
    means = {
        stratum: {
            field: statistics.mean(row[field] for row in rows if row["stratum"] == stratum)
            for field in fields
        }
        for stratum in measured_counts
    }
    estimates = {
        field: sum(pool["strata"][s] * means[s][field] for s in means) for field in fields
    }
    estimates["batched_prediction_rental_usd"] = (
        estimates["median_amortized_prediction_seconds"] * args.hourly_rate / 3600
    )
    estimates["one_fresh_load_per_case_additional_seconds"] = (
        pool["prepared"] * statistics.median(setup)
    )
    atomic_json(
        args.output,
        {
            "scope": "Cost extrapolation, not an executed full-pool cache attack or a security lower bound. Uses all validation cases regardless of eligibility or correctness. Seven dependent observations per case; first call supplies storage bytes. Per-case trusted-adapter times are augmented by an equal share of the externally measured batch remainder. Pool-weighted stratum means of case medians assume the selected distinct-cluster panel represents each size stratum; that assumption is unvalidated. Larger precomputation batches may amortize first-use and transport costs differently. Coordinate-only caches omit every required confidence output, lookup metadata and code. Quantization, partial caches and learned compression are not evaluated. Rental estimates exclude storage, setup, idle time, failures and reference eligibility retries.",
            "plan_sha256": digest(plan),
            "preparation_sha256": sha(args.preparation),
            "source_sha256": sha(Path(__file__)),
            "pool_cases": pool["prepared"],
            "pool_strata": pool["strata"],
            "hourly_rate_usd": args.hourly_rate,
            "measured": {
                "executions": len(setup),
                "distinct_cases": len(rows),
                "total_setup_seconds": sum(setup),
                "total_external_prediction_seconds": sum(prediction),
                "median_setup_seconds": statistics.median(setup),
                "pool_compressed_input_bytes": pool["compressed_bytes"],
                "pool_uncompressed_definition_bytes": sum(
                    row["definition_bytes"] for row in pool["definition_sizes"]
                ),
            },
            "stratum_means": means,
            "full_pool_estimates": estimates,
            "cases": rows,
        },
    )


if __name__ == "__main__":
    main()
