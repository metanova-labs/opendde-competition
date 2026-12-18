"""Component-level pool and deterministic future-block disjoint draw (v4).

Each round draws `n_analogue` (default 20) unseen structural-analogue complexes + `n_random` (default 20)
unseen random-pair complexes across `n_analogue + n_random` (default 40) STRICTLY DISJOINT 30%-identity
protein clusters, balanced across Small / Medium / Large and all 8 structural fold families (preserving
diversity across fallbacks). All source IDs and stratum tags are stripped before container delivery.
"""

from __future__ import annotations

import hashlib
import hmac
from collections import defaultdict
from dataclasses import dataclass

from .codec import digest


@dataclass(frozen=True)
class ProteinEntry:
    protein_id: str
    seq_cluster: str
    size_stratum: str  # small | medium | large
    fold_family: str
    sequence: str
    msa_digest: str
    excluded_inchikey14s: tuple[str, ...] = ()  # native ligand(s) to avoid in random pairing

    def to_dict(self) -> dict:
        return {
            "protein_id": self.protein_id,
            "seq_cluster": self.seq_cluster,
            "size_stratum": self.size_stratum,
            "fold_family": self.fold_family,
            "sequence": self.sequence,
            "msa_digest": self.msa_digest,
            "excluded_inchikey14s": list(self.excluded_inchikey14s),
        }


