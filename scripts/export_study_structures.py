"""Derive stock-serialized coordinates from preserved raw predictions, without inference."""

import argparse
import hashlib
import inspect
import json
import os
from pathlib import Path

os.environ["OPENDDE_ROOT_DIR"] = "/assets"


def main():
    import numpy as np
    import torch
    from biotite.structure.io.pdbx import CIFFile, get_structure
    from opendde.data.inference.featurizer import InferenceFeaturizer
    from opendde.data.utils import _repair_terminal_oxt_coordinates, save_structure_cif
    from opendde.utils.seed import seed_everything
    from runner.batch_inference import build_predict_config

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--case")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    cases = {r["id"]: r for r in json.loads((args.root / "prepared/cases.json").read_text())}
    config = build_predict_config(
        out_dir="/tmp/export",
        model_name="opendde_v2",
        device="cpu",
        use_msa=False,
        use_template=False,
        use_rna_msa=False,
    )
    featurizer = InferenceFeaturizer(config)
    function_sha = hashlib.sha256(
        inspect.getsource(_repair_terminal_oxt_coordinates).encode()
    ).hexdigest()
    cache, verified = {}, set()
    for path in sorted(args.root.glob("runs/*/attempt-*/*.result.json")):
        receipt = json.loads(path.read_text())
        case = cases[receipt["case"]]
        if args.case and case["id"] != args.case:
            continue
        digest = receipt["artifact_sha256"]
        destination = args.output / (digest + ".npz")
        metadata_path = destination.with_suffix(".json")
        if metadata_path.exists():
            old = json.loads(metadata_path.read_text())
            if (
                old["repair_function_sha256"] != function_sha
                or hashlib.sha256(destination.read_bytes()).hexdigest() != old["sha256"]
            ):
                raise ValueError("Existing derivation has changed")
            continue
        raw = path.with_name(receipt["artifact"])
        if hashlib.sha256(raw.read_bytes()).hexdigest() != digest:
            raise ValueError("Raw prediction digest differs")
        ref = {
            k: v for k, v in receipt["features"].items() if k.startswith("/input_feature_dict/ref_")
        }
        key = (case["id"], json.dumps(ref, sort_keys=True))
        if key not in cache:
            seed_everything(seed=receipt["seed"], deterministic=False)
            data, atoms = featurizer.featurize(
                case["model_input"] | {"modelSeeds": [receipt["seed"]]}
            )
            names = [
                f"{c}:{int(r)}:{a}"
                for c, r, a in zip(atoms.chain_id, atoms.res_id, atoms.atom_name, strict=True)
            ]
            if names != case["atoms"]:
                raise ValueError("Reconstructed topology differs")
            for name, expected in ref.items():
                value = data["input_feature_dict"][name.split("/")[-1]].cpu().contiguous()
                actual = {
                    "shape": list(value.shape),
                    "dtype": str(value.dtype),
                    "sha256": hashlib.sha256(
                        value.reshape(-1).view(torch.uint8).numpy().tobytes()
                    ).hexdigest(),
                }
                if actual != expected:
                    raise ValueError("Reconstructed reference features differ")
            cache[key] = atoms, data["entity_poly_type"]
        atoms, entity_poly_type = cache[key]
        with np.load(raw, allow_pickle=False) as archive:
            coordinates = archive["coordinates"]
        structures, changed = [], []
        for coordinates_for_sample in coordinates:
            structure = atoms.copy()
            structure.coord = coordinates_for_sample.copy()
            repairs = _repair_terminal_oxt_coordinates(structure)
            difference = np.linalg.norm(structure.coord - coordinates_for_sample, axis=1)
            changed.append(
                {
                    "repairs": repairs,
                    "atoms": [case["atoms"][i] for i in np.flatnonzero(difference)],
                    "maximum_displacement_angstrom": float(difference.max()),
                }
            )
            structures.append(structure.coord.copy())
        if case["id"] not in verified:
            cif = Path("/tmp/export-check.cif")
            save_structure_cif(
                atoms, torch.from_numpy(coordinates[0]), str(cif), entity_poly_type, case["id"]
            )
            written = get_structure(CIFFile.read(cif), model=1)
            if written.coord.shape != structures[0].shape or not np.allclose(
                written.coord, structures[0], atol=0.00051, rtol=0
            ):
                raise ValueError("Canonical coordinates disagree with upstream CIF serialization")
            verified.add(case["id"])
        temporary = destination.with_suffix(".partial")
        with temporary.open("wb") as stream:
            np.savez_compressed(stream, coordinates=np.stack(structures))
        temporary.replace(destination)
        metadata = {
            "case": case["id"],
            "raw_sha256": digest,
            "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
            "repair_function_sha256": function_sha,
            "method": "pinned upstream terminal OXT repair used by save_structure_cif; before decimal rounding",
            "reference_features_verified": True,
            "changes": changed,
        }
        temporary = metadata_path.with_suffix(".partial")
        temporary.write_text(json.dumps(metadata, sort_keys=True) + "\n")
        temporary.replace(metadata_path)
        print(
            json.dumps(
                {
                    "case": case["id"],
                    "raw_sha256": digest,
                    "repairs": sum(r["repairs"] for r in changed),
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
