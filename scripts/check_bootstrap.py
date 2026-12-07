"""Check paired uncertainty against an analytic Gaussian population; not model validation."""

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from scipy.stats import binomtest

from opendde_competition.equivalence import EquivalencePolicy, bounds, call_kernel


def population_distance(shift):
    def expectation(mean):
        return math.exp(-1) * sum(
            math.exp(-k * mean**2 / (2 + 4 * k)) / math.sqrt(1 + 2 * k) / math.factorial(k)
            for k in range(30)
        )

    return math.sqrt(max(0, 2 * (expectation(0) - expectation(shift))))


def proportion(count, trials):
    interval = binomtest(count, trials).proportion_ci()
    return {
        "count": count,
        "trials": trials,
        "fraction": count / trials,
        "interval": list(interval),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--trials", type=int, default=500)
    args = parser.parse_args()
    rng = np.random.default_rng(2026120709)
    rows = []
    for count in (8, 20):
        policy = EquivalencePolicy(
            {"x": 0.2}, {"x": (1, 1)}, minimum_calls=count, paired=True, bootstrap=999
        )
        for correlation in (0.0, 0.9):
            for shift in (0.0, 0.5, 1.0, 2.0):
                population = population_distance(shift)
                covered = false_pass = upper_covers = 0
                uppers = []
                for _ in range(args.trials):
                    reference = rng.normal(size=count)
                    candidate = (
                        shift
                        + correlation * reference
                        + (1 - correlation**2) ** 0.5 * rng.normal(size=count)
                    )
                    calls = [np.full((5, 1), value) for value in np.r_[reference, candidate]]
                    result = bounds(call_kernel(calls, 1), count, policy, rng)
                    covered += result["lower"] <= population <= result["upper"]
                    upper_covers += population <= result["upper"]
                    false_pass += result["upper"] < 0.9 * population
                    uppers.append(result["upper"])
                rows.append(
                    {
                        "calls_per_role": count,
                        "pair_correlation": correlation,
                        "mean_shift": shift,
                        "population_distance": population,
                        "interval_coverage": proportion(covered, args.trials),
                        "upper_bound_coverage": proportion(upper_covers, args.trials),
                        "false_equivalence_at_90_percent_of_true_distance": proportion(
                            false_pass, args.trials
                        ),
                        "upper_median": float(np.median(uppers)),
                    }
                )
    report = {
        "scope": "Analytic Gaussian scalar example with five identical samples per call; cannot validate OpenDDE or finite-sample guarantees",
        "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "seed": 2026120709,
        "bootstrap": 999,
        "results": rows,
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(
        json.dumps(
            {
                "conditions": len(rows),
                "minimum_coverage": min(r["interval_coverage"]["fraction"] for r in rows),
                "maximum_false_equivalence": max(
                    r["false_equivalence_at_90_percent_of_true_distance"]["fraction"] for r in rows
                ),
            }
        )
    )


if __name__ == "__main__":
    main()
