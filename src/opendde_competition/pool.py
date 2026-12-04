import gzip
import hashlib
import tempfile
from pathlib import Path

from .challenge import Case
from .codec import atomic_json, digest, dumps, loads


def register_pool(
    api, definitions, expected_sha256, provenance, release, destination, progress=None
):
    raw = Path(definitions).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("Dataset definitions differ from the pinned digest")
    rows = loads(gzip.decompress(raw) if Path(definitions).suffix == ".gz" else raw)
    if not isinstance(rows, list) or not 1 <= len(rows) <= 100000:
        raise ValueError("A pool needs a bounded nonempty list of case definitions")
    rows.sort(key=lambda row: row["id"])
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Pool case identities must be unique")
    for row in rows:
        Case.from_dict(row)
    source = {
        "schema": 1,
        "release": release,
        "definitions_sha256": expected_sha256,
        "provenance": provenance,
    }
    manifest = {
        "schema_version": 1,
        "release": release,
        "source_manifest": digest(source),
        "cases": [
            {
                "id": row["id"],
                "stratum": row["stratum"],
                "input_digest": digest(row["model_input"]),
                "definition_digest": digest(row),
                "artifact": digest(row),
            }
            for row in rows
        ],
    }
    if len(dumps(manifest)) > 2 * 1024**2:
        raise ValueError("Pool index exceeds the API metadata limit")
    with tempfile.TemporaryDirectory(prefix="contest-pool-") as temporary:
        path = Path(temporary) / "artifact.json"
        for index, row in enumerate([source, *rows]):
            path.write_bytes(dumps(row))
            if api.upload(path, "manifest") != digest(row):
                raise ValueError("API returned an unexpected case identity")
            if progress:
                progress(index, len(rows))
    receipt = api.request("POST", "/v1/pools", manifest, timeout=120)
    if receipt != {"digest": digest(manifest), "cases": len(rows)}:
        raise ValueError("API did not confirm the complete pool")
    atomic_json(Path(destination), {"manifest": manifest, "receipt": receipt})
    return receipt
