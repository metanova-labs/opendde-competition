import numpy as np
import pytest

from opendde_competition.chemistry import ranked_index, structure_errors


def test_ranking_uses_valid_candidates_and_stock_order_for_ties():
    assert ranked_index([0.9, 0.7, 0.8], [["chirality"], [], []]) == 2
    assert ranked_index([0.9, 0.8, 0.8], [["chirality"], [], []]) == 1
    assert ranked_index([0.9, 0.8], [[], []]) == 0


def test_no_valid_candidate_preserves_stock_failure():
    errors = [["chirality"], ["bond_geometry"]]
    assert ranked_index([0.8, 0.9], errors) == 1
    assert errors == [["chirality"], ["bond_geometry"]]


@pytest.mark.parametrize("scores,errors", [([], []), ([1], []), ([np.nan], [[]])])
def test_invalid_ranking_rejected(scores, errors):
    with pytest.raises(ValueError, match="finite stock ranking"):
        ranked_index(scores, errors)


def test_chemical_check_matches_emitted_precision(case, output):
    coordinates = np.asarray(output["predictions"]["case-a"][0]["coordinates"], dtype=np.float32)
    assert (
        structure_errors(coordinates, vars(case))
        == structure_errors(coordinates.astype(np.float64), vars(case))
        == []
    )
    coordinates[5] = coordinates[4]
    assert "bond_geometry" in structure_errors(coordinates, vars(case))


def test_input_constraints_omit_experimental_pocket_and_match_judge(case, challenge, output):
    job = challenge.payload()["jobs"][0]
    assert set(job["chemistry"]) == {"receptor", "ligand", "bonds", "chirality"}
    coordinates = np.asarray(output["predictions"]["case-a"][0]["coordinates"])
    topology = job["chemistry"] | {"atoms": job["atoms"]}
    assert structure_errors(coordinates, topology) == structure_errors(coordinates, vars(case))
    coordinates[4] = coordinates[0]
    assert set(structure_errors(coordinates, topology)) == set(
        structure_errors(coordinates, vars(case))
    )
