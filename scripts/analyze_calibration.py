import argparse
import statistics
from dataclasses import asdict
from pathlib import Path

from opendde_competition.calibration import (
    degradation_controls,
    propose_thresholds,
    validation_summary,
)
from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import atomic_json, loads
from opendde_competition.fidelity import Thresholds, compare


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root
    raw = loads((root / "raw-comparisons.json").read_bytes())["comparisons"]
    training = [r["comparison"] for r in raw if r["partition"] == "calibration"]
    metric_keys = next(iter(training[0]["cases"].values()))["matches"][0]["metric_absolute"]
    floor = Thresholds(
        metric_absolute={
            k: 0.05 if "plddt" not in k else (2 if k == "plddt" else 0.05) for k in metric_keys
        }
    )
    thresholds = propose_thresholds(training, floor)
    challenge_data = loads((root / "challenge-203.json").read_bytes())
    payload = challenge_data["challenge"]
    challenge = Challenge(
        tuple(Case.from_dict(c) for c in challenge_data["case_definitions"]),
        payload["samples"],
        tuple(j["seed"] for j in payload["jobs"]),
        payload["nonce"],
    )
    reference = loads((root / "run-4.json").read_bytes())["output"]
    validation = [
        compare(loads(path.read_bytes())["output"], reference, challenge, thresholds)
        for path in sorted(root.glob("run-*.json"))
        if int(path.stem.split("-")[1]) > 4
    ]
    controls = degradation_controls(reference, challenge, thresholds)
    runs = [loads(path.read_bytes()) for path in sorted(root.glob("run-*.json"))]
    timed = [r["prediction_seconds"] for r in runs]
    report = {
        "schema": 1,
        "approved": False,
        "proposed_thresholds": asdict(thresholds),
        "validation": validation_summary(validation),
        "validation_details": validation,
        "degradation_controls": controls,
        "timing": {
            "runs": len(runs),
            "structures_per_batch": challenge.samples * len(challenge.cases),
            "median_prediction_seconds": statistics.median(timed),
            "min_prediction_seconds": min(timed),
            "max_prediction_seconds": max(timed),
            "cv": statistics.stdev(timed) / statistics.mean(timed),
            "median_setup_seconds": statistics.median(r["setup_seconds"] for r in runs),
        },
        "limitations": [
            "Two public complexes; not a representative hidden benchmark",
            "Same targets in calibration and validation; only the seed cohort is held out",
            "Few repeated ensembles; no validated false-rejection guarantee",
            "Threshold proposals must not be automatically used for competitive promotion",
            "Chemical checks cover configured bonds, chirality, and clashes, not a complete energy assessment",
        ],
    }
    atomic_json(root / "report.json", report)
    print(report["timing"])
    print(report["validation"])
    print(controls)


if __name__ == "__main__":
    main()
