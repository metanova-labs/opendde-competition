import copy
import gzip
import importlib
import json
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pytest

from opendde_competition.codec import atomic_json, digest
from opendde_competition.experimental import ExperimentalReference, reference_document
from opendde_competition.single import SinglePolicy, assess, calibrate, qualified_cases


@pytest.fixture
def rehearsal(tmp_path, monkeypatch, case, output, request):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    module = importlib.import_module("rehearsal_confirmation")
    sample = copy.deepcopy(output["predictions"]["case-a"][0])
    sample["coordinates"][3] = [20, 0, 2]
    x = np.array(sample["coordinates"], dtype=float)
    contacts = np.where(np.linalg.norm(x[:, None] - x[None, :], axis=-1) < 8, 0.8, 0.2)
    sample["metrics"]["contact_probs"] = contacts.tolist()
    cases = [
        replace(
            case,
            id=f"case-{i}",
            stratum=("small", "medium", "large")[i % 3],
            atom_to_token=tuple(range(7)),
            metric_shapes={"confidence": (), "contact_probs": (7, 7)},
            metric_token_axes={"contact_probs": (0, 1)},
        )
        for i in range(getattr(request, "param", 6))
    ]
    policy = SinglePolicy(
        (0.5, 1),
        (0.5, 2),
        {"confidence": (0.05, 0.2), "contact_probs": (0.05, 0.1)},
        reference_mode="consensus",
    )
    definitions, truths, natives, jobs = [], {}, {}, []
    numeric = (x, {"confidence": np.array(0.8), "contact_probs": contacts})
    calibrated = {}
    for c in cases:
        definition = asdict(c)
        definitions.append(definition)
        truths[c.id] = {
            "id": c.id,
            "source_sha256": "a" * 64,
            "indices": list(range(7)),
            "coordinates": x.tolist(),
        }
        document = reference_document(c, digest(definition), truths[c.id])
        natives[c.id] = ExperimentalReference.from_dict(document, c, digest(definition))
        jobs.append(
            {
                "id": c.id,
                "stratum": c.stratum,
                "seed": 1,
                "definition_digest": digest(definition),
                "experimental": natives[c.id].sha256,
            }
        )
        calibrated[c.id] = calibrate([numeric] * 3, c, policy, weighted_contacts=True)
    chosen = qualified_cases(jobs, dict.fromkeys((c.id for c in cases), True))

    def save(value):
        temporary = tmp_path / "results" / "pending.json"
        atomic_json(temporary, value)
        sha = module.checksum(temporary)
        temporary.replace(tmp_path / "results" / (sha + ".json"))
        return sha

    qualification = save({"cases": calibrated, "selected": chosen})
    assessment = save(
        {
            c.id: assess(
                numeric, [numeric] * 3, calibrated[c.id], c, policy, natives[c.id], interface=True
            )
            for c in cases
            if c.id in chosen
        }
    )
    runs, executions = [], []
    for role, repeat in [("reference", i) for i in range(3)] + [
        ("incumbent", 0),
        ("challenger", 0),
    ]:
        ids = [c.id for c in cases] if role == "reference" else chosen
        execution = f"{role}-{repeat}"
        executions.append({"id": execution, "cleaned_at": "verified", "provenance": {"cases": ids}})
        payload = {"schema": 2, "nonce": "test", "predictions": {key: [sample] for key in ids}}
        runs.append(
            {
                "role": role,
                "repeat": repeat,
                "execution": execution,
                "status": "succeeded",
                "output": save(payload),
                "prediction_seconds": 10,
                "assessment": {"report": qualification if role == "reference" else assessment},
            }
        )
    history = [
        {
            "state": "finished",
            "attempts": [
                {
                    "draw": {"selection": {"jobs": jobs, "nonce": "test"}},
                    "runs": runs,
                    "executions": executions,
                }
            ],
        }
    ]
    atomic_json(tmp_path / "history.json", history)
    return module, tmp_path, definitions, truths, policy, history, save


def test_real_flow_analysis_counts_only_executed_stock_cases(rehearsal):
    module, folder, definitions, truths, policy, _, _ = rehearsal
    rows, defaults, selected, _ = module.replay_history(folder, definitions, truths, policy)
    assert len(rows) == 6 and len(defaults) == 3 and len(selected) == 3
    assert sum(bool(row["replays"]) for row in rows) == 3
    assert all(r["passed"] for row in rows for r in row["replays"])
    timing = [{"stable": True, "faster": False}]
    summary, _ = module.summarize(rows, timing, timing)
    assert summary["all_stock_passes"]["total"] == 6
    assert summary["both_replays_pass"]["total"] == 3


