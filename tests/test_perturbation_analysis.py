import importlib
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def analysis(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    return importlib.import_module("analyze_perturbations")


@pytest.fixture
def plan(analysis):
    return analysis.read_json(
        Path(__file__).parents[1] / "benchmarks/study-20261204/perturbation-analysis.json"
    )


@pytest.fixture
def prediction(output, case):
    coordinates = np.array([row["coordinates"] for row in output["predictions"][case.id]])
    result = {"coordinates": coordinates}
    for i, values in enumerate(coordinates):
        result.update(
            {
                f"summary/{i}/plddt": np.array(50 + i),
                f"summary/{i}/has_clash": np.array(i % 2),
                f"full/{i}/atom_coordinate": values,
                f"full/{i}/atom_plddt": np.full(7, 0.5 + i * 0.1),
                f"full/{i}/token_pair_pae": np.full((7, 7), float(i)),
                f"full/{i}/token_has_frame": np.ones(7, dtype=bool),
                f"full/{i}/token_asym_id": np.array([0, 0, 0, 0, 1, 1, 1]),
                f"full/{i}/atom_to_token_idx": np.arange(7),
                f"full/{i}/atom_is_polymer": np.array([1, 1, 1, 1, 0, 0, 0]),
            }
        )
    return result


@pytest.mark.parametrize("operation", ["null", "rigid_transform", "reverse_samples"])
def test_invariance_controls_preserve_all_matched_endpoints(
    analysis, prediction, case, plan, operation
):
    candidate = analysis.perturb(prediction, case, operation, 0, "", plan, 101)
    result = analysis.compare(candidate, prediction, case)
    assert result["diversity_error"] < 1e-12
    for match in result["matches"]:
        assert match["complex_rmsd"] < 1e-12
        assert match["ligand_rmsd"] < 1e-12
        for metrics in match["model_outputs"].values():
            assert max(metrics.values()) == 0


def test_translation_and_bond_corruption_have_declared_magnitudes(analysis, prediction, case, plan):
    before = prediction["coordinates"].copy()
    moved = analysis.perturb(prediction, case, "translate_ligand", 5, "", plan, 101)
    assert np.array_equal(moved["coordinates"][:, case.receptor], before[:, case.receptor])
    assert np.allclose(moved["coordinates"][:, case.ligand] - before[:, case.ligand], [5, 0, 0])
    stretched = analysis.perturb(prediction, case, "stretch_ligand_bond", 0, "", plan, 101)
    a, b, *_ = case.bonds[0]
    assert np.allclose(
        stretched["coordinates"][:, b] - before[:, a], 2 * (before[:, b] - before[:, a])
    )
    assert np.array_equal(prediction["coordinates"], before)
    for i in range(3):
        assert np.array_equal(moved[f"full/{i}/atom_coordinate"], moved["coordinates"][i])


def test_noise_is_replayable_and_does_not_change_confidence(analysis, prediction, case, plan):
    first = analysis.perturb(prediction, case, "coordinate_noise", 0.5, "", plan, 101)
    replay = analysis.perturb(prediction, case, "coordinate_noise", 0.5, "", plan, 101)
    other = analysis.perturb(prediction, case, "coordinate_noise", 0.5, "", plan, 203)
    assert np.array_equal(first["coordinates"], replay["coordinates"])
    assert not np.array_equal(first["coordinates"], other["coordinates"])
    for key in prediction:
        if key != "coordinates" and not key.endswith("atom_coordinate"):
            assert np.array_equal(first[key], prediction[key])


def test_confidence_corruption_is_scaled_clipped_and_independent(analysis, prediction, case, plan):
    shifted = analysis.perturb(prediction, case, "confidence_shift", 0.05, "plddt", plan, 101)
    clipped = analysis.perturb(prediction, case, "confidence_shift", 0.9, "atom_plddt", plan, 101)
    flipped = analysis.perturb(prediction, case, "flip_clash", 0, "has_clash", plan, 101)
    for key in prediction:
        if key.endswith("/plddt"):
            assert shifted[key] == prediction[key] + 5
        else:
            assert np.array_equal(shifted[key], prediction[key])
    for i in range(3):
        assert np.all(clipped[f"full/{i}/atom_plddt"] == 1)
        assert flipped[f"summary/{i}/has_clash"] == 1 - prediction[f"summary/{i}/has_clash"]


def test_ensemble_collapse_copies_complete_samples_and_loses_diversity(
    analysis, prediction, case, plan
):
    collapsed = analysis.perturb(prediction, case, "collapse_ensemble", 0, "", plan, 101)
    for i in range(3):
        assert np.array_equal(collapsed["coordinates"][i], prediction["coordinates"][0])
        assert np.array_equal(
            collapsed[f"full/{i}/token_pair_pae"], prediction["full/0/token_pair_pae"]
        )
        assert collapsed[f"summary/{i}/plddt"] == prediction["summary/0/plddt"]
    assert analysis.compare(collapsed, prediction, case)["diversity_error"] > 0.1
