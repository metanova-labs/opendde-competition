"""Unit tests for v4 unique-protein component pool & deterministic future-block selection (20 analogue + 20 random = 40 disjoint clusters)."""

from collections import Counter

from opendde_competition.component_pool import (
    AnalogueProteinEntry,
    ComponentPool,
    LigandEntry,
    ProteinEntry,
    select_disjoint_batch,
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


def _make_pool(n_analogue=48, n_random=60, n_ligands=60):
    sizes = ("small", "medium", "large")
    lsizes = ("fragment", "druglike", "large")
    analogue_proteins = tuple(
        AnalogueProteinEntry(
            protein_id=f"ana-{i:04d}",
            seq_cluster=f"cluster-a-{i:04d}",
            size_stratum=sizes[i % 3],
            fold_family=FOLDS[i % len(FOLDS)],
            sequence="A" * (100 + (i % 3) * 200),
            msa_digest=f"{i:064x}",
            analogue_smiles=f"CCC{'C' * (i % 10)}O",
            analogue_inchikey14=f"ANAKEY{i:08d}",
            excluded_inchikey14s=(f"NATKEY{i:08d}",),
        )
        for i in range(n_analogue)
    )
    random_proteins = tuple(
        ProteinEntry(
            protein_id=f"rnd-{i:04d}",
            # First 10 deliberately overlap analogue clusters to prove cross-stratum cluster disjointness!
            seq_cluster=f"cluster-a-{i:04d}" if i < 10 else f"cluster-r-{i:04d}",
            size_stratum=sizes[i % 3],
            fold_family=FOLDS[i % len(FOLDS)],
            sequence="M" * (100 + (i % 3) * 200),
            msa_digest=f"{1000 + i:064x}",
            excluded_inchikey14s=(f"RNATKEY{i:08d}",),
        )
        for i in range(n_random)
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
    return ComponentPool(
        release="pool-v4-disjoint-test",
        analogue_proteins=analogue_proteins,
        random_proteins=random_proteins,
        ligands=ligands,
    )


def test_disjoint_40_unique_protein_draw_is_deterministic_balanced_and_blind():
    pool = _make_pool()
    commit = "a" * 64
    block = "0x" + "1b" * 32

    draw1 = select_disjoint_batch(pool, commit, block, n_analogue=20, n_random=20, stage=1)
    draw2 = select_disjoint_batch(pool, commit, block, n_analogue=20, n_random=20, stage=1)
    stage2 = select_disjoint_batch(pool, commit, block, n_analogue=20, n_random=20, stage=2)

    assert draw1 == draw2
    assert draw1["nonce"] != stage2["nonce"]
    assert draw1["n_unique_proteins"] == 40
    assert draw1["n_complexes"] == 40

    audit = draw1["audit_jobs"]
    ana = [j for j in audit if j["pairing_type"] == "unseen_analogue"]
    rnd = [j for j in audit if j["pairing_type"] == "unseen_random"]
    assert len(ana) == 20 and len(rnd) == 20

    # All 40 complexes have 40 STRICTLY UNIQUE protein sequence clusters (zero sharing!)
    assert len({j["seq_cluster"] for j in audit}) == 40
    assert set(j["seq_cluster"] for j in ana).isdisjoint({j["seq_cluster"] for j in rnd})

    # Balanced across small/medium/large in both halves (7/7/6 each)
    assert sorted(Counter(j["size_stratum"] for j in ana).values()) == [6, 7, 7]
    assert sorted(Counter(j["size_stratum"] for j in rnd).values()) == [6, 7, 7]

    # All 8 fold families covered in both halves
    assert len(Counter(j["fold_family"] for j in ana)) == 8
    assert len(Counter(j["fold_family"] for j in rnd)) == 8

    # All 40 ligands have distinct InChIKey14
    assert len({j["ligand_inchikey14"] for j in audit}) == 40

    # Blind jobs leak ZERO PDB/protein IDs or analogue/random tags
    for bj in draw1["blind_jobs"]:
        assert set(bj.keys()) == {"id", "seed", "input"}
        assert bj["id"].startswith("case-")
        assert set(bj["input"].keys()) == {"sequence", "msa_digest", "ligand_smiles"}
