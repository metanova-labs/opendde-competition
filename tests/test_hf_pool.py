"""Tests for Hugging Face component pool registration, OpenProteinSet MSA merging/caching, and on-the-fly challenge prep."""

import hashlib
import json

import httpx
import pytest

from opendde_competition.codec import digest
from opendde_competition.hf_pool import (
    fetch_openproteinset_msa,
    merge_a3ms,
    prepare_hf_challenge,
    register_hf_pool,
)


def test_register_hf_pool_downloads_verifies_and_registers_schema_v4(tmp_path):
    blobs = {
        "proteins": b"PAR1-proteins-fixture",
        "ligands": b"PAR1-ligands-fixture",
        "analogues": b"PAR1-analogues-fixture",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        for name, data in blobs.items():
            if request.url.path == f"/datasets/Metanova/OpenDDE-Eval-Pool/resolve/v1.0.0/data/{name}.parquet":
                return httpx.Response(200, content=data)
        return httpx.Response(404)

    uploaded = {}
    posted = []

    class FakeApi:
        def upload(self, path, kind):
            assert kind == "manifest"
            raw = path.read_bytes()
            sha = hashlib.sha256(raw).hexdigest()
            uploaded[sha] = raw
            return sha

        def request(self, method, path, body, timeout=None):
            assert method == "POST" and path == "/v1/pools"
            posted.append(body)
            return {"digest": digest(body), "schema_version": 4, "proteins": 10, "ligands": 20, "analogues": 5}

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        receipt = register_hf_pool(
            FakeApi(), "Metanova/OpenDDE-Eval-Pool", "v1.0.0", tmp_path / "receipt.json", client=client
        )

    assert receipt["schema_version"] == 4
    manifest = posted[0]
    assert manifest["schema_version"] == 4
    assert manifest["source"] == "Metanova/OpenDDE-Eval-Pool@v1.0.0"
    for name, raw in blobs.items():
        assert manifest["files"][name] == hashlib.sha256(raw).hexdigest()
    assert json.loads((tmp_path / "receipt.json").read_text())["manifest"] == manifest


def test_openproteinset_msa_merge_cache_and_sequence_verification(tmp_path):
    seq = "ACDEFGHIKL"
    a3m_1 = f">query\n{seq}\n>h1\nACDEFGHIKM\n>h2\nACDEaaaFGHIKV\n".encode()
    a3m_2 = f">query\n{seq}\n>h1_dup\nACDEFGHIKM\n>h3\nACDEFGHIKW\n".encode()
    a3m_3 = f">query\n{seq}\n>bad_len\nACDEF\n".encode()

    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if request.url.path.endswith("uniref90_hits.a3m"):
            return httpx.Response(200, content=a3m_1)
        if request.url.path.endswith("bfd_uniclust_hits.a3m"):
            return httpx.Response(200, content=a3m_2)
        if request.url.path.endswith("mgnify_hits.a3m"):
            return httpx.Response(200, content=a3m_3)
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        text1, sha1 = fetch_openproteinset_msa("1miv_A", seq, tmp_path / "msa", client=client)
        assert calls == 3
        assert ">query\nACDEFGHIKL\n" in text1
        assert "ACDEFGHIKM" in text1 and "ACDEFGHIKW" in text1 and "ACDEF\n" not in text1
        # Second call hits disk cache (0 HTTP calls)
        text2, sha2 = fetch_openproteinset_msa("1miv_A", seq, tmp_path / "msa", client=client)
        assert calls == 3 and text2 == text1 and sha2 == sha1

    with pytest.raises(ValueError, match="query sequence"):
        merge_a3ms([b">query\nWRONGSEQ\n>h1\nWRONGSEW\n"], seq)


def test_prepare_hf_challenge_embeds_msa_and_builds_manifest(tmp_path):
    selected = {
        "schema": 4,
        "nonce": "n" * 64,
        "samples": 1,
        "jobs": [
            {
                "id": "case-000",
                "seed": 12345,
                "protein_id": "1miv_A",
                "cluster": "cl-0",
                "size": "small",
                "pairing": "analogue",
                "sequence": "AAA",
                "smiles": "O=CO",
                "input_digest": "a" * 64,
            }
        ],
    }

    def fake_msa(pid, seq, cache_dir):
        return f">query\n{seq}\n>h1\nAAG\n", "b" * 64

    def fake_featurizer(jobs, workdir):
        return [
            {
                "id": jobs[0]["id"],
                "stratum": "small:analogue",
                "seq_cluster": "cl-0",
                "atoms": ["A:1:N", "A:1:CA", "A:1:C", "L:1:C1", "L:1:O1"],
                "elements": ["N", "C", "C", "C", "O"],
                "receptor": [0, 1, 2],
                "ligand": [3, 4],
                "pocket": [0, 1, 2],
                "permutations": [[0, 1, 2, 3, 4]],
                "bonds": [[3, 4, 0.8, 2.2]],
                "chirality": [],
                "chain_order": ["A", "L"],
                "atom_to_token": [0, 0, 0, 1, 2],
                "metric_shapes": {"atom_plddt": [5], "ptm": [], "iptm": [], "token_pair_pae": [3, 3], "token_pair_pde": [3, 3], "contact_probs": [3, 3]},
                "metric_atom_axes": {"atom_plddt": [0]},
                "metric_token_axes": {"token_pair_pae": [0, 1], "token_pair_pde": [0, 1], "contact_probs": [0, 1]},
            }
        ]

    challenge, manifest = prepare_hf_challenge(
        selected,
        schema=2,
        msa_cache=tmp_path / "msa",
        workdir=tmp_path / "work",
        featurizer=fake_featurizer,
        msa_fetcher=fake_msa,
    )
    assert len(challenge.cases) == 1
    assert challenge.cases[0].model_input["sequences"][0]["proteinChain"]["unpairedMsa"] == ">query\nAAA\n>h1\nAAG\n"
    assert manifest["challenge"]["jobs"][0]["msa_sha256"] == "b" * 64
    assert len(manifest["challenge"]["jobs"][0]["definition_digest"]) == 64
