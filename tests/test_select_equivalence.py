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
