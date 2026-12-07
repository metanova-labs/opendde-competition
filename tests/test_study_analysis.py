import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

spec = importlib.util.spec_from_file_location(
    "analyze_study", Path(__file__).parents[1] / "scripts/analyze_study.py"
)
study = importlib.util.module_from_spec(spec)
spec.loader.exec_module(study)


def test_study_matching_preserves_rigid_and_chemical_symmetry(case, output):
    y = np.asarray(output["predictions"][case.id][0]["coordinates"])
    permutation = np.asarray(case.permutations[1])
    rotation = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]])
    x = y[permutation] @ rotation + 12
    _, recovered, metrics = study.structural_pair(x, y, case)
    assert np.array_equal(recovered, permutation)
    assert max(metrics.values()) < 1e-12
    matrix = np.arange(49).reshape(7, 7).astype(float)
    candidate = {
        "full/0/atom_to_token_idx": np.arange(7),
        "full/0/token_pair_pae": matrix[np.ix_(permutation, permutation)],
    }
    reference = {"full/0/atom_to_token_idx": np.arange(7), "full/0/token_pair_pae": matrix}
    errors = study.output_metrics(candidate, reference, 0, 0, recovered)
    assert errors["token_pair_pae"]["max_absolute"] == 0


def test_study_rejects_symmetry_that_splits_a_token():
    with pytest.raises(ValueError, match="splits"):
        study.token_permutation(np.array([0, 0, 1, 1]), np.array([0, 2, 1, 3]))


def test_study_ligand_shift_is_measured_in_angstroms(case, output):
    y = np.asarray(output["predictions"][case.id][0]["coordinates"])
    x = y.copy()
    x[list(case.ligand)] += [3, 4, 0]
    _, _, metrics = study.structural_pair(x, y, case)
    assert metrics["protein_rmsd"] < 1e-12
    assert metrics["ligand_rmsd"] == pytest.approx(5)
    assert metrics["pocket_aligned_ligand_rmsd"] == pytest.approx(5)


def test_float32_self_alignment_does_not_add_single_precision_error():
    x = np.random.default_rng(101).normal(size=(200, 3)).astype(np.float32) * 100
    rotated = study.aligned(x, x, list(range(len(x))))
    assert study.rmsd(rotated, x) < 1e-10


@pytest.mark.parametrize("complete", [True, False])
def test_interrupted_sessions_never_mix_attempts_or_select_by_quality(tmp_path, complete):
    prepared = tmp_path / "prepared"
    prepared.mkdir()
    (prepared / "cases.json").write_text(json.dumps([{"id": "a"}, {"id": "b"}]))
    (prepared / "protocol.json").write_text(
        json.dumps({"sessions": [{"id": "stock-0", "seeds": [101]}]})
    )
    for index, cases in [(1, ["a"]), (2, ["a", "b"]), (3, ["a", "b"])]:
        attempt = tmp_path / "runs" / "stock-0" / f"attempt-{index}"
        attempt.mkdir(parents=True)
        (attempt / "session.json").write_text(
            json.dumps({"status": "complete" if complete and index > 1 else "interrupted"})
        )
        for case in cases:
            (attempt / f"{case}.result.json").write_text(
                json.dumps(
                    {
                        "case": case,
                        "round": 0,
                        "seed": 101,
                        "quality": 100 if index == 1 else -index,
                    }
                )
            )
    if not complete:
        with pytest.raises(ValueError, match="do not mix"):
            study.selected_receipts(tmp_path)
        return
    paths, decisions = study.selected_receipts(tmp_path)
    assert len(paths) == 2 and all(p.parent.name == "attempt-2" for p in paths)
    assert decisions == [
        {
            "session": "stock-0",
            "selected_attempt": "attempt-2",
            "selected_jobs": 2,
            "excluded_partial_or_later_jobs": 3,
        }
    ]


