"""Analyze frozen single-prediction calibration without opening validation targets."""

import argparse
import gzip
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from analyze_msa_probe import native_agreement
from scipy.stats import binomtest

from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import atomic_json, digest
from opendde_competition.fidelity import validate_output
from opendde_competition.single import SinglePolicy, assess, calibrate, chemistry, pair


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def native_subset(path, wanted):
    decoder, buffer, result = json.JSONDecoder(), "", {}
    if ".jsonl" in path.suffixes:
        opener = gzip.open if path.suffix == ".gz" else open
        with opener(path, "rt") as stream:
            for line in stream:
                row = json.loads(line)
                if row["id"] in wanted:
                    if row["id"] in result:
                        raise ValueError("Duplicate native case identity")
                    result[row["id"]] = row
        if set(result) != wanted:
            raise ValueError("Native archive lacks selected cases")
        return result
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt") as stream:
        while chunk := stream.read(1024**2):
            buffer += chunk
            while True:
                buffer = buffer.lstrip(" \n\r\t,[")
                try:
                    row, end = decoder.raw_decode(buffer)
                except json.JSONDecodeError:
                    break
                if row["id"] in wanted:
                    if row["id"] in result:
                        raise ValueError("Duplicate native case identity")
                    result[row["id"]] = row
                buffer = buffer[end:]
        if buffer.strip() != "]" or set(result) != wanted:
            raise ValueError("Native archive is incomplete or lacks selected cases")
    return result


def controls(sample, case, policy, *, interface=False):
    x, metrics = sample
    yield "identical", sample
    rotation = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]])
    yield "rigid_transform", (x @ rotation + [19, -13, 5], metrics)
    for distance in (2, 5, 20):
        moved = x.copy()
        moved[list(case.ligand)] += [distance, 0, 0]
        yield f"ligand_shift_{distance}A", (moved, metrics)
    collapsed = x.copy()
    collapsed[list(case.ligand)] = collapsed[case.ligand[0]]
    yield "collapsed_ligand", (collapsed, metrics)
    noise = np.random.default_rng(int(digest(case.id)[:16], 16))
    distorted = x.copy()
    distorted[list(case.receptor)] += noise.normal(size=(len(case.receptor), 3)) / 3**0.5
    yield "protein_noise_1A", (distorted, metrics)
    for key, value in metrics.items():
        amount = 2 * policy.metric_mae[key][1]
        maximum = 100 if key == "plddt" else 1
        if "pae" in key or "pde" in key or key == "ranking_score":
            changed = value + amount
        elif key == "has_clash":
            changed = 1 - value
        else:
            changed = np.where(value <= maximum - amount, value + amount, value - amount)
        yield "metric:" + key, (x, metrics | {key: changed})
    if interface:
        value = metrics["contact_probs"]
        receptor = set(case.atom_to_token[i] for i in case.receptor)
        groups = np.array([i in receptor for i in range(len(value))])
        cross = groups[:, None] != groups[None, :]
        for name, changed in (
            ("zero", np.zeros_like(value)),
            ("one", np.ones_like(value)),
            ("half", np.full_like(value, 0.5)),
            ("flipped", 1 - value),
        ):
            yield (
                "interface:" + name,
                (x, metrics | {"contact_probs": np.where(cross, changed, value)}),
            )


