"""Freeze and test single-answer fidelity on the reserved, untouched target panel."""

import argparse
import gzip
import json
import platform
import shutil
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import scipy
from analyze_msa_probe import native_agreement
from analyze_single_calibration import checksum, controls, native_subset, rate
from collect_single_calibration import collect
from measure_warmup import CODE, LIMITS

from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import atomic_json, digest, dumps
from opendde_competition.experimental import ExperimentalReference, reference_document
from opendde_competition.fidelity import validate_output
from opendde_competition.single import SinglePolicy, assess, calibrate, chemistry, speed_decision

CRITERIA = {
    "minimum_reference_coverage": 0.5,
    "minimum_stratum_reference_coverage": 1 / 3,
    "minimum_admissible_stock_pass_fraction": 0.95,
    "minimum_all_stock_pass_fraction": 0.9,
    "minimum_damage_block_fraction": 0.95,
    "minimum_stable_timing_fraction": 0.95,
    "maximum_unchanged_speed_qualifications": 0,
}


def sources():
    names = [
        "scripts/validate_single.py",
        "scripts/confirm_single.py",
        "scripts/rehearsal_confirmation.py",
        "scripts/collect_single_calibration.py",
        "scripts/analyze_single_calibration.py",
        "scripts/analyze_msa_probe.py",
        "examples/default_opendde/main.py",
        "scripts/package_reference.py",
    ] + [
        f"src/opendde_competition/{name}.py"
        for name in (
            "single",
            "experimental",
            "chemistry",
            "fidelity",
            "challenge",
            "codec",
            "runner",
            "artifacts",
        )
    ]
    return {name: checksum(CODE / name) for name in names}


def numerical_environment():
    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
    }


def verify_release(report, gate, runtime, reference_archive, pool_sha256, native_sha256=None):
    if (
        report.get("accepted") is not True
        or report.get("collection")
        not in {
            "single-answer-untouched-v1",
            "single-answer-confirmation-v1",
            "single-answer-e2e-confirmation-v1",
        }
        or report.get("gate_sha256") != digest(gate)
        or report.get("analysis_sources") != sources()
        or report.get("numerical_environment") != numerical_environment()
        or report.get("reference_archive_sha256") != reference_archive
        or report.get("pool_sha256") != pool_sha256
        or report.get("runtime") != runtime
        or (
            gate.get("evaluator") in {"single-structure-v2", "single-structure-v3"}
            and (native_sha256 is None or report.get("native_sha256") != native_sha256)
        )
    ):
        raise ValueError("Acceptance does not bind the current gate, code, model, pool and runtime")


