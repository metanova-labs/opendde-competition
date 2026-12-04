import copy
from dataclasses import replace

import numpy as np
import pytest

from opendde_competition.fidelity import Thresholds, compare, validate_output


def test_rigid_alignment_symmetry_and_sample_order(output, challenge):
    candidate = copy.deepcopy(output)
    rotation = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]])
    for sample in candidate["predictions"]["case-a"]:
        x = np.asarray(sample["coordinates"])[[0, 1, 2, 3, 4, 6, 5]]
        sample["coordinates"] = (x @ rotation + [9, 10, 11]).tolist()
    candidate["predictions"]["case-a"].reverse()
    result = compare(candidate, output, challenge, Thresholds())
    assert result["passed"]
    assert max(match["ligand_rmsd"] for match in result["cases"]["case-a"]["matches"]) < 1e-10


def test_wrong_pose_is_not_aligned_away(output, challenge):
    candidate = copy.deepcopy(output)
    for sample in candidate["predictions"]["case-a"]:
        for atom in sample["coordinates"][4:]:
            atom[0] += 8
    assert not compare(candidate, output, challenge, Thresholds())["passed"]


def test_bad_confidence_rejected(output, challenge):
    candidate = copy.deepcopy(output)
    candidate["predictions"]["case-a"][0]["metrics"]["confidence"] = 1
    assert not compare(candidate, output, challenge, Thresholds())["passed"]


def test_ensemble_collapse(output, challenge):
    reference = copy.deepcopy(output)
    for sample in reference["predictions"]["case-a"][1:]:
        for atom in sample["coordinates"][4:]:
            atom[0] += 2
    candidate = copy.deepcopy(reference)
    candidate["predictions"]["case-a"] = [candidate["predictions"]["case-a"][0]] * 3
    limits = replace(Thresholds(), ligand_rmsd=10, interface_rmse=10, contact_disagreement=1)
    assert not compare(candidate, reference, challenge, limits)["passed"]


@pytest.mark.parametrize(
    "mutation", ["nan", "atoms", "missing", "duplicate-job", "shape", "boolean", "nonce"]
)
def test_malformed_outputs(output, challenge, mutation):
    bad = copy.deepcopy(output)
    sample = bad["predictions"]["case-a"][0]
    if mutation == "nan":
        sample["coordinates"][0][0] = float("nan")
    elif mutation == "atoms":
        sample["atoms"][0] = "X"
    elif mutation == "missing":
        bad["predictions"]["case-a"].pop()
    elif mutation == "duplicate-job":
        bad["predictions"]["another"] = []
    elif mutation == "shape":
        sample["coordinates"].pop()
    elif mutation == "boolean":
        sample["metrics"]["confidence"] = True
    else:
        bad["nonce"] = "old-batch"
    with pytest.raises(ValueError):
        validate_output(bad, challenge)


def test_clash_and_chemistry(output, challenge):
    bad = copy.deepcopy(output)
    bad["predictions"]["case-a"][0]["coordinates"][4] = [0, 0, 0]
    report = compare(bad, output, challenge, Thresholds())
    assert not report["passed"]
    assert "interface_clash" in report["cases"]["case-a"]["geometry_errors"][0]


def test_chemically_invalid_symmetry_rejected(case):
    with pytest.raises(ValueError, match="chemistry"):
        replace(case, permutations=(tuple(range(7)), (0, 1, 2, 3, 5, 4, 6)))
