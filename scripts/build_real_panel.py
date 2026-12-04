"""Build a small public calibration panel; never use this panel as a hidden contest pool."""

import hashlib
import itertools
import json
import os
import urllib.request
from pathlib import Path

os.environ["OPENDDE_ROOT_DIR"] = "/assets"

import numpy as np
from opendde.data.inference.featurizer import InferenceFeaturizer
from runner.batch_inference import build_predict_config

ROOT = Path("/panel")
ROOT.mkdir(exist_ok=True)


def fetch(path):
    with urllib.request.urlopen(
        "https://data.rcsb.org/rest/v1/core/" + path, timeout=30
    ) as response:
        raw = response.read()
    (ROOT / (path.replace("/", "-") + ".json")).write_bytes(raw)
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def main():
    conf = build_predict_config(
        out_dir="/tmp/panel",
        model_name="opendde_v2",
        use_msa=False,
        use_template=False,
        use_rna_msa=False,
        device="cpu",
    )
    featurizer = InferenceFeaturizer(conf)
    cases, provenance = [], []
    for pdb, ligand, ions in [("1AZM", "AZM", ["ZN"]), ("1FKJ", "FK5", [])]:
        entity, sha = fetch(f"polymer_entity/{pdb}/1")
        entry, entry_sha = fetch(f"entry/{pdb}")
        components = []
        for entity_id in entry["rcsb_entry_container_identifiers"].get(
            "non_polymer_entity_ids", []
        ):
            component, _ = fetch(f"nonpolymer_entity/{pdb}/{entity_id}")
            components.append(component["pdbx_entity_nonpoly"]["comp_id"])
        if ligand not in components:
            raise ValueError(f"Ligand {ligand} absent from {pdb}: {components}")
        sequence = "".join(entity["entity_poly"]["pdbx_seq_one_letter_code_can"].split())
        if not set(sequence) <= set("ACDEFGHIKLMNPQRSTVWY"):
            raise ValueError("Panel requires standard protein sequence")
        job = {
            "name": pdb.lower(),
            "modelSeeds": [101],
            "sequences": [
                {"proteinChain": {"sequence": sequence, "count": 1, "id": ["A"]}},
                {"ligand": {"ligand": "CCD_" + ligand, "count": 1, "id": ["L"]}},
                *[{"ion": {"ion": ion, "count": 1, "id": ["Z"]}} for ion in ions],
            ],
        }
        _, atoms = featurizer.featurize(job)
        n = len(atoms)
        names = [
            f"{c}:{int(r)}:{a}"
            for c, r, a in zip(atoms.chain_id, atoms.res_id, atoms.atom_name, strict=True)
        ]
        receptor = np.flatnonzero(atoms.chain_id == "A").tolist()
        ligand_indices = np.flatnonzero(atoms.chain_id == "L").tolist()
        if not receptor or not ligand_indices:
            raise ValueError(f"Unexpected featurizer chain IDs: {set(atoms.chain_id)}")
        ligand_set = set(ligand_indices)
        bond_rows = [
            (int(a), int(b), int(kind))
            for a, b, kind in atoms.bonds.as_array()
            if a in ligand_set and b in ligand_set
        ]
        bonds = [(a, b, 0.8, 2.2) for a, b, _ in bond_rows]
        adjacency = {i: [] for i in ligand_indices}
        for a, b, kind in bond_rows:
            adjacency[a].append((b, kind))
            adjacency[b].append((a, kind))
        terminal_groups = {}
        for i, neighbors in adjacency.items():
            if len(neighbors) == 1:
                terminal_groups.setdefault((neighbors[0], str(atoms.element[i])), []).append(i)
        symmetries = [list(range(n))]
        for group in terminal_groups.values():
            if len(group) > 1:
                expanded = []
                for previous, equivalent in itertools.product(
                    symmetries, itertools.permutations(group)
                ):
                    p = previous.copy()
                    for a, b in zip(group, equivalent, strict=True):
                        p[a] = b
                    expanded.append(p)
                symmetries = expanded
        chains = len(job["sequences"])
        shapes = {
            k: []
            for k in ("plddt", "gpde", "ptm", "iptm", "ranking_score", "disorder", "has_clash")
        }
        shapes.update(
            {k: [chains] for k in ("chain_gpde", "chain_ptm", "chain_iptm", "chain_plddt")}
        )
        shapes.update(
            {
                k: [chains, chains]
                for k in (
                    "chain_pair_gpde",
                    "chain_pair_iptm",
                    "chain_pair_iptm_global",
                    "chain_pair_plddt",
                )
            }
        )
        shapes["atom_plddt"] = [n]
        cases.append(
            {
                "id": pdb.lower(),
                "stratum": "medium" if len(sequence) > 200 else "small",
                "model_input": job,
                "atoms": names,
                "elements": atoms.element.tolist(),
                "receptor": receptor,
                "ligand": ligand_indices,
                "pocket": receptor,
                "permutations": symmetries,
                "metric_shapes": shapes,
                "bonds": bonds,
                "metric_atom_axes": {"atom_plddt": [0]},
            }
        )
        provenance.append(
            {
                "pdb": pdb,
                "ligand": ligand,
                "ions": ions,
                "sequence_length": len(sequence),
                "atoms": n,
                "ligand_atoms": len(ligand_indices),
                "symmetries": len(symmetries),
                "polymer_record_sha256": sha,
                "entry_record_sha256": entry_sha,
                "description": entity.get("rcsb_polymer_entity", {}).get("pdbx_description"),
            }
        )
    (ROOT / "cases.json").write_text(json.dumps(cases))
    (ROOT / "provenance.json").write_text(json.dumps(provenance, indent=2))
    print(json.dumps(provenance, indent=2))


if __name__ == "__main__":
    main()
