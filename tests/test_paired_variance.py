import importlib
from pathlib import Path

import numpy as np
import pytest


def test_paired_variance_separates_shift_from_seed_correlation(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    describe = importlib.import_module("summarize_paired_variance").describe
    values = np.array([[-1.0, -1.0], [0.0, 0.0], [1.0, 1.0]])
    shifted = describe(values, values + 10)
    assert shifted["reference_call_mean_rms_sd"] == 1
    assert shifted["same_seed_call_mean_rms_difference"] == 10
    assert shifted["between_process_mean_rms_shift"] == 10
    assert shifted["centered_pair_difference_rms_sd"] == 0
    assert shifted["paired_correlation"] == 1
    reversed_values = describe(values, -values)
    assert reversed_values["paired_correlation"] == -1
    assert reversed_values["same_seed_call_mean_rms_difference"] == pytest.approx((8 / 3) ** 0.5)
    assert reversed_values["centered_pair_difference_rms_sd"] == 2
