import copy
from dataclasses import replace

import numpy as np
import pytest

from opendde_competition.experimental import ExperimentalReference, reference_document
from opendde_competition.single import SinglePolicy, assess, calibrate, metric_error


@pytest.fixture
def system(case):
    case = replace(
        case,
        atom_to_token=tuple(range(7)),
        metric_shapes={"confidence": (), "contact_probs": (7, 7)},
        metric_token_axes={"contact_probs": (0, 1)},
    )
    coordinates = np.array(
        [[0, 0, 0], [2, 0, 0], [0, 2, 0], [20, 0, 2], [3, 3, 3], [4, 3, 3], [3, 4, 3]], dtype=float
    )
    receptor = np.array([i in case.receptor for i in range(7)])
    cross = receptor[:, None] != receptor[None, :]
    labels = np.linalg.norm(coordinates[:, None] - coordinates[None, :], axis=-1) < 8
    baseline = labels.astype(float)
    baseline[cross] = 0.4
    improved = baseline.copy()
    improved[cross] = np.where(labels[cross], 0.9, 0.1)
    candidate = coordinates, {"confidence": np.array(0.8), "contact_probs": improved}
    wrong = coordinates.copy()
    wrong[list(case.ligand)] += [8, 0, 0]
    references = [(wrong, {"confidence": np.array(0.8), "contact_probs": baseline})] * 3
    policy = SinglePolicy(
        (0.5, 1), (0.5, 2), {"confidence": (0.05, 0.2), "contact_probs": (0.05, 0.1)}
    )
    calibration = calibrate(references, case, policy)
    document = reference_document(
        case,
        "d" * 64,
        {
            "id": case.id,
            "source_sha256": "a" * 64,
            "indices": list(range(7)),
            "coordinates": coordinates.tolist(),
        },
    )
    native = ExperimentalReference.from_dict(document, case, "d" * 64)
    return case, candidate, references, policy, calibration, native, cross, document


def test_accurate_pose_and_better_contact_probabilities_pass_without_reproducing_wrong_default(
    system,
):
    case, sample, refs, policy, calibration, native, _, _ = system
    original = assess(sample, refs, calibration, case, policy, native)
    assert original["failures"] == ["model:contact_probs"]
    result = assess(sample, refs, calibration, case, policy, native, interface=True)
    assert result["passed"]
    assert result["match"]["basis"]["model:contact_probs"] == "experimental_interface"
    assert result["match"]["default_distances"]["model:contact_probs"] > 0.3
    assert result["match"]["distances"]["model:contact_probs"] == 0
    evidence = result["match"]["interface_contacts"]
    assert evidence["native_errors"]["positive"] == pytest.approx(0.1)
    assert evidence["native_errors"]["negative"] == pytest.approx(0.1)
    assert calibration == calibrate(refs, case, policy)


@pytest.mark.parametrize(
    "mode",
    ["zero", "one", "half", "flipped", "invalid", "other_output", "same_chain", "wrong_pose"],
)
def test_interface_alternative_does_not_hide_incorrect_outputs(system, mode):
    case, sample, refs, policy, calibration, native, cross, _ = system
    sample = copy.deepcopy(sample)
    contacts = sample[1]["contact_probs"]
    if mode in {"zero", "one", "half", "invalid"}:
        contacts[cross] = {"zero": 0, "one": 1, "half": 0.5, "invalid": -1}[mode]
    elif mode == "flipped":
        contacts[cross] = 1 - contacts[cross]
    elif mode == "other_output":
        sample[1]["confidence"] = np.array(0.1)
    elif mode == "same_chain":
        contacts[~cross] = 1 - contacts[~cross]
    else:
        sample[0][list(case.ligand)] += [0, 0, 8]
    assert not assess(sample, refs, calibration, case, policy, native, interface=True)["passed"]


def test_missing_experimental_contacts_still_require_default_agreement(system):
    case, sample, refs, policy, calibration, _, cross, document = system
    sample = copy.deepcopy(sample)
    keep = [i for i in range(7) if i != 1]
    document |= {"indices": keep, "coordinates": sample[0][keep].tolist()}
    native = ExperimentalReference.from_dict(document, case, "d" * 64)
    unknown = cross & ((np.arange(7)[:, None] == 1) | (np.arange(7)[None, :] == 1))
    sample[1]["contact_probs"][unknown] = 0.4
    assert assess(sample, refs, calibration, case, policy, native, interface=True)["passed"]
    sample[1]["contact_probs"][unknown] = 1
    assert not assess(sample, refs, calibration, case, policy, native, interface=True)["passed"]


