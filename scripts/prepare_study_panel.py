import argparse
import copy
import hashlib
import json
import os
from pathlib import Path

os.environ["OPENDDE_ROOT_DIR"] = "/assets"

import numpy as np
import rdkit
from opendde.data.core.ccd import get_component_rdkit_mol
from opendde.data.inference.featurizer import InferenceFeaturizer
from rdkit import Chem
from runner.batch_inference import build_predict_config


def chemistry(code, atoms, ligand):
    cached = get_component_rdkit_mol(code)
    if cached is None:
        raise ValueError("Ligand absent from pinned CCD cache")
    molecule = copy.deepcopy(cached)
    for name, index in molecule.atom_map.items():
        molecule.GetAtomWithIdx(index).SetProp("ccd_atom_name", name)
    Chem.SanitizeMol(molecule)
    molecule = Chem.RemoveHs(molecule)
    Chem.AssignStereochemistry(molecule, cleanIt=True, force=True)
    indices = {str(atoms.atom_name[i]): i for i in ligand}
    names = [atom.GetProp("ccd_atom_name") for atom in molecule.GetAtoms()]
    if len(names) != len(indices) or set(names) != set(indices):
        raise ValueError("Model ligand atoms differ from the complete chemical template")
    mapping = [indices[name] for name in names]
    matches = molecule.GetSubstructMatches(
        molecule, uniquify=False, useChirality=True, maxMatches=257
    )
    if not matches or len(matches) > 256:
        raise ValueError("Complete ligand symmetry group exceeds the explicit bound")
    permutations = []
    for match in sorted(set(matches)):
        permutation = list(range(len(atoms)))
        for source, target in enumerate(match):
            permutation[mapping[source]] = mapping[target]
        permutations.append(permutation)
    periodic = Chem.GetPeriodicTable()
    bonds = []
    for bond in molecule.GetBonds():
        a, b = bond.GetBeginAtom(), bond.GetEndAtom()
        radius = periodic.GetRcovalent(a.GetAtomicNum()) + periodic.GetRcovalent(b.GetAtomicNum())
        bonds.append([mapping[a.GetIdx()], mapping[b.GetIdx()], 0.7 * radius, 1.25 * radius])
    centers = dict(Chem.FindMolChiralCenters(molecule, includeUnassigned=False))
    inferred = Chem.Mol(molecule)
    Chem.AssignAtomChiralTagsFromStructure(
        inferred, confId=cached.ref_conf_id, replaceExistingTags=True
    )
    Chem.AssignStereochemistry(inferred, cleanIt=True, force=True)
    observed = dict(Chem.FindMolChiralCenters(inferred, includeUnassigned=False))
    if any(observed.get(index) != expected for index, expected in centers.items()):
        raise ValueError("CCD conformer chirality disagrees with chemical template")
    coordinates = molecule.GetConformer(cached.ref_conf_id).GetPositions()
    chirality = []
    for center in centers:
        neighbors = [atom.GetIdx() for atom in molecule.GetAtomWithIdx(center).GetNeighbors()][:3]
        if len(neighbors) != 3:
            raise ValueError("Unsupported stereocenter topology")
        volume = np.linalg.det(coordinates[neighbors] - coordinates[center])
        if abs(volume) < 0.1:
            raise ValueError("CCD stereocenter is nearly planar")
        chirality.append(
            [mapping[center], *[mapping[i] for i in neighbors], 1 if volume > 0 else -1]
        )
    return permutations, bonds, chirality, Chem.MolToSmiles(molecule, isomericSmiles=True)