def test_variance_decomposition_keeps_calls_and_samples_distinct(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    from summarize_variance import summarize

    calls = [np.asarray([[1.0, 4.0], [3.0, 6.0]]), np.asarray([[5.0, 8.0], [7.0, 10.0]])]
    result = summarize(calls)
    assert result["calls"] == result["samples_per_call"] == 2
    assert result["within_call_rms_sd"] == pytest.approx(1)
    assert result["between_call_mean_rms_sd"] == pytest.approx(2)
    assert result["pooled_rms_sd"] ** 2 == pytest.approx(np.concatenate(calls).var(axis=0).mean())


@pytest.mark.parametrize(
    "endpoint,values,magnitude",
    [
        ("plddt", [0.0, 95.0], 10),
        ("atom_plddt", [0.0, 0.95], 0.1),
        ("token_pair_pae", [0.0, 31.0], 5),
        ("ranking_score", [-100.0, 0.8], 0.1),
        ("has_clash", [0.0, 1.0], 1),
    ],
)
def test_individual_metric_damage_cannot_be_hidden_by_clipping_or_another_endpoint(
    case, monkeypatch, endpoint, values, magnitude
):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    from analyze_equivalence import altered

    coordinates = np.zeros((len(case.atoms), 3))
    original = np.asarray(values)
    call = [(coordinates, {endpoint: original, "unchanged": np.array(7.0)})]
    changed = altered(call, case, "metric:" + endpoint, np.random.default_rng(1))[0]
    assert np.array_equal(changed[0], coordinates)
    assert np.array_equal(changed[1]["unchanged"], call[0][1]["unchanged"])
    assert np.allclose(abs(changed[1][endpoint] - original), magnitude)
    assert np.array_equal(call[0][1][endpoint], original)


def test_calibration_receipts_cannot_inflate_calls_or_change_seeds(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    from analyze_equivalence import stock_receipts

    attempt = tmp_path / "runs/stock-0/attempt-1"
    attempt.mkdir(parents=True)
    protocol = {"sessions": [{"id": "stock-0", "seeds": [11]}]}
    receipt = {"case": "a", "round": 0, "seed": 11}
    path = attempt / "a.result.json"
    path.write_text(json.dumps(receipt))
    assert len(stock_receipts(tmp_path, protocol, {"a"})[0]["a"]) == 1
    duplicate = attempt / "duplicate.result.json"
    duplicate.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="duplicates a call"):
        stock_receipts(tmp_path, protocol, {"a"})
    duplicate.unlink()
    path.write_text(json.dumps(receipt | {"seed": 12}))
    with pytest.raises(ValueError, match="frozen call plan"):
        stock_receipts(tmp_path, protocol, {"a"})


def test_captured_boolean_metrics_are_numeric_for_comparison(case, output, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    from analyze_equivalence import samples

    from opendde_competition.equivalence import features
    from opendde_competition.fidelity import Thresholds

    captured = {
        "coordinates": np.asarray(
            [s["coordinates"] for s in output["predictions"][case.id]], dtype=np.float32
        )
    }
    for i in range(len(captured["coordinates"])):
        captured[f"summary/{i}/confidence"] = np.asarray(True)
    parsed = samples(captured, case)
    assert all(s[1]["confidence"].dtype == np.float64 for s in parsed)
    result = features(parsed, parsed[0], case, Thresholds())
    assert np.all(result["model:confidence"] == 1)


def test_serialized_coordinates_require_verified_derivation_and_preserve_raw(tmp_path):
    coordinates = np.ones((1, 3, 3), dtype=np.float32)
    values = {"coordinates": coordinates, "full/0/atom_coordinate": coordinates[0]}
    for name in ("token_has_frame", "token_asym_id", "atom_to_token_idx", "atom_is_polymer"):
        values["full/0/" + name] = np.arange(3)
    raw = tmp_path / "raw.npz"
    np.savez(raw, **values)
    digest = hashlib.sha256(raw.read_bytes()).hexdigest()
    receipt = {"artifact": raw.name, "artifact_sha256": digest}
    exported = tmp_path / (digest + ".npz")
    repaired = coordinates.copy()
    repaired[0, -1] += 2
    np.savez(exported, coordinates=repaired)
    metadata_path = exported.with_suffix(".json")
    metadata_path.write_text(
        json.dumps(
            {"raw_sha256": digest, "sha256": hashlib.sha256(exported.read_bytes()).hexdigest()}
        )
    )
    assert np.array_equal(study.load_prediction(receipt, raw)["coordinates"], coordinates)
    derived = study.load_prediction(receipt, raw, tmp_path)
    assert np.array_equal(derived["coordinates"], repaired)
    assert np.array_equal(derived["full/0/atom_coordinate"], coordinates[0])
    exported.write_bytes(b"changed")
    with pytest.raises(ValueError, match="derivation receipt"):
        study.load_prediction(receipt, raw, tmp_path)
