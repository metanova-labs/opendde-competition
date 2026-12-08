import copy
from dataclasses import replace

import numpy as np
import pytest

from opendde_competition.equivalence import EquivalencePolicy, bounds, call_kernel, compare_calls
from opendde_competition.fidelity import Thresholds, validate_output
from opendde_competition.worker import ApiEvaluator


def policy(margin=0.15, calls=8):
    names = [
        "complex",
        "protein",
        "ligand",
        "pocket",
        "interface",
        "contacts",
        "diversity",
        "chemistry",
        "model:confidence",
    ]
    return EquivalencePolicy(
        {key: margin for key in names},
        {key: (0.1, 1.0) for key in names},
        minimum_calls=calls,
        calibration_calls=4,
        bootstrap=999,
    )


def test_kernel_is_positive_semidefinite_and_ensemble_order_invariant():
    rng = np.random.default_rng(41)
    calls = [rng.normal(size=(5, 7)) for _ in range(16)]
    kernel = call_kernel(calls, 1)
    assert np.linalg.eigvalsh(kernel).min() >= -1e-12
    assert np.allclose(kernel, call_kernel([row[::-1] for row in calls], 1))
    assert np.allclose(np.diag(kernel), 1)


def test_vectorized_kernel_matches_direct_distances_with_unequal_call_sizes():
    from scipy.spatial.distance import cdist

    rng = np.random.default_rng(198)
    calls = [rng.normal(size=(count, 200)) + 1e4 for count in (3, 5, 2, 5)]
    inner = np.array(
        [
            [np.exp(-cdist(a, b, "sqeuclidean") / (200 * 0.3**2 * 2)).mean() for b in calls]
            for a in calls
        ]
    )
    expected = np.exp(-(np.diag(inner)[:, None] + np.diag(inner)[None, :] - 2 * inner) / 2)
    assert np.allclose(call_kernel(calls, 0.3), expected, rtol=1e-12, atol=1e-12)


def test_joint_kernel_preserves_structure_confidence_association():
    x = np.array([[-2.0], [2.0]])
    reference = {"coordinates": x, "confidence": x, "diversity": np.ones((1, 3))}
    reversed_confidence = reference | {"confidence": x[::-1]}
    calls = [reference] * 8 + [reversed_confidence] * 8
    for endpoint in reference:
        assert np.allclose(call_kernel([c[endpoint] for c in calls], 1), 1)
    widths = dict.fromkeys(reference, 1)
    kernel = call_kernel(calls, widths)
    assert np.linalg.eigvalsh(kernel).min() > -1e-12
    shuffled = [{k: v[::-1] for k, v in call.items()} for call in calls]
    assert np.allclose(kernel, call_kernel(shuffled, widths))
    assert bounds(kernel, 8, policy(), np.random.default_rng(1))["lower"] > 0.8


def test_spread_gate_rejects_cached_call_but_allows_matching_ensemble():
    from opendde_competition.equivalence import spread_bounds

    rng = np.random.default_rng(93)
    reference = [rng.normal(size=(5, 3)) for _ in range(8)]
    settings = replace(policy(), paired=True, minimum_spread_ratio=0.1)
    matching = spread_bounds(call_kernel(reference * 2, 1), 8, settings, rng)
    assert matching["status"] == "pass"
    assert matching["lower"] == pytest.approx(1)
    cached = spread_bounds(call_kernel(reference + [reference[0]] * 8, 1), 8, settings, rng)
    assert cached["status"] == "fail"
    assert cached["upper"] < 1e-10
    stable = spread_bounds(call_kernel([reference[0]] * 16, 1), 8, settings, rng)
    assert stable["status"] == "pass"
    assert "practical resolution" in stable["reason"]


def test_known_exact_distribution_and_separated_calls():
    calls = [np.zeros((5, 2)) for _ in range(16)]
    same = bounds(call_kernel(calls, 1), 8, policy(), np.random.default_rng(2))
    assert same["upper"] < 1e-7
    calls[8:] = [np.full((5, 2), 20) for _ in range(8)]
    different = bounds(call_kernel(calls, 1), 8, policy(), np.random.default_rng(2))
    assert different["lower"] > 1
    with pytest.raises(ValueError, match="practical margin"):
        policy(margin=1.13)


