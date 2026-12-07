import importlib.util
import json
from pathlib import Path

import pytest

pytest.importorskip("boto3")
spec = importlib.util.spec_from_file_location(
    "research_archive", Path(__file__).parents[1] / "scripts/research_archive.py"
)
archive = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archive)


@pytest.mark.parametrize(
    "override",
    [
        {"name": "../escape"},
        {"name": ".."},
        {"sha256": "invalid"},
        {"bytes": 2**30 + 1},
        {"bytes": True},
        {"bytes": 0},
    ],
)
def test_archive_ticket_manifest_rejects_unsafe_or_unbounded_chunks(tmp_path, override):
    path = tmp_path / "manifest.json"
    path.write_text(
        json.dumps([{"name": "stock-0.part000", "sha256": "a" * 64, "bytes": 100} | override])
    )
    with pytest.raises(ValueError):
        archive.checked_manifest(path)


def test_repeated_content_cannot_have_conflicting_sizes(tmp_path):
    path = tmp_path / "manifest.json"
    rows = [
        {"name": f"part{i}", "sha256": "a" * 64, "bytes": size} for i, size in enumerate((10, 20))
    ]
    path.write_text(json.dumps(rows))
    with pytest.raises(ValueError):
        archive.checked_manifest(path)
    rows[1]["bytes"] = 10
    path.write_text(json.dumps(rows))
    assert archive.checked_manifest(path) == rows