def load_calls(root, probe):
    plan = json.loads((root / "plan.json").read_text())
    if (
        json.loads((root / "complete.json").read_text())
        != {
            "runs": len(plan["runs"]),
            "plan_sha256": digest(plan),
        }
        or checksum(root / "cases.json") != plan["cases_sha256"]
    ):
        raise ValueError("Complete frozen collection required")
    cases = {
        row["id"]: Case.from_dict(row) for row in json.loads((root / "cases.json").read_text())
    }
    probe_plan = json.loads((probe / "plan.json").read_text())
    if digest(probe_plan) != plan["reused_probe_plan_sha256"]:
        raise ValueError("Reused probe plan changed")
    samples, observations = {key: {} for key in cases}, []
    schedules = [(root, task, task["cases"], task["repeat"]) for task in plan["runs"]]
    schedules += [(probe, task, [task["case"]], task["seed"] - 20261208) for task in plan["reused"]]
    for folder, task, identities, repeat in schedules:
        folder = folder / "calls" / task["id"]
        receipt = json.loads((folder / "receipt.json").read_text())
        path = folder / "output.json.gz"
        if checksum(path) != receipt["output_sha256"] or any(
            receipt[key] != value for key, value in task.items()
        ):
            raise ValueError("Frozen output or receipt changed")
        original = {key: value for key, value in task.items() if key != "output_sha256"}
        challenge = Challenge(
            tuple(cases[k] for k in identities),
            1,
            (task["seed"],) * len(identities),
            digest(original),
            schema=2,
        )
        output = validate_output(json.loads(gzip.decompress(path.read_bytes())), challenge)
        for key in identities:
            if repeat in samples[key]:
                raise ValueError("Duplicate case and call")
            samples[key][repeat] = output[key][0]
        observations.append(
            {
                "cases": identities,
                "repeat": repeat,
                "reused": folder.is_relative_to(probe),
                "output_sha256": receipt["output_sha256"],
                "setup_seconds": receipt["setup_seconds"],
                "prediction_seconds": receipt["prediction_seconds"],
            }
        )
    if any(set(rows) != set(range(7)) for rows in samples.values()):
        raise ValueError("Every calibration case needs all seven planned calls")
    return (
        plan,
        cases,
        {key: [rows[i] for i in range(7)] for key, rows in samples.items()},
        observations,
    )


