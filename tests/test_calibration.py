import copy
from dataclasses import replace

import numpy as np
import pytest

from opendde_competition.fidelity import Thresholds, compare
from opendde_competition.runner import DockerConfig, DockerRunner, RunFailure


def test_per_atom_confidence_follows_symmetry(case, challenge, output):
    case = replace(
        case, metric_shapes={"confidence": (), "atom": (7,)}, metric_atom_axes={"atom": (0,)}
    )
    challenge = replace(challenge, cases=(case,))
    for sample in output["predictions"]["case-a"]:
        sample["metrics"]["atom"] = list(range(7))
    candidate = copy.deepcopy(output)
    for sample in candidate["predictions"]["case-a"]:
        sample["coordinates"] = np.asarray(sample["coordinates"])[[0, 1, 2, 3, 4, 6, 5]].tolist()
        sample["metrics"]["atom"] = [0, 1, 2, 3, 4, 6, 5]
    limits = replace(Thresholds(), metric_absolute={"confidence": 0.05, "atom": 0.01})
    assert compare(candidate, output, challenge, limits)["passed"]


def test_same_worker_exclusive_across_state_directories(tmp_path):
    config = DockerConfig("sha256:" + "b" * 64)
    a, b = DockerRunner(config, tmp_path / "a"), DockerRunner(config, tmp_path / "b")
    with a.exclusive(), pytest.raises(RunFailure, match="owns"), b.exclusive():
        pass