def prepare(args):
    gate = json.loads(args.gate.read_text())
    policy = SinglePolicy(**gate["policy"])
    if (
        gate.get("evaluator")
        not in {"single-structure-v1", "single-structure-v2", "single-structure-v3"}
        or gate["timing"]["repeats"] != 1
    ):
        raise ValueError("A frozen single-answer gate is required")
    experimental = gate["evaluator"] in {"single-structure-v2", "single-structure-v3"}
    if experimental and not getattr(args, "native", None):
        raise ValueError("Experimental acceptance must freeze its native reference source")
    rows = json.loads(args.cases.read_text())
    selection = json.loads(args.selection.read_text())
    entries = selection["cases"] if isinstance(selection, dict) else selection
    expected = {r["system_id"] for r in entries if r["partition"] == "validation"}
    if (
        len(expected) != 72
        or {r["id"] for r in rows} != expected
        or Counter(r["stratum"] for r in rows) != dict.fromkeys(("small", "medium", "large"), 24)
    ):
        raise ValueError("Use all 72 reserved validation cases, without substitutions")
    if isinstance(selection, dict):
        definitions = {r["system_id"]: r["definition_sha256"] for r in entries}
        if any(digest(row) != definitions[row["id"]] for row in rows):
            raise ValueError("Validation inputs differ from the frozen release-pool selection")
    cases = {row["id"]: Case.from_dict(row) for row in rows}
    if experimental:
        native = native_subset(args.native, set(cases))
        for row in rows:
            reference_document(cases[row["id"]], digest(row), native[row["id"]])
    if any(set(case.metric_shapes) != set(policy.metric_mae) for case in cases.values()):
        raise ValueError("Every required output needs a declared tolerance")
    groups = {
        s: sorted(
            [c for c in cases.values() if c.stratum == s],
            key=lambda c: digest([digest(gate), c.id]),
        )
        for s in ("small", "medium", "large")
    }
    batches = [
        [c.id for group in groups.values() for c in group[i : i + 2]] for i in range(0, 24, 2)
    ]
    runs = []
    for batch, identities in enumerate(batches):
        for repeat in range(7):
            seed = (
                int(digest(["single-validation-v1", digest(gate), batch, repeat])[:8], 16) % 2**31
            )
            offset = repeat % len(identities) if repeat < 5 else 0
            runs.append(
                {
                    "id": f"batch-{batch:02d}-call-{repeat}",
                    "batch": batch,
                    "repeat": repeat,
                    "cases": identities[offset:] + identities[:offset],
                    "seed": seed,
                    "samples": 1,
                    "package": "reference" if repeat < 5 else "replay",
                }
            )
    limits = replace(
        LIMITS,
        input_bytes=256 * 1024**2,
        stdout_bytes=256 * 1024**2,
        setup_seconds=600,
        prediction_seconds=1800,
    )
    for task in runs:
        challenge = Challenge(
            tuple(cases[key] for key in task["cases"]),
            1,
            (task["seed"],) * len(task["cases"]),
            digest(task),
            schema=2,
        )
        if len(dumps(challenge.payload())) > limits.input_bytes:
            raise ValueError("Frozen validation batch exceeds its input bound")
    args.root.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(args.cases, args.root / "cases.json")
    shutil.copyfile(args.selection, args.root / "selection.json")
    atomic_json(args.root / "gate.json", gate)
    packages = {}
    for name, path in (("reference", args.reference), ("replay", args.replay)):
        shutil.copyfile(path, args.root / f"{name}.tar.gz")
        packages[name] = checksum(path)
    atomic_json(
        args.root / "plan.json",
        {
            "schema": 1,
            "collection": "single-answer-untouched-v1",
            "purpose": "Untouched validation. Do not refit policy or acceptance criteria after opening predictions. All targets, failures and exclusions are retained.",
            "cases_sha256": checksum(args.cases),
            "selection_sha256": checksum(args.selection),
            "pool_sha256": selection["pool_sha256"]
            if isinstance(selection, dict)
            else checksum(args.cases),
            "gate_sha256": digest(gate),
            **({"native_sha256": checksum(args.native)} if experimental else {}),
            "sources": sources(),
            "numerical_environment": numerical_environment(),
            "image": args.image,
            "packages": packages,
            "limits": asdict(limits),
            "runs": runs,
            "criteria": CRITERIA,
            "analysis": "Three default calls qualify a case, otherwise up to five. Unneeded fourth/fifth calls are research diagnostics, not required competition work. Two independent stock replay calls evaluate acceptance and paired timing. Report chemically admissible and all-output pass rates separately; invalid chemistry remains a correct rejection. Experimental accuracy can satisfy structural acceptance in v2/v3; v3 additionally checks probability-weighted contact disagreement per molecular block and permits improved experimental interface probabilities. Version 3 includes interface-only zero, one, half and flipped-probability controls. These use the same predeclared corruption rejection criterion. Experimental results never change eligibility or remove failed replays. Six cases per timing batch, two per stratum; no inference that casewise trials or perturbations are independent. Two-angstrom translations are boundary diagnostics, not mandatory damage controls.",
        },
    )


