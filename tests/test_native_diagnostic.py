import importlib
from pathlib import Path

import numpy as np
import pytest

from opendde_competition.experimental import ExperimentalReference, reference_document
from opendde_competition.fidelity import validate_output
from opendde_competition.single import SinglePolicy, assess, calibrate


@pytest.fixture
def diagnostic(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    return importlib.import_module("diagnose_native_acceptance")


def setup_case(case, challenge, output):
    correct = validate_output(output, challenge)[case.id][0]
    wrong = correct[0].copy()
    wrong[list(case.ligand)] += [8, 0, 0]
    references = [(wrong, correct[1])] * 3
    policy = SinglePolicy((0.5, 1), (0.5, 2), {"confidence": (0.05, 0.2)})
    truth = {"indices": list(range(len(case.atoms))), "coordinates": correct[0].tolist()}
    return correct, references, policy, calibrate(references, case, policy), truth


def test_experiment_can_admit_correct_pose_when_stable_defaults_are_wrong(
    diagnostic, case, challenge, output
):
    candidate, references, policy, calibration, truth = setup_case(case, challenge, output)
    document = reference_document(
        case, "d" * 64, truth | {"id": case.id, "source_sha256": "a" * 64}
    )
    native = ExperimentalReference.from_dict(document, case, "d" * 64)
    production = assess(candidate, references, calibration, case, policy, native)
    assert production["passed"]
    assert production["match"]["basis"]["ligand_rmsd"] == "experimental"
    assert production["match"]["default_distances"]["ligand_rmsd"] > 7
    assert production["match"]["distances"]["ligand_rmsd"] < 1e-10
    assert production["limits"]["ligand_rmsd"] == policy.ligand_rmsd[0]
    check = diagnostic.compare(candidate, references, calibration, case, policy, truth)
    assert not check["original_passed"] and check["passed"]
    assert check["match"]["native"]["ligand_rmsd"] < 1e-10
    wrong_confidence = (candidate[0], {"confidence": np.array(0.1)})
    assert not assess(wrong_confidence, references, calibration, case, policy, native)["passed"]
    assert not diagnostic.compare(wrong_confidence, references, calibration, case, policy, truth)[
        "passed"
    ]
    broken = candidate[0].copy()
    broken[case.ligand[1]] = broken[case.ligand[0]]
    assert not assess((broken, candidate[1]), references, calibration, case, policy, native)[
        "passed"
    ]
    assert not diagnostic.compare(
        (broken, candidate[1]), references, calibration, case, policy, truth
    )["passed"]


def test_missing_experimental_atom_cannot_hide_damaged_protein(diagnostic, case, challenge, output):
    candidate, references, policy, calibration, truth = setup_case(case, challenge, output)
    keep = [i for i in truth["indices"] if i != 3]
    truth = {"indices": keep, "coordinates": candidate[0][keep].tolist()}
    damaged = candidate[0].copy()
    damaged[3] += [30, 40, 50]
    check = diagnostic.compare(
        (damaged, candidate[1]), references, calibration, case, policy, truth
    )
    assert not check["complete_experimental_protein"]
    assert not check["match"]["native_alternative"]["protein_rmsd"]
    assert not check["passed"]
    document = reference_document(
        case, "d" * 64, truth | {"id": case.id, "source_sha256": "a" * 64}
    )
    native = ExperimentalReference.from_dict(document, case, "d" * 64)
    assert not assess((damaged, candidate[1]), references, calibration, case, policy, native)[
        "passed"
    ]


def test_experimental_identity_and_mapping_are_immutable(case, challenge, output):
    _, _, _, _, truth = setup_case(case, challenge, output)
    document = reference_document(
        case, "d" * 64, truth | {"id": case.id, "source_sha256": "a" * 64}
    )
    for changed in (
        {"schema": True},
        {"source_sha256": None},
        {"id": "wrong"},
        {"definition_digest": "b" * 64},
        {"indices": [0] * 7},
        {"coordinates": [[float("nan"), 0, 0]] * 7},
    ):
        with pytest.raises(ValueError):
            ExperimentalReference.from_dict(document | changed, case, "d" * 64)


def test_native_diagnostic_requires_observed_ligand_and_nondegenerate_alignment(
    diagnostic, case, challenge, output
):
    candidate, _, _, _, truth = setup_case(case, challenge, output)
    for removed in (case.ligand[-1],):
        keep = [i for i in truth["indices"] if i != removed]
        with pytest.raises(ValueError, match="ligand atoms"):
            diagnostic.native_errors(
                candidate, case, {"indices": keep, "coordinates": candidate[0][keep].tolist()}
            )
    coordinates = candidate[0].copy()
    coordinates[list(case.pocket)] = 0
    with pytest.raises(ValueError, match="noncollinear"):
        diagnostic.native_errors(candidate, case, truth | {"coordinates": coordinates.tolist()})
