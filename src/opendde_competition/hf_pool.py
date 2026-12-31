"""Hugging Face component pool registration, OpenProteinSet MSA fetching, and on-the-fly CPU featurization."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import httpx

from .challenge import Case, Challenge
from .codec import atomic_json, digest

HF_FILES = ("proteins", "ligands", "analogues")
OPS_A3M_NAMES = ("uniref90_hits.a3m", "bfd_uniclust_hits.a3m", "mgnify_hits.a3m")
OPS_BASE_URL = "https://openfold.s3.amazonaws.com/pdb"
MAX_PARQUET_BYTES = 128 * 1024**2


def register_hf_pool(
    api,
    repo: str,
    revision: str,
    destination: Path | str,
    *,
    base_url: str = "https://huggingface.co",
    client: httpx.Client | None = None,
) -> dict:
    """Download the 3 pinned Parquet tables from Hugging Face, upload them as verified
    manifest artifacts, and register a schema_version=4 ComponentPool with the competition API."""
    if not repo or "/" not in repo or not revision:
        raise ValueError("Provide a Hugging Face dataset repo (org/name) and pinned revision/tag")
    owned = client is None
    http = client or httpx.Client(timeout=120, follow_redirects=True, trust_env=False)
    try:
        file_digests: dict[str, str] = {}
        with tempfile.TemporaryDirectory(prefix="opendde-hf-pool-") as tmp:
            for name in HF_FILES:
                url = f"{base_url.rstrip('/')}/datasets/{repo}/resolve/{revision}/data/{name}.parquet"
                local = Path(tmp) / f"{name}.parquet"
                hasher = hashlib.sha256()
                total = 0
                with http.stream("GET", url) as resp:
                    resp.raise_for_status()
                    with local.open("wb") as out:
                        for chunk in resp.iter_bytes():
                            total += len(chunk)
                            if total > MAX_PARQUET_BYTES:
                                raise ValueError(f"{name}.parquet exceeds size limit")
                            hasher.update(chunk)
                            out.write(chunk)
                sha = hasher.hexdigest()
                uploaded = api.upload(local, "manifest")
                if uploaded != sha:
                    raise ValueError(f"API returned unexpected SHA-256 for {name}.parquet")
                file_digests[name] = sha

        manifest = {
            "schema_version": 4,
            "release": revision,
            "source": f"{repo}@{revision}",
            "files": file_digests,
        }
        receipt = api.request("POST", "/v1/pools", manifest, timeout=120)
        if receipt.get("digest") != digest(manifest):
            raise ValueError("API did not confirm the complete component pool digest")
        atomic_json(Path(destination), {"manifest": manifest, "receipt": receipt})
        return receipt
    finally:
        if owned:
            http.close()


def _iter_a3m(raw: bytes):
    header = None
    seq: list[str] = []
    for line in raw.decode(errors="replace").replace("\x00", "").splitlines():
        if line.startswith("#"):
            continue
        if line.startswith(">"):
            if header is not None:
                yield header, "".join(seq)
            header = line
            seq = []
        elif line.strip():
            seq.append(line.strip())
    if header is not None:
        yield header, "".join(seq)


def merge_a3ms(raws: list[bytes], sequence: str) -> str:
    seen = {sequence}
    out = [">query", sequence]
    for raw in raws:
        rows = list(_iter_a3m(raw))
        if not rows or rows[0][1] != sequence:
            raise ValueError("OpenProteinSet MSA query sequence differs from committed protein")
        for header, aligned_seq in rows[1:]:
            if len("".join(c for c in aligned_seq if not c.islower() and c != ".")) != len(sequence):
                continue
            if aligned_seq not in seen:
                seen.add(aligned_seq)
                out.extend([header, aligned_seq])
    if len(seen) < 2:
        raise ValueError("Merged MSA contains no homologous sequences")
    return "\n".join(out) + "\n"


def fetch_openproteinset_msa(
    protein_id: str,
    sequence: str,
    cache_dir: Path,
    *,
    client: httpx.Client | None = None,
    base_url: str = OPS_BASE_URL,
) -> tuple[str, str]:
    """Fetch (or read cached) frozen OpenProteinSet A3M alignment, verifying exact query sequence."""
    cache_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    cached = cache_dir / f"{protein_id}.a3m"
    if cached.exists():
        text = cached.read_text()
        first = list(_iter_a3m(text.encode()))
        if first and first[0][1] == sequence:
            return text, hashlib.sha256(text.encode()).hexdigest()

    owned = client is None
    http = client or httpx.Client(timeout=60, follow_redirects=False, trust_env=False)
    try:
        raws = []
        for name in OPS_A3M_NAMES:
            url = f"{base_url.rstrip('/')}/{protein_id}/a3m/{name}"
            resp = http.get(url)
            if resp.status_code == 404:
                continue
            resp.raise_for_status()
            raws.append(resp.content)
        merged = merge_a3ms(raws, sequence)
        tmp = cache_dir / f".{protein_id}.{os.getpid()}.tmp"
        tmp.write_text(merged)
        tmp.replace(cached)
        return merged, hashlib.sha256(merged.encode()).hexdigest()
    finally:
        if owned:
            http.close()


_CONTAINER_FEATURIZE_SCRIPT = r"""
import json, os
from collections import Counter
from pathlib import Path