def test_within_call_separation_blocks_partial_copies_even_with_jitter():
    from opendde_competition.equivalence import separation_bounds

    rng = np.random.default_rng(120)
    reference = [rng.normal(size=(5, 30)) for _ in range(12)]
    settings = replace(
        policy(calls=12),
        feature_version=4,
        paired=True,
        minimum_spread_ratio=0.1,
        minimum_sample_separation_ratio=0.001,
    )
    copied = [np.vstack((call[:4], call[0] + rng.normal(0, 1e-5, 30))) for call in reference]
    same = separation_bounds(reference * 2, 1, 12, settings, np.random.default_rng(4))
    changed = separation_bounds(reference + copied, 1, 12, settings, np.random.default_rng(4))
    assert same["status"] == "pass"
    assert same["lower"] == pytest.approx(1)
    assert changed["status"] == "fail"
    assert changed["upper"] < 1e-8
    reordered = [call[::-1] for call in copied]
    assert (
        separation_bounds(reference + reordered, 1, 12, settings, np.random.default_rng(4))
        == changed
    )
    assert separation_bounds(
        [call * 100 for call in reference + copied], 100, 12, settings, np.random.default_rng(4)
    )["ratio"] == pytest.approx(changed["ratio"])
    with pytest.raises(ValueError, match="complete pairs"):
        separation_bounds(reference + copied[:4], 1, 12, settings, rng)


def test_within_call_separation_handles_constant_reference_and_requires_explicit_policy():
    from opendde_competition.equivalence import separation_bounds

    settings = replace(
        policy(),
        feature_version=4,
        paired=True,
        minimum_spread_ratio=0.1,
        minimum_sample_separation_ratio=0.001,
    )
    result = separation_bounds([np.zeros((5, 1))] * 16, 1, 8, settings, np.random.default_rng(9))
    assert result["status"] == "pass"
    assert "numerical resolution" in result["reason"]
    with pytest.raises(ValueError, match="paired calls"):
        replace(settings, paired=False)
    with pytest.raises(ValueError, match="positive retained spread"):
        replace(settings, minimum_spread_ratio=0)
    with pytest.raises(ValueError, match="sample separation"):
        replace(settings, minimum_sample_separation_ratio=0)


def test_version_four_checks_confidence_reuse_without_rejecting_unchanged_stock(
    output, challenge, case
):
    from opendde_competition.equivalence import features

    baseline = validate_output(output, challenge)[case.id][0]
    rng = np.random.default_rng(304)
    calls = []
    for _ in range(12):
        call = []
        for sample in range(5):
            coordinates, metrics = copy.deepcopy(baseline)
            coordinates[list(case.ligand)] += rng.normal(0, 0.1, 3)
            metrics["confidence"] = np.array(sample / 10 + rng.uniform(0, 0.01))
            call.append((coordinates, metrics))
        calls.append(call)
    endpoints = [*features(calls[0], calls[0][0], case, Thresholds(), 4), "joint"]
    settings = EquivalencePolicy(
        dict.fromkeys(endpoints, 1.0),
        {key: (1, 1) if key == "joint" else (0.01, 100) for key in endpoints},
        minimum_calls=8,
        calibration_calls=4,
        feature_version=4,
        paired=True,
        minimum_spread_ratio=0.1,
        minimum_sample_separation_ratio=0.001,
    )
    unchanged = compare_calls(calls[:4], calls[4:], calls[4:], case, settings, Thresholds())
    assert unchanged["status"] == "pass"
    changed = [[(sample[0], call[0][1]) for sample in call] for call in calls[4:]]
    result = compare_calls(calls[:4], calls[4:], changed, case, settings, Thresholds())
    assert result["status"] == "fail"
    assert result["endpoints"]["model:confidence"]["sample_separation"]["status"] == "fail"


def test_uncertainty_remains_with_limited_independent_calls():
    rng = np.random.default_rng(45)
    # Five samples are not counted as five independent calls.
    calls = [rng.normal(size=(5, 3)) for _ in range(16)]
    result = bounds(call_kernel(calls, 0.3), 8, policy(), np.random.default_rng(4))
    assert result["reference_calls"] == result["candidate_calls"] == 8
    assert result["upper"] > result["estimate"] > result["lower"]
    with pytest.raises(ValueError, match="Too few"):
        bounds(call_kernel(calls[:12], 0.3), 8, policy(), np.random.default_rng(4))


