import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def study(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    confirm = importlib.import_module("confirm_single")
    validation = importlib.import_module("validate_single")
    parent, timing = tmp_path / "parent", tmp_path / "timing"
    parent.mkdir()
    timing.mkdir()
    rows, runs = [], []
    for batch in range(12):
        cases = [f"case-{batch}-{i}" for i in range(6)]
        rows.extend(
            {"id": key, "stratum": ("small", "medium", "large")[i // 2]}
            for i, key in enumerate(cases)
        )
        runs.extend(
            {"id": f"{batch}-{repeat}", "batch": batch, "repeat": repeat, "cases": cases}
            for repeat in range(7)
        )
    gate = {"timing": {"maximum_cv": 0.1}}
    selection = {"cases": [{"system_id": row["id"]} for row in rows]}
    for name, value in (
        ("cases", rows),
        ("selection", selection),
        ("gate", gate),
        ("environment", {"gpu": "test"}),
    ):
        validation.atomic_json(parent / f"{name}.json", value)
    for name in ("reference", "replay"):
        (parent / f"{name}.tar.gz").write_bytes(name.encode())
    plan = {
        "collection": "single-answer-untouched-v1",
        "runs": runs,
        "sources": validation.sources(),
        "criteria": validation.CRITERIA,
        "cases_sha256": confirm.checksum(parent / "cases.json"),
        "selection_sha256": confirm.checksum(parent / "selection.json"),
        "gate_sha256": validation.digest(gate),
        "pool_sha256": "a" * 64,
        "packages": {
            name: confirm.checksum(parent / f"{name}.tar.gz") for name in ("reference", "replay")
        },
        "image": "pinned",
        "limits": {"cpus": 6},
    }
    validation.atomic_json(parent / "plan.json", plan)
    validation.atomic_json(
        parent / "administrative-stop.json",
        {
            "plan_sha256": validation.digest(plan),
            "status": "administratively_stopped_at_completed_execution_boundary",
            "gpu_idle": True,
            "worker_containers_removed": True,
        },
    )
    for task in runs[:11]:
        folder = parent / "calls" / task["id"]
        folder.mkdir(parents=True)
        (folder / "output.json.gz").write_bytes(b"opaque saved output")
        validation.atomic_json(folder / "started.json", task)
        validation.atomic_json(
            folder / "receipt.json",
            task | {"output_sha256": confirm.checksum(folder / "output.json.gz")},
        )
    validation.atomic_json(timing / "plan.json", plan)
    validation.atomic_json(timing / "gate.json", gate)
    validation.atomic_json(
        timing / "report.json",
        {
            "accepted": True,
            "plan_sha256": validation.digest(plan),
            "gate_sha256": validation.digest(gate),
            "runtime": {"gpu": "test"},
            "timing": [{"stable": True, "faster": False}] * 12,
        },
    )
    return confirm, parent, timing, tmp_path / "confirmation"


def test_confirmation_keeps_fixed_prefix_and_reuses_exact_saved_calls(study):
    confirm, parent, timing, root = study
    confirm.prepare(parent, root, timing)
    plan = confirm.read(root / "plan.json")
    assert len(plan["runs"]) == 24
    assert len(plan["reused"]) == 10
    assert {row["batch"] for row in plan["runs"]} == {0, 1, 2, 3}
    assert {row["repeat"] for row in plan["runs"]} == set(range(6))
    assert len(confirm.read(root / "cases.json")) == 24
    assert (parent / "calls/0-6/receipt.json").exists()
    assert not (root / "calls/0-6").exists()
    assert not (parent / "complete.json").exists()
    for row in plan["reused"]:
        assert (
            confirm.checksum(root / "calls" / row["id"] / "output.json.gz") == row["output_sha256"]
        )


def test_confirmation_rejects_changed_saved_output(study):
    confirm, parent, timing, root = study
    (parent / "calls/0-0/output.json.gz").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Reused output"):
        confirm.prepare(parent, root, timing)
    assert not (root / "plan.json").exists()


@pytest.mark.parametrize("change", ["runtime", "limits", "package", "source", "report"])
def test_confirmation_cannot_reuse_unmatched_timing(study, change):
    confirm, parent, timing, root = study
    confirm.prepare(parent, root, timing)
    plan, gate = confirm.read(root / "plan.json"), confirm.read(root / "gate.json")
    if change == "runtime":
        (root / "environment.json").write_text('{"gpu":"different"}')
    elif change == "limits":
        plan["limits"] = {"cpus": 3}
    elif change == "package":
        plan["packages"]["reference"] = "b" * 64
    elif change == "source":
        plan["sources"]["src/opendde_competition/runner.py"] = "b" * 64
    else:
        (root / "prior-timing-report.json").write_text(json.dumps({"accepted": True}))
    with pytest.raises(ValueError, match="Reused timing"):
        confirm.timing_evidence(root, plan, gate)