os.environ["OPENDDE_ROOT_DIR"] = "/assets/opendde"

import numpy as np
from rdkit import Chem
from rdkit.Chem import AllChem
from opendde.data.inference.featurizer import InferenceFeaturizer
from runner.batch_inference import build_predict_config

jobs = json.loads(Path("/work/jobs.json").read_text())
cfg = build_predict_config(
    out_dir="/tmp/feat", model_name="opendde_v2",
    use_msa=False, use_template=False, use_rna_msa=False, device="cpu",
)
featurizer = InferenceFeaturizer(cfg)
pt = Chem.GetPeriodicTable()
out = []
for job in jobs:
    model_input = {
        "name": job["id"],
        "sequences": [
            {"proteinChain": {"sequence": job["sequence"], "count": 1, "id": ["A"]}},
            {"ligand": {"ligand": job["smiles"], "count": 1, "id": ["L"]}},
        ],
    }
    data, atoms = featurizer.featurize(model_input)
    n = len(atoms)
    names = [f"{c}:{int(r)}:{a}" for c, r, a in zip(atoms.chain_id, atoms.res_id, atoms.atom_name, strict=True)]
    receptor = np.flatnonzero(atoms.chain_id == "A").tolist()
    ligand = np.flatnonzero(atoms.chain_id == "L").tolist()

    mol = Chem.MolFromSmiles(job["smiles"])
    if mol is None or mol.GetNumHeavyAtoms() != len(ligand):
        raise ValueError(f"Ligand atom count mismatch for {job['id']}")
    counter = Counter()
    rdkit_names = []
    for a in mol.GetAtoms():
        e = a.GetSymbol().upper()
        counter[e] += 1
        rdkit_names.append(f"{e}{counter[e]}")
    lig_by_name = {str(atoms.atom_name[i]): int(i) for i in ligand}
    if set(rdkit_names) != set(lig_by_name):
        raise ValueError(f"Ligand atom identity mismatch for {job['id']}")
    mapping = [lig_by_name[rn] for rn in rdkit_names]

    bonds = []
    for b in mol.GetBonds():
        radius = pt.GetRcovalent(b.GetBeginAtom().GetAtomicNum()) + pt.GetRcovalent(b.GetEndAtom().GetAtomicNum())
        bonds.append([mapping[b.GetBeginAtomIdx()], mapping[b.GetEndAtomIdx()], round(0.7 * radius, 4), round(1.25 * radius, 4)])

    matches = mol.GetSubstructMatches(mol, uniquify=False, useChirality=True, maxMatches=257)
    if not matches or len(matches) > 256:
        raise ValueError(f"Ligand symmetry exceeds 256 for {job['id']}")
    perms = []
    for match in sorted(set(matches)):
        p = list(range(n))
        for src_i, dst_i in enumerate(match):
            p[mapping[src_i]] = mapping[dst_i]
        perms.append(p)

    # Derive exact 3D tetrahedral determinant signs from a stereochemistry-verified ETKDGv3 conformer
    chirality = []
    expected_chiral = {
        idx: tag for idx, tag in Chem.FindMolChiralCenters(mol, includeUnassigned=False) if tag in ("R", "S")
    }
    if expected_chiral:
        m3d = Chem.AddHs(mol)
        params = AllChem.ETKDGv3()
        params.randomSeed = 42
        params.useRandomCoords = True
        if AllChem.EmbedMolecule(m3d, params) == 0:
            Chem.AssignStereochemistryFrom3D(m3d)
            actual = {
                idx: tag for idx, tag in Chem.FindMolChiralCenters(m3d, includeUnassigned=False) if tag in ("R", "S")
            }
            conf = m3d.GetConformer()
            for center_idx, tag in sorted(expected_chiral.items()):
                if actual.get(center_idx) != tag:
                    continue
                nbrs = [nb.GetIdx() for nb in mol.GetAtomWithIdx(center_idx).GetNeighbors()]
                if len(nbrs) < 3:
                    continue
                pa = np.array(conf.GetAtomPosition(center_idx), dtype=float)
                pb = np.array(conf.GetAtomPosition(nbrs[0]), dtype=float)
                pc = np.array(conf.GetAtomPosition(nbrs[1]), dtype=float)
                pd = np.array(conf.GetAtomPosition(nbrs[2]), dtype=float)
                vol = float(np.linalg.det(np.stack([pb - pa, pc - pa, pd - pa])))
                if abs(vol) > 0.05:
                    chirality.append([
                        mapping[center_idx], mapping[nbrs[0]], mapping[nbrs[1]], mapping[nbrs[2]],
                        1 if vol > 0 else -1,
                    ])

    atom_to_token = data["input_feature_dict"]["atom_to_token_idx"].detach().cpu().numpy().astype(int).tolist()
    n_tok = max(atom_to_token) + 1
    ca = [i for i in receptor if str(atoms.atom_name[i]) == "CA"]
    pocket = ca[: min(len(ca), 128)] if len(ca) >= 3 else receptor[: min(len(receptor), 128)]
    out.append({
        "id": job["id"],
        "stratum": f"{job['size']}:{job['pairing']}",
        "seq_cluster": job["cluster"],
        "atoms": names,
        "elements": [str(e) for e in atoms.element.tolist()],
        "receptor": receptor,
        "ligand": ligand,
        "pocket": pocket,
        "permutations": perms,
        "bonds": bonds,
        "chirality": chirality,
        "chain_order": ["A", "L"],
        "atom_to_token": atom_to_token,
        "metric_shapes": {
            "atom_plddt": [n],
            "ptm": [],
            "iptm": [],
            "token_pair_pae": [n_tok, n_tok],
            "token_pair_pde": [n_tok, n_tok],
            "contact_probs": [n_tok, n_tok],
        },
        "metric_atom_axes": {"atom_plddt": [0]},
        "metric_token_axes": {
            "token_pair_pae": [0, 1],
            "token_pair_pde": [0, 1],
            "contact_probs": [0, 1],
        },
    })
