import argparse
import hashlib
import json
from pathlib import Path

import duckdb

FILTERS = [
    (
        "single_protein_single_ligand",
        "system_receptor_type='protein' AND system_num_protein_chains=1 AND system_num_ligand_chains=1 AND len(system_protein_chains_asym_id)=1",
    ),
    (
        "noncovalent_small_molecule",
        "ligand_is_proper IS TRUE AND ligand_is_ion IS FALSE AND ligand_is_artifact IS FALSE AND ligand_is_invalid IS FALSE AND ligand_is_covalent IS FALSE AND system_num_covalent_ligands=0 AND ligand__is_multi_residue IS FALSE",
    ),
    (
        "bounded_workload",
        "chain_length BETWEEN 50 AND 600 AND ligand_num_heavy_atoms BETWEEN 8 AND 100",
    ),
    (
        "standard_complete_sequence",
        "regexp_full_match(chain_sequence,'[ACDEFGHIKLMNPQRSTVWY]+') AND coalesce(len(chain_modified_residues),0)=0 AND chain_num_unresolved_residues<=0.05*chain_length",
    ),
    (
        "resolved_ligand",
        "ligand_num_unresolved_heavy_atoms=0 AND ligand_resolved_stereo_matches_template IS TRUE AND ligand_num_interacting_residues>=3",
    ),
    (
        "experimental_quality",
        "entry_resolution<=2.5 AND entry_pass_validation_criteria IS TRUE AND system_pass_validation_criteria IS TRUE",
    ),
    (
        "identified_chemistry_and_clusters",
        "ligand_ccd_code IS NOT NULL AND ligand_smiles IS NOT NULL AND protein_cluster IS NOT NULL AND ligand_cluster IS NOT NULL",
    ),
]


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def main():
    parser = argparse.ArgumentParser(
        description="Profile a pinned PLINDER release before preparing model inputs"
    )
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--omit-experimental-quality", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    output = args.output.resolve() if args.output else root
    if args.output:
        output.mkdir(parents=True, exist_ok=False)
    filters = [
        (name, condition)
        for name, condition in FILTERS
        if not (args.omit_experimental_quality and name == "experimental_quality")
    ]
    manifest = json.loads((root / "manifest.json").read_text())
    for item in manifest:
        path = root / item["path"]
        if path.parent != root:
            raise ValueError("Invalid dataset manifest path")
        with path.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        if checksum != item["sha256"]:
            raise ValueError("Dataset file does not match the pinned source manifest")
    db = duckdb.connect(
        config={
            "memory_limit": "4GB",
            "threads": 2,
            "temp_directory": str(output / ".spill"),
            "max_temp_directory_size": "2GB",
        }
    )
    for view, name in {
        "annotation": "annotation_table",
        "entries": "entry_metadata",
        "chains": "entry_chains",
        "sources": "entry_sources",
        "ligands": "ligand_clusters",
        "proteins": "protein_sequence_clusters",
    }.items():
        filename = str(root / f"{name}.parquet").replace("'", "''")
        db.sql(f"CREATE VIEW {view} AS SELECT * FROM read_parquet('{filename}')")
    db.sql("""CREATE TEMP TABLE joined AS
        SELECT a.*, e.entry_resolution,e.entry_release_date,e.entry_pass_validation_criteria,
               c.chain_sequence,c.chain_length,c.chain_num_unresolved_residues,c.chain_modified_residues,c.chain_auth_id,c.chain_asym_id AS receptor_asym_id,
               s.source_mmcif_major_revision,s.source_mmcif_minor_revision,
               p.representative_entry_pdb_id || ':' || p.representative_chain_asym_id AS protein_cluster,
               l.tanimoto_similarity_ecfp4_1024__50__ligand__set_cover AS ligand_cluster
        FROM annotation a
        LEFT JOIN entries e USING(entry_pdb_id)
        LEFT JOIN chains c ON c.entry_pdb_id=a.entry_pdb_id AND c.chain_asym_id=split_part(a.system_protein_chains_asym_id[1],'.',-1)
        LEFT JOIN sources s ON s.entry_pdb_id=a.entry_pdb_id
        LEFT JOIN proteins p ON p.entry_pdb_id=a.entry_pdb_id AND p.chain_asym_id=split_part(a.system_protein_chains_asym_id[1],'.',-1)
        LEFT JOIN ligands l ON l.ligand_id=a.ligand_id
    """)
    stages, predicates = [], []
    for name, condition in [("unfiltered", "TRUE"), *filters]:
        predicates.append(condition)
        row = db.sql(
            "SELECT count(*) AS ligand_rows,count(DISTINCT system_id) AS systems,count(DISTINCT entry_pdb_id) AS pdb_entries,count(DISTINCT chain_sequence) AS protein_sequences,count(DISTINCT ligand_smiles) AS ligand_smiles,count(DISTINCT protein_cluster) AS protein_clusters,count(DISTINCT ligand_cluster) AS ligand_clusters FROM joined WHERE "
            + " AND ".join(predicates)
        ).fetchall()[0]
        stages.append(
            dict(
                zip(
                    (
                        "ligand_rows",
                        "systems",
                        "pdb_entries",
                        "protein_sequences",
                        "ligand_smiles",
                        "protein_clusters",
                        "ligand_clusters",
                    ),
                    row,
                    strict=True,
                )
            )
            | {"stage": name}
        )
    where = " AND ".join(predicates)
    db.sql(f"""CREATE TEMP TABLE eligible AS SELECT *,
        sha256(chain_sequence || ':' || ligand_smiles) AS input_identity,
        CASE WHEN chain_length<=150 THEN 'small' WHEN chain_length<=300 THEN 'medium' ELSE 'large' END AS stratum
        FROM joined WHERE {where}
        QUALIFY row_number() OVER(PARTITION BY chain_sequence,ligand_smiles ORDER BY entry_resolution,system_id,ligand_id)=1
    """)
    columns = "system_id,ligand_id,entry_pdb_id,system_biounit_id,system_protein_chains_asym_id,receptor_asym_id,chain_auth_id,chain_sequence,chain_length,ligand_asym_id,ligand_instance,ligand_ccd_code,ligand_smiles,ligand_num_heavy_atoms,ligand_num_rot_bonds,entry_resolution,entry_release_date,protein_cluster,ligand_cluster,source_mmcif_major_revision,source_mmcif_minor_revision,input_identity,stratum"
    pool = (
        db.sql(f"SELECT {columns} FROM eligible ORDER BY system_id,ligand_id")
        .to_arrow_table()
        .to_pylist()
    )
    (output / "eligible.json").write_bytes(canonical(pool) + b"\n")
    profile = {
        "release": "2026-09",
        "source_manifest_sha256": hashlib.sha256(canonical(manifest)).hexdigest(),
        "filters": filters,
        "stages": stages,
        "deduplicated_candidates": len(pool),
        "pool_sha256": hashlib.sha256(canonical(pool)).hexdigest(),
        "strata": dict(
            db.sql(
                "SELECT stratum,count(*) FROM eligible GROUP BY stratum ORDER BY stratum"
            ).fetchall()
        ),
        "status": "metadata candidates; model preparation and source structure verification pending",
    }
    (output / "profile.json").write_text(json.dumps(profile, indent=2) + "\n")
    print(json.dumps(profile, indent=2))


if __name__ == "__main__":
    main()
