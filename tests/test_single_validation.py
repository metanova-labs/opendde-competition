import importlib
import json
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def validation(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    return importlib.import_module("validate_single")


def test_single_release_binds_science_code_runtime_and_inputs(validation):
    gate, runtime = {"policy": "frozen"}, {"gpu": "one-a100"}
    report = {
        "accepted": True,
        "collection": "single-answer-untouched-v1",
        "gate_sha256": validation.digest(gate),
        "analysis_sources": validation.sources(),
        "numerical_environment": validation.numerical_environment(),
        "reference_archive_sha256": "a" * 64,
        "pool_sha256": "b" * 64,
        "runtime": runtime,
    }
    validation.verify_release(report, gate, runtime, "a" * 64, "b" * 64)
    for key in report:
        with pytest.raises(ValueError, match="does not bind"):
            validation.verify_release(report | {key: None}, gate, runtime, "a" * 64, "b" * 64)


def test_single_validation_freezes_all_reserved_targets_and_matched_timing(
    validation, tmp_path, case
):
    rows = [
        asdict(replace(case, id=f"case-{i}", stratum=("small", "medium", "large")[i // 24]))
        for i in range(72)
    ]
    selection = [{"system_id": r["id"], "partition": "validation"} for r in rows]
    gate = {
        "evaluator": "single-structure-v1",
        "policy": {
            "protein_rmsd": [1, 3],
            "ligand_rmsd": [2, 2],
            "metric_mae": {"confidence": [0.05, 0.1]},
        },
        "timing": {
            "repeats": 1,
            "relative_margin": 0.1,
            "absolute_margin": 1,
            "maximum_cv": 0.1,
        },
    }
    args = SimpleNamespace(
        root=tmp_path / "validation",
        gate=tmp_path / "gate.json",
        cases=tmp_path / "cases.json",
        selection=tmp_path / "selection.json",
        reference=tmp_path / "reference.tar.gz",
        replay=tmp_path / "replay.tar.gz",
        image="sha256:" + "c" * 64,
    )
    for path, value in ((args.gate, gate), (args.cases, rows), (args.selection, selection)):
        path.write_text(json.dumps(value))
    args.reference.write_bytes(b"reference-package")
    args.replay.write_bytes(b"independent-stock-package")
    validation.prepare(args)
    plan = json.loads((args.root / "plan.json").read_text())
    assert len(plan["runs"]) == 84
    for batch in range(12):
        calls = [r for r in plan["runs"] if r["batch"] == batch]
        assert len(calls) == 7
        assert len({tuple(sorted(r["cases"])) for r in calls}) == 1
        assert all(len(r["cases"]) == 6 and r["samples"] == 1 for r in calls)
        assert len({r["seed"] for r in calls}) == 7
        assert [r["package"] for r in calls] == ["reference"] * 5 + ["replay"] * 2
        assert calls[-1]["cases"] == calls[-2]["cases"]
    assert plan["criteria"] == validation.CRITERIA
    assert plan["sources"] == validation.sources()
    assert plan["packages"]["reference"] != plan["packages"]["replay"]
    args.root = tmp_path / "replacement"
    args.selection.write_text(json.dumps(selection[:-1] + [selection[0]]))
    with pytest.raises(ValueError, match="without substitutions"):
        validation.prepare(args)
    assert not args.root.exists()
