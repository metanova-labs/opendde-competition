import importlib.util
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
