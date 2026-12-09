import copy
from dataclasses import replace

import numpy as np
import pytest

from opendde_competition.fidelity import validate_output
from opendde_competition.single import (
    SinglePolicy,
    assess,
    calibrate,
    chemistry,
    metric_error,
    qualified_cases,
    speed_decision,
)


@pytest.fixture
def policy():
    return SinglePolicy((0.5, 1), (0.5, 2), {"confidence": (0.05, 0.2)})


@pytest.fixture
def samples(output, challenge):
    return validate_output(output, challenge)["case-a"]


def moved(sample, indices, delta):
    result = copy.deepcopy(sample)
    result[0][list(indices)] += delta
    return result


def test_one_structure_matches_reference_without_imitation(case, samples, policy):
    calibration = calibrate(samples, case, policy)
    assert calibration["status"] == "eligible"
    assert calibration["limits"]["ligand_rmsd"] == 0.5
    candidate = moved(samples[0], case.ligand, [0.15, 0, 0])
    result = assess(candidate, samples, calibration, case, policy)
    assert result["passed"]
    assert result["match"]["reference"] in (1, 2)


def test_rotation_translation_and_chemical_symmetry(case, samples, policy):
    calibration = calibrate(samples, case, policy)
    permutation = case.permutations[1]
    rotation = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]])
    candidate = (samples[0][0][list(permutation)] @ rotation + [12, 6, -8], samples[0][1])
    assert assess(candidate, samples, calibration, case, policy)["passed"]


@pytest.mark.parametrize("change", ["pose", "protein", "confidence", "bond", "clash"])
def test_meaningful_wrong_answer_fails(case, samples, policy, change):
    calibration = calibrate(samples, case, policy)
    candidate = copy.deepcopy(samples[0])
    if change == "pose":
        candidate = moved(candidate, case.ligand, [5, 0, 0])
    elif change == "protein":
        candidate = moved(candidate, [0], [0, 0, 10])
    elif change == "confidence":
        candidate[1]["confidence"] = np.array(0.1)
    elif change == "bond":
        candidate[0][5] = candidate[0][4]
    else:
        candidate = moved(candidate, case.ligand, -candidate[0][4])
    assert not assess(candidate, samples, calibration, case, policy)["passed"]


def test_invalid_default_never_becomes_eligible(case, samples, policy):
    bad = moved(samples[0], case.ligand, -samples[0][0][4])
    assert calibrate([bad] * 3, case, policy)["status"] == "need_more"
    result = calibrate([bad] * 5, case, policy)
    assert result["status"] == "excluded"
    with pytest.raises(ValueError, match="eligible"):
        assess(samples[0], [bad] * 5, result, case, policy)


def test_default_outlier_requires_additional_calls_and_keeps_evidence(case, samples, policy):
    unstable = moved(samples[0], case.ligand, [10, 0, 0])
    reference = [samples[0], unstable, samples[1]]
    assert calibrate(reference, case, policy)["status"] == "need_more"
    reference += [samples[2], samples[0]]
    result = calibrate(reference, case, policy)
    assert result["status"] == "eligible"
    assert result["reference_indices"] == (0, 2, 3, 4)
    assert len(result["pairs"]) == 10
    assert assess(samples[0], reference, result, case, policy)["passed"]


def test_exclusion_cannot_be_fixed_by_bad_candidate(case, samples, policy):
    reference = [moved(samples[0], case.ligand, [i * 10, 0, 0]) for i in range(5)]
    calibration = calibrate(reference, case, policy)
    assert calibration["status"] == "excluded"
    with pytest.raises(ValueError, match="eligible"):
        assess(reference[0], reference, calibration, case, policy)


def test_calibration_is_bounded_and_responds_to_reference_variation(case, samples, policy):
    reference = [moved(samples[0], case.ligand, [i * 0.3, 0, 0]) for i in range(3)]
    calibration = calibrate(reference, case, policy)
    assert calibration["limits"]["ligand_rmsd"] == pytest.approx(1.2)
    assert calibration["limits"]["protein_rmsd"] == 0.5
    calibration["limits"]["ligand_rmsd"] = 20
    with pytest.raises(ValueError, match="bounds"):
        assess(samples[0], reference, calibration, case, policy)


