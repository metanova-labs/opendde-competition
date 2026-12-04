"""Diagnostics for reference variability, held-out checks, and degradation controls."""

import copy
from dataclasses import asdict

import numpy as np

from .fidelity import Thresholds, compare


def propose_thresholds(reports: list[dict], floor: Thresholds, safety_factor=1.25):
    if not reports or safety_factor < 1:
        raise ValueError("Calibration needs comparisons and a nonshrinking safety factor")
    values = asdict(floor)
    for report in reports:
        for case in report["cases"].values():
            values["diversity_error"] = max(
                values["diversity_error"], case["diversity_error"] * safety_factor
            )
            for match in case["matches"]:
                for key in (
                    "complex_rmsd",
                    "protein_rmsd",
                    "ligand_rmsd",
                    "interface_rmse",
                    "contact_disagreement",
                ):
                    values[key] = max(values[key], match[key] * safety_factor)
                for key, value in match["metric_absolute"].items():
                    values["metric_absolute"][key] = max(
                        values["metric_absolute"].get(key, 0.01), value * safety_factor
                    )
    values["contact_disagreement"] = min(1.0, values["contact_disagreement"])
    return Thresholds(**values)


def degradation_controls(reference, challenge, thresholds):
    controls = {}
    for mode in ("ligand_shift", "ensemble_collapse", "metric_corruption"):
        output = copy.deepcopy(reference)
        for case in challenge.cases:
            samples = output["predictions"][case.id]
            if mode == "ensemble_collapse":
                output["predictions"][case.id] = [copy.deepcopy(samples[0]) for _ in samples]
                continue
            for sample in samples:
                if mode == "ligand_shift":
                    for i in case.ligand:
                        sample["coordinates"][i][0] += 20
                else:
                    for key, value in sample["metrics"].items():
                        sample["metrics"][key] = (
                            np.asarray(value) + max(10, thresholds.metric_absolute[key] * 4)
                        ).tolist()
        controls[mode] = {
            "rejected": not compare(output, reference, challenge, thresholds)["passed"]
        }
    return controls


def validation_summary(checks):
    if not checks:
        raise ValueError("Held-out validation comparisons required")
    failures = sum(not check["passed"] for check in checks)
    n, z = len(checks), 1.96
    rate = failures / n
    centre = (rate + z * z / (2 * n)) / (1 + z * z / n)
    radius = z * np.sqrt(rate * (1 - rate) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return {
        "comparisons": n,
        "false_rejections": failures,
        "observed_rate": rate,
        "wilson_95_interval": [max(0, float(centre - radius)), min(1, float(centre + radius))],
        "caveat": "Repeated comparisons share cases and reference samples; this binomial interval is descriptive, not an independence-adjusted guarantee.",
    }
