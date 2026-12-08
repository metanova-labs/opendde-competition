"""Freeze and assess an untouched complex panel against a fixed fidelity policy."""

import argparse
import hashlib
import inspect
import json
import platform
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import numpy as np
import scipy
from analyze_equivalence import REUSE_CONTROLS, altered
from analyze_study import read_json
from run_study import IMAGE
from scipy.stats import binomtest
from validation_runs import LIMITS, case_calls, collect, inventory, timing_controls

from opendde_competition.challenge import Case
from opendde_competition.cli import pack
from opendde_competition.codec import atomic_json, digest, dumps
from opendde_competition.engine import Policy, speed_decision
from opendde_competition.equivalence import EquivalencePolicy, compare_calls
from opendde_competition.fidelity import Thresholds, validate_output
from opendde_competition.runner import DockerRunner
from opendde_competition.worker import ApiEvaluator

CONTROLS = ("stock", "ligand_20", "protein_noise_1", "confidence", "collapse", "cached_call")
CRITERIA = {
    "minimum_stock_pass_fraction": 0.95,
    "minimum_damage_block_fraction": 0.95,
    "minimum_stable_timing_fraction": 0.95,
    "maximum_unchanged_speed_qualifications": 0,
}


def sources():
    functions = (
        compare_calls,
        Thresholds,
        altered,
        validate_output,
        collect,
        DockerRunner,
        speed_decision,
        ApiEvaluator,
        Case,
        dumps,
    )
    paths = {Path(inspect.getfile(f)) for f in functions} | {Path(__file__)}
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def numerical_environment():
    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
    }


def verify_release(report, gate, runtime, reference_archive, pool_sha256):
    if (
        report.get("accepted") is not True
        or report.get("collection") != "fresh-stock-containers-v1"
        or report.get("gate_sha256") != digest(gate)
        or report.get("analysis_sources") != sources()
        or report.get("numerical_environment") != numerical_environment()
        or report.get("reference_archive_sha256") != reference_archive
        or report.get("pool_sha256") != pool_sha256
        or report.get("execution", {}).get("runtime") != runtime
    ):
        raise ValueError("Acceptance does not bind the current gate, code, model, pool and runtime")


def outcome_rates(outcomes, timing):
    def rate(successes, total):
        return {
            "count": successes,
            "total": total,
            "fraction": successes / total,
            "binomial_95_interval": list(binomtest(successes, total).proportion_ci()),
        }

    total = len(outcomes)
    controls = {}
    for kind in outcomes[0]["controls"]:
        counts = Counter(row["controls"][kind] for row in outcomes)
        controls[kind] = {
            status: rate(counts[status], total) for status in ("pass", "fail", "inconclusive")
        } | {"blocked": rate(total - counts["pass"], total)}
    passed = {row["case"] for row in outcomes if row["controls"]["stock"] == "pass"}
    batches = timing["controls"]
    return {
        "scope": "Descriptive binomial intervals over this fixed panel; not simultaneous guarantees or independent perturbation trials",
        "per_control": controls,
        "stock_batch_pass": rate(
            sum(set(batch["cases"]) <= passed for batch in batches), len(batches)
        ),
        "stable_timing": rate(sum(batch["stable"] for batch in batches), len(batches)),
        "unchanged_speed_qualification": rate(
            sum(batch["faster"] for batch in batches), len(batches)
        ),
    }