def test_consensus_requires_three_valid_compatible_defaults(case, samples, policy):
    reference = [
        samples[0],
        moved(samples[0], case.ligand, [10, 0, 0]),
        samples[1],
        moved(samples[0], case.ligand, [20, 0, 0]),
        samples[2],
    ]
    assert calibrate(reference, case, policy)["status"] == "excluded"
    policy = replace(policy, reference_mode="consensus")
    assert calibrate(reference[:3], case, policy)["status"] == "need_more"
    result = calibrate(reference, case, policy)
    assert result["reference_indices"] == (0, 2, 4)
    assert result["limits"]["protein_rmsd"] == 1
    assert result["limits"]["ligand_rmsd"] == 2
    reference[4] = moved(samples[0], case.ligand, -samples[0][0][4])
    assert calibrate(reference, case, policy)["status"] == "excluded"


def test_consensus_preserves_weak_interface_signal(case, samples, policy):
    case = replace(
        case,
        atom_to_token=tuple(range(7)),
        metric_shapes={"confidence": (), "contact_probs": (7, 7)},
        metric_token_axes={"contact_probs": (0, 1)},
    )
    policy = replace(
        policy,
        reference_mode="consensus",
        metric_mae=policy.metric_mae | {"contact_probs": (0.05, 0.1)},
    )
    contacts = np.zeros((7, 7))
    contacts[:4, 4:] = contacts[4:, :4] = 0.08
    reference = [(x, metrics | {"contact_probs": contacts}) for x, metrics in samples]
    result = calibrate(reference, case, policy, weighted_contacts=True)
    assert result["limits"]["model:contact_probs"] == 0.05
    candidate = (reference[0][0], reference[0][1] | {"confidence": np.array(0.65)})
    assert assess(candidate, reference, result, case, policy, weighted_contacts=True)["passed"]
    erased = (candidate[0], candidate[1] | {"contact_probs": np.zeros((7, 7))})
    check = assess(erased, reference, result, case, policy, weighted_contacts=True)
    assert check["failures"] == ["model:contact_probs"]


def test_unknown_reference_mode_cannot_change_contract_behavior(policy):
    with pytest.raises(ValueError, match="reference calibration"):
        replace(policy, reference_mode="typo")


def test_supported_default_may_witness_without_expanding_eligibility(case, samples, policy):
    base = samples[0]
    outside_core = (base[0], {"confidence": base[1]["confidence"] - 0.15})
    unsupported = (base[0], {"confidence": base[1]["confidence"] - 0.30})
    reference = [base, base, base, outside_core, unsupported]
    consensus = replace(policy, reference_mode="consensus")
    before = calibrate(reference, case, consensus)
    policy = replace(policy, reference_mode="supported")
    after = calibrate(reference, case, policy)
    assert after["core_reference_indices"] == before["reference_indices"] == (0, 1, 2)
    assert after["reference_indices"] == (0, 1, 2, 3)
    assert after["limits"] == before["limits"]
    assert after["pairs"] == before["pairs"]
    assert not assess(unsupported, reference, before, case, consensus)["passed"]
    assert assess(unsupported, reference, after, case, policy)["passed"]
    assert calibrate([base, outside_core, unsupported], case, policy)["status"] == "need_more"
    broken = moved(outside_core, [case.ligand[-1]], [20, 0, 0])
    reference[3] = broken
    after = calibrate(reference, case, policy)
    assert after["reference_indices"] == (0, 1, 2)
    assert after["geometry_errors"][3]
    assert not assess(broken, reference, after, case, policy)["passed"]