def summarize(results, timing, timing_health, *, single_replay=False):
    eligible = [r for r in results if r["calibration"]["status"] == "eligible"]
    replays = [r for case in eligible for r in case["replays"]]
    admissible = [r for r in replays if not r["geometry_errors"]]
    tested = [r for r in eligible if r["replays"]]
    summary = {
        "coverage": rate(len(eligible), len(results)),
        "coverage_by_stratum": {
            s: rate(
                sum(r["stratum"] == s for r in eligible), sum(r["stratum"] == s for r in results)
            )
            for s in ("small", "medium", "large")
        },
        "all_stock_passes": rate(sum(r["passed"] for r in replays), len(replays)),
        "admissible_stock_passes": rate(sum(r["passed"] for r in admissible), len(admissible)),
        "all_replays_pass" if single_replay else "both_replays_pass": rate(
            sum(all(r["passed"] for r in c["replays"]) for c in tested), len(tested)
        ),
        "control_passes": {
            name: rate(sum(c["controls"][name]["passed"] for c in eligible), len(eligible))
            for name in eligible[0]["controls"]
        }
        if eligible
        else {},
        "stable_timing": rate(sum(t["stable"] for t in timing), len(timing)),
        "current_reference_timing_health": rate(
            sum(t["stable"] for t in timing_health), len(timing_health)
        ),
        "unchanged_speed_qualifications": sum(t["faster"] for t in timing),
    }
    checks = {
        "coverage": summary["coverage"]["fraction"] >= CRITERIA["minimum_reference_coverage"],
        "strata": all(
            r["fraction"] >= CRITERIA["minimum_stratum_reference_coverage"]
            for r in summary["coverage_by_stratum"].values()
        ),
        "stock": bool(replays)
        and summary["all_stock_passes"]["fraction"] >= CRITERIA["minimum_all_stock_pass_fraction"],
        "admissible_stock": bool(admissible)
        and summary["admissible_stock_passes"]["fraction"]
        >= CRITERIA["minimum_admissible_stock_pass_fraction"],
        "timing": summary["stable_timing"]["fraction"] >= CRITERIA["minimum_stable_timing_fraction"]
        and summary["current_reference_timing_health"]["fraction"]
        >= CRITERIA["minimum_stable_timing_fraction"]
        and summary["unchanged_speed_qualifications"]
        <= CRITERIA["maximum_unchanged_speed_qualifications"],
        "controls": bool(eligible)
        and all(
            r["fraction"] == 1
            if name in ("identical", "rigid_transform")
            else r["fraction"] <= 1 - CRITERIA["minimum_damage_block_fraction"]
            for name, r in summary["control_passes"].items()
            if name != "ligand_shift_2A"
        ),
    }
    return summary, checks


