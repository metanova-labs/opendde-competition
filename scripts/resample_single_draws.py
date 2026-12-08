"""Resample observed case outcomes to expose whole-batch rejection, not forecast new cases."""

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

from opendde_competition.codec import atomic_json
from opendde_competition.single import qualified_cases


def resample(cases, count, trials, seed):
    groups = {
        stratum: sorted(r["case"] for r in cases if r["stratum"] == stratum)
        for stratum in sorted({r["stratum"] for r in cases})
    }
    if any(len(group) < (count + len(groups) - 1) // len(groups) for group in groups.values()):
        raise ValueError("Every stratum needs enough observed cases for a balanced draw")
    eligible = {r["case"]: r["calibration"]["status"] == "eligible" for r in cases}
    replays = {r["case"]: [v["passed"] for v in r["replays"]] for r in cases}
    if any(len(replays[key]) != 2 for key, allowed in eligible.items() if allowed):
        raise ValueError("Every eligible case needs two preserved replay outcomes")
    randomizer = random.Random(seed)
    outcomes = Counter()
    for _ in range(trials):
        names = list(groups)
        randomizer.shuffle(names)
        shuffled = {name: randomizer.sample(group, len(group)) for name, group in groups.items()}
        jobs = [
            {
                "id": shuffled[names[i % len(names)]][i // len(names)],
                "stratum": names[i % len(names)],
            }
            for i in range(count)
        ]
        randomizer.shuffle(jobs)
        try:
            selected = qualified_cases(jobs, {j["id"]: eligible[j["id"]] for j in jobs})
        except ValueError:
            outcomes["reference_insufficient"] += 1
            continue
        passed = [all(replays[key][index] for key in selected) for index in range(2)]
        outcomes["qualified"] += 1
        outcomes["replay_1_passes"] += passed[0]
        outcomes["replay_2_passes"] += passed[1]
        outcomes["both_replays_pass"] += all(passed)
    qualified = outcomes["qualified"]
    return {
        "drawn": count,
        "selected": max(len(groups), count // 2),
        "trials": trials,
        "counts": dict(outcomes),
        "qualification_fraction": qualified / trials,
        "both_fidelity_pass_and_qualified_fraction": outcomes["both_replays_pass"] / trials,
        "both_fidelity_pass_given_qualified_fraction": outcomes["both_replays_pass"] / qualified
        if qualified
        else None,
        "mean_single_replay_pass_given_qualified_fraction": (
            outcomes["replay_1_passes"] + outcomes["replay_2_passes"]
        )
        / (2 * qualified)
        if qualified
        else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--trials", type=int, default=20000)
    parser.add_argument("--seed", type=int, default=20261208)
    args = parser.parse_args()
    if not 1 <= args.trials <= 1000000:
        parser.error("Use a bounded number of resampled draws")
    report = json.loads(args.report.read_bytes())
    atomic_json(
        args.output,
        {
            "scope": "Diagnostic resampling of fixed observed eligibility and two observed replay outcomes per complex. No new inference and no policy or acceptance criterion changes. This is not measured production success or a validated full-pool forecast. New default calibration uncertainty, cross-case dependencies and unobserved input behavior are not modeled. The resampling trial count is not the experimental sample size.",
            "method": "Uniform balanced draws without replacement within each observed stratum, shuffled case order, then the actual qualified_cases rule. The two preserved replay outcomes act as unchanged competitors; no inference of statistical independence between them. Count a joint pass only when every selected case passes both. No timing or artificial speed advantage is modeled.",
            "source_report_sha256": hashlib.sha256(args.report.read_bytes()).hexdigest(),
            "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "observed_cases": len(report["cases"]),
            "seed": args.seed,
            "draws": [
                resample(report["cases"], count, args.trials, args.seed + count)
                for count in range(12, 17)
            ],
        },
    )


if __name__ == "__main__":
    main()
