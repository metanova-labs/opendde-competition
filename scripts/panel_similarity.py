import argparse
import gzip
import hashlib
import itertools
import json
from pathlib import Path

import Bio
import rdkit
from Bio import Align
from Bio.Align import substitution_matrices
from rdkit import Chem, DataStructs
from rdkit.Chem import rdFingerprintGenerator
from rdkit.Chem.Scaffolds import MurckoScaffold


def read(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def aligner(mode):
    return Align.PairwiseAligner(
        mode=mode,
        substitution_matrix=substitution_matrices.load("BLOSUM62"),
        open_gap_score=-10,
        extend_gap_score=-0.5,
    )


def sequence_metrics(first, second, algorithm):
    if not first or not second:
        raise ValueError("Sequence comparisons require two nonempty proteins")
    alignment = next(iter(algorithm.align(first, second)), None)
    if alignment is None:
        return {
            "identity": 0.0,
            "matches": 0,
            "columns": 0,
            "paired_residues": 0,
            "coverage_first": 0.0,
            "coverage_second": 0.0,
            "score": 0.0,
        }
    a, b = alignment[0], alignment[1]
    matches = sum(x == y and x != "-" for x, y in zip(a, b, strict=True))
    paired = sum(x != "-" and y != "-" for x, y in zip(a, b, strict=True))
    return {
        "identity": matches / len(a),
        "matches": matches,
        "columns": len(a),
        "paired_residues": paired,
        "coverage_first": paired / len(first),
        "coverage_second": paired / len(second),
        "score": float(alignment.score),
    }


def molecule(smiles):
    value = Chem.MolFromSmiles(smiles)
    if value is None:
        raise ValueError("Invalid model ligand SMILES")
    fingerprints = [
        rdFingerprintGenerator.GetMorganGenerator(
            radius=2, fpSize=1024, includeChirality=chirality
        ).GetFingerprint(value)
        for chirality in (True, False)
    ]
    scaffold = Chem.MolToSmiles(MurckoScaffold.GetScaffoldForMol(value))
    return fingerprints, scaffold or None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("panel", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cases = {row["id"]: row for row in read(args.panel / "cases.json.gz")}
    truth = {row["id"]: row for row in read(args.panel / "experimental.json.gz")}
    selected = {row["system_id"]: row for row in read(args.panel / "study-candidates.json")}
    molecules = {name: molecule(truth[name]["ccd_smiles"]) for name in cases}
    global_alignment, local_alignment = aligner("global"), aligner("local")
    rows = []
    for first, second in itertools.combinations(sorted(cases), 2):
        a, b = selected[first], selected[second]
        fingerprints_a, scaffold_a = molecules[first]
        fingerprints_b, scaffold_b = molecules[second]
        rows.append(
            {
                "first": first,
                "second": second,
                "first_partition": truth[first]["partition"],
                "second_partition": truth[second]["partition"],
                "same_protein_cluster": a["protein_cluster"] == b["protein_cluster"],
                "same_ligand_cluster": a["ligand_cluster"] == b["ligand_cluster"],
                "global": sequence_metrics(
                    a["chain_sequence"], b["chain_sequence"], global_alignment
                ),
                "local": sequence_metrics(
                    a["chain_sequence"], b["chain_sequence"], local_alignment
                ),
                "ligand_tanimoto_chiral": DataStructs.TanimotoSimilarity(
                    fingerprints_a[0], fingerprints_b[0]
                ),
                "ligand_tanimoto_achiral": DataStructs.TanimotoSimilarity(
                    fingerprints_a[1], fingerprints_b[1]
                ),
                "same_nonempty_scaffold": scaffold_a is not None and scaffold_a == scaffold_b,
            }
        )
    cross = [r for r in rows if r["first_partition"] != r["second_partition"]]
    summary = {
        "targets": len(cases),
        "all_pairs": len(rows),
        "cross_partition_pairs": len(cross),
        "cross_global_identity_max": max(r["global"]["identity"] for r in cross),
        "cross_ligand_tanimoto_chiral_max": max(r["ligand_tanimoto_chiral"] for r in cross),
        "cross_global_identity_at_least_40_percent": sum(
            r["global"]["identity"] >= 0.4 for r in cross
        ),
        "cross_local_identity_40_with_one_sequence_coverage_80": sum(
            r["local"]["identity"] >= 0.4
            and max(r["local"]["coverage_first"], r["local"]["coverage_second"]) >= 0.8
            for r in cross
        ),
        "cross_ligand_tanimoto_at_least_50_percent": sum(
            r["ligand_tanimoto_chiral"] >= 0.5 for r in cross
        ),
        "cross_same_nonempty_scaffold": sum(r["same_nonempty_scaffold"] for r in cross),
    }
    report = {
        "schema": 1,
        "prediction_outputs_examined": False,
        "versions": {"biopython": Bio.__version__, "rdkit": rdkit.__version__},
        "inputs": {
            name: hashlib.sha256((args.panel / name).read_bytes()).hexdigest()
            for name in ("cases.json.gz", "experimental.json.gz", "study-candidates.json")
        },
        "sequence_method": "Global and local BLOSUM62 alignments; gap open -10, extension -0.5; first optimal alignment; identity is exact matches divided by alignment columns including gaps; paired-residue coverage is reported for both full sequences.",
        "ligand_method": "Morgan radius 2, 1024 bits, Tanimoto with and without chirality; exact nonempty Murcko scaffold equality.",
        "interpretation": "Similarity diagnostics do not prove statistical independence. Inputs and chemical definitions only; validation prediction outputs remain reserved. Threshold counts are descriptive and do not remove or replace targets.",
        "summary": summary,
        "pairs": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, separators=(",", ":"), allow_nan=False) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
