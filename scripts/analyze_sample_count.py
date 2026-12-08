"""Compare one-sample answers with the stock-ranked answer from five samples."""

import argparse
import gzip
import itertools
import json
from pathlib import Path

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
            (task["seed"],) * len(cases),
            digest(task),
            schema=2,
        )
        output = validate_output(json.loads(gzip.decompress(path.read_bytes())), batch)
        timings.append(
            task | {key: receipt[key] for key in ("setup_seconds", "prediction_seconds")}
        )
        for key, samples in output.items():
            index = max(range(len(samples)), key=lambda i: float(samples[i][1]["ranking_score"]))
            predictions.setdefault((key, task["samples"]), []).append(samples[index])
            observations.append(
                {
                    "case": key,
                    "samples": task["samples"],
                    "repeat": task["repeat"],
                    "selected_index": index,
                    "ranking_scores": [float(s[1]["ranking_score"]) for s in samples],
                    "selected_geometry_errors": chemistry(samples[index], cases[key], policy),
                    "selected_native": native_agreement(samples[index], cases[key], truth[key]),
                    "all_geometry_errors": [chemistry(s, cases[key], policy) for s in samples],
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
        "scope": "Six deliberately selected, previously observed targets; three calls per condition. Highest stock ranking_score selects one answer, with original sample order breaking ties. Neither native coordinates nor chemistry select the answer. No untouched validation or competitor ensemble requirement.",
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
            for count in (1, 5)
        },
    }
    args.output.mkdir(parents=True, exist_ok=True)
    atomic_json(args.output / "report.json", report)
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