def prepare(args):
    partition = getattr(args, "partition", "validation")
    gate = read_json(args.gate)
    policy = EquivalencePolicy(**gate["policy"])
    repeats = gate["timing"]["repeats"]
    timing = gate["timing"]
    Policy(repeats, timing["relative_margin"], timing["absolute_margin"], timing["maximum_cv"])
    if (
        not 8 <= policy.minimum_calls <= repeats <= 20
        or policy.feature_version not in (2, 3, 4)
        or not policy.paired
        or "joint" not in policy.margins
        or not policy.minimum_spread_ratio
        or gate["coordinates"] != "stock-serialized-before-cif-rounding"
    ):
        raise ValueError("Final validation requires the complete paired stock-serialization gate")
    original = read_json(args.selection)
    selected = [r for r in original if r["partition"] == partition]
    pool = {row["id"]: row for row in read_json(args.pool)}
    count = 72 if partition == "validation" else 24
    if len({r["system_id"] for r in selected}) != count or Counter(
        r["stratum"] for r in selected
    ) != dict.fromkeys(("small", "medium", "large"), count // 3):
        raise ValueError(f"Use all {count} reserved {partition} cases with no replacements")
    cases = [pool[r["system_id"]] for r in selected]
    endpoints = sorted(cases[0]["metric_shapes"])
    if any(sorted(row["metric_shapes"]) != endpoints for row in cases):
        raise ValueError("Validation requires a common complete model-output contract")
    required = set(
        [
            "complex",
            "protein",
            "ligand",
            "pocket",
            "interface",
            "contacts",
            "chemistry",
            "diversity",
            "protein_local",
            "protein_chirality",
            "joint",
        ]
    ) | {"model:" + key for key in endpoints}
    if policy.feature_version >= 3:
        required |= {"ligand_local", "ligand_chirality"}
    if set(policy.margins) != required:
        raise ValueError("Validation policy must cover every structural and model endpoint")
    gate_hash = digest(gate)

    def seeds(phase, count):
        return [
            int.from_bytes(
                hashlib.sha256(f"opendde-validation-v1:{gate_hash}:{phase}:{i}".encode()).digest()[
                    :4
                ],
                "big",
            )
            % 2**31
            for i in range(count)
        ]

    evaluation_seeds = seeds("evaluation", repeats)
    sessions = [
        {"id": "stock-calibration", "seeds": seeds("calibration", policy.calibration_calls)},
        {"id": "stock-reference", "seeds": evaluation_seeds},
        {"id": "stock-candidate", "seeds": evaluation_seeds},
        {"id": "stock-diagnostic", "seeds": seeds("diagnostic", 1) * 2},
    ]
    for session, phase in zip(
        sessions, ("calibration", "evaluation", "evaluation", "diagnostic"), strict=True
    ):
        session["case_seeds"] = {
            row["id"]: seeds(phase + ":" + row["id"], 1) * 2
            if phase == "diagnostic"
            else seeds(phase + ":" + row["id"], len(session["seeds"]))
            for row in cases
        }
    prepared = args.root / "prepared"
    prepared.mkdir(parents=True, exist_ok=False)
    raw = dumps(cases)
    (prepared / "cases.json").write_bytes(raw)
    atomic_json(prepared / "gate.json", gate)
    reference = Path(__file__).resolve().parents[1] / "examples/default_opendde"
    archive_hash = pack(reference, args.root / "reference.tar.gz")
    protocol = {
        "schema": 1,
        "partition": partition,
        "purpose": "untouched scientific validation; never refit this policy on these outputs"
        if partition == "validation"
        else "calibration in fresh competition containers; exploratory data cannot approve a policy",
        "gate_sha256": gate_hash,
        "cases_sha256": hashlib.sha256(raw).hexdigest(),
        "selection_sha256": hashlib.sha256(args.selection.read_bytes()).hexdigest(),
        "pool_sha256": hashlib.sha256(args.pool.read_bytes()).hexdigest(),
        "partitions": selected,
        "sessions": [r | {"mode": "stock", "steps": 200, "deterministic": False} for r in sessions],
        "samples_per_job": 5,
        "controls": [*CONTROLS, *["metric:" + key for key in endpoints]]
        + (["ligand_noise_1"] if policy.feature_version >= 3 else [])
        + (list(REUSE_CONTROLS) if policy.feature_version >= 4 else []),
        "criteria": CRITERIA if partition == "validation" else None,
        "analysis_sources": sources(),
        "numerical_environment": numerical_environment(),
        "collection": "fresh-stock-containers-v1",
        "schedule": "calibration-then-paired-v1",
        "image": IMAGE,
        "batch_sizes": [3, 4, 5] * (count // 12),
        "limits": asdict(LIMITS),
        "reference_archive_sha256": archive_hash,
        "failure_policy": "Preserve every attempt; no replacement cases or favorable reruns. Infrastructure recovery must retain the original plan.",
        "stopping_rule": "Assess once after all planned calls complete. Failed criteria require a new policy and a new untouched panel, not relabeling this panel."
        if partition == "validation"
        else "Complete the fixed calibration panel. Explore repeat counts and margins without opening reserved validation predictions.",
        "claim_scope": "Stock reproduction and specified perturbation sensitivity, not biological noninferiority or a universal anti-cheating guarantee",
    }
    atomic_json(prepared / "protocol.json", protocol)
    print(
        json.dumps(
            {
                "gate_sha256": gate_hash,
                "calls": len(cases) * sum(len(r["seeds"]) for r in sessions),
                "protocol_sha256": hashlib.sha256(
                    (prepared / "protocol.json").read_bytes()
                ).hexdigest(),
            }
        )
    )


def assess(args):
    plan = read_json(args.root / "prepared/protocol.json")
    if plan["partition"] != "validation":
        raise ValueError("Calibration data cannot approve a fidelity policy")
    gate = read_json(args.root / "prepared/gate.json")
    policy = EquivalencePolicy(**gate["policy"])
    if (
        sources() != plan["analysis_sources"]
        or numerical_environment() != plan["numerical_environment"]
        or digest(gate) != plan["gate_sha256"]
    ):
        raise ValueError(
            "Validation code, numerical environment or policy changed after the panel was frozen"
        )
    raw = (args.root / "prepared/cases.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != plan["cases_sha256"]:
        raise ValueError("Validation cases changed")
    cases = [Case.from_dict(r) for r in json.loads(raw)]
    indexed = inventory(args.root, plan, cases)
    timing = timing_controls(indexed, cases, gate["timing"])
    args.output.mkdir(parents=True, exist_ok=False)
    outcomes = []
    for case in cases:
        calls, inputs = case_calls(indexed, plan, case)
        alignment = Thresholds(metric_absolute={k: 1 for k in case.metric_shapes})
        seed = int.from_bytes(hashlib.sha256(case.id.encode()).digest()[:8], "big")
        report = {"case": case.id, "stratum": case.stratum, "inputs": inputs, "controls": {}}
        for kind in plan["controls"]:
            candidate = calls["stock-candidate"]
            if kind == "cached_call":
                candidate = [candidate[0]] * len(candidate)
            elif kind != "stock":
                rng = np.random.default_rng(seed)
                candidate = [altered(call, case, kind, rng) for call in candidate]
            report["controls"][kind] = compare_calls(
                calls["stock-calibration"],
                calls["stock-reference"],
                candidate,
                case,
                policy,
                alignment,
                seed,
            )
        atomic_json(args.output / (case.id + ".json"), report)
        outcomes.append(
            {
                "case": case.id,
                "stratum": case.stratum,
                "controls": {k: r["status"] for k, r in report["controls"].items()},
            }
        )
        print(json.dumps(outcomes[-1]), flush=True)
    counts = {
        kind: dict(Counter(row["controls"][kind] for row in outcomes)) for kind in plan["controls"]
    }
    fractions = {kind: counts[kind].get("pass", 0) / len(cases) for kind in counts}
    fidelity_accepted = fractions["stock"] >= plan["criteria"][
        "minimum_stock_pass_fraction"
    ] and all(
        1 - fractions[k] >= plan["criteria"]["minimum_damage_block_fraction"]
        for k in counts
        if k != "stock"
    )
    atomic_json(
        args.output / "validation.json",
        {
            "gate_sha256": digest(gate),
            "accepted": fidelity_accepted
            and timing["stable_fraction"] >= plan["criteria"]["minimum_stable_timing_fraction"]
            and timing["unchanged_qualifications"]
            <= plan["criteria"]["maximum_unchanged_speed_qualifications"],
            "fidelity_accepted": fidelity_accepted,
            "timing_controls": timing,
            "scope": plan["claim_scope"],
            "protocol_sha256": hashlib.sha256(
                (args.root / "prepared/protocol.json").read_bytes()
            ).hexdigest(),
            "coordinates": gate["coordinates"],
            "analysis_sources": sources(),
            "numerical_environment": numerical_environment(),
            "collection": plan["collection"],
            "reference_archive_sha256": plan["reference_archive_sha256"],
            "pool_sha256": plan["pool_sha256"],
            "batch_sizes": plan["batch_sizes"],
            "samples_per_job": plan["samples_per_job"],
            "execution": read_json(args.root / "complete.json"),
            "cases": outcomes,
            "counts": counts,
            "outcome_rates": outcome_rates(outcomes, timing),
            "criteria": plan["criteria"],
            "stock_pass_interval": list(
                binomtest(counts["stock"].get("pass", 0), len(cases)).proportion_ci()
            ),
            "damage_blocking_includes_inconclusive": True,
            "perturbations_are_new_inference": False,
            "gpu_isolation_and_positive_speed_controls_require_separate_acceptance": True,
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "collect", "assess"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--gate", type=Path)
    parser.add_argument("--selection", type=Path)
    parser.add_argument("--pool", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--assets", type=Path)
    parser.add_argument("--deadline")
    parser.add_argument("--partition", choices=("calibration", "validation"), default="validation")
    args = parser.parse_args()
    if args.command == "prepare":
        if not all((args.gate, args.selection, args.pool)):
            parser.error("Preparation requires gate, selection and pool")
        prepare(args)
    elif args.command == "collect":
        if not args.assets or not args.deadline:
            parser.error("Collection requires assets and a bounded deadline")
        collect(args)
    else:
        if args.output is None:
            parser.error("Assessment requires an output directory")
        assess(args)


if __name__ == "__main__":
    main()
