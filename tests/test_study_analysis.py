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
                    {"case": case, "round": 0, "seed": 101, "quality": 100 if index == 1 else -index}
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
