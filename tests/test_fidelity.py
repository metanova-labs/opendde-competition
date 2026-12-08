import copy
from dataclasses import replace

import numpy as np
import pytest

from opendde_competition.challenge import Case, Challenge
from opendde_competition.fidelity import Thresholds, compare, pair_metrics, validate_output
from opendde_competition.worker import measurements


def test_one_prediction_contract_validates_exactly_one_output(output, challenge):
    single = replace(challenge, samples=1)
    candidate = copy.deepcopy(output)
    candidate["predictions"]["case-a"] = candidate["predictions"]["case-a"][:1]
    assert len(validate_output(candidate, single)["case-a"]) == 1
    with pytest.raises(ValueError, match="ensemble size"):
        validate_output(output, single)
    for count in (0, True, 1.5, 21):
        with pytest.raises(ValueError, match="sampling contract"):
            replace(challenge, samples=count)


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
    "mutation",
    ["nan", "atoms", "missing", "duplicate-job", "shape", "boolean", "nonce", "degenerate"],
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
    elif mutation == "degenerate":
        sample["coordinates"][:4] = [[0, 0, 0]] * 4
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


def test_atom_confidence_tracks_ligand_symmetry(case, challenge, output):
    case = replace(
        case,
        metric_shapes={"confidence": (), "atom_plddt": (7,)},
        metric_atom_axes={"atom_plddt": (0,)},
    )
    challenge = replace(challenge, cases=(case,))
    reference = copy.deepcopy(output)
    for sample in reference["predictions"]["case-a"]:
        sample["metrics"]["atom_plddt"] = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.9]
    candidate = copy.deepcopy(reference)
    permutation = [0, 1, 2, 3, 4, 6, 5]
    for sample in candidate["predictions"]["case-a"]:
        sample["coordinates"] = np.asarray(sample["coordinates"])[permutation].tolist()
        sample["metrics"]["atom_plddt"] = np.asarray(sample["metrics"]["atom_plddt"])[
            permutation
        ].tolist()
    thresholds = replace(Thresholds(), metric_absolute={"confidence": 0.01, "atom_plddt": 0.01})
    assert compare(candidate, reference, challenge, thresholds)["passed"]


def test_identical_chain_swap_permutes_pair_confidence():
    permutation = (4, 5, 6, 7, 0, 1, 2, 3, 8)
    case = Case(
        "chains",
        "fixture",
        {},
        tuple([f"{chain}:{i}:C" for chain in ("A", "B") for i in range(4)] + ["L:1:C"]),
        ("C",) * 9,
        tuple(range(8)),
        (8,),
        tuple(range(8)),
        (tuple(range(9)), permutation),
        {"chain_confidence": (3, 3)},
        chain_order=("A", "B", "L"),
        metric_chain_axes={"chain_confidence": (0, 1)},
    )
    challenge = Challenge((case,), 2, (1,), nonce="chains")
    xyz = np.array(
        [
            [0, 0, 0],
            [2, 0, 0],
            [0, 2, 0],
            [0, 0, 2],
            [10, 0, 0],
            [12, 0, 0],
            [10, 2, 0],
            [10, 0, 2],
            [5, 5, 5],
        ]
    )
    confidence = np.arange(9).reshape(3, 3) / 10
    sample = {
        "atoms": list(case.atoms),
        "coordinates": xyz.tolist(),
        "metrics": {"chain_confidence": confidence.tolist()},
    }
    reference = {"schema": 1, "nonce": challenge.nonce, "predictions": {"chains": [sample, sample]}}
    candidate = copy.deepcopy(reference)
    for sample in candidate["predictions"]["chains"]:
        sample["coordinates"] = xyz[list(permutation)].tolist()
        sample["metrics"]["chain_confidence"] = confidence[np.ix_([1, 0, 2], [1, 0, 2])].tolist()
    limits = replace(Thresholds(), metric_absolute={"chain_confidence": 0.001})
    assert compare(candidate, reference, challenge, limits)["passed"]
    candidate["predictions"]["chains"][0]["metrics"]["chain_confidence"] = confidence.tolist()
    assert not compare(candidate, reference, challenge, limits)["passed"]


def test_chirality_constraint_rejects_reflection(case, challenge, output):
    case = replace(case, chirality=((0, 1, 2, 3, 1),))
    challenge = replace(challenge, cases=(case,))
    candidate = copy.deepcopy(output)
    candidate["predictions"]["case-a"][0]["coordinates"][3][2] = -2
    report = compare(candidate, output, challenge, Thresholds())
    assert "chirality" in report["cases"]["case-a"]["geometry_errors"][0]


def test_pocket_diagnostics_preserve_pose_error_without_becoming_new_gates(case, challenge, output):
    reference = validate_output(output, challenge)[case.id][0]
    moving = reference[0].copy()
    moving[list(case.ligand)] += [3, 4, 0]
    _, pair = pair_metrics((moving, reference[1]), reference, case, Thresholds())
    assert pair["pocket_rmsd"] < 1e-12
    assert pair["pocket_aligned_ligand_rmsd"] == pytest.approx(5)
    report = compare(output, output, challenge, Thresholds())
    rows = measurements(report, Thresholds())
    diagnostics = [
        r
        for r in rows
        if r["endpoint"]
        in {
            "pocket_rmsd",
            "pocket_aligned_ligand_rmsd",
            "model_rmse:confidence",
            "model_mae:confidence",
        }
    ]
    assert len(diagnostics) == 12
    assert all("limit" not in r and "passed" not in r for r in diagnostics)


def test_underdetermined_pocket_alignment_is_explicitly_unavailable(case, challenge, output):
    case = replace(case, pocket=(0,))
    challenge = replace(challenge, cases=(case,))
    report = compare(output, output, challenge, Thresholds())
    assert report["passed"]
    assert all(m["pocket_aligned_ligand_rmsd"] is None for m in report["cases"][case.id]["matches"])
    assert not any(
        r["endpoint"] == "pocket_aligned_ligand_rmsd" for r in measurements(report, Thresholds())
    )
