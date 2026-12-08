import copy
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def selection(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    return importlib.import_module("select_equivalence")


def panel():
    return [
        {
            "comparisons": {
                kind: {"endpoint": {"upper": value, "reference_supported": True}}
                for kind, value in (("stock", 0.2), ("damage", 0.8))
            }
        }
        for _ in range(24)
    ]


def test_common_margin_counts_unsupported_cases_and_each_damage_control(selection):
    rows = panel()
    rows[0]["comparisons"]["stock"]["endpoint"]["reference_supported"] = False
    rows[1]["comparisons"]["damage"]["endpoint"]["upper"] = 0.1
    result = selection.separation(rows, ["stock", "damage"])
    assert result["margin"] == pytest.approx(0.5)
    assert result["passes"] == {"stock": 23, "damage": 1}
    rows[2]["comparisons"]["stock"]["endpoint"]["spread"] = {"status": "inconclusive"}
    assert selection.separation(rows, ["damage"])["margin"] is None


def test_no_separating_margin_when_damage_and_stock_overlap(selection):
    rows = panel()
    for row in rows:
        row["comparisons"]["damage"] = copy.deepcopy(row["comparisons"]["stock"])
    assert selection.separation(rows, ["damage"])["margin"] is None
    rows[0]["comparisons"].pop("damage")
    with pytest.raises(ValueError, match="Missing required"):
        selection.separation(rows, ["damage"])


def test_nonfinite_bounds_and_vacuous_margins_cannot_qualify(selection):
    rows = panel()
    rows[0]["comparisons"]["stock"]["endpoint"]["upper"] = float("nan")
    with pytest.raises(ValueError, match="finite nonnegative"):
        selection.separation(rows, ["damage"])
    for row in rows:
        row["comparisons"]["stock"]["endpoint"]["upper"] = selection.MAX_DISTANCE
    assert selection.separation(rows, ["damage"])["margin"] is None


def test_sample_separation_blocks_even_when_marginal_distance_passes(selection):
    rows = panel()
    rows[0]["comparisons"]["stock"]["endpoint"]["sample_separation"] = {"status": "fail"}
    rows[1]["comparisons"]["stock"]["endpoint"]["sample_separation"] = {"status": "inconclusive"}
    assert selection.separation(rows, ["damage"])["margin"] is None


def test_separation_grid_reassesses_bounds_without_changing_other_gates(selection):
    row = {
        "endpoint": {
            "upper": 0.2,
            "reference_supported": True,
            "sample_separation": {"status": "inconclusive", "lower": 0.005},
        }
    }
    assert selection.score(row, 0.001) == 0.2
    assert selection.score(row, 0.01) == float("inf")
    row["endpoint"]["spread"] = {"status": "inconclusive"}
    assert selection.score(row, 0.001) == float("inf")
    row["endpoint"].pop("spread")
    row["endpoint"]["sample_separation"]["lower"] = float("nan")
    assert selection.score(row, 0.001) == float("inf")


def test_calibration_reanalysis_cannot_relabel_holdout_or_change_collection(selection, monkeypatch):
    current = {name: "new" for name in ("equivalence.py", "runner.py", "validate_equivalence.py")}
    monkeypatch.setattr(selection, "sources", lambda: current)
    plan = {"partition": "calibration", "analysis_sources": current.copy()}
    assert selection.calibration_sources(plan, False)["changed"] == []
    plan["analysis_sources"]["equivalence.py"] = "original"
    with pytest.raises(ValueError, match="explicitly requested"):
        selection.calibration_sources(plan, False)
    assert selection.calibration_sources(plan, True)["changed"] == ["equivalence.py"]
    plan["analysis_sources"]["runner.py"] = "original"
    with pytest.raises(ValueError, match="collection and runtime"):
        selection.calibration_sources(plan, True)
    plan["partition"] = "validation"
    with pytest.raises(ValueError, match="original calibration"):
        selection.calibration_sources(plan, True)