def test_paired_bootstrap_resamples_joint_differences_and_respects_common_seeds():
    rng = np.random.default_rng(12)
    calls = [rng.normal(size=(5, 3)) for _ in range(8)]
    settings = replace(policy(), paired=True)
    equal = bounds(call_kernel(calls + calls, 1), 8, settings, np.random.default_rng(4))
    assert equal["upper"] < 1e-7
    x = rng.normal(size=(16, 4))
    kernel = x @ x.T
    measured = bounds(kernel, 8, settings, np.random.default_rng(4))
    weights = (np.random.default_rng(4).multinomial(8, np.full(8, 1 / 8), size=999) - 1) / 8
    differences = x[:8] - x[8:]
    expected = np.quantile(np.linalg.norm(weights @ differences, axis=1), 0.95, method="higher")
    assert measured["estimate"] == pytest.approx(np.linalg.norm(differences.mean(axis=0)))
    assert measured["uncertainty"] == pytest.approx(expected)
    with pytest.raises(ValueError, match="complete seed pairs"):
        bounds(np.eye(17), 8, settings, np.random.default_rng(4))


def test_rigid_symmetry_and_sample_order_pass(output, challenge, case):
    baseline = validate_output(output, challenge)[case.id]
    rotated = copy.deepcopy(output)
    rotation = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]])
    for sample in rotated["predictions"][case.id]:
        sample["coordinates"] = (
            np.asarray(sample["coordinates"])[[0, 1, 2, 3, 4, 6, 5]] @ rotation + [30, -4, 7]
        ).tolist()
    rotated["predictions"][case.id].reverse()
    contender = validate_output(rotated, challenge)[case.id]
    report = compare_calls(
        [baseline] * 4, [baseline] * 8, [contender] * 8, case, policy(), Thresholds()
    )
    assert report["status"] == "pass"
    assert max(row["upper"] for row in report["endpoints"].values()) < 1e-6


def test_version_two_resampling_does_not_depend_on_policy_key_order(output, challenge, case):
    baseline = validate_output(output, challenge)[case.id]
    rng = np.random.default_rng(48)
    calls = []
    for _ in range(20):
        call = copy.deepcopy(baseline)
        for coordinates, metrics in call:
            coordinates[list(case.ligand)] += rng.normal(size=(3, 3)) * 0.1
            metrics["confidence"] += rng.normal() * 0.1
        calls.append(call)
    settings = replace(
        policy(),
        feature_version=2,
        paired=True,
        minimum_spread_ratio=0.1,
        margins=policy().margins
        | {"protein_local": 0.15, "protein_chirality": 0.15, "joint": 0.15},
        scale_bounds=policy().scale_bounds
        | {"protein_local": (0.05, 5), "protein_chirality": (0.01, 2), "joint": (1, 1)},
    )
    first = compare_calls(calls[:4], calls[4:12], calls[12:], case, settings, Thresholds(), 19)
    changed = replace(settings, margins=dict(reversed(list(settings.margins.items()))))
    second = compare_calls(calls[:4], calls[4:12], calls[12:], case, changed, Thresholds(), 19)
    assert first == second


def test_pose_error_cannot_hide_in_empty_contacts(output, challenge, case):
    baseline = validate_output(output, challenge)[case.id]
    altered = copy.deepcopy(output)
    for sample in altered["predictions"][case.id]:
        for coordinate in sample["coordinates"][4:]:
            coordinate[0] += 30
    contender = validate_output(altered, challenge)[case.id]
    report = compare_calls(
        [baseline] * 4, [baseline] * 8, [contender] * 8, case, policy(), Thresholds()
    )
    assert report["status"] == "fail"
    assert report["endpoints"]["ligand"]["status"] == "fail"


