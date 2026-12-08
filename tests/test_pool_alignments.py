import importlib
from pathlib import Path

import pytest


def test_frozen_alignment_merge_preserves_insertions_and_rejects_wrong_query(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    alignments = importlib.import_module("fetch_pool_alignments")
    first = b">query\nACDE\n>hit\nACqDE\n"
    second = b">query2\nACDE\n>duplicate\nACqDE\n>other\nA-DE\n"
    merged, count = alignments.merge([first, second], "ACDE")
    assert count == 3
    assert merged == b">query\nACDE\n>hit\nACqDE\n>other\nA-DE\n"
    for bad in (b">query\nACDF\n", b">query\nACDE\n>bad\nABCDE\n"):
        with pytest.raises(ValueError):
            alignments.merge([first, bad], "ACDE")
    with pytest.raises(ValueError, match="lacks homologues"):
        alignments.merge([b">query\nACDE\n"], "ACDE")
