"""Freeze and assess an untouched complex panel against a fixed fidelity policy."""

import argparse
import hashlib
import inspect
import json
import shutil
from collections import Counter
from pathlib import Path

import numpy as np
from analyze_equivalence import altered, samples
from analyze_study import load_prediction, read_json, selected_receipts
from scipy.stats import binomtest

from opendde_competition.challenge import Case
from opendde_competition.codec import atomic_json, digest, dumps
from opendde_competition.equivalence import EquivalencePolicy, compare_calls
from opendde_competition.fidelity import Thresholds

CONTROLS = ("stock", "ligand_20", "protein_noise_1", "confidence", "collapse", "cached_call")
CRITERIA = {"minimum_stock_pass_fraction": 0.95, "minimum_damage_block_fraction": 0.95}


def sources():
    functions = (compare_calls, Thresholds, samples, load_prediction)
    paths = {Path(inspect.getfile(f)) for f in functions} | {Path(__file__)}
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def prepare(args):
    gate = read_json(args.gate)
    policy = EquivalencePolicy(**gate["policy"])
    repeats = gate["timing"]["repeats"]
    if (
        not 8 <= policy.minimum_calls <= repeats <= 20
        or policy.feature_version != 2
        or not policy.paired
        or "joint" not in policy.margins
        or not policy.minimum_spread_ratio
        or gate["coordinates"] != "stock-serialized-before-cif-rounding"
    ):
        raise ValueError("Final validation requires the complete paired stock-serialization gate")
    original = read_json(args.selection)
    selected = [r for r in original if r["partition"] == "validation"]
    pool = {row["id"]: row for row in read_json(args.pool)}
    if len({r["system_id"] for r in selected}) != 72 or Counter(
        r["stratum"] for r in selected
    ) != dict.fromkeys(("small", "medium", "large"), 24):
        raise ValueError("Use all 72 reserved validation cases with no replacements")
    cases = [pool[r["system_id"]] for r in selected]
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
    protocol = {
        "schema": 1,
        "purpose": "untouched scientific validation; never refit this policy on these outputs",
        "gate_sha256": gate_hash,
        "cases_sha256": hashlib.sha256(raw).hexdigest(),
        "selection_sha256": hashlib.sha256(args.selection.read_bytes()).hexdigest(),
        "pool_sha256": hashlib.sha256(args.pool.read_bytes()).hexdigest(),
        "partitions": selected,
        "sessions": [r | {"mode": "stock", "steps": 200, "deterministic": False} for r in sessions],
        "samples_per_job": 5,
        "controls": CONTROLS,
        "criteria": CRITERIA,
        "analysis_sources": sources(),
        "model_sources": {
            name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in ("run_study.py", "study_inference.py")
        },
        "failure_policy": "Preserve every attempt; no replacement cases or favorable reruns. Infrastructure recovery must retain the original plan.",
        "stopping_rule": "Assess once after all planned calls complete. Failed criteria require a new policy and a new untouched panel, not relabeling this panel.",
        "claim_scope": "Stock reproduction and specified perturbation sensitivity, not biological noninferiority or a universal anti-cheating guarantee",
    }
    atomic_json(prepared / "protocol.json", protocol)
    for name in ("run_study.py", "study_inference.py"):
        shutil.copyfile(Path(__file__).with_name(name), args.root / name)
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
    gate = read_json(args.root / "prepared/gate.json")
    policy = EquivalencePolicy(**gate["policy"])
    if sources() != plan["analysis_sources"] or digest(gate) != plan["gate_sha256"]:
        raise ValueError("Validation code or policy changed after the panel was frozen")
    raw = (args.root / "prepared/cases.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != plan["cases_sha256"]:
        raise ValueError("Validation cases changed")
    cases = [Case.from_dict(r) for r in json.loads(raw)]
    expected = {
        (s["id"], c.id, i): seed
        for s in plan["sessions"]
        for c in cases
        for i, seed in enumerate(s["case_seeds"][c.id])
    }
    paths, adjudication = selected_receipts(args.root)
    indexed = {}
    for path in paths:
        row = read_json(path)
        key = path.parent.parent.name, row["case"], row["round"]
        if key in indexed or row["seed"] != expected.get(key):
            raise ValueError("Unexpected or duplicated validation call")
        indexed[key] = row, path
    if set(indexed) != set(expected):
        raise ValueError("Validation is incomplete")
    for session in plan["sessions"]:
        complete = read_json(args.root / "runs" / session["id"] / "complete.json")
        if complete["status"] != "complete" or complete["jobs_completed"] != len(cases) * len(
            session["seeds"]
        ):
            raise ValueError("Validation session did not finish")
        if (
            complete["script_sha256"] != plan["model_sources"]
            or complete["protocol_sha256"]
            != hashlib.sha256((args.root / "prepared/protocol.json").read_bytes()).hexdigest()
        ):
            raise ValueError("Inference did not use the frozen validation source and protocol")
    args.output.mkdir(parents=True, exist_ok=False)
    outcomes = []
    for case in cases:
        calls = {}
        inputs = []
        for session in plan["sessions"]:
            values = []
            for i in range(len(session["seeds"])):
                row, path = indexed[session["id"], case.id, i]
                values.append(samples(load_prediction(row, path, args.root / "serialized"), case))
                inputs.append(
                    {
                        "session": session["id"],
                        "seed": row["seed"],
                        "raw_sha256": row["artifact_sha256"],
                    }
                )
            calls[session["id"]] = values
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
    accepted = fractions["stock"] >= plan["criteria"]["minimum_stock_pass_fraction"] and all(
        1 - fractions[k] >= plan["criteria"]["minimum_damage_block_fraction"]
        for k in counts
        if k != "stock"
    )
    atomic_json(
        args.output / "validation.json",
        {
            "gate_sha256": digest(gate),
            "accepted": accepted,
            "scope": plan["claim_scope"],
            "protocol_sha256": hashlib.sha256(
                (args.root / "prepared/protocol.json").read_bytes()
            ).hexdigest(),
            "coordinates": gate["coordinates"],
            "analysis_sources": sources(),
            "adjudication": adjudication,
            "cases": outcomes,
            "counts": counts,
            "criteria": plan["criteria"],
            "stock_pass_interval": list(
                binomtest(counts["stock"].get("pass", 0), len(cases)).proportion_ci()
            ),
            "damage_blocking_includes_inconclusive": True,
            "perturbations_are_new_inference": False,
            "runtime_isolation_and_timing_require_separate_acceptance": True,
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "assess"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--gate", type=Path)
    parser.add_argument("--selection", type=Path)
    parser.add_argument("--pool", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        if not all((args.gate, args.selection, args.pool)):
            parser.error("Preparation requires gate, selection and pool")
        prepare(args)
    else:
        if args.output is None:
            parser.error("Assessment requires an output directory")
        assess(args)


if __name__ == "__main__":
    main()
