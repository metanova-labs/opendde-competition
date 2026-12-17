"""Component-level pool and deterministic future-block paired shared-protein draw (v4).

Each round draws `n_proteins` (default 20 -> 40 complexes) distinct 30%-identity protein clusters
balanced across Small / Medium / Large and all 8 structural fold families (preserving diversity across
fallbacks). Each selected protein is paired BOTH with its unseen close structural analogue AND with a
diverse non-native random ligand (distinct Murcko scaffolds), shuffled together with all source IDs
and stratum tags stripped before delivery to submission containers.
"""

from __future__ import annotations

import hashlib
import hmac
from collections import defaultdict
from dataclasses import dataclass

from .codec import digest


@dataclass(frozen=True)
class PairedProteinEntry:
    protein_id: str
    seq_cluster: str
    size_stratum: str  # small | medium | large
    fold_family: str
    sequence: str
    msa_digest: str
    analogue_smiles: str
    analogue_inchikey14: str
    excluded_inchikey14s: tuple[str, ...] = ()  # native ligand(s) to avoid in random pairing

    def to_dict(self) -> dict:
        return {
            "protein_id": self.protein_id,
            "seq_cluster": self.seq_cluster,
            "size_stratum": self.size_stratum,
            "fold_family": self.fold_family,
            "sequence": self.sequence,
            "msa_digest": self.msa_digest,
            "analogue_smiles": self.analogue_smiles,
            "analogue_inchikey14": self.analogue_inchikey14,
            "excluded_inchikey14s": list(self.excluded_inchikey14s),
        }


@dataclass(frozen=True)
class LigandEntry:
    ligand_id: str
    canonical_smiles: str
    inchikey14: str
    scaffold: str
    lig_stratum: str  # fragment | druglike | large

    def to_dict(self) -> dict:
        return {
            "ligand_id": self.ligand_id,
            "canonical_smiles": self.canonical_smiles,
            "inchikey14": self.inchikey14,
            "scaffold": self.scaffold,
            "lig_stratum": self.lig_stratum,
        }


@dataclass(frozen=True)
class PairedComponentPool:
    release: str
    proteins: tuple[PairedProteinEntry, ...]
    ligands: tuple[LigandEntry, ...]

    def __post_init__(self):
        if not self.proteins or not self.ligands:
            raise ValueError("Component pool requires non-empty proteins and ligands")
        pids = [p.protein_id for p in self.proteins]
        if pids != sorted(set(pids)):
            raise ValueError("Protein entries must have unique sorted protein_id values")
        lids = [l.ligand_id for l in self.ligands]
        if lids != sorted(set(lids)):
            raise ValueError("Ligand entries must have unique sorted ligand_id values")

    @property
    def sha256(self) -> str:
        return digest(
            {
                "schema_version": 3,
                "release": self.release,
                "proteins": [p.to_dict() for p in self.proteins],
                "ligands": [l.to_dict() for l in self.ligands],
            }
        )


class _Stream:
    """Domain-separated deterministic PRNG stream matching opendde-competition-api selection."""

    def __init__(self, key: bytes, domain: str):
        self.key = hmac.new(key, domain.encode("utf-8"), hashlib.sha256).digest()
        self.counter = 0

    def next_u64(self) -> int:
        block = hmac.new(self.key, self.counter.to_bytes(8, "big"), hashlib.sha256).digest()
        self.counter += 1
        return int.from_bytes(block[:8], "big")

    def below(self, bound: int) -> int:
        if bound <= 0:
            raise ValueError("Positive bound required")
        limit = (1 << 64) - ((1 << 64) % bound)
        while True:
            v = self.next_u64()
            if v < limit:
                return v % bound

    def shuffle(self, items: list) -> None:
        for i in range(len(items) - 1, 0, -1):
            j = self.below(i + 1)
            items[i], items[j] = items[j], items[i]


def _round_robin_by_fold(entries: list[PairedProteinEntry], key: bytes, domain: str) -> list[PairedProteinEntry]:
    """Order entries round-robin across fold families so diversity is preserved even across fallbacks."""
    by_fold: dict[str, list[PairedProteinEntry]] = defaultdict(list)
    for e in entries:
        by_fold[e.fold_family].append(e)
    folds = sorted(by_fold)
    _Stream(key, domain + ":folds").shuffle(folds)
    for f in folds:
        _Stream(key, f"{domain}:fold:{f}").shuffle(by_fold[f])
    ordered = []
    while any(by_fold.values()):
        for f in folds:
            if by_fold[f]:
                ordered.append(by_fold[f].pop(0))
    return ordered


