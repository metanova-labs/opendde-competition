import hashlib
import importlib.util
import io
import json
import tarfile
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "archive_study", Path(__file__).parents[1] / "scripts/archive_study.py"
)
archive = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archive)


def test_chunk_boundaries_preserve_complete_tar_stream(tmp_path):
    source = tmp_path / "data.json"
    source.write_text(json.dumps({"values": list(range(1000))}))
    sink = archive.Chunks(tmp_path, limit=1024)
    with tarfile.open(fileobj=sink, mode="w|") as stream:
        stream.add(source, arcname=source.name)
    sink.close()
    data = b""
    for row in sink.rows:
        chunk = (tmp_path / row["name"]).read_bytes()
        assert 0 < len(chunk) == row["bytes"] <= 1024
        assert hashlib.sha256(chunk).hexdigest() == row["sha256"]
        data += chunk
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as restored:
        assert restored.getnames() == ["data.json"]
        assert restored.extractfile("data.json").read() == source.read_bytes()


@pytest.mark.parametrize("case_specific", [False, True])
def test_inventory_excludes_code_secrets_and_incomplete_sessions(tmp_path, case_specific):
    prepared = tmp_path / "prepared"
    prepared.mkdir()
    (prepared / "cases.json").write_text('[{"id":"case"}]')
    session = {"id": "stock-0", "seeds": [42]}
    if case_specific:
        session.update(seeds=[7], case_seeds={"case": [42]})
    (prepared / "protocol.json").write_text(json.dumps({"sessions": [session]}))
    folder = tmp_path / "runs/stock-0"
    attempt = folder / "attempt-1"
    attempt.mkdir(parents=True)
    completed = {"status": "complete", "attempt": 1, "jobs_completed": 1}
    (folder / "complete.json").write_text(json.dumps(completed))
    (attempt / "session.json").write_text(json.dumps(completed))
    (attempt / "prediction.npz").write_bytes(b"model output")
    digest = hashlib.sha256(b"model output").hexdigest()
    receipt = {
        "case": "case",
        "round": 0,
        "seed": 42,
        "artifact": "prediction.npz",
        "artifact_sha256": digest,
    }
    (attempt / "prediction.result.json").write_text(json.dumps(receipt))
    derived = tmp_path / "serialized"
    derived.mkdir()
    (derived / (digest + ".npz")).write_bytes(b"structure output")
    (derived / (digest + ".json")).write_text(
        json.dumps(
            {"raw_sha256": digest, "sha256": hashlib.sha256(b"structure output").hexdigest()}
        )
    )
    (attempt / "credentials.json").write_text('{"key":"must not leave"}')
    (tmp_path / "private-source.py").write_text("private implementation")
    files = archive.inventory(tmp_path, "stock-0")
    assert len(files) == 8
    assert not any(p.name in {"credentials.json", "private-source.py"} for p in files)
    (attempt / "prediction.npz").write_bytes(b"changed")
    with pytest.raises(ValueError, match="prediction changed"):
        archive.inventory(tmp_path, "stock-0")