def test_native_contact_alternative_is_invariant_to_ligand_atom_symmetry(system):
    case, sample, _, policy, _, _, cross, document = system
    coordinates = sample[0].copy()
    coordinates[3] = [11.1, 3, 3]
    labels = np.linalg.norm(coordinates[:, None] - coordinates[None, :], axis=-1) < 8
    baseline = labels.astype(float)
    baseline[cross] = np.where(labels[cross], 0.7, 0.2)
    wrong = coordinates.copy()
    wrong[list(case.ligand)] += [0, 0, 8]
    refs = [(wrong, {"confidence": np.array(0.8), "contact_probs": baseline})] * 3
    policy = replace(policy, ligand_rmsd=(2, 2))
    calibration = calibrate(refs, case, policy, weighted_contacts=True)
    document |= {"coordinates": coordinates.tolist()}
    native = ExperimentalReference.from_dict(document, case, "d" * 64)
    for permutation in case.permutations:
        candidate = (
            coordinates[list(permutation)],
            {
                "confidence": np.array(0.8),
                "contact_probs": labels[np.ix_(permutation, permutation)].astype(float),
            },
        )
        assert assess(candidate, refs, calibration, case, policy, native, interface=True)["passed"]


def test_interface_approval_needs_both_classes_from_one_reference(system):
    case, sample, refs, policy, calibration, native, cross, _ = system
    sample = copy.deepcopy(sample)
    value = sample[1]["contact_probs"]
    positive, negative = cross & (value > 0.5), cross & (value < 0.5)
    first, second = copy.deepcopy(refs[0]), copy.deepcopy(refs[1])
    first[1]["contact_probs"][positive] = 1
    first[1]["contact_probs"][negative] = 0.4
    second[1]["contact_probs"][positive] = 0.4
    second[1]["contact_probs"][negative] = 0
    assert native.interface_alternative(sample, first, case, 0) is None
    assert native.interface_alternative(sample, second, case, 0) is None
    with pytest.raises(ValueError, match="pinned experimental"):
        assess(sample, refs, calibration, case, policy, interface=True)


def test_fresh_validation_corruptions_change_only_interface_probabilities(system, monkeypatch):
    import importlib
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    controls = importlib.import_module("analyze_single_calibration").controls
    case, sample, refs, policy, calibration, native, cross, _ = system
    original = sample[1]["contact_probs"].copy()
    changes = {
        k: v
        for k, v in controls(sample, case, policy, interface=True)
        if k.startswith("interface:")
    }
    assert set(changes) == {"interface:" + k for k in ("zero", "one", "half", "flipped")}
    for changed in changes.values():
        np.testing.assert_array_equal(changed[0], sample[0])
        np.testing.assert_array_equal(changed[1]["contact_probs"][~cross], original[~cross])
        assert not assess(changed, refs, calibration, case, policy, native, interface=True)[
            "passed"
        ]
    np.testing.assert_array_equal(sample[1]["contact_probs"], original)


@pytest.mark.parametrize("probability", [0.8, 0.36])
def test_sparse_interface_erasure_cannot_hide_behind_protein_contacts(probability):
    from types import SimpleNamespace

    case = SimpleNamespace(
        receptor=tuple(range(99)),
        ligand=(99,),
        atom_to_token=tuple(range(100)),
        chain_order=("A", "L"),
        metric_atom_axes={},
        metric_chain_axes={},
        metric_token_axes={"contact_probs": (0, 1)},
    )
    target = np.zeros((100, 100))
    target[:99, :99] = 1
    target[0, 99] = target[99, 0] = probability
    erased = target.copy()
    erased[0, 99] = erased[99, 0] = 0
    assert metric_error(erased, target, "contact_probs", case) < 0.05
    assert metric_error(erased, target, "contact_probs", case, True) == pytest.approx(probability)
    assert metric_error(target, erased, "contact_probs", case, True) == pytest.approx(probability)
