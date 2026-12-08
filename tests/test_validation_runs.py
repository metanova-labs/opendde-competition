import importlib
import json
import shutil
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from opendde_competition.codec import atomic_json, digest, dumps
from opendde_competition.runner import Run


def test_fresh_validation_collection_replays_pairs_and_checks_corruption(
    tmp_path, case, output, archive_factory, monkeypatch
):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    module = importlib.import_module("validation_runs")
    validation = importlib.import_module("validate_equivalence")
    cases = [replace(case, id=f"case-{i}") for i in range(3)]
    archive, checksum = archive_factory()
    shutil.copyfile(archive, tmp_path / "reference.tar.gz")
    raw = dumps([asdict(c) for c in cases])
    prepared = tmp_path / "prepared"
    prepared.mkdir()
    (prepared / "cases.json").write_bytes(raw)
    plan = {
        "cases_sha256": module.hashlib.sha256(raw).hexdigest(),
        "gate_sha256": "a" * 64,
        "analysis_sources": validation.sources(),
        "numerical_environment": validation.numerical_environment(),
        "collection": "fresh-stock-containers-v1",
        "image": validation.IMAGE,
        "limits": asdict(module.LIMITS),
        "reference_archive_sha256": checksum,
        "batch_size": 2,
        "samples_per_job": 3,
        "sessions": [
            {
                "id": name,
                "seeds": [1, 2],
                "case_seeds": {c.id: [i + 1, i + 10] for i, c in enumerate(cases)},
            }
            for name in ("stock-reference", "stock-candidate")
        ],
    }
    atomic_json(prepared / "protocol.json", plan)
    atomic_json(prepared / "gate.json", {"test": True})
    seen = []

    class MockRunner:
        profile = {"mock": True}
        last_cleanup = {"absence_verified": True, "gpu_idle_verified": True}

        def __init__(self, *args):
            pass

        def recover(self):
            pass

        def run(self, artifact, payload, **kwargs):
            assert artifact.directory.exists()
            assert artifact.directory not in [p for p, _ in seen]
            seen.append((artifact.directory, payload))
            predictions = {job["id"]: output["predictions"]["case-a"] for job in payload["jobs"]}
            return Run(
                {"schema": 2, "nonce": payload["nonce"], "predictions": predictions}, 1, 2, ""
            )

    monkeypatch.setattr(module, "DockerRunner", MockRunner)
    monkeypatch.setattr(
        module.subprocess,
        "check_output",
        lambda command, **_: "sha256:" + "b" * 64 if command[0] == "docker" else "GPU-a1",
    )
    args = SimpleNamespace(
        root=tmp_path,
        assets=tmp_path / "assets",
        deadline=(datetime.now(UTC) + timedelta(minutes=5)).isoformat(),
    )
    changed = plan | {"numerical_environment": plan["numerical_environment"] | {"scipy": "0.0.0"}}
    atomic_json(prepared / "protocol.json", changed)
    with pytest.raises(ValueError, match="numerical environment changed"):
        module.collect(args)
    assert not seen and not (tmp_path / "calls").exists()
    atomic_json(prepared / "protocol.json", plan)
    module.collect(args)
    assert len(seen) == 8
    assert all(not directory.exists() for directory, _ in seen)
    indexed = module.inventory(tmp_path, plan, cases)
    timing = {"repeats": 2, "relative_margin": 0.05, "absolute_margin": 0.01, "maximum_cv": 0.1}
    measured = module.timing_controls(indexed, cases, timing)
    assert len(measured["controls"]) == 2
    assert measured["unchanged_qualifications"] == 0
    assert measured["stable_fraction"] == 1
    calls, inputs = module.case_calls(indexed, plan, cases[0])
    assert len(calls["stock-reference"]) == len(calls["stock-candidate"]) == 2
    assert [r["seed"] for r in inputs] == [1, 10, 1, 10]
    pairs = {}
    for _, session, repeat, challenge in module.jobs(plan, cases):
        for c, seed in zip(challenge.cases, challenge.seeds, strict=True):
            pairs.setdefault((c.id, repeat), {})[session] = seed
    assert all(len(set(values.values())) == 1 for values in pairs.values())
    module.collect(args)
    assert len(seen) == 8
    assert json.loads((tmp_path / "complete.json").read_text())["protocol_sha256"] == digest(plan)
    archive = importlib.import_module("archive_study")
    (tmp_path / "credentials.json").write_text('{"secret":"excluded"}')
    (tmp_path / "code.py").write_text("private source")
    preserved = archive.inventory(tmp_path, "fresh-containers")
    assert len(preserved) == 5 + 3 * len(seen)
    assert not {"credentials.json", "code.py", "reference.tar.gz"} & {p.name for p in preserved}
    row, path, _ = indexed["stock-reference", cases[0].id, 0]
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="prediction changed"):
        archive.inventory(tmp_path, "fresh-containers")
    with pytest.raises(ValueError, match="differs from its receipt"):
        module.case_calls(indexed, plan, cases[0])
    receipt = path.with_suffix("")
    row["cleanup"]["gpu_idle_verified"] = False
    atomic_json(receipt, row)
    with pytest.raises(ValueError, match="lacks cleanup"):
        module.inventory(tmp_path, plan, cases)
