import base64
from copy import deepcopy
from dataclasses import replace

import numpy as np
import pytest

from opendde_competition.fidelity import Thresholds, array, compare, validate_output


def encoded(value, dtype="<f4"):
    data = np.asarray(value, dtype=dtype)
    return {
        "encoding": "base64",
        "dtype": dtype,
        "shape": list(data.shape),
        "data": base64.b64encode(data.tobytes()).decode("ascii"),
    }


@pytest.mark.parametrize("dtype", ["<f4", "<f8"])
def test_compact_arrays_preserve_values_and_require_version_two(output, challenge, dtype):
    compact = deepcopy(output)
    compact["schema"] = 2
    for sample in compact["predictions"]["case-a"]:
        sample["coordinates"] = encoded(sample["coordinates"], dtype)
    actual = validate_output(compact, replace(challenge, schema=2))
    assert actual["case-a"][0][0].shape == (7, 3)
    expected = np.asarray(output["predictions"]["case-a"][0]["coordinates"], dtype=dtype)
    assert np.array_equal(actual["case-a"][0][0], expected)
    with pytest.raises(ValueError, match="another challenge"):
        validate_output(compact, challenge)
    compact["schema"] = 1
    with pytest.raises(ValueError, match="compact"):
        validate_output(compact, challenge)


@pytest.mark.parametrize(
    "mutation",
    [
        {"shape": [100000000]},
        {"dtype": "object"},
        {"encoding": "pickle"},
        {"data": "!" * 16},
        {"data": "A" * 20},
        {"unexpected": True},
    ],
)
def test_compact_arrays_reject_invalid_shape_encoding_and_size(mutation):
    value = encoded([1, 2, 3]) | mutation
    with pytest.raises(ValueError):
        array(value, (3,), compact=True)


def test_compact_arrays_reject_nonfinite_values():
    with pytest.raises(ValueError, match="nonfinite"):
        array(encoded([1, np.nan]), (2,), compact=True)


def test_token_pair_metrics_follow_both_axes_of_chemical_symmetry(case, challenge, output):
    case = replace(
        case,
        metric_shapes={"confidence": (), "pae": (7, 7)},
        atom_to_token=tuple(range(7)),
        metric_token_axes={"pae": (0, 1)},
    )
    challenge = replace(challenge, cases=(case,), schema=2)
    reference = deepcopy(output)
    reference["schema"] = 2
    matrix = np.arange(49, dtype=float).reshape(7, 7)
    for sample in reference["predictions"][case.id]:
        sample["metrics"]["pae"] = encoded(matrix)
    candidate = deepcopy(reference)
    order = list(case.permutations[1])
    for sample in candidate["predictions"][case.id]:
        sample["coordinates"] = np.asarray(sample["coordinates"])[order].tolist()
        sample["metrics"]["pae"] = encoded(matrix[np.ix_(order, order)])
    limits = Thresholds(metric_absolute={"confidence": 0.05, "pae": 0.001})
    assert compare(candidate, reference, challenge, limits)["passed"]
    candidate["predictions"][case.id][0]["metrics"]["pae"] = encoded(matrix[order])
    assert not compare(candidate, reference, challenge, limits)["passed"]


def test_token_topology_cannot_split_under_an_allowed_symmetry(case):
    with pytest.raises(ValueError, match="splits"):
        replace(case, atom_to_token=(0, 0, 1, 1, 2, 2, 3))


def test_sparse_pair_error_preserves_maximum_rmse_and_mean_absolute(case, challenge, output):
    case = replace(case, metric_shapes={"pae": (7, 7)})
    challenge = replace(challenge, cases=(case,))
    reference = deepcopy(output)
    for sample in reference["predictions"][case.id]:
        sample["metrics"] = {"pae": np.zeros((7, 7)).tolist()}
    candidate = deepcopy(reference)
    candidate["predictions"][case.id][0]["metrics"]["pae"][0][0] = 0.1
    report = compare(candidate, reference, challenge, Thresholds(metric_absolute={"pae": 0.5}))
    assert report["passed"]
    match = next(m for m in report["cases"][case.id]["matches"] if m["candidate"] == 0)
    assert match["metric_absolute"]["pae"] == pytest.approx(0.1)
    assert match["metric_rmse"]["pae"] == pytest.approx(0.1 / 7)
    assert match["metric_mean_absolute"]["pae"] == pytest.approx(0.1 / 49)
