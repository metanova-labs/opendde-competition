import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("Bio", reason="Install the research dependency group")
pytest.importorskip("rdkit", reason="Install the research dependency group")

spec = importlib.util.spec_from_file_location(
    "panel_similarity", Path(__file__).parents[1] / "scripts/panel_similarity.py"
)
panel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(panel)


def test_sequence_identity_includes_gaps_and_reports_partial_coverage():
    sequence = "ACDEFGHIKLMNPQRSTVWY"
    exact = panel.sequence_metrics(sequence, sequence, panel.aligner("global"))
    assert exact["identity"] == exact["coverage_first"] == exact["coverage_second"] == 1
    global_result = panel.sequence_metrics(sequence, "WWW" + sequence, panel.aligner("global"))
    assert global_result["matches"] == len(sequence)
    assert global_result["identity"] == pytest.approx(len(sequence) / (len(sequence) + 3))
    local_result = panel.sequence_metrics(sequence, "WWW" + sequence, panel.aligner("local"))
    assert local_result["identity"] == 1
    assert local_result["coverage_second"] < 1


def test_chemical_order_invariance_and_stereochemical_difference():
    a, _ = panel.molecule("CCO")
    b, _ = panel.molecule("OCC")
    assert panel.DataStructs.TanimotoSimilarity(a[0], b[0]) == 1
    a, _ = panel.molecule("N[C@@H](C)C(=O)O")
    b, _ = panel.molecule("N[C@H](C)C(=O)O")
    assert panel.DataStructs.TanimotoSimilarity(a[0], b[0]) < 1
    assert panel.DataStructs.TanimotoSimilarity(a[1], b[1]) == 1


def test_empty_scaffolds_do_not_assert_shared_ring_systems():
    _, acyclic = panel.molecule("CCC")
    _, ring = panel.molecule("c1ccccc1")
    assert acyclic is None and ring is not None
