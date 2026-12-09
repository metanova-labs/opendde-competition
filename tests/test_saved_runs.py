import hashlib
from dataclasses import replace

import numpy as np
import pytest

from opendde_competition.codec import atomic_json
from opendde_competition.equivalence import EquivalencePolicy
from opendde_competition.worker import ApiEvaluator, SavedRun, execution_order


def test_saved_prediction_preserves_values_and_checks_the_uploaded_bytes(
    tmp_path, output, challenge, case
):
    other = replace(case, id="other")
    challenge = replace(challenge, cases=(case, other), seeds=(101, 203))
    output["predictions"][other.id] = output["predictions"][case.id]
    path = tmp_path / "output.json"
    atomic_json(path, output)
    saved = SavedRun(path, hashlib.sha256(path.read_bytes()).hexdigest(), 12.3, 45.6)
    selected = saved.samples(other, challenge)
    assert len(selected) == challenge.samples
    np.testing.assert_array_equal(selected[0][0], output["predictions"][other.id][0]["coordinates"])
    assert selected[0][1]["confidence"] == 0.8
    first = saved.output
    first["predictions"].clear()
    assert saved.output == output
    path.write_bytes(path.read_bytes().replace(b"0.8", b"0.9"))
    with pytest.raises(ValueError, match="changed before scoring"):
        saved.samples(case, challenge)


@pytest.mark.parametrize("reverse", (0, 1))
def test_common_seed_triples_are_adjacent_after_reference_calibration(challenge, reverse):
    policy = EquivalencePolicy({"a": 0.2}, {"a": (0.1, 1)}, calibration_calls=8)
    schedule = list(execution_order(8, 8, reverse))
    assert schedule[:8] == [("reference", i) for i in range(8)]
    assert schedule[-2:] == [("reference", 16), ("reference", 17)]
    for repeat in range(8):
        group = schedule[8 + 3 * repeat : 11 + 3 * repeat]
        assert {role for role, _ in group} == {"reference", "incumbent", "challenger"}
        assert (
            len(
                {
                    ApiEvaluator.replicate(challenge, role, index, 8, policy).seeds
                    for role, index in group
                }
            )
            == 1
        )
        pair = [role for role, _ in group if role != "reference"]
        assert pair == (
            ["challenger", "incumbent"] if (repeat + reverse) % 2 else ["incumbent", "challenger"]
        )
