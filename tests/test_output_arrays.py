import base64
from copy import deepcopy
from dataclasses import replace

import numpy as np
import pytest

from opendde_competition.evaluator import array, validate_output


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
        validate_output(compact, replace(challenge, schema=1))
    compact["schema"] = 1
    with pytest.raises(ValueError, match="compact"):
        validate_output(compact, replace(challenge, schema=1))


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


def test_token_topology_cannot_split_under_an_allowed_symmetry(case):
    with pytest.raises(ValueError, match="splits"):
        replace(case, atom_to_token=(0, 0, 1, 1, 2, 2, 3))
