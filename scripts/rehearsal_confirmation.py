"""Confirm fidelity from a frozen real upload-to-result rehearsal, without extra inference."""

import argparse
import json
from collections import Counter
from pathlib import Path

from analyze_single_calibration import checksum, controls, native_subset
from confirm_single import timing_evidence
from validate_single import CRITERIA, numerical_environment, sources, summarize

from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import atomic_json, digest
from opendde_competition.experimental import ExperimentalReference, reference_document
from opendde_competition.fidelity import validate_output
from opendde_competition.single import (
    SinglePolicy,
    assess,
    calibrate,
    qualified_cases,
    speed_decision,
)
from opendde_competition.single_worker import subset


def read(path):
    return json.loads(path.read_text())


def artifact(folder, sha):
    path = folder / "results" / (sha + ".json")
    if checksum(path) != sha:
        raise ValueError("Retrieved result artifact changed")
    return read(path)


def replay_history(folder, definitions, truths, policy):
    history = read(folder / "history.json")
    if len(history) != 1 or history[0]["state"] != "finished":
        raise ValueError("Confirm the first completed submission only, without retries or redraws")
    attempt = history[0]["attempts"]
    if len(attempt) != 1:
        raise ValueError("Confirmation requires one preserved first attempt")
    attempt = attempt[0]
    selection = attempt["draw"]["selection"]
    jobs = selection["jobs"]
    cases = {row["id"]: Case.from_dict(row) for row in definitions}
    raw = {row["id"]: row for row in definitions}
    for job in jobs:
        if digest(raw[job["id"]]) != job["definition_digest"]:
            raise ValueError("Drawn case differs from its frozen definition")
    challenge = Challenge(
        tuple(cases[j["id"]] for j in jobs),
        1,
        tuple(j["seed"] for j in jobs),
        selection["nonce"],
        schema=2,
    )
    executions = {e["id"]: e for e in attempt["executions"]}
    runs = attempt["runs"]
    defaults = sorted((r for r in runs if r["role"] == "reference"), key=lambda r: r["repeat"])
    if (
        len(defaults) not in (3, 5)
        or [r["repeat"] for r in defaults] != list(range(len(defaults)))
        or {r["execution"] for r in runs} != set(executions)
        or any(not e["cleaned_at"] for e in executions.values())
        or any(r["status"] != "succeeded" for r in runs)
    ):
        raise ValueError("Complete, consecutive, cleaned executions required")
    stored = artifact(folder, defaults[0]["assessment"]["report"])
    if any(r["assessment"]["report"] != defaults[0]["assessment"]["report"] for r in defaults):
        raise ValueError("Reference qualification changed between runs")
    predictions = {role: {} for role in ("reference", "incumbent", "challenger")}
    for run in sorted(runs, key=lambda r: (r["role"], r["repeat"])):
        ids = executions[run["execution"]]["provenance"]["cases"]
        batch = subset(challenge, ids, run["repeat"] if run["role"] == "reference" else None)
        if [c.id for c in batch.cases] != ids:
            raise ValueError("Execution changed case order")
        values = validate_output(artifact(folder, run["output"]), batch)
        for key, samples in values.items():
            predictions[run["role"]].setdefault(key, []).append(samples[0])
    calibrations = {}
    for case in challenge.cases:
        calls = predictions["reference"][case.id]
        calibrated = calibrate(calls[:3], case, policy, weighted_contacts=True)
        if calibrated["status"] != "eligible" and len(calls) == 5:
            calibrated = calibrate(calls, case, policy, weighted_contacts=True)
        if digest(calibrated) != digest(stored["cases"][case.id]):
            raise ValueError("Independent calibration differs from the persisted worker decision")
        calibrations[case.id] = calibrated
    eligibility = {key: value["status"] == "eligible" for key, value in calibrations.items()}
    try:
        selected = qualified_cases(jobs, eligibility)
    except ValueError:
        selected = []
    if selected != stored["selected"]:
        raise ValueError("The selected workload differs from default-only qualification")
    expected = {"reference": len(defaults)} | (
        {"incumbent": 1, "challenger": 1} if selected else {}
    )
    if Counter(r["role"] for r in runs) != expected or any(
        set(predictions[role]) != set(selected) for role in ("incumbent", "challenger")
    ):
        raise ValueError("Both stock competitors must predict every selected case exactly once")
    saved_assessments = {
        role: artifact(folder, next(r for r in runs if r["role"] == role)["assessment"]["report"])
        for role in ("incumbent", "challenger")
        if selected
    }
    rows = []
    for case in challenge.cases:
        reference, calibrated = predictions["reference"][case.id], calibrations[case.id]
        replays, damage = [], {}
        if calibrated["status"] == "eligible":
            document = reference_document(case, digest(raw[case.id]), truths[case.id])
            native = ExperimentalReference.from_dict(document, case, digest(raw[case.id]))
            job = next(j for j in jobs if j["id"] == case.id)
            if native.sha256 != job["experimental"]:
                raise ValueError("Pinned experimental reference differs from the audited draw")
            for role in ("incumbent", "challenger") if case.id in selected else ():
                result = assess(
                    predictions[role][case.id][0],
                    reference,
                    calibrated,
                    case,
                    policy,
                    native,
                    interface=True,
                )
                if digest(result) != digest(saved_assessments[role][case.id]):
                    raise ValueError(
                        "Independent fidelity check differs from the persisted assessment"
                    )
                replays.append(result)
            base = reference[calibrated["reference_indices"][0]]
            damage = {
                name: assess(value, reference, calibrated, case, policy, native, interface=True)
                for name, value in controls(base, case, policy, interface=True)
            }
        rows.append(
            {
                "case": case.id,
                "stratum": case.stratum,
                "calibration": calibrated,
                "replays": replays,
                "controls": damage,
            }
        )
    return rows, defaults, selected, attempt