def analyze(args):
    root = args.root
    plan = json.loads((root / "plan.json").read_text())
    gate = json.loads((root / "gate.json").read_text())
    if (
        plan["sources"] != sources()
        or plan["numerical_environment"] != numerical_environment()
        or plan["gate_sha256"] != digest(gate)
        or plan["criteria"] != CRITERIA
        or checksum(root / "cases.json") != plan["cases_sha256"]
        or checksum(root / "selection.json") != plan["selection_sha256"]
        or json.loads((root / "complete.json").read_text())
        != {"runs": len(plan["runs"]), "plan_sha256": digest(plan)}
    ):
        raise ValueError("Completed validation must match its frozen inputs, code and criteria")
    policy = SinglePolicy(**gate["policy"])
    rows = json.loads((root / "cases.json").read_text())
    cases = {r["id"]: Case.from_dict(r) for r in rows}
    confirmation = plan["collection"] == "single-answer-confirmation-v1"
    expected = 8 if confirmation else 24
    if Counter(c.stratum for c in cases.values()) != dict.fromkeys(
        ("small", "medium", "large"), expected
    ):
        raise ValueError("Validation case counts differ from the frozen study type")
    truth = native_subset(args.native, set(cases))
    experimental = {}
    if gate["evaluator"] in {"single-structure-v2", "single-structure-v3"}:
        if checksum(args.native) != plan["native_sha256"]:
            raise ValueError("Experimental reference changed since validation was frozen")
        for row in rows:
            case = cases[row["id"]]
            document = reference_document(case, digest(row), truth[case.id])
            experimental[case.id] = ExperimentalReference.from_dict(document, case, digest(row))
    predictions, receipts, times = {key: {} for key in cases}, [], {}
    for task in plan["runs"]:
        folder = root / "calls" / task["id"]
        receipt = json.loads((folder / "receipt.json").read_text())
        output = folder / "output.json.gz"
        if checksum(output) != receipt["output_sha256"] or any(
            receipt[key] != value for key, value in task.items()
        ):
            raise ValueError("Output or receipt differs from the frozen schedule")
        challenge = Challenge(
            tuple(cases[key] for key in task["cases"]),
            1,
            (task["seed"],) * len(task["cases"]),
            digest(task),
            schema=2,
        )
        parsed = validate_output(json.loads(gzip.decompress(output.read_bytes())), challenge)
        for key, samples in parsed.items():
            predictions[key][task["repeat"]] = samples[0]
        times[task["batch"], task["repeat"]] = receipt["prediction_seconds"]
        receipts.append(
            task | {k: receipt[k] for k in ("output_sha256", "setup_seconds", "prediction_seconds")}
        )
    results = []
    for key, case in cases.items():
        calls = [predictions[key][i] for i in range(6 if confirmation else 7)]
        calibration = calibrate(
            calls[:3], case, policy, weighted_contacts=gate["evaluator"] == "single-structure-v3"
        )
        if calibration["status"] != "eligible":
            calibration = calibrate(
                calls[:5],
                case,
                policy,
                weighted_contacts=gate["evaluator"] == "single-structure-v3",
            )
        replay, damage = [], {}
        if calibration["status"] == "eligible":
            references = calls[: calibration["calls"]]
            replay = [
                assess(
                    c,
                    references,
                    calibration,
                    case,
                    policy,
                    experimental.get(key),
                    interface=gate["evaluator"] == "single-structure-v3",
                )
                for c in calls[5:]
            ]
            base = references[calibration["reference_indices"][0]]
            damage = {
                name: assess(
                    c,
                    references,
                    calibration,
                    case,
                    policy,
                    experimental.get(key),
                    interface=gate["evaluator"] == "single-structure-v3",
                )
                for name, c in controls(
                    base, case, policy, interface=gate["evaluator"] == "single-structure-v3"
                )
            }
        results.append(
            {
                "case": key,
                "stratum": case.stratum,
                "calibration": calibration,
                "replays": replay,
                "controls": damage,
                "geometry_errors": [chemistry(c, case, policy) for c in calls],
                "native_agreement": [native_agreement(c, case, truth[key]) for c in calls],
            }
        )
    timing_health = [
        {
            k: v
            for k, v in speed_decision(
                times[b, 5], times[b, 5], [times[b, i] for i in range(3)], gate["timing"]
            ).items()
            if k in {"stable", "reference_timing_cv"}
        }
        for b in sorted({b for b, _ in times})
    ]
    if confirmation:
        from confirm_single import timing_evidence

        timing = timing_evidence(root, plan, gate)["timing"]
    else:
        timing = [
            speed_decision(
                times[b, 6], times[b, 5], [times[b, i] for i in range(3)], gate["timing"]
            )
            for b in sorted({b for b, _ in times})
        ]
    summary, checks = summarize(results, timing, timing_health, single_replay=confirmation)
    report = {
        "accepted": all(checks.values()),
        "collection": plan["collection"],
        "plan_sha256": digest(plan),
        "gate_sha256": digest(gate),
        "analysis_sources": sources(),
        "numerical_environment": numerical_environment(),
        "reference_archive_sha256": plan["packages"]["reference"],
        "pool_sha256": plan["pool_sha256"],
        "runtime": json.loads((root / "environment.json").read_text()),
        "native_sha256": checksum(args.native),
        "scope": (
            "Bounded 24-complex confirmation from the first four preselected batches. One stock replay per case. Existing outputs are reused; the original partial 72-case study is not relabeled complete. Paired timing evidence is reused from the bound prior study, with current default timing health checked separately. Smaller sample size reduces precision; interpret alongside the preserved 216-case exploration and final real E2E. "
            if confirmation
            else "Reserved 72-complex panel. "
        )
        + "Engineering acceptance thresholds, not guarantees of biological accuracy. Replays, controls and pairwise comparisons within each complex are dependent. Version 2 permits the frozen experimental structural alternative; version 3 also permits experimentally supported interface probabilities; native results never remove a failed replay or change eligibility. Case-count intervals are descriptive; interpret pooled replay rates with the per-case outcomes.",
        "criteria": CRITERIA,
        "checks": checks,
        "summary": summary,
        "cases": results,
        "timing": timing,
        **(
            {
                "reused_timing_report_sha256": plan["timing_report_sha256"],
                "current_reference_timing_health": timing_health,
                "parent_plan_sha256": plan["parent_plan_sha256"],
            }
            if confirmation
            else {}
        ),
        "receipts": receipts,
    }
    atomic_json(args.output, report)
    print(
        json.dumps({"accepted": report["accepted"], "checks": checks, "summary": summary}, indent=2)
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("root", type=Path)
    for name in ("gate", "cases", "selection", "reference", "replay"):
        prep.add_argument("--" + name, type=Path, required=True)
    prep.add_argument("--image", required=True)
    prep.add_argument("--native", type=Path)
    run = commands.add_parser("collect")
    run.add_argument("root", type=Path)
    run.add_argument("--assets", type=Path, required=True)
    run.add_argument("--deadline", required=True)
    analysis = commands.add_parser("analyze")
    for name in ("root", "native", "output"):
        analysis.add_argument(name, type=Path)
    args = parser.parse_args()
    {"prepare": prepare, "collect": collect, "analyze": analyze}[args.command](args)


if __name__ == "__main__":
    main()