def select_paired_batch(
    pool: PairedComponentPool,
    commitment_sha256: str,
    block_hash: str,
    *,
    n_proteins: int = 20,
    stage: int = 1,
) -> dict:
    """Deterministically draw `n_proteins` disjoint diverse clusters x [analogue, random] = 2*n_proteins blind jobs."""
    if n_proteins < 1:
        raise ValueError("n_proteins must be positive")
    clean_hash = block_hash[2:] if block_hash.startswith("0x") else block_hash
    key = hashlib.sha256(
        b"opendde-competition/paired-draw/v3\x00"
        + f"stage:{stage}\x00".encode()
        + bytes.fromhex(commitment_sha256)
        + bytes.fromhex(clean_hash)
    ).digest()

    # 1. Select `n_proteins` distinct sequence clusters balanced across size strata & fold families
    by_size: dict[str, list[PairedProteinEntry]] = defaultdict(list)
    for p in pool.proteins:
        by_size[p.size_stratum].append(p)
    sizes = sorted(by_size)
    _Stream(key, "size-order").shuffle(sizes)
    ordered_by_size = {
        sz: _round_robin_by_fold(by_size[sz], key, f"size:{sz}") for sz in sizes
    }

    chosen_proteins: list[PairedProteinEntry] = []
    used_clusters: set[str] = set()
    used_analogue_iks: set[str] = set()
    # Balanced round-robin across size strata; advance within fold-diversified queue if cluster/analogue already used
    idx = 0
    while len(chosen_proteins) < n_proteins:
        progressed = False
        for _ in range(len(sizes)):
            sz = sizes[idx % len(sizes)]
            idx += 1
            queue = ordered_by_size[sz]
            while queue:
                cand = queue.pop(0)
                if cand.seq_cluster in used_clusters or cand.analogue_inchikey14 in used_analogue_iks:
                    continue
                used_clusters.add(cand.seq_cluster)
                used_analogue_iks.add(cand.analogue_inchikey14)
                chosen_proteins.append(cand)
                progressed = True
                break
            if len(chosen_proteins) >= n_proteins:
                break
        if not progressed:
            raise ValueError(
                f"Pool has only {len(chosen_proteins)} disjoint protein clusters; need {n_proteins}"
            )

    # 2. Select `n_proteins` diverse random ligands (distinct Murcko scaffolds, balanced across ligand sizes)
    lig_by_size: dict[str, list[LigandEntry]] = defaultdict(list)
    for lig in pool.ligands:
        lig_by_size[lig.lig_stratum].append(lig)
    lsizes = sorted(lig_by_size)
    _Stream(key, "lig-size-order").shuffle(lsizes)
    for lsz in lsizes:
        _Stream(key, f"lig-size:{lsz}").shuffle(lig_by_size[lsz])

    chosen_random_ligands: list[LigandEntry] = []
    used_scaffolds: set[str] = set()
    used_rand_iks: set[str] = set(used_analogue_iks)
    lidx = 0
    for prot in chosen_proteins:
        forbidden = set(prot.excluded_inchikey14s) | {prot.analogue_inchikey14}
        picked = None
        for _ in range(len(lsizes)):
            lsz = lsizes[lidx % len(lsizes)]
            lidx += 1
            q = lig_by_size[lsz]
            for pos, cand in enumerate(q):
                if (
                    cand.scaffold in used_scaffolds
                    or cand.inchikey14 in used_rand_iks
                    or cand.inchikey14 in forbidden
                ):
                    continue
                picked = q.pop(pos)
                break
            if picked is not None:
                break
        if picked is None:
            raise ValueError("Insufficient scaffold-diverse non-native ligands in component pool")
        used_scaffolds.add(picked.scaffold)
        used_rand_iks.add(picked.inchikey14)
        chosen_random_ligands.append(picked)

    # 3. Assemble 2*n_proteins paired jobs (each protein once with analogue, once with random ligand)
    raw_jobs = []
    for slot, (prot, rlig) in enumerate(zip(chosen_proteins, chosen_random_ligands, strict=True)):
        raw_jobs.append(
            {
                "pair_group": f"p{slot:02d}",
                "stratum": f"{prot.size_stratum}:analogue",
                "size_stratum": prot.size_stratum,
                "fold_family": prot.fold_family,
                "pairing_type": "unseen_analogue",
                "protein_id": prot.protein_id,
                "seq_cluster": prot.seq_cluster,
                "sequence": prot.sequence,
                "msa_digest": prot.msa_digest,
                "ligand_smiles": prot.analogue_smiles,
                "ligand_inchikey14": prot.analogue_inchikey14,
            }
        )
        raw_jobs.append(
            {
                "pair_group": f"p{slot:02d}",
                "stratum": f"{prot.size_stratum}:random",
                "size_stratum": prot.size_stratum,
                "fold_family": prot.fold_family,
                "pairing_type": "unseen_random",
                "protein_id": prot.protein_id,
                "seq_cluster": prot.seq_cluster,
                "sequence": prot.sequence,
                "msa_digest": prot.msa_digest,
                "ligand_smiles": rlig.canonical_smiles,
                "ligand_inchikey14": rlig.inchikey14,
            }
        )

    _Stream(key, "case-order").shuffle(raw_jobs)
    nonce = hashlib.sha256(b"nonce\x00" + key).hexdigest()

    # Assign blind opaque job IDs (job-00 .. job-39) so containers NEVER see PDB IDs or analogue/random labels!
    audit_jobs = []
    blind_jobs = []
    for idx_pos, item in enumerate(raw_jobs):
        blind_id = f"case-{idx_pos:03d}"
        seed = _Stream(key, f"seed:{blind_id}").below(2**31)
        input_payload = {
            "sequence": item["sequence"],
            "msa_digest": item["msa_digest"],
            "ligand_smiles": item["ligand_smiles"],
        }
        input_digest = digest(input_payload)
        audit_jobs.append(item | {"id": blind_id, "seed": seed, "input_digest": input_digest})
        blind_jobs.append(
            {
                "id": blind_id,
                "seed": seed,
                "input": input_payload,
            }
        )

    return {
        "schema": 3,
        "stage": stage,
        "pool": pool.sha256,
        "commitment": commitment_sha256,
        "nonce": nonce,
        "samples": 1,
        "n_proteins": n_proteins,
        "n_complexes": len(audit_jobs),
        "initial_timing_reverse": _Stream(key, "timing-order").below(2),
        "audit_jobs": audit_jobs,
        "blind_jobs": blind_jobs,
    }