Path("/work/cases.json").write_text(json.dumps(out))
"""


def featurize_with_docker(docker_config, jobs: list[dict], workdir: Path) -> list[dict]:
    """Run OpenDDE's exact CPU InferenceFeaturizer inside the pinned Docker image (no network, no GPU)."""
    workdir.mkdir(parents=True, exist_ok=True, mode=0o700)
    (workdir / "jobs.json").write_text(json.dumps(jobs))
    (workdir / "run_feat.py").write_text(_CONTAINER_FEATURIZE_SCRIPT)
    argv = [
        "docker", "run", "--rm",
        "--user", "0:0",
        "--network", "none",
        "--read-only",
        "--env", "OPENDDE_ROOT_DIR=/assets/opendde",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=2g",
        "--volume", f"{workdir.resolve()}:/work:rw",
    ]
    for source, target in docker_config.assets:
        argv += ["--volume", f"{Path(source).resolve()}:{target}:ro"]
    argv += [docker_config.image, "/opt/python/current/bin/python", "/work/run_feat.py"]
    subprocess.run(argv, check=True, timeout=600)
    return json.loads((workdir / "cases.json").read_text())


def prepare_hf_challenge(
    selected: dict,
    *,
    schema: int,
    msa_cache: Path,
    workdir: Path,
    featurizer,
    msa_fetcher=fetch_openproteinset_msa,
) -> tuple[Challenge, dict]:
    """Fetch frozen OpenProteinSet MSAs and featurize the drawn schema=4 jobs on the fly."""
    jobs = selected["jobs"]
    msa_by_id: dict[str, tuple[str, str]] = {}
    for row in jobs:
        msa_by_id[row["id"]] = msa_fetcher(row["protein_id"], row["sequence"], msa_cache)

    featurized = featurizer(jobs, workdir / "featurize")
    if len(featurized) != len(jobs):
        raise ValueError("Featurizer output count differs from drawn jobs")

    cases = []
    manifest_jobs = []
    for row, topo in zip(jobs, featurized, strict=True):
        if topo["id"] != row["id"]:
            raise ValueError("Featurizer reordered drawn cases")
        msa_text, msa_sha = msa_by_id[row["id"]]
        model_input = {
            "name": row["id"],
            "sequences": [
                {
                    "proteinChain": {
                        "sequence": row["sequence"],
                        "count": 1,
                        "id": ["A"],
                        "unpairedMsa": msa_text,
                        "pairedMsa": f">query\n{row['sequence']}\n",
                    }
                },
                {
                    "ligand": {
                        "ligand": row["smiles"],
                        "count": 1,
                        "id": ["L"],
                    }
                },
            ],
        }
        full_def = dict(topo) | {"model_input": model_input}
        cases.append(Case.from_dict(full_def))
        manifest_jobs.append(
            {
                "id": row["id"],
                "seed": row["seed"],
                "input_digest": row["input_digest"],
                "msa_sha256": msa_sha,
                "definition_digest": digest(topo),
            }
        )

    challenge = Challenge(
        tuple(cases),
        selected["samples"],
        tuple(row["seed"] for row in jobs),
        selected["nonce"],
        schema=schema,
    )
    manifest = {
        "challenge": {
            "schema": challenge.schema,
            "nonce": challenge.nonce,
            "samples": challenge.samples,
            "jobs": manifest_jobs,
        }
    }
    return challenge, manifest
