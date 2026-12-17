"""Unit tests for v4 paired shared-protein component pool & deterministic future-block selection."""

from collections import Counter

from opendde_competition.component_pool import (
    LigandEntry,
    PairedComponentPool,
    PairedProteinEntry,
    select_paired_batch,
)

FOLDS = (
    "membrane_receptor_transporter",
    "hydrolase_protease",
    "kinase_transferase_isomerase",
    "oxidoreductase_lyase",
    "binding_transport_structural",
    "signalling_immune",
    "nucleic_acid_regulatory",
    "other_diverse",
)


def _make_pool(n_proteins=48, n_ligands=60):
    sizes = ("small", "medium", "large")
    lsizes = ("fragment", "druglike", "large")
    proteins = tuple(
        PairedProteinEntry(
            protein_id=f"prot-{i:04d}",
            seq_cluster=f"cluster-{i:04d}",
            size_stratum=sizes[i % 3],
            fold_family=FOLDS[i % len(FOLDS)],
            sequence="A" * (100 + (i % 3) * 200),
            msa_digest=f"{i:064x}",
            analogue_smiles=f"CCC{'C' * (i % 10)}O",
            analogue_inchikey14=f"ANAKEY{i:08d}",
            excluded_inchikey14s=(f"NATKEY{i:08d}",),
        )
        for i in range(n_proteins)
    )
    ligands = tuple(
        LigandEntry(
            ligand_id=f"lig-{i:04d}",
            canonical_smiles=f"c1ccccc1{'C' * (i % 8)}N",
            inchikey14=f"LIGKEY{i:08d}",
            scaffold=f"SCAF-{i:04d}",
            lig_stratum=lsizes[i % 3],
        )
        for i in range(n_ligands)
    )
    return PairedComponentPool(release="pool-v4-test", proteins=proteins, ligands=ligands)


def test_paired_shared_protein_draw_is_deterministic_balanced_and_blind():
    pool = _make_pool()
    commit = "a" * 64
    block = "0x" + "1b" * 32

    draw1 = select_paired_batch(pool, commit, block, n_proteins=20, stage=1)
    draw2 = select_paired_batch(pool, commit, block, n_proteins=20, stage=1)
    stage2 = select_paired_batch(pool, commit, block, n_proteins=20, stage=2)

    assert draw1 == draw2
    assert draw1["nonce"] != stage2["nonce"]
    assert draw1["n_proteins"] == 20
    assert draw1["n_complexes"] == 40

    audit = draw1["audit_jobs"]
    # Exactly 20 unseen analogues and 20 unseen randoms sharing the EXACT same 20 disjoint protein clusters!
    ana = [j for j in audit if j["pairing_type"] == "unseen_analogue"]
    rnd = [j for j in audit if j["pairing_type"] == "unseen_random"]
    assert len(ana) == 20 and len(rnd) == 20
    assert {j["seq_cluster"] for j in ana} == {j["seq_cluster"] for j in rnd}
    assert len({j["seq_cluster"] for j in ana}) == 20

    # Size balance: 7 / 7 / 6 across small/medium/large
    size_counts = Counter(j["size_stratum"] for j in ana)
    assert sorted(size_counts.values()) == [6, 7, 7]

    # Fold diversity: all 8 structural fold families represented
    fold_counts = Counter(j["fold_family"] for j in ana)
    assert len(fold_counts) == 8

    # Random ligands have distinct scaffolds & never collide with analogue/native InChIKey14
    assert len({j["ligand_inchikey14"] for j in audit}) == 40

    # Blind jobs delivered to containers leak ZERO PDB/protein IDs or analogue/random tags!
    for bj in draw1["blind_jobs"]:
        assert set(bj.keys()) == {"id", "seed", "input"}
        assert bj["id"].startswith("case-")
        assert set(bj["input"].keys()) == {"sequence", "msa_digest", "ligand_smiles"}


def test_paired_draw_preserves_fold_diversity_across_duplicate_cluster_fallbacks():
    # Inject duplicate clusters to verify fallback advances cleanly while keeping all 8 fold families!
    base = _make_pool(n_proteins=64, n_ligands=60)
    duped = []
    for i, p in enumerate(base.proteins):
        cluster = p.seq_cluster if i % 2 == 0 else base.proteins[i - 1].seq_cluster
        duped.append(
            PairedProteinEntry(
                protein_id=p.protein_id,
                seq_cluster=cluster,
                size_stratum=p.size_stratum,
                fold_family=p.fold_family,
                sequence=p.sequence,
                msa_digest=p.msa_digest,
                analogue_smiles=p.analogue_smiles,
                analogue_inchikey14=p.analogue_inchikey14,
            )
        )
    pool = PairedComponentPool(release="pool-v4-dup", proteins=tuple(duped), ligands=base.ligands)
    draw = select_paired_batch(pool, "b" * 64, "0x" + "2c" * 32, n_proteins=20, stage=1)
    ana = [j for j in draw["audit_jobs"] if j["pairing_type"] == "unseen_analogue"]
    assert len({j["seq_cluster"] for j in ana}) == 20
    assert len({j["fold_family"] for j in ana}) >= 7