def test_confidence_tracks_the_same_chemical_symmetry(case, samples, policy):
    case = replace(case, metric_shapes={"atom": (7,)}, metric_atom_axes={"atom": (0,)})
    policy = replace(policy, metric_mae={"atom": (0.001, 0.01)})
    reference = [(row[0], {"atom": np.arange(7) / 7}) for row in samples]
    calibration = calibrate(reference, case, policy)
    permutation = list(case.permutations[1])
    candidate = (reference[0][0][permutation], {"atom": reference[0][1]["atom"][permutation]})
    assert assess(candidate, reference, calibration, case, policy)["passed"]
    candidate[1]["atom"] = reference[0][1]["atom"]
    assert not assess(candidate, reference, calibration, case, policy)["passed"]


def test_partial_calibration_and_missing_endpoint_policy_rejected(case, samples, policy):
    with pytest.raises(ValueError, match="three or five"):
        calibrate(samples[:2], case, policy)
    with pytest.raises(ValueError, match="Every required output"):
        calibrate(samples, case, replace(policy, metric_mae={"wrong": (0.1, 0.2)}))
    with pytest.raises(ValueError, match="finite cap"):
        replace(policy, ligand_rmsd=(1, float("inf")))


def test_fixed_reserve_order_preserves_each_stratum_and_never_redraws():
    jobs = [{"id": str(i), "stratum": "large" if i == 5 else "small"} for i in range(6)]
    eligible = {str(i): i not in (0, 3) for i in range(6)}
    assert qualified_cases(jobs, eligible) == ["1", "2", "5"]
    with pytest.raises(ValueError, match="stratum"):
        qualified_cases(jobs, eligible | {"5": False})
    with pytest.raises(ValueError, match="Insufficient"):
        qualified_cases(jobs, eligible | {"1": False, "2": False})


def test_one_trial_timing_does_not_claim_competitor_variance():
    timing = {"relative_margin": 0.1, "absolute_margin": 1, "maximum_cv": 0.1}
    result = speed_decision(8, 10, [20, 20, 20], timing)
    assert result["faster"] and result["competitor_timing_cv"] is None
    assert not speed_decision(9, 10, [20, 20, 20], timing)["faster"]
    assert not speed_decision(8, 10, [20, 30, 20], timing)["stable"]
    with pytest.raises(ValueError):
        speed_decision(float("nan"), 10, [20, 20, 20], timing)


def test_ligand_confidence_error_cannot_hide_in_a_large_protein():
    from types import SimpleNamespace

    case = SimpleNamespace(
        receptor=tuple(range(99)),
        ligand=(99,),
        atom_to_token=(),
        chain_order=("A", "L"),
        metric_atom_axes={"atom_plddt": (0,)},
        metric_chain_axes={},
        metric_token_axes={},
    )
    target, candidate = np.ones(100), np.ones(100)
    candidate[-1] = 0
    assert np.mean(np.abs(candidate - target)) == 0.01
    assert metric_error(candidate, target, "atom_plddt", case) == 1


def test_sparse_contacts_cannot_be_replaced_by_zeros(case):
    case = replace(
        case,
        atom_to_token=tuple(range(7)),
        metric_shapes={"contact_probs": (7, 7)},
        metric_token_axes={"contact_probs": (0, 1)},
    )
    target, candidate = np.zeros((7, 7)), np.zeros((7, 7))
    target[0, 1] = target[1, 0] = 0.8
    assert np.mean(np.abs(candidate - target)) < 0.05
    assert metric_error(candidate, target, "contact_probs", case) == 0.8
    assert metric_error(target, candidate, "contact_probs", case) == 0.8


def test_broken_backbone_cannot_hide_under_global_rmsd(case, samples, policy):
    case = replace(case, atoms=("A:1:N", "A:1:CA", "A:1:C", "A:1:O", *case.atoms[4:]))
    sample = copy.deepcopy(samples[0])
    sample[0][:4] = [[0, 0, 0], [1.46, 0, 0], [2.3, 1.2, 0], [3.4, 1.2, 0]]
    assert chemistry(sample, case, policy) == []
    sample[0][1] += [0, 3, 0]
    assert "protein_backbone_bond_lengths" in chemistry(sample, case, policy)