def test_metric_tampering_and_policy_completeness(output, challenge, case):
    baseline = validate_output(output, challenge)[case.id]
    altered = copy.deepcopy(output)
    for sample in altered["predictions"][case.id]:
        sample["metrics"]["confidence"] = 0
    contender = validate_output(altered, challenge)[case.id]
    report = compare_calls(
        [baseline] * 4, [baseline] * 8, [contender] * 8, case, policy(), Thresholds()
    )
    assert report["endpoints"]["model:confidence"]["status"] == "fail"
    incomplete = policy()
    del incomplete.margins["model:confidence"]
    with pytest.raises(ValueError, match="all structural and model"):
        compare_calls(
            [baseline] * 4, [baseline] * 8, [contender] * 8, case, incomplete, Thresholds()
        )


def test_excess_reference_variance_cannot_be_clipped_into_a_pass(output, challenge, case):
    baseline = validate_output(output, challenge)[case.id]
    calls = []
    for displacement in (0, 30, 60, 90):
        call = copy.deepcopy(baseline)
        for coordinates, _ in call:
            coordinates[list(case.ligand)] += [displacement, 0, 0]
        calls.append(call)
    report = compare_calls(calls, calls * 2, calls * 2, case, policy(1), Thresholds())
    assert not report["reference_supported"]
    assert report["endpoints"]["ligand"]["status"] == "inconclusive"
    assert report["status"] != "pass"


def test_local_protein_geometry_detects_noise_and_mirror_independent_of_fold(
    output, challenge, case
):
    from opendde_competition.equivalence import features

    case = replace(case, atoms=("A:1:N", "A:1:CA", "A:1:C", "A:1:CB", *case.atoms[4:]))
    baseline = validate_output(output, challenge)[case.id]
    reference = features(baseline, baseline[0], case, Thresholds(), version=2)
    changed = copy.deepcopy(baseline)
    for coordinates, _ in changed:
        coordinates[:4] *= [-1, 1, 1]
    mirrored = features(changed, baseline[0], case, Thresholds(), version=2)
    assert np.allclose(reference["protein_local"], mirrored["protein_local"])
    assert np.allclose(reference["protein_chirality"], -mirrored["protein_chirality"])
    settings = replace(
        policy(),
        feature_version=2,
        paired=True,
        minimum_spread_ratio=0.1,
        margins=policy().margins
        | {"protein_local": 0.15, "protein_chirality": 0.15, "joint": 0.15},
        scale_bounds=policy().scale_bounds
        | {"protein_local": (0.05, 5), "protein_chirality": (0.01, 2), "joint": (1, 1)},
    )
    report = compare_calls(
        [baseline] * 4, [baseline] * 8, [changed] * 8, case, settings, Thresholds()
    )
    assert report["endpoints"]["protein_chirality"]["status"] == "fail"
    for coordinates, _ in changed:
        coordinates[0] += [3, 0, 0]
    report = compare_calls(
        [baseline] * 4, [baseline] * 8, [changed] * 8, case, settings, Thresholds()
    )
    assert report["endpoints"]["protein_local"]["status"] == "fail"


def test_confidence_values_cannot_choose_a_different_structure_alignment(output, challenge, case):
    from opendde_competition.equivalence import features

    case = replace(
        case,
        metric_shapes={"atom_confidence": (7,)},
        metric_atom_axes={"atom_confidence": (0,)},
    )
    coordinates = np.asarray(output["predictions"][case.id][0]["coordinates"], dtype=float)
    reference = (coordinates, {"atom_confidence": np.arange(7, dtype=float) * 100})
    changed = (coordinates.copy(), {"atom_confidence": np.array([0, 1, 2, 3, 4, 6, 5]) * 100})
    limits = Thresholds(metric_absolute={"atom_confidence": 1})
    expected = features([reference] * 2, reference, case, limits, version=2)
    observed = features([changed] * 2, reference, case, limits, version=2)
    assert np.allclose(observed["complex"], expected["complex"])
    assert not np.allclose(observed["model:atom_confidence"], expected["model:atom_confidence"])


def test_replicate_seeds_match_contestants_and_keep_calibration_disjoint(challenge):
    p = policy()
    reference = [ApiEvaluator.replicate(challenge, "reference", i, 8, p).seeds for i in range(14)]
    incumbent = [ApiEvaluator.replicate(challenge, "incumbent", i, 8, p).seeds for i in range(8)]
    challenger = [ApiEvaluator.replicate(challenge, "challenger", i, 8, p).seeds for i in range(8)]
    assert reference[4:12] == incumbent == challenger
    assert not set(reference[:4]) & set(challenger)
    assert len(set(challenger)) == 8
    assert reference[-2] == reference[-1]
    assert not set(reference[-2:]) & set(challenger)


