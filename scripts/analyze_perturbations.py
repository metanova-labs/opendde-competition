import argparse
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
from analyze_study import compare, load_prediction, read_json

from opendde_competition.challenge import Case
from opendde_competition.codec import dumps
from opendde_competition.fidelity import Thresholds, geometry_errors


def reorder(data, order):
    result = dict(data)
    result["coordinates"] = data["coordinates"][order].copy()
    for i, original in enumerate(order):
        for prefix in ("summary", "full"):
            for key in data:
                if key.startswith(f"{prefix}/{i}/"):
                    result[key] = data[f"{prefix}/{original}/{key.split('/')[-1]}"]
    return result


def perturb(data, case, operation, amplitude, endpoint, plan, seed):
    if operation == "null":
        return data
    if operation == "reverse_samples":
        return reorder(data, list(reversed(range(len(data["coordinates"])))))
    if operation == "collapse_ensemble":
        return reorder(data, [0] * len(data["coordinates"]))
    result = dict(data)
    if operation in {"confidence_shift", "flip_clash"}:
        for index in range(len(data["coordinates"])):
            key = next(
                k for k in (f"summary/{index}/{endpoint}", f"full/{index}/{endpoint}") if k in data
            )
            value = np.asarray(data[key], dtype=float)
            if operation == "flip_clash":
                if not np.isin(value, [0, 1]).all():
                    raise ValueError("The clash flag is not binary")
                result[key] = 1 - value
            else:
                scale, lower, upper = plan["confidence_scales"][endpoint]
                result[key] = np.clip(value + amplitude * scale, lower, upper)
        return result
    coordinates = np.array(data["coordinates"], dtype=float, copy=True)
    ligand = list(case.ligand)
    if operation == "translate_ligand":
        coordinates[:, ligand, 0] += amplitude
    elif operation == "coordinate_noise":
        coordinates += np.random.Generator(np.random.PCG64(seed)).normal(
            0, amplitude, coordinates.shape
        )
    elif operation == "mirror_ligand":
        coordinates[:, ligand, 0] = (
            2 * coordinates[:, ligand, 0].mean(axis=1, keepdims=True) - coordinates[:, ligand, 0]
        )
    elif operation == "stretch_ligand_bond":
        a, b, *_ = case.bonds[0]
        coordinates[:, b] = coordinates[:, a] + 2 * (coordinates[:, b] - coordinates[:, a])
    elif operation == "collapse_ligand":
        coordinates[:, ligand] = coordinates[:, ligand].mean(axis=1, keepdims=True)
    elif operation == "rigid_transform":
        rotation = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]])
        coordinates = coordinates @ rotation + np.array([13, -7, 4])
    else:
        raise ValueError("Unregistered perturbation")
    result["coordinates"] = coordinates
    for index, value in enumerate(coordinates):
        result[f"full/{index}/atom_coordinate"] = value
    return result


def schedule(protocol, plan):
    yield from [(name, 0, "") for name in ("null", "rigid_transform", "reverse_samples")]
    for name, key in (
        ("translate_ligand", "ligand_translation_angstrom"),
        ("coordinate_noise", "coordinate_gaussian_sigma_angstrom"),
    ):
        for value in protocol["perturbations"][key]:
            yield name, value, ""
    yield from [
        (name, 0, "")
        for name in ("mirror_ligand", "stretch_ligand_bond", "collapse_ligand", "collapse_ensemble")
    ]
    yield "flip_clash", 0, "has_clash"
    for endpoint in sorted(plan["confidence_scales"]):
        for fraction in protocol["perturbations"]["confidence_shift_fraction_of_scale"]:
            yield "confidence_shift", fraction, endpoint


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--panel", type=Path, default=Path("benchmarks/study-20261204"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    plan = read_json(args.panel / "perturbation-analysis.json")
    protocol = read_json(args.panel / "protocol.json")
    cases = {row["id"]: Case.from_dict(row) for row in read_json(args.panel / "cases.json.gz")}
    selected = {
        row["id"]
        for row in read_json(args.panel / "experimental.json.gz")
        if row["partition"] == "calibration"
    }
    receipts = {}
    for path in sorted(args.root.glob("runs/*/attempt-*/*.result.json")):
        session = path.parent.parent.name
        if session not in {"stock-0", "deterministic-0"}:
            continue
        row = read_json(path)
        if row["case"] not in selected or row["round"] not in {0, 1}:
            continue
        key = row["case"], session, row["round"]
        if key in receipts:
            raise ValueError("Duplicate completed input requires prior adjudication")
        receipts[key] = row, path
    if len(receipts) != 4 * len(selected):
        raise ValueError("The complete registered calibration substrate is required")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(".partial")
    count = 0
    try:
        with gzip.open(temporary, "wb") as output:
            metadata = {
                "schema": 1,
                "type": "metadata",
                "calibration_targets": len(selected),
                "validation_predictions_opened": False,
                "thresholds_approved": False,
                "plan_sha256": hashlib.sha256(
                    (args.panel / "perturbation-analysis.json").read_bytes()
                ).hexdigest(),
                "protocol_sha256": hashlib.sha256(
                    (args.panel / "protocol.json").read_bytes()
                ).hexdigest(),
                "analysis_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "matcher_source_sha256": hashlib.sha256(
                    Path(__file__).with_name("analyze_study.py").read_bytes()
                ).hexdigest(),
                "interpretation": "Synthetic alterations of actual model outputs, not additional inference runs or evidence of worse experimental accuracy. Matching is geometry-only; chemical limits remain diagnostic.",
            }
            output.write(dumps(metadata) + b"\n")
            for name in sorted(selected):
                case = cases[name]
                for session in ("stock-0", "deterministic-0"):
                    ref_receipt, ref_path = receipts[name, session, 0]
                    sub_receipt, sub_path = receipts[name, session, 1]
                    reference = load_prediction(ref_receipt, ref_path)
                    substrate = load_prediction(sub_receipt, sub_path)
                    for operation, amplitude, endpoint in schedule(protocol, plan):
                        seed_text = name + session + str(amplitude)
                        seed = int.from_bytes(hashlib.sha256(seed_text.encode()).digest()[:16])
                        candidate = perturb(
                            substrate, case, operation, amplitude, endpoint, plan, seed
                        )
                        result = compare(candidate, reference, case)
                        record = {
                            "type": "comparison",
                            "case": name,
                            "session": session,
                            "operation": operation,
                            "amplitude": amplitude,
                            "endpoint": endpoint,
                            "reference_artifact": ref_receipt["artifact_sha256"],
                            "substrate_artifact": sub_receipt["artifact_sha256"],
                            "noise_seed": str(seed),
                            "chemical_errors": [
                                geometry_errors(x, case, Thresholds())
                                for x in candidate["coordinates"]
                            ],
                            **result,
                        }
                        output.write(dumps(record) + b"\n")
                        count += 1
                    print(
                        json.dumps({"case": name, "session": session, "comparisons": count}),
                        flush=True,
                    )
        temporary.replace(args.output)
    finally:
        temporary.unlink(missing_ok=True)
    with args.output.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    print(json.dumps({"comparisons": count, "sha256": sha, "bytes": args.output.stat().st_size}))


if __name__ == "__main__":
    main()
