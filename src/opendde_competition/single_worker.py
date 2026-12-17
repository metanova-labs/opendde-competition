import hashlib
from dataclasses import replace

import httpx

from .api import ApiError, ApiUnavailable
from .codec import atomic_json, loads
from .experimental import ExperimentalReference
from .fidelity import validate_output
from .runner import InfrastructureUnavailable, Quarantined
from .single import SinglePolicy, assess, calibrate, qualified_cases, speed_decision
from .single_v4 import (
    CORE_METRICS,
    PolicyV4,
    assess_batch_v4,
    assess_v4,
    calibrate_v4,
    two_stage_decision,
)


def subset(challenge, ids, repeat=None):
    cases, seeds = [], []
    for case, seed in zip(challenge.cases, challenge.seeds, strict=True):
        if case.id in ids:
            cases.append(case)
            seeds.append(
                seed
                if repeat is None
                else int.from_bytes(
                    hashlib.sha256(
                        f"opendde-single-default-v1:{challenge.nonce}:{seed}:{repeat}".encode()
                    ).digest()[:4],
                    "big",
                )
                % 2**31
            )
    return replace(challenge, cases=tuple(cases), seeds=tuple(seeds))


def evaluate(worker, job, directory, challenge, selected, roles, guard):
    specification = job["contract"]["specification"]
    if specification["evaluator"]["name"] == "single-structure-v4":
        return evaluate_v4(worker, job, directory, challenge, selected, roles, guard)
    policy = SinglePolicy(**specification["evaluator"]["policy"])
    experimental = {}
    if specification["evaluator"]["name"] in {"single-structure-v2", "single-structure-v3"}:
        for case, row in zip(challenge.cases, selected["jobs"], strict=True):
            value = loads(
                (directory / "experimental" / (row["experimental"] + ".json")).read_bytes()
            )
            reference = ExperimentalReference.from_dict(value, case, row["definition_digest"])
            if reference.sha256 != row["experimental"]:
                raise ValueError("Experimental artifact differs from the audited draw")
            experimental[case.id] = reference
    result = {"competitive": job["contract"]["approved"], "promoted": False, "order": []}
    runs = {role: [] for role in roles}
    references = {case.id: [] for case in challenge.cases}
    calibration = {}
    role = "reference"

    def execute(role, repeat, batch):
        guard.require()
        result["order"].append(
            {"role": role, "repeat": repeat, "cases": [c.id for c in batch.cases]}
        )
        value = worker.execute(job, role, repeat, roles[role], batch, directory, guard)
        runs[role].append(value)
        return value[0]

    def persist(run_id, report, measurements):
        guard.require()
        worker.api.request(
            "POST",
            f"/v1/runs/{run_id}/assessment",
            {
                "token": job["token"],
                "report": report,
                "measurements": measurements,
            },
        )

    try:
        ids = list(references)
        chosen = None
        for repeat in range(5):
            batch = subset(challenge, ids, repeat)
            run = execute("reference", repeat, batch)
            samples = validate_output(run.output, batch)
            for case in batch.cases:
                references[case.id].append(samples[case.id][0])
            if repeat not in (2, 4):
                continue
            for case in batch.cases:
                calibration[case.id] = calibrate(
                    references[case.id],
                    case,
                    policy,
                    weighted_contacts=specification["evaluator"]["name"] == "single-structure-v3",
                )
            eligible = {key: value["status"] == "eligible" for key, value in calibration.items()}
            try:
                chosen = qualified_cases(selected["jobs"], eligible)
                break
            except ValueError:
                ids = [key for key, value in eligible.items() if not value]
        report = {
            "policy": specification["evaluator"]["policy"],
            "cases": calibration,
            "selected": chosen or [],
            "drawn": len(challenge.cases),
            "eligible": sum(value["status"] == "eligible" for value in calibration.values()),
            "scope": "Default-only judge eligibility; not experimental accuracy or a confidence interval",
        }
        atomic_json(directory / "reference-eligibility.json", report)
        sha = worker.api.upload(directory / "reference-eligibility.json", "report", job)
        eligibility = [
            {
                "case_id": key,
                "endpoint": "reference_eligible",
                "value": int(value["status"] == "eligible"),
                "passed": value["status"] == "eligible",
            }
            for key, value in calibration.items()
        ]
        for _, run_id, _ in runs["reference"]:
            persist(run_id, sha, eligibility)
        result["reference_qualification"] = {
            "report": sha,
            "selected": chosen or [],
            "drawn": report["drawn"],
            "eligible": report["eligible"],
        }
        if chosen is None:
            return result | {"outcome": "reference_coverage_insufficient"}
        batch = subset(challenge, chosen)
        order = ["incumbent", "challenger"]
        if selected["initial_timing_reverse"]:
            order.reverse()
        passes = {}
        for role in order:
            run = execute(role, 0, batch)
            samples = validate_output(run.output, batch)
            checks, measurements = {}, []
            for case in batch.cases:
                check = assess(
                    samples[case.id][0],
                    references[case.id],
                    calibration[case.id],
                    case,
                    policy,
                    experimental.get(case.id),
                    interface=specification["evaluator"]["name"] == "single-structure-v3",
                )
                checks[case.id] = check
                measurements.append(
                    {
                        "case_id": case.id,
                        "endpoint": "chemical_errors",
                        "sample": 0,
                        "value": len(check["geometry_errors"]),
                        "limit": 0,
                        "passed": not check["geometry_errors"],
                    }
                )
                for key, value in check["match"]["distances"].items():
                    measurements.append(
                        {
                            "case_id": case.id,
                            "endpoint": key,
                            "sample": 0,
                            "reference_sample": -1
                            if check["match"].get("basis", {}).get(key) == "experimental"
                            else check["match"]["reference"],
                            "value": value,
                            "limit": check["limits"][key],
                            "passed": value <= check["limits"][key],
                            "unit": "angstrom" if key in ("protein_rmsd", "ligand_rmsd") else "",
                        }
                    )
            path = runs[role][0][2] / "assessment.json"
            atomic_json(path, checks)
            persist(runs[role][0][1], worker.api.upload(path, "report", job), measurements)
            passes[role] = all(check["passed"] for check in checks.values())
        speed = speed_decision(
            runs["challenger"][0][0].prediction_seconds,
            runs["incumbent"][0][0].prediction_seconds,
            [r[0].prediction_seconds for r in runs["reference"][:3]],
            specification["timing"],
        )
        result |= {"fidelity_passed": passes, "speed": speed}
        outcome = (
            "incumbent_ineligible"
            if not passes["incumbent"]
            else "challenger_fidelity_failed"
            if not passes["challenger"]
            else "timing_inconclusive"
            if not speed["stable"]
            else "not_faster"
            if not speed["faster"]
            else "promoted"
            if result["competitive"]
            else "provisional_win"
        )
        return result | {"outcome": outcome, "promoted": outcome == "promoted"}
    except (ApiError, ApiUnavailable, InfrastructureUnavailable, httpx.TransportError):
        raise
    except Exception as error:
        return result | {
            "outcome": "worker_quarantined" if isinstance(error, Quarantined) else f"{role}_failed",
            "error_type": type(error).__name__,
        }


