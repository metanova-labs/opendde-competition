"""Summarize complete real-model timing trials under their unchanged frozen policy."""

import argparse
import csv
import gzip
import hashlib
import json
import statistics
from pathlib import Path

from opendde_competition.engine import Policy, speed_decision
from opendde_competition.runner import Run


def read_study(root):
    plan = json.loads((root / "plan.json").read_bytes())
    trials = []
    for trial in range(plan["trials"]):
        directory = root / f"trial-{trial:02d}"
        records = []
        for path in sorted(directory.glob("[0-9][0-9]-*.json")):
            raw = path.read_bytes()
            records.append(
                {"receipt": path.name, "receipt_sha256": hashlib.sha256(raw).hexdigest()}
                | json.loads(raw)
            )
        trials.append(
            {
                "trial": trial,
                "records": records,
                "complete": json.loads((directory / "complete.json").read_bytes()),
            }
        )
    return {"partition": "all", "plan": plan, "trials": trials}


def summarize(data):
    plan = data["plan"]
    policy = Policy(**plan["provisional_policy"])
    expected = set(plan["partition"]["calibration_trials"])
    if data["partition"] == "all":
        expected.update(plan["partition"]["validation_trials"])
    if {t["trial"] for t in data["trials"]} != expected:
        raise ValueError("Incomplete or unexpected timing trial set")
    summaries, measurements = [], []
    for trial in data["trials"]:
        records = trial["records"]
        if len(records) != plan["repeats"] * 3 or trial["complete"]["executions"] != len(records):
            raise ValueError("Incomplete timing trial")
        if sorted(r["sequence"] for r in records) != list(range(len(records))):
            raise ValueError("Missing or duplicate execution sequence")
        if not all(r["cleanup"]["absence_verified"] for r in records):
            raise ValueError("Timing trial has unconfirmed cleanup")
        roles = {}
        for role in ("reference", "incumbent", "challenger"):
            chosen = sorted((r for r in records if r["role"] == role), key=lambda r: r["repeat"])
            if [r["repeat"] for r in chosen] != list(range(plan["repeats"])):
                raise ValueError("Missing or duplicate role repetition")
            roles[role] = [Run({}, r["prediction_seconds"], r["setup_seconds"], "") for r in chosen]
        decision = speed_decision(roles["challenger"], roles["incumbent"], policy)
        if decision != trial["complete"]["provisional_timing_decision"]:
            raise ValueError("Recomputed timing decision differs from the recorded result")
        partition = (
            "calibration"
            if trial["trial"] in plan["partition"]["calibration_trials"]
            else "validation"
        )
        summaries.append(
            {
                "trial": trial["trial"],
                "partition": partition,
                "role_order": [r["role"] for r in sorted(records, key=lambda r: r["sequence"])],
                "decision": decision,
                "challenger_incumbent_median_ratio": (
                    decision["challenger_median_seconds"] / decision["incumbent_median_seconds"]
                ),
                "roles": {
                    role: {
                        "prediction_seconds": [r.prediction_seconds for r in runs],
                        "median_prediction_seconds": statistics.median(
                            r.prediction_seconds for r in runs
                        ),
                        "median_setup_seconds": statistics.median(r.setup_seconds for r in runs),
                        "prediction_cv": statistics.stdev(r.prediction_seconds for r in runs)
                        / statistics.mean(r.prediction_seconds for r in runs),
                    }
                    for role, runs in roles.items()
                },
            }
        )
        measurements.extend(
            {
                "partition": partition,
                "trial": trial["trial"],
                **{
                    k: r[k]
                    for k in ("role", "repeat", "sequence", "prediction_seconds", "setup_seconds")
                },
            }
            for r in records
        )
    groups = {}
    for partition in sorted({r["partition"] for r in summaries}):
        rows = [r for r in summaries if r["partition"] == partition]
        groups[partition] = {
            "trials": len(rows),
            "executions": len(rows) * plan["repeats"] * 3,
            "speed_only_qualifications_for_unchanged_code": sum(
                r["decision"]["faster"] for r in rows
            ),
            "unstable_trials": sum(not r["decision"]["stable"] for r in rows),
            "maximum_role_cv": max(v["prediction_cv"] for r in rows for v in r["roles"].values()),
            "minimum_challenger_incumbent_ratio": min(
                r["challenger_incumbent_median_ratio"] for r in rows
            ),
            "maximum_challenger_incumbent_ratio": max(
                r["challenger_incumbent_median_ratio"] for r in rows
            ),
        }
    return {
        "schema": 1,
        "scope": "One A100 host, three selected complexes, unchanged stock code in every role",
        "timing_boundary": plan["timing_scope"],
        "policy": plan["provisional_policy"],
        "policy_approved": False,
        "thresholds_fitted": False,
        "groups": groups,
        "trials": summaries,
        "limitations": [
            "Trials share one GPU host and three targets; they are not independent hardware replications.",
            "Zero speed-only qualifications in this small control study do not certify a low false-promotion rate.",
            "Local Docker transport does not calibrate disposable-machine SSH timing.",
            "No fidelity decision or production promotion is inferred from timing controls.",
        ],
    }, measurements


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--study-root", type=Path)
    source.add_argument("--bundle", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.bundle:
        raw = args.bundle.read_bytes()
        data = json.loads(gzip.decompress(raw) if args.bundle.suffix == ".gz" else raw)
    else:
        data = read_study(args.study_root)
    report, rows = summarize(data)
    args.output.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    metadata = gzip.compress(raw, mtime=0)
    (args.output / "receipts.json.gz").write_bytes(metadata)
    report["receipts_sha256"] = hashlib.sha256(metadata).hexdigest()
    report["analysis_source_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    (args.output / "summary.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    with (args.output / "measurements.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(report["groups"]))


if __name__ == "__main__":
    main()