@dataclass(frozen=True)
class AnalogueProteinEntry(ProteinEntry):
    analogue_smiles: str = ""
    analogue_inchikey14: str = ""

    def __post_init__(self):
        if not self.analogue_smiles or not self.analogue_inchikey14:
            raise ValueError("AnalogueProteinEntry requires analogue_smiles and analogue_inchikey14")

    def to_dict(self) -> dict:
        return super().to_dict() | {
            "analogue_smiles": self.analogue_smiles,
            "analogue_inchikey14": self.analogue_inchikey14,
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
class ComponentPool:
    release: str
    analogue_proteins: tuple[AnalogueProteinEntry, ...]
    random_proteins: tuple[ProteinEntry, ...]
    ligands: tuple[LigandEntry, ...]

    def __post_init__(self):
        if not self.analogue_proteins or not self.random_proteins or not self.ligands:
            raise ValueError("Component pool requires non-empty analogue_proteins, random_proteins, and ligands")
        for label, seq in (
            ("analogue_proteins", [p.protein_id for p in self.analogue_proteins]),
            ("random_proteins", [p.protein_id for p in self.random_proteins]),
            ("ligands", [l.ligand_id for l in self.ligands]),
        ):
            if seq != sorted(set(seq)):
                raise ValueError(f"{label} entries must have unique sorted IDs")

    @property
    def sha256(self) -> str:
        return digest(
            {
                "schema_version": 3,
                "release": self.release,
                "analogue_proteins": [p.to_dict() for p in self.analogue_proteins],
                "random_proteins": [p.to_dict() for p in self.random_proteins],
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


def _round_robin_by_fold(entries: list, key: bytes, domain: str) -> list:
    """Order entries round-robin across fold families so diversity is preserved even across fallbacks."""
    by_fold: dict[str, list] = defaultdict(list)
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


def _draw_disjoint_proteins(
    entries: tuple,
    count: int,
    used_clusters: set[str],
    used_iks: set[str],
    key: bytes,
    domain: str,
    *,
    check_analogue_ik: bool = False,
) -> list:
    by_size: dict[str, list] = defaultdict(list)
    for p in entries:
        by_size[p.size_stratum].append(p)
    sizes = sorted(by_size)
    _Stream(key, domain + ":size-order").shuffle(sizes)
    queues = {sz: _round_robin_by_fold(by_size[sz], key, f"{domain}:size:{sz}") for sz in sizes}

    chosen = []
    idx = 0
    while len(chosen) < count:
        progressed = False
        for _ in range(len(sizes)):
            sz = sizes[idx % len(sizes)]
            idx += 1
            q = queues[sz]
            while q:
                cand = q.pop(0)
                if cand.seq_cluster in used_clusters:
                    continue
                if check_analogue_ik and cand.analogue_inchikey14 in used_iks:
                    continue
                used_clusters.add(cand.seq_cluster)
                if check_analogue_ik:
                    used_iks.add(cand.analogue_inchikey14)
                chosen.append(cand)
                progressed = True
                break
            if len(chosen) >= count:
                break
        if not progressed:
            raise ValueError(
                f"Pool has only {len(chosen)} disjoint protein clusters for {domain}; need {count}"
            )
    return chosen


def select_disjoint_batch(
    pool: ComponentPool,
    commitment_sha256: str,
    block_hash: str,
    *,
    n_analogue: int = 20,
    n_random: int = 20,
    stage: int = 1,
) -> dict:
    """Deterministically draw `n_analogue` + `n_random` (default 40) complexes across strictly disjoint protein clusters."""
    if n_analogue < 1 or n_random < 1:
        raise ValueError("Both n_analogue and n_random must be positive")
    clean_hash = block_hash[2:] if block_hash.startswith("0x") else block_hash
    key = hashlib.sha256(
        b"opendde-competition/disjoint-draw/v3\x00"
        + f"stage:{stage}\x00".encode()
        + bytes.fromhex(commitment_sha256)
        + bytes.fromhex(clean_hash)
    ).digest()

    used_clusters: set[str] = set()
    used_iks: set[str] = set()

    # 1. Draw `n_analogue` disjoint protein clusters (balanced across size & 8 fold families)
    chosen_analogue = _draw_disjoint_proteins(
        pool.analogue_proteins, n_analogue, used_clusters, used_iks, key, "analogue", check_analogue_ik=True
    )

    # 2. Draw `n_random` MORE strictly disjoint protein clusters (disjoint from analogue clusters too!)
    chosen_random_proteins = _draw_disjoint_proteins(
        pool.random_proteins, n_random, used_clusters, used_iks, key, "random", check_analogue_ik=False
    )

    # 3. Draw `n_random` diverse non-native ligands (distinct Murcko scaffolds, balanced across ligand sizes)
    lig_by_size: dict[str, list[LigandEntry]] = defaultdict(list)
    for lig in pool.ligands:
        lig_by_size[lig.lig_stratum].append(lig)
    lsizes = sorted(lig_by_size)
    _Stream(key, "lig-size-order").shuffle(lsizes)
    for lsz in lsizes:
        _Stream(key, f"lig-size:{lsz}").shuffle(lig_by_size[lsz])

    chosen_random_ligands: list[LigandEntry] = []
    used_scaffolds: set[str] = set()
    lidx = 0
    for prot in chosen_random_proteins:
        forbidden = set(prot.excluded_inchikey14s)
        picked = None
        for _ in range(len(lsizes)):
            lsz = lsizes[lidx % len(lsizes)]
            lidx += 1
            q = lig_by_size[lsz]
            for pos, cand in enumerate(q):
                if (
                    cand.scaffold in used_scaffolds
                    or cand.inchikey14 in used_iks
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
        used_iks.add(picked.inchikey14)
        chosen_random_ligands.append(picked)

    # 4. Assemble 40 strictly unique-protein complexes (20 analogue + 20 random), shuffle & blind!
    raw_jobs = []
    for prot in chosen_analogue:
        raw_jobs.append(
            {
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
    for prot, rlig in zip(chosen_random_proteins, chosen_random_ligands, strict=True):
        raw_jobs.append(
            {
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
        blind_jobs.append({"id": blind_id, "seed": seed, "input": input_payload})

    return {
        "schema": 3,
        "stage": stage,
        "pool": pool.sha256,
        "commitment": commitment_sha256,
        "nonce": nonce,
        "samples": 1,
        "n_analogue": n_analogue,
        "n_random": n_random,
        "n_unique_proteins": n_analogue + n_random,
        "n_complexes": len(audit_jobs),
        "initial_timing_reverse": _Stream(key, "timing-order").below(2),
        "audit_jobs": audit_jobs,
        "blind_jobs": blind_jobs,
    }