def rate(count, total):
    return {
        "count": count,
        "total": total,
        "fraction": count / total if total else None,
        "binomial_95_interval": list(binomtest(count, total).proportion_ci()) if total else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "probe", "native", "policy", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    configuration = json.loads(args.policy.read_text())
    policy = SinglePolicy(**configuration["policy"])
    plan, cases, samples, receipts = load_calls(args.root, args.probe)
    truth = native_subset(args.native, set(cases))
    reports = []
    for key, case in cases.items():
        calls = samples[key]
        initial = calibrate(calls[:3], case, policy)
        calibration = (
            initial if initial["status"] == "eligible" else calibrate(calls[:5], case, policy)
        )
        checked, damaged = [], {}
        if calibration["status"] == "eligible":
            reference = calls[: calibration["calls"]]
            checked = [assess(c, reference, calibration, case, policy) for c in calls[5:]]
            base = reference[calibration["reference_indices"][0]]
            damaged = {
                kind: assess(value, reference, calibration, case, policy)
                for kind, value in controls(base, case, policy)
            }
        pairs = [pair(a, b, case, policy)["distances"] for a, b in itertools.combinations(calls, 2)]
        row = {
            "case": key,
            "stratum": case.stratum,
            "initial_eligible": initial["status"] == "eligible",
            "calibration": calibration,
            "replays": checked,
            "controls": damaged,
            "geometry_errors": [chemistry(c, case, policy) for c in calls],
            "native_agreement": [native_agreement(c, case, truth[key]) for c in calls],
            "pairwise_variation": {
                endpoint: {
                    "median": float(np.median(values)),
                    "maximum": float(max(values)),
                    "std": float(np.std(values, ddof=1)),
                }
                for endpoint in policy.bounds
                for values in [[p[endpoint] for p in pairs]]
            },
            "metric_means": {
                metric: [float(np.mean(c[1][metric])) for c in calls]
                for metric in case.metric_shapes
            },
        }
        reports.append(row)
        print(
            json.dumps(
                {
                    "case": key,
                    "eligible": calibration["status"],
                    "replay_passes": sum(r["passed"] for r in checked),
                    "replay_count": len(checked),
                }
            ),
            flush=True,
        )
    eligible = [row for row in reports if row["calibration"]["status"] == "eligible"]
    summary = {
        "coverage": rate(len(eligible), len(reports)),
        "both_stock_replays_pass": rate(
            sum(all(c["passed"] for c in row["replays"]) for row in eligible), len(eligible)
        ),
        "coverage_by_stratum": {
            s: rate(
                sum(r["stratum"] == s for r in eligible), sum(r["stratum"] == s for r in reports)
            )
            for s in sorted({r["stratum"] for r in reports})
        },
        "control_passes": {
            kind: rate(sum(r["controls"][kind]["passed"] for r in eligible), len(eligible))
            for kind in eligible[0]["controls"]
        }
        if eligible
        else {},
        "replay_failure_endpoints": dict(
            Counter(k for r in eligible for c in r["replays"] for k in c["failures"])
        ),
    }
    args.output.mkdir(parents=True, exist_ok=True)
    atomic_json(
        args.output / "report.json",
        {
            "approved": False,
            "scope": "24 previously observed calibration targets, seven actual single predictions each; first three or five calibrate, final two test replay. No untouched validation. Pairwise observations and controls are dependent; intervals describe case counts, not a population guarantee.",
            "plan_sha256": digest(plan),
            "policy": configuration,
            "analysis_sources": {
                str(p.name): checksum(p)
                for p in (
                    Path(__file__),
                    Path(__file__).resolve().parents[1] / "src/opendde_competition/single.py",
                )
            },
            "native_source_sha256": checksum(args.native),
            "receipts": receipts,
            "summary": summary,
            "cases": reports,
        },
    )
    fig, axes = plt.subplots(3, 1, figsize=(14, 10), sharex=True)
    for ax, endpoint, title, unit in zip(
        axes,
        ("protein_rmsd", "ligand_rmsd", "model:plddt"),
        (
            "Protein repeatability after protein alignment",
            "Ligand placement after pocket alignment",
            "Mean-confidence disagreement",
        ),
        ("Heavy-atom RMSD (Å)", "Heavy-atom RMSD (Å)", "pLDDT points"),
        strict=True,
    ):
        for index, row in enumerate(reports):
            values = [p["distances"][endpoint] for p in row["calibration"]["pairs"]]
            color = "#286db8" if row in eligible else "#b97534"
            ax.scatter(index + np.linspace(-0.15, 0.15, len(values)), values, c=color, s=12)
        ax.axhline(policy.bounds[endpoint][1] / 2, c="#b04040", ls="--", label="Reference pair cap")
        ax.set(ylabel=unit, title=title)
        ax.grid(axis="y", alpha=0.2)
        ax.legend(fontsize=8)
    axes[-1].set_xticks(
        range(len(reports)), [r["case"].split("__")[0].upper() for r in reports], rotation=60
    )
    fig.suptitle("MSA-enabled stock reference: target-specific variation", fontsize=15)
    fig.text(
        0.5,
        0.012,
        "24 calibration complexes • N_sample=1 • 3 or 5 reference calls • blue: eligible; orange: excluded • dependent pairwise points",
        ha="center",
        fontsize=10,
    )
    fig.tight_layout(rect=(0, 0.045, 1, 0.95))
    fig.savefig(args.output / "calibration-variation.png", dpi=170)
    plt.close(fig)
    endpoints = list(policy.bounds)
    matrix = np.array(
        [
            [
                max(p["distances"][endpoint] for p in row["calibration"]["pairs"])
                / (policy.bounds[endpoint][1] / 2)
                for row in reports
            ]
            for endpoint in endpoints
        ]
    )
    fig, ax = plt.subplots(figsize=(14, 9))
    plot = ax.imshow(np.minimum(matrix, 3), cmap="YlOrRd", aspect="auto", vmin=0, vmax=3)
    ax.set_xticks(
        range(len(reports)), [r["case"].split("__")[0].upper() for r in reports], rotation=60
    )
    ax.set_yticks(range(len(endpoints)), [key.removeprefix("model:") for key in endpoints])
    ax.set_title("Every required endpoint: maximum default disagreement / reference pair cap")
    fig.colorbar(plot, ax=ax, label="Ratio: 1 reaches the pair cap; colors capped at 3")
    fig.text(
        0.5,
        0.012,
        "First 3 or 5 reference calls, including any rejected outlier • this diagnostic maximum is not the compatible-cluster eligibility rule",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.045, 1, 1))
    fig.savefig(args.output / "endpoint-variation.png", dpi=170)
    plt.close(fig)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
