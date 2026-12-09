import hashlib
import json
from dataclasses import asdict

import pytest

from opendde_competition.codec import digest
from opendde_competition.pool import register_pool


def test_pool_pins_experimental_objects_separately_from_submission_inputs(tmp_path, case, output):
    uploads = {}

    class Api:
        def upload(self, path, kind):
            value = json.loads(path.read_text())
            uploads[digest(value)] = value
            return digest(value)

        def request(self, method, path, manifest, **kwargs):
            assert (method, path) == ("POST", "/v1/pools")
            assert manifest["schema_version"] == 2
            entry = manifest["cases"][0]
            assert "coordinates" not in uploads[entry["artifact"]]
            native = uploads[entry["experimental"]]
            assert native["definition_digest"] == entry["definition_digest"]
            assert native["id"] == entry["id"]
            return {"digest": digest(manifest), "cases": 1}

    definitions, native = tmp_path / "cases.json", tmp_path / "native.json"
    definitions.write_text(json.dumps([asdict(case)]))
    truth = {
        "id": case.id,
        "source_sha256": "a" * 64,
        "indices": list(range(7)),
        "coordinates": output["predictions"][case.id][0]["coordinates"],
    }
    native.write_text(json.dumps([truth]))

    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    register_pool(
        Api(),
        definitions,
        sha(definitions),
        {},
        "test",
        tmp_path / "receipt.json",
        experimental=native,
        experimental_sha256=sha(native),
    )
    with pytest.raises(ValueError, match="pinned digest"):
        register_pool(
            Api(),
            definitions,
            sha(definitions),
            {},
            "test",
            tmp_path / "wrong.json",
            experimental=native,
            experimental_sha256="0" * 64,
        )