def analyze(root, folder, native_path, output):
    plan, gate = read(root / "plan.json"), read(root / "gate.json")
    if (
        plan["collection"] != "single-answer-e2e-confirmation-v1"
        or plan["sources"] != sources()
        or plan["criteria"] != CRITERIA
        or plan["numerical_environment"] != numerical_environment()
        or checksum(root / "cases.json") != plan["cases_sha256"]
        or checksum(native_path) != plan["native_sha256"]
        or checksum(root / "source-manifest.json") != plan["source_manifest_sha256"]
        or digest(gate) != plan["gate_sha256"]
        or read(folder / "input-source.json")["sha256"] != plan["cases_sha256"]
    ):
        raise ValueError("Rehearsal differs from the frozen confirmation")
    source_root = Path(__file__).resolve().parents[2]
    for item in read(root / "source-manifest.json")["files"]:
        if checksum(source_root / item["path"]) != item["sha256"]:
            raise ValueError("Deployed source differs from the frozen rehearsal")
    contract, result = read(folder / "contract.json"), read(folder / "result.json")
    specification = contract["specification"]
    if (
        digest(specification) != contract["digest"]
        or specification["evaluator"] != {"name": gate["evaluator"], "policy": gate["policy"]}
        or specification["timing"] != gate["timing"]
        or specification["executor_profile"] != read(root / "environment.json")
        or contract["reference"] != plan["packages"]["reference"]
        or not result["actual_inference"]
        or not result["test_contract_approval"]
        or result["scientific_gate_validated"]
        or result["credit_debits"] != 1
        or result["accepted_uploads"] != 1
        or not result["review"]["pending_uploads_could_not_run"]
        or result["submission_controls"] != {"fast": "unchanged stock model"}
    ):
        raise ValueError("Confirmation requires the frozen stock model and normal reviewed upload")
    completion = read(folder / "completion-check.json")
    if not completion["fresh_authenticated_claim_returned_no_job"] or completion["cleanup_pending"]:
        raise ValueError("Completed work must be cleaned and unclaimable")
    definitions = read(root / "cases.json")
    truths = native_subset(native_path, {r["id"] for r in definitions})
    rows, defaults, selected, attempt = replay_history(
        folder, definitions, truths, SinglePolicy(**gate["policy"])
    )
    if attempt["contract"] != contract["digest"]:
        raise ValueError("Actual execution used another contract")
    if Counter(r["stratum"] for r in rows) != dict.fromkeys(("small", "medium", "large"), 8):
        raise ValueError("Confirm exactly 24 drawn cases, eight per workload stratum")
    timings = timing_evidence(root, plan, gate)["timing"]
    health = [speed_decision(1, 1, [r["prediction_seconds"] for r in defaults[:3]], gate["timing"])]
    summary, checks = summarize(rows, timings, health)
    checks["selected_stock_cases"] = len(selected) == 12
    report = {
        "accepted": all(checks.values()),
        "collection": plan["collection"],
        "plan_sha256": digest(plan),
        "gate_sha256": digest(gate),
        "analysis_sources": sources(),
        "numerical_environment": numerical_environment(),
        "reference_archive_sha256": contract["reference"],
        "pool_sha256": plan["pool_sha256"],
        "confirmation_pool_sha256": plan["cases_sha256"],
        "native_sha256": plan["native_sha256"],
        "runtime": specification["executor_profile"],
        "scope": "First real test-credit upload on 24 previously unexecuted, public-block-drawn cases. Default-only qualification selects 12 cases; actual stock incumbent and challenger outputs are the two replays. Remaining eligible reserves receive corruption checks but are not counted as stock successes. Existing 12 matched unchanged-stock timing trials are reused under exact timing source, model, limits and environment checks. This report is a subsequent independent numerical assessment, not retroactive scientific approval of the test contract. Per-case outcomes and uncertainty remain; stability is not experimental accuracy.",
        "criteria": CRITERIA,
        "checks": checks,
        "summary": summary,
        "cases": rows,
        "timing": timings,
        "current_reference_timing_health": health,
        "reused_timing_report_sha256": plan["timing_report_sha256"],
        "history_sha256": checksum(folder / "history.json"),
        "contract_sha256": contract["digest"],
        "incumbent_decision": attempt["decision"],
        "selected_cases": selected,
    }
    if output.exists():
        raise ValueError("Do not overwrite the first confirmation outcome")
    atomic_json(output, report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "folder", "native", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    report = analyze(args.root, args.folder, args.native, args.output)
    print(json.dumps({k: report[k] for k in ("accepted", "checks", "summary")}, indent=2))