def prepare(row, native, featurizer):
    job = {
        "name": row["system_id"],
        "modelSeeds": [101],
        "sequences": [
            {"proteinChain": {"sequence": row["chain_sequence"], "count": 1, "id": ["A"]}},
            {"ligand": {"ligand": "CCD_" + row["ligand_ccd_code"], "count": 1, "id": ["L"]}},
        ],
    }
    data, atoms = featurizer.featurize(job)
    atom_to_token = np.asarray(data["input_feature_dict"]["atom_to_token_idx"]).tolist()
    token_count = max(atom_to_token) + 1
    names = [
        f"{c}:{int(r)}:{a}"
        for c, r, a in zip(atoms.chain_id, atoms.res_id, atoms.atom_name, strict=True)
    ]
    receptor = np.flatnonzero(atoms.chain_id == "A").tolist()
    ligand = np.flatnonzero(atoms.chain_id == "L").tolist()
    if not receptor or not ligand or len(set(names)) != len(names):
        raise ValueError("Invalid model atom identities")
    permutations, bonds, chirality, smiles = chemistry(row["ligand_ccd_code"], atoms, ligand)
    experimental = native["atoms"]
    if any(names[index] not in experimental for index in ligand):
        raise ValueError("Experimental ligand has missing model atoms")
    observed = [i for i, name in enumerate(names) if name in experimental]
    if any(
        experimental[names[i]]["element"].upper() != str(atoms.element[i]).upper() for i in observed
    ):
        raise ValueError("Experimental and model elements disagree")
    observed_receptor = [i for i in receptor if names[i] in experimental]
    if len(observed_receptor) < 0.9 * len(receptor):
        raise ValueError("Experimental receptor atom coverage is below 90 percent")
    receptor_coordinates = np.asarray(
        [experimental[names[i]]["coordinates"] for i in observed_receptor]
    )
    ligand_coordinates = np.asarray([experimental[names[i]]["coordinates"] for i in ligand])
    near = np.any(
        np.sum((receptor_coordinates[:, None] - ligand_coordinates[None]) ** 2, axis=2) <= 36,
        axis=1,
    )
    residues = {
        int(atoms.res_id[i])
        for i, selected in zip(observed_receptor, near, strict=True)
        if selected
    }
    pocket = [i for i in receptor if int(atoms.res_id[i]) in residues]
    if len(residues) < 3:
        raise ValueError("Experimental complex lacks three contacting receptor residues")
    shapes = {
        key: []
        for key in ("plddt", "gpde", "ptm", "iptm", "ranking_score", "disorder", "has_clash")
    }
    chain_metrics = ("chain_gpde", "chain_ptm", "chain_iptm", "chain_plddt")
    pair_metrics = (
        "chain_pair_gpde",
        "chain_pair_iptm",
        "chain_pair_iptm_global",
        "chain_pair_plddt",
    )
    shapes.update({key: [2] for key in chain_metrics})
    shapes.update({key: [2, 2] for key in pair_metrics})
    shapes["atom_plddt"] = [len(atoms)]
    token_metrics = ("token_pair_pae", "token_pair_pde", "contact_probs")
    shapes.update({key: [token_count, token_count] for key in token_metrics})
    case = {
        "id": row["system_id"],
        "stratum": row["stratum"],
        "model_input": job,
        "atoms": names,
        "elements": atoms.element.tolist(),
        "receptor": receptor,
        "ligand": ligand,
        "pocket": pocket,
        "permutations": permutations,
        "metric_shapes": shapes,
        "bonds": bonds,
        "chirality": chirality,
        "metric_atom_axes": {"atom_plddt": [0]},
        "chain_order": ["A", "L"],
        "metric_chain_axes": {
            **{key: [0] for key in chain_metrics},
            **{key: [0, 1] for key in pair_metrics},
        },
        "atom_to_token": atom_to_token,
        "metric_token_axes": {key: [0, 1] for key in token_metrics},
    }
    truth = {
        "id": row["system_id"],
        "partition": row.get("partition", "pool"),
        "indices": observed,
        "coordinates": [experimental[names[i]]["coordinates"] for i in observed],
        "source_sha256": native["source_sha256"],
        "protein_atoms": len(receptor),
        "observed_protein_atoms": len(observed_receptor),
        "ligand_atoms": len(ligand),
        "symmetries": len(permutations),
        "stereocenters": len(chirality),
        "ccd_smiles": smiles,
    }
    return case, truth


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--jsonl", action="store_true")
    args = parser.parse_args()
    root = args.root
    output = args.output or root
    output.mkdir(parents=True, exist_ok=True)
    native_report = json.loads(
        (root / ("native.report.json" if args.jsonl else "native.json")).read_text()
    )
    native = {} if args.jsonl else {row["system_id"]: row for row in native_report["prepared"]}
    cases, truth, failures = [], [], list(native_report["failures"])
    config = build_predict_config(
        out_dir="/tmp/study",
        model_name="opendde_v2",
        use_msa=False,
        use_template=False,
        use_rna_msa=False,
        device="cpu",
    )
    featurizer = InferenceFeaturizer(config)
    candidates = {
        r["system_id"]: r for r in json.loads((root / "study-candidates.json").read_text())
    }

    def natives():
        if args.jsonl:
            with (root / "native.jsonl").open() as stream:
                for line in stream:
                    yield json.loads(line)
        else:
            yield from native.values()

    suffix, count = ("jsonl" if args.jsonl else "json"), 0
    with (
        (output / f"cases.{suffix}").open("w") as case_stream,
        (output / f"experimental.{suffix}").open("w") as truth_stream,
    ):
        for observed in natives():
            row = candidates[observed["system_id"]]
            try:
                case, reference = prepare(row, observed, featurizer)
                encoded_case = json.dumps(case, separators=(",", ":"), allow_nan=False) + "\n"
                encoded_truth = json.dumps(reference, separators=(",", ":"), allow_nan=False) + "\n"
            except Exception as error:
                failures.append(
                    {"system_id": row["system_id"], "reason": f"{type(error).__name__}: {error}"}
                )
                continue
            if args.jsonl:
                case_stream.write(encoded_case)
                truth_stream.write(encoded_truth)
            else:
                cases.append(case)
                truth.append(reference)
            count += 1
        if not args.jsonl:
            case_stream.write(json.dumps(cases, separators=(",", ":"), allow_nan=False) + "\n")
            truth_stream.write(json.dumps(truth, separators=(",", ":"), allow_nan=False) + "\n")

    def sha(path):
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    report = {
        "prepared": count,
        "failures": failures,
        "rdkit_version": rdkit.__version__,
        "case_sha256": sha(output / f"cases.{suffix}"),
        "experimental_sha256": sha(output / f"experimental.{suffix}"),
        "chemical_bounds_status": "covalent radius bounds are provisional diagnostics, not approved fidelity limits",
    }
    (output / "preparation.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