@pytest.mark.parametrize(
    "fault", ["second_attempt", "unclean", "wrong_definition", "wrong_assessment", "wrong_workload"]
)
def test_analysis_rejects_unreliable_or_changed_evidence(rehearsal, fault):
    module, folder, definitions, truths, policy, history, save = rehearsal
    attempt = history[0]["attempts"][0]
    if fault == "second_attempt":
        history[0]["attempts"].append(copy.deepcopy(attempt))
    elif fault == "unclean":
        attempt["executions"][0]["cleaned_at"] = None
    elif fault == "wrong_definition":
        definitions[0]["model_input"] = {"changed": True}
    elif fault == "wrong_workload":
        attempt["executions"][-1]["provenance"]["cases"] = [definitions[-1]["id"]]
    else:
        run = attempt["runs"][-1]
        value = module.artifact(folder, run["assessment"]["report"])
        next(iter(value.values()))["passed"] = False
        run["assessment"]["report"] = save(value)
    atomic_json(folder / "history.json", history)
    with pytest.raises(ValueError):
        module.replay_history(folder, definitions, truths, policy)


@pytest.mark.parametrize(
    "path",
    [
        "validation/report.json",
        "validation-next/report.json",
        "validation-experimental/report.json.gz",
        "confirmation-interface/report.json",
    ],
)
def test_shared_summary_preserves_all_original_acceptance_decisions(monkeypatch, path):
    root = Path(__file__).parents[1]
    monkeypatch.syspath_prepend(str(root / "scripts"))
    module = importlib.import_module("validate_single")
    file = root / "benchmarks/launch-20261208" / path
    if not file.exists():
        file = file.parent / "results" / file.name
    raw = file.read_bytes()
    report = json.loads(gzip.decompress(raw) if file.suffix == ".gz" else raw)
    summary, checks = module.summarize(
        report["cases"],
        report["timing"],
        report.get("current_reference_timing_health", report["timing"]),
        single_replay=report["collection"] == "single-answer-confirmation-v1",
    )
    assert checks == report["checks"]
    assert digest({key: summary[key] for key in report["summary"]}) == digest(report["summary"])


@pytest.mark.parametrize("rehearsal", [24], indirect=True)
def test_complete_analysis_binds_frozen_inputs_and_preserves_first_result(rehearsal):
    module, folder, definitions, truths, policy, history, _ = rehearsal
    root = folder / "frozen"
    root.mkdir()
    timing = {"repeats": 1, "relative_margin": 0.1, "absolute_margin": 1, "maximum_cv": 0.1}
    gate = {"evaluator": "single-structure-v3", "policy": asdict(policy), "timing": timing}
    environment = {"image": "pinned-test-image"}
    for name, value in (
        ("cases", definitions),
        ("gate", gate),
        ("environment", environment),
        ("native", list(truths.values())),
        ("source-manifest", {"files": []}),
    ):
        atomic_json(root / (name + ".json"), value)
    plan = {
        "collection": "single-answer-e2e-confirmation-v1",
        "sources": module.sources(),
        "numerical_environment": module.numerical_environment(),
        "criteria": module.CRITERIA,
        "gate_sha256": digest(gate),
        "pool_sha256": "b" * 64,
        "packages": {"reference": "a" * 64, "replay": "c" * 64},
        "image": environment["image"],
        "limits": {"cpus": 6},
        **{
            name.replace("-", "_") + "_sha256": module.checksum(root / (name + ".json"))
            for name in ("cases", "native", "source-manifest")
        },
    }
    atomic_json(root / "prior-timing-plan.json", plan)
    atomic_json(root / "prior-timing-gate.json", gate)
    atomic_json(
        root / "prior-timing-report.json",
        {
            "accepted": True,
            "plan_sha256": digest(plan),
            "gate_sha256": digest(gate),
            "runtime": environment,
            "timing": [{"stable": True, "faster": False}] * 12,
        },
    )
    plan["timing_report_sha256"] = module.checksum(root / "prior-timing-report.json")
    atomic_json(root / "plan.json", plan)
    specification = {
        "evaluator": {"name": gate["evaluator"], "policy": asdict(policy)},
        "timing": timing,
        "executor_profile": environment,
    }
    contract = {
        "digest": digest(specification),
        "specification": specification,
        "reference": "a" * 64,
    }
    history[0]["attempts"][0].update(contract=contract["digest"], decision={"outcome": "promoted"})
    atomic_json(folder / "history.json", history)
    for name, value in (
        ("contract", contract),
        ("input-source", {"sha256": plan["cases_sha256"]}),
        (
            "completion-check",
            {"fresh_authenticated_claim_returned_no_job": True, "cleanup_pending": 0},
        ),
        (
            "result",
            {
                "actual_inference": True,
                "test_contract_approval": True,
                "scientific_gate_validated": False,
                "credit_debits": 1,
                "accepted_uploads": 1,
                "review": {"pending_uploads_could_not_run": True},
                "submission_controls": {"fast": "unchanged stock model"},
            },
        ),
    ):
        atomic_json(folder / (name + ".json"), value)
    out = folder / "report.json"
    result = module.analyze(root, folder, root / "native.json", out)
    assert result["summary"]["coverage"]["count"] == 24
    assert result["summary"]["all_stock_passes"]["total"] == 24
    assert result["summary"]["both_replays_pass"]["total"] == 12
    assert out.exists()
    with pytest.raises(ValueError, match="overwrite"):
        module.analyze(root, folder, root / "native.json", out)
    gate["policy"]["reference_mode"] = "adaptive"
    atomic_json(root / "gate.json", gate)
    with pytest.raises(ValueError, match="frozen"):
        module.analyze(root, folder, root / "native.json", out)