def evaluate_v4(worker, job, directory, challenge, selected, roles, guard):
    """Execute single-structure-v4: 3 varied-seed stock refs, zero experimental coords,
    zero discarded diffuse complexes, 3-tier batch gate, decoupled incumbent timing, and 2-stage confirmation."""
    specification = job["contract"]["specification"]
    policy = PolicyV4(**specification["evaluator"].get("policy", {}))
    result = {"competitive": job["contract"]["approved"], "promoted": False, "order": []}
    runs = {role: [] for role in roles}
    references = {case.id: [] for case in challenge.cases}
    calibration = {}
    role = "reference"

    def execute(role_name, repeat, batch):
        guard.require()
        result["order"].append(
            {"role": role_name, "repeat": repeat, "cases": [c.id for c in batch.cases]}
        )
        value = worker.execute(job, role_name, repeat, roles[role_name], batch, directory, guard)
        runs[role_name].append(value)
        return value[0]

    def persist(run_id, report_sha, measurements):
        guard.require()
        worker.api.request(
            "POST",
            f"/v1/runs/{run_id}/assessment",
            {"token": job["token"], "report": report_sha, "measurements": measurements},
        )

    try:
        all_ids = [c.id for c in challenge.cases]
        for repeat in range(3):
            batch = subset(challenge, all_ids, repeat)
            run = execute("reference", repeat, batch)
            samples = validate_output(run.output, batch)
            for case in batch.cases:
                references[case.id].append(samples[case.id][0])

        for case in challenge.cases:
            calibration[case.id] = calibrate_v4(references[case.id], case, policy)

        chosen = [c.id for c in challenge.cases if calibration[c.id]["status"] == "eligible"]
        report = {
            "evaluator": "single-structure-v4",
            "policy": specification["evaluator"].get("policy", {}),
            "cases": calibration,
            "selected": chosen,
            "drawn": len(challenge.cases),
            "eligible": len(chosen),
            "unimodal_prot": sum(1 for v in calibration.values() if v["unimodal_prot"]),
            "unimodal_lig": sum(1 for v in calibration.values() if v["unimodal_lig"]),
        }
        atomic_json(directory / "reference-eligibility.json", report)
        sha = worker.api.upload(directory / "reference-eligibility.json", "report", job)
        eligibility = [
            {
                "case_id": key,
                "endpoint": "reference_eligible",
                "value": int(value["status"] == "eligible"),
                "passed": value["status"] == "eligible",
            }
            for key, value in calibration.items()
        ]
        for _, run_id, _ in runs["reference"]:
            persist(run_id, sha, eligibility)
        result["reference_qualification"] = {
            "report": sha,
            "selected": chosen,
            "drawn": report["drawn"],
            "eligible": report["eligible"],
            "unimodal_prot": report["unimodal_prot"],
            "unimodal_lig": report["unimodal_lig"],
        }
        if not chosen:
            return result | {"outcome": "reference_coverage_insufficient"}

        batch = subset(challenge, chosen)
        order = ["incumbent", "challenger"]
        if selected["initial_timing_reverse"]:
            order.reverse()
        batch_reports = {}
        for role in order:
            run = execute(role, 0, batch)
            samples = validate_output(run.output, batch)
            checks, measurements = {}, []
            for case in batch.cases:
                check = assess_v4(
                    samples[case.id][0], references[case.id], calibration[case.id], case, policy
                )
                checks[case.id] = check
                measurements.append(
                    {
                        "case_id": case.id,
                        "endpoint": "chemical_errors",
                        "sample": 0,
                        "value": len(check["geometry_errors"]),
                        "limit": 0,
                        "passed": check["chem_valid"],
                    }
                )
                dist = check["match"]["distances"]
                ref_idx = check["match"]["reference"]
                measurements.append(
                    {
                        "case_id": case.id,
                        "endpoint": "protein_core_rmsd",
                        "sample": 0,
                        "reference_sample": ref_idx,
                        "value": dist["protein_core_rmsd"],
                        "limit": policy.per_complex_caps["protein_core_rmsd"],
                        "passed": (not check["unimodal_prot"])
                        or dist["protein_core_rmsd"] <= policy.per_complex_caps["protein_core_rmsd"],
                        "unit": "angstrom",
                    }
                )
                measurements.append(
                    {
                        "case_id": case.id,
                        "endpoint": "ligand_pocket_rmsd",
                        "sample": 0,
                        "reference_sample": ref_idx,
                        "value": dist["ligand_pocket_rmsd"],
                        "limit": policy.per_complex_caps["ligand_pocket_rmsd"],
                        "passed": (not check["unimodal_lig"])
                        or dist["ligand_pocket_rmsd"] <= policy.per_complex_caps["ligand_pocket_rmsd"],
                        "unit": "angstrom",
                    }
                )
                for key in CORE_METRICS:
                    measurements.append(
                        {
                            "case_id": case.id,
                            "endpoint": "model:" + key,
                            "sample": 0,
                            "reference_sample": ref_idx,
                            "value": dist[key],
                            "limit": policy.per_complex_caps[key],
                            "passed": dist[key] <= policy.per_complex_caps[key],
                            "unit": "angstrom" if key in ("token_pair_pae", "token_pair_pde") else "",
                        }
                    )

            batch_eval = assess_batch_v4(checks, policy)
            batch_reports[role] = batch_eval
            measurements.extend(
                [
                    {
                        "case_id": "__batch__",
                        "endpoint": "batch_chem_valid_rate",
                        "sample": -1,
                        "reference_sample": -1,
                        "value": batch_eval["chem_valid_frac"],
                        "limit": policy.min_chem_valid_frac,
                        "passed": batch_eval["chem_floor_passed"],
                    },
                    {
                        "case_id": "__batch__",
                        "endpoint": "batch_pass_rate",
                        "sample": -1,
                        "reference_sample": -1,
                        "value": batch_eval["per_complex_pass_frac"],
                        "limit": policy.min_pass_frac,
                        "passed": batch_eval["per_complex_bar_passed"],
                    },
                ]
            )
            for key, mcheck in batch_eval["median_checks"].items():
                measurements.append(
                    {
                        "case_id": "__batch__",
                        "endpoint": "batch_median:" + key,
                        "sample": -1,
                        "reference_sample": -1,
                        "value": mcheck["median"],
                        "limit": mcheck["limit"],
                        "passed": mcheck["passed"],
                    }
                )

            path = runs[role][0][2] / "assessment.json"
            atomic_json(path, {"cases": checks, "batch": batch_eval})
            persist(runs[role][0][1], worker.api.upload(path, "report", job), measurements)

        speed = speed_decision(
            runs["challenger"][0][0].prediction_seconds,
            runs["incumbent"][0][0].prediction_seconds,
            [r[0].prediction_seconds for r in runs["reference"][:3]],
            specification["timing"],
        )
        passes = {r: batch_reports[r]["passed"] for r in ("incumbent", "challenger")}
        result |= {
            "fidelity_passed": passes,
            "batch_summary": batch_reports,
            "speed": speed,
            "incumbent_fidelity_warning": not passes["incumbent"],
        }
        if not policy.decoupled_incumbent and not passes["incumbent"]:
            return result | {"outcome": "incumbent_ineligible", "promoted": False}
        decision = two_stage_decision(
            passes["challenger"],
            speed["faster"],
            speed["stable"],
            confirmation_stages=policy.confirmation_stages,
            competitive=result["competitive"],
        )
        return result | decision
    except (ApiError, ApiUnavailable, InfrastructureUnavailable, httpx.TransportError):
        raise
    except Exception as error:
        return result | {
            "outcome": "worker_quarantined" if isinstance(error, Quarantined) else f"{role}_failed",
            "error_type": type(error).__name__,
        }
