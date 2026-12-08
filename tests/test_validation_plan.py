import copy
import importlib
import json
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace

import pytest


def test_validation_reports_case_and_batch_uncertainty_separately(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    validation = importlib.import_module("validate_equivalence")
    outcomes = [
        {"case": "a", "controls": {"stock": "pass", "damage": "fail"}},
        {"case": "b", "controls": {"stock": "inconclusive", "damage": "inconclusive"}},
        {"case": "c", "controls": {"stock": "pass", "damage": "pass"}},
    ]
    timing = {
        "controls": [
            {"cases": ["a", "b"], "stable": True, "faster": False},
            {"cases": ["c"], "stable": False, "faster": False},
        ]
    }
    report = validation.outcome_rates(outcomes, timing)
    assert report["per_control"]["stock"]["pass"]["fraction"] == 2 / 3
    assert report["stock_batch_pass"]["fraction"] == 1 / 2
    damage = report["per_control"]["damage"]
    assert damage["blocked"]["count"] == 2
    assert damage["fail"]["count"] == damage["inconclusive"]["count"] == 1
    assert report["stable_timing"]["fraction"] == 1 / 2
    assert report["unchanged_speed_qualification"]["total"] == 2
    low, high = damage["blocked"]["binomial_95_interval"]
    assert 0 < low < 2 / 3 < high < 1
    assert report["unchanged_speed_qualification"]["binomial_95_interval"][1] > 0


def test_release_refuses_acceptance_from_another_runtime_model_or_policy(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    validation = importlib.import_module("validate_equivalence")
    gate, runtime = {"policy": "frozen"}, {"gpu": "gpu-a", "limits": {"cpus": 6}}
    report = {
        "accepted": True,
        "collection": "fresh-stock-containers-v1",
        "gate_sha256": validation.digest(gate),
        "analysis_sources": validation.sources(),
        "numerical_environment": validation.numerical_environment(),
        "reference_archive_sha256": "a" * 64,
        "pool_sha256": "b" * 64,
        "execution": {"runtime": runtime},
    }
    validation.verify_release(report, gate, runtime, "a" * 64, "b" * 64)
    changes = {
        "accepted": False,
        "collection": "research-process",
        "gate_sha256": "c" * 64,
        "analysis_sources": {},
        "numerical_environment": validation.numerical_environment() | {"numpy": "0.0.0"},
        "reference_archive_sha256": "d" * 64,
        "pool_sha256": "e" * 64,
        "execution": {"runtime": {"gpu": "gpu-b", "limits": {"cpus": 6}}},
    }
    for field, value in changes.items():
        changed = copy.deepcopy(report)
        changed[field] = value
        with pytest.raises(ValueError, match="does not bind"):
            validation.verify_release(changed, gate, runtime, "a" * 64, "b" * 64)


@pytest.mark.parametrize("feature_version", (2, 3, 4))
def test_validation_freezes_policy_pairs_and_refuses_incomplete_or_changed_evidence(
    tmp_path, case, monkeypatch, feature_version
):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    validation = importlib.import_module("validate_equivalence")
    rows = [
        asdict(replace(case, id=f"case-{i}", stratum=("small", "medium", "large")[i // 24]))
        for i in range(72)
    ]
    selection = [
        {"system_id": r["id"], "stratum": r["stratum"], "partition": "validation"} for r in rows
    ]
    endpoints = [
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
        "model:confidence",
    ]
    if feature_version >= 3:
        endpoints.extend(("ligand_local", "ligand_chirality"))
    gate = {
        "policy": {
            "margins": dict.fromkeys(endpoints, 0.5),
            "scale_bounds": dict.fromkeys(endpoints, [1, 1]),
            "paired": True,
            "feature_version": feature_version,
            "minimum_spread_ratio": 0.1,
            "minimum_sample_separation_ratio": 0.001 if feature_version >= 4 else 0,
        },
        "timing": {
            "repeats": 8,
            "relative_margin": 0.05,
            "absolute_margin": 0.01,
            "maximum_cv": 0.1,
        },
        "coordinates": "stock-serialized-before-cif-rounding",
    }
    args = SimpleNamespace(
        root=tmp_path / "study",
        gate=tmp_path / "gate.json",
        selection=tmp_path / "selection.json",
        pool=tmp_path / "pool.json",
        output=tmp_path / "assessed",
    )
    for path, value in ((args.gate, gate), (args.selection, selection), (args.pool, rows)):
        path.write_text(json.dumps(value))
    validation.prepare(args)
    plan = json.loads((args.root / "prepared/protocol.json").read_text())
    seeds = {r["id"]: r["seeds"] for r in plan["sessions"]}
    assert seeds["stock-reference"] == seeds["stock-candidate"]
    assert not set(seeds["stock-calibration"]) & set(seeds["stock-reference"])
    assert len(set(seeds["stock-diagnostic"])) == 1
    reference = plan["sessions"][1]["case_seeds"]
    assert reference == plan["sessions"][2]["case_seeds"]
    assert len({tuple(value) for value in reference.values()}) == 72
    assert plan["collection"] == "fresh-stock-containers-v1"
    assert plan["schedule"] == "calibration-then-paired-v1"
    assert plan["batch_sizes"] == [3, 4, 5] * 6
    assert "metric:confidence" in plan["controls"]
    assert ("ligand_noise_1" in plan["controls"]) == (feature_version >= 3)
    assert (
        set(validation.REUSE_CONTROLS) <= set(plan["controls"])
        if feature_version >= 4
        else not set(validation.REUSE_CONTROLS) & set(plan["controls"])
    )
    collection = importlib.import_module("validation_runs")
    assignments = {}
    collected = list(collection.jobs(plan, [case.from_dict(row) for row in rows]))
    for _, _, _, challenge in collected:
        assert len(challenge.cases) in (3, 4, 5)
        assert {c.stratum for c in challenge.cases} == {"small", "medium", "large"}
        identities = tuple(c.id for c in challenge.cases)
        for c in challenge.cases:
            assert assignments.setdefault(c.id, identities) == identities
    for offset in range(0, len(collected), 26):
        batch = collected[offset : offset + 26]
        assert len(batch[0][3].cases) == plan["batch_sizes"][offset // 26]
        assert len({tuple(c.id for c in row[3].cases) for row in batch}) == 1
        assert [r[1] for r in batch[:8]] == ["stock-calibration"] * 8
        assert [r[1] for r in batch[-2:]] == ["stock-diagnostic"] * 2
        for repeat in range(8):
            left, right = batch[8 + 2 * repeat : 10 + 2 * repeat]
            assert {left[1], right[1]} == {"stock-reference", "stock-candidate"}
            assert left[2] == right[2] == repeat
            assert left[3].seeds == right[3].seeds
    with pytest.raises(ValueError, match="batch sizes must cover"):
        list(collection.jobs(plan | {"batch_sizes": [3] * 18}, [case.from_dict(r) for r in rows]))
    with pytest.raises(ValueError, match="incomplete"):
        validation.assess(args)
    assert not args.output.exists()
    frozen = args.root / "prepared/gate.json"
    changed = json.loads(frozen.read_text())
    changed["policy"]["margins"]["joint"] = 0.8
    frozen.write_text(json.dumps(changed))
    with pytest.raises(ValueError, match="changed after"):
        validation.assess(args)
    args.root = tmp_path / "replacement"
    args.selection.write_text(json.dumps(selection[:-1] + [selection[0]]))
    with pytest.raises(ValueError, match="no replacements"):
        validation.prepare(args)
    assert not args.root.exists()
    args.selection.write_text(json.dumps(selection))
    del gate["policy"]["margins"]["protein_local"]
    del gate["policy"]["scale_bounds"]["protein_local"]
    args.gate.write_text(json.dumps(gate))
    with pytest.raises(ValueError, match="every structural and model endpoint"):
        validation.prepare(args)
    assert not args.root.exists()
    gate["policy"]["margins"]["protein_local"] = 0.5
    gate["policy"]["scale_bounds"]["protein_local"] = [1, 1]
    args.gate.write_text(json.dumps(gate))
    args.partition = "calibration"
    selected = [*selection[:8], *selection[24:32], *selection[48:56]]
    args.selection.write_text(json.dumps([r | {"partition": "calibration"} for r in selected]))
    validation.prepare(args)
    with pytest.raises(ValueError, match="Calibration data cannot approve"):
        validation.assess(args)