def test_different_chemical_defects_and_severity_cannot_cancel(output, challenge, case):
    baseline = validate_output(output, challenge)[case.id]
    stretched, clashing, more_stretched = (copy.deepcopy(baseline) for _ in range(3))
    for call, displacement in ((stretched, 5), (more_stretched, 15)):
        for coordinates, _ in call:
            coordinates[5, 0] += displacement
    for coordinates, _ in clashing:
        coordinates[list(case.ligand)] -= [3, 3, 3]
    for altered in (clashing, more_stretched):
        result = compare_calls(
            [stretched] * 4,
            [stretched] * 8,
            [altered] * 8,
            case,
            policy(),
            Thresholds(),
        )
        assert result["endpoints"]["chemistry"]["status"] == "fail"


def test_local_ligand_damage_cannot_hide_behind_an_existing_worse_bond(output, challenge, case):
    from opendde_competition.equivalence import features

    baseline = validate_output(output, challenge)[case.id]
    for coordinates, _ in baseline:
        coordinates[5] = coordinates[4] + [10, 0, 0]
    changed = copy.deepcopy(baseline)
    for coordinates, _ in changed:
        coordinates[6] = coordinates[4] + [0, 5, 0]
    original = features(baseline, baseline[0], case, Thresholds(), version=3)
    damaged = features(changed, baseline[0], case, Thresholds(), version=3)
    assert np.array_equal(original["chemistry"], damaged["chemistry"])
    assert not np.allclose(original["ligand_local"], damaged["ligand_local"])
    legacy = features(baseline, baseline[0], case, Thresholds(), version=2)
    assert set(original) - set(legacy) == {"ligand_local", "ligand_chirality"}
    for key in legacy:
        np.testing.assert_array_equal(original[key], legacy[key])
    names = set(original) - set(policy().margins)
    settings = replace(
        policy(),
        feature_version=3,
        paired=True,
        margins=policy().margins | dict.fromkeys(names, 0.15),
        scale_bounds=policy().scale_bounds | dict.fromkeys(names, (0.01, 5)),
    )
    report = compare_calls(
        [baseline] * 4, [baseline] * 8, [changed] * 8, case, settings, Thresholds()
    )
    assert report["endpoints"]["ligand_local"]["status"] == "fail"


def test_ligand_local_geometry_is_rigid_invariant_and_chirality_sensitive(output, case):
    from opendde_competition.equivalence import features

    case = replace(
        case,
        atoms=(*case.atoms, "L:4:N"),
        elements=(*case.elements, "N"),
        ligand=(*case.ligand, 7),
        permutations=(tuple(range(8)),),
        bonds=(*case.bonds, (4, 7, 0.8, 1.8)),
        chirality=((4, 5, 6, 7, 1),),
    )
    x = np.array(output["predictions"][case.id][0]["coordinates"] + [[3, 3, 4]], dtype=float)
    sample = (x, {"confidence": np.array(0.8)})
    original = features([sample] * 2, sample, case, Thresholds(), version=3)
    shifted = x.copy()
    shifted[list(case.ligand)] = shifted[list(case.ligand)] @ np.array(
        [[0, -1, 0], [1, 0, 0], [0, 0, 1]]
    ) + [20, -10, 3]
    moved = features([(shifted, sample[1])] * 2, sample, case, Thresholds(), version=3)
    for key in ("ligand_local", "ligand_chirality"):
        np.testing.assert_allclose(original[key], moved[key])
    shifted[list(case.ligand)] *= [-1, 1, 1]
    mirrored = features([(shifted, sample[1])] * 2, sample, case, Thresholds(), version=3)
    np.testing.assert_allclose(original["ligand_local"], mirrored["ligand_local"])
    np.testing.assert_allclose(original["ligand_chirality"], -mirrored["ligand_chirality"])


@pytest.mark.parametrize(
    "field,value", [("minimum_calls", True), ("calibration_calls", 8.0), ("bootstrap", 1999.0)]
)
def test_policy_rejects_ambiguous_repetition_counts(field, value):
    with pytest.raises(ValueError, match="integers"):
        replace(policy(), **{field: value})
