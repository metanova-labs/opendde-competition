"""Register schema_version=3 cluster-annotated evaluation pools with the competition API."""

import gzip
import hashlib
import tempfile
from pathlib import Path

from .challenge import Case
from .codec import atomic_json, digest, dumps, loads


def iter_definitions(path):
    path = Path(path)
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as stream:
        if ".jsonl" in path.suffixes:
            for line in stream:
                yield loads(line)
        else:
            rows = loads(stream.read())
            if not isinstance(rows, list):
                raise ValueError("A pool needs a list or JSON Lines case definitions")
            yield from rows


def register_pool(api, definitions, expected_sha256, provenance, release, destination, progress=None):
    definitions = Path(definitions)
    with definitions.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != expected_sha256:
        raise ValueError("Dataset definitions differ from the pinned digest")

    entries = {}
    for row in iter_definitions(definitions):
        Case.from_dict(row)
        seq_cluster = row.get("seq_cluster")
        if not isinstance(seq_cluster, str) or not seq_cluster:
            raise ValueError(f"Pool case {row.get('id')!r} requires a non-empty seq_cluster")
        if row["id"] in entries:
            raise ValueError("Pool case identities must be unique")
        row_digest = digest(row)
        entries[row["id"]] = {
            "id": row["id"],
            "stratum": row["stratum"],
            "seq_cluster": seq_cluster,
            "input_digest": digest(row["model_input"]),
            "definition_digest": row_digest,
            "artifact": row_digest,
        }
        if len(entries) > 100000:
            raise ValueError("Pool exceeds the case limit")
    if not entries:
        raise ValueError("A pool needs at least one case")

    source = {
        "schema": 1,
        "release": release,
        "definitions_sha256": expected_sha256,
        "provenance": provenance,
    }
    manifest = {
        "schema_version": 3,
        "release": release,
        "source_manifest": digest(source),
        "cases": [entries[key] for key in sorted(entries)],
    }
    if len(dumps(manifest)) > 8 * 1024**2:
        raise ValueError("Pool index exceeds the API metadata limit")

    with tempfile.TemporaryDirectory(prefix="contest-pool-") as temporary:
        path = Path(temporary) / "artifact.json"
        path.write_bytes(dumps(source))
        if api.upload(path, "manifest") != digest(source):
            raise ValueError("API returned an unexpected source identity")
        seen = set()
        for index, row in enumerate(iter_definitions(definitions), 1):
            if row["id"] in seen or digest(row) != entries[row["id"]]["artifact"]:
                raise ValueError("Dataset changed during registration")
            seen.add(row["id"])
            path.write_bytes(dumps(row))
            if api.upload(path, "manifest") != entries[row["id"]]["artifact"]:
                raise ValueError("API returned an unexpected case identity")
            if progress:
                progress(index, len(entries))
        if seen != entries.keys():
            raise ValueError("Dataset changed during registration")

    receipt = api.request("POST", "/v1/pools", manifest, timeout=120)
    if receipt != {"digest": digest(manifest), "cases": len(entries)}:
        raise ValueError("API did not confirm the complete pool")
    atomic_json(Path(destination), {"manifest": manifest, "receipt": receipt})
    return receipt
