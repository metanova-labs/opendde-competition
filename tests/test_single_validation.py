import gzip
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


@pytest.mark.parametrize("experimental", [False, True, "single-structure-v3"])
@pytest.mark.parametrize(
    "collection",
    [
        "single-answer-untouched-v1",
        "single-answer-confirmation-v1",
        "single-answer-e2e-confirmation-v1",
    ],
)
def test_single_release_binds_science_code_runtime_and_inputs(validation, experimental, collection):
    gate = {
        "evaluator": experimental
        if isinstance(experimental, str)
        else "single-structure-v2"
        if experimental
        else "single-structure-v1"
    }
    runtime = {"gpu": "one-a100"}
    native = "c" * 64 if experimental else None
    report = {
        "accepted": True,
        "collection": collection,
        "gate_sha256": validation.digest(gate),
        "analysis_sources": validation.sources(),
        "numerical_environment": validation.numerical_environment(),
        "reference_archive_sha256": "a" * 64,
        "pool_sha256": "b" * 64,
        "runtime": runtime,
        **({"native_sha256": native} if experimental else {}),
    }
    validation.verify_release(report, gate, runtime, "a" * 64, "b" * 64, native)
    for key in report:
        with pytest.raises(ValueError, match="does not bind"):
            validation.verify_release(
                report | {key: None}, gate, runtime, "a" * 64, "b" * 64, native
            )
    if experimental:
        for changed in (None, "d" * 64):
            with pytest.raises(ValueError, match="does not bind"):
                validation.verify_release(report, gate, runtime, "a" * 64, "b" * 64, changed)


@pytest.mark.parametrize("release_pool", [False, True])
@pytest.mark.parametrize("experimental", [False, True, "single-structure-v3"])
def test_single_validation_freezes_all_reserved_targets_and_matched_timing(
    validation, tmp_path, case, output, release_pool, experimental
):
    rows = [
        asdict(replace(case, id=f"case-{i}", stratum=("small", "medium", "large")[i // 24]))
        for i in range(72)
    ]
    selection = [{"system_id": r["id"], "partition": "validation"} for r in rows]
    if release_pool:
        selection = {
            "pool_sha256": "d" * 64,
            "cases": [
                entry | {"definition_sha256": validation.digest(row)}
                for entry, row in zip(selection, rows, strict=True)
            ],
        }
    gate = {
        "evaluator": experimental
        if isinstance(experimental, str)
        else "single-structure-v2"
        if experimental
        else "single-structure-v1",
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
    if experimental:
        with pytest.raises(ValueError, match="freeze its native"):
            validation.prepare(args)
        args.native = tmp_path / "native.json"
        args.native.write_text(
            json.dumps(
                [
                    {
                        "id": row["id"],
                        "source_sha256": "a" * 64,
                        "indices": list(range(len(case.atoms))),
                        "coordinates": output["predictions"][case.id][0]["coordinates"],
                    }
                    for row in rows
                ]
            )
        )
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
    if experimental:
        assert plan["native_sha256"] == validation.checksum(args.native)
    assert plan["packages"]["reference"] != plan["packages"]["replay"]
    args.root = tmp_path / "replacement"
    if release_pool:
        assert plan["pool_sha256"] == "d" * 64
        selection["cases"][0]["definition_sha256"] = "e" * 64
        args.selection.write_text(json.dumps(selection))
        with pytest.raises(ValueError, match="frozen release-pool selection"):
            validation.prepare(args)
        assert not args.root.exists()
        selection = selection["cases"]
    args.selection.write_text(json.dumps(selection[:-1] + [selection[0]]))
    with pytest.raises(ValueError, match="without substitutions"):
        validation.prepare(args)
    assert not args.root.exists()


def test_release_selection_excludes_observed_clusters(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    selector = importlib.import_module("select_single_validation")
    metadata = {
        f"{s}-{i}": {
            "stratum": s,
            "protein_cluster": f"protein-{s}-{i}",
            "ligand_cluster": f"ligand-{s}-{i}",
        }
        for s in ("small", "medium", "large")
        for i in range(30)
    }
    metadata["medium-0"]["protein_cluster"] = metadata["small-0"]["protein_cluster"]
    metadata["large-0"]["ligand_cluster"] = metadata["small-0"]["ligand_cluster"]
    selected = selector.select(metadata, set(metadata), ["small-0"])
    assert len(selected) == 72
    assert not {"small-0", "medium-0", "large-0"} & set(selected)
    assert selector.select(metadata, list(reversed(sorted(metadata))), ["small-0"]) == selected
    with pytest.raises(ValueError, match="lacks metadata"):
        selector.select(metadata, set(metadata), ["unknown"])


def test_streamed_pool_and_native_records_preserve_definitions(validation, tmp_path):
    from opendde_competition.pool import iter_definitions

    rows = [{"id": str(i), "coordinates": [[i, 0, 0]]} for i in range(4)]
    native = importlib.import_module("analyze_single_calibration")
    for suffix in ("jsonl", "jsonl.gz", "json", "json.gz"):
        path = tmp_path / ("cases." + suffix)
        raw = (
            "\n".join(json.dumps(r) for r in rows) + "\n" if "jsonl" in suffix else json.dumps(rows)
        ).encode()
        path.write_bytes(gzip.compress(raw) if suffix.endswith(".gz") else raw)
        assert list(iter_definitions(path)) == rows
        assert native.native_subset(path, {"1", "3"}) == {"1": rows[1], "3": rows[3]}
        with pytest.raises(ValueError, match="lacks selected cases"):
            native.native_subset(path, {"missing"})
