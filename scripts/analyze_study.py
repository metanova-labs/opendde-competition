import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist

from opendde_competition.challenge import Case
from opendde_competition.codec import atomic_json
from opendde_competition.fidelity import Thresholds, aligned, geometry_errors, rmsd


def read_json(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def selected_receipts(root):
    sessions = {}
    for path in sorted(root.glob("runs/*/attempt-*/*.result.json")):
        sessions.setdefault(path.parent.parent.name, {}).setdefault(path.parent, []).append(path)
    selected, decisions = [], []
    for session, attempts in sorted(sessions.items()):
        ordered = sorted(attempts, key=lambda p: int(p.name.removeprefix("attempt-")))
        if len(ordered) == 1:
            chosen = ordered[0]
        else:
            plan = read_json(root / "prepared/protocol.json")
            cases = read_json(root / "prepared/cases.json")
            specification = next(row for row in plan["sessions"] if row["id"] == session)
            expected = {
                (case["id"], i, seed)
                for case in cases
                for i, seed in enumerate(
                    specification.get("case_seeds", {}).get(case["id"], specification["seeds"])
                )
            }
            completed = []
            for attempt in ordered:
                metadata = read_json(attempt / "session.json")
                inventory = [
                    (row["case"], row["round"], row["seed"])
                    for path in attempts[attempt]
                    if (row := read_json(path))
                ]
                if (
                    metadata["status"] == "complete"
                    and len(inventory) == len(expected)
                    and set(inventory) == expected
                ):
                    completed.append(attempt)
            if not completed:
                raise ValueError(
                    "Repeated session has no complete primary attempt; do not mix partial attempts"
                )
            chosen = completed[0]
        selected.extend(attempts[chosen])
        decisions.append(
            {
                "session": session,
                "selected_attempt": chosen.name,
                "selected_jobs": len(attempts[chosen]),
                "excluded_partial_or_later_jobs": sum(
                    len(paths) for attempt, paths in attempts.items() if attempt != chosen
                ),
            }
        )
    return selected, decisions


def load_prediction(receipt, path, structure_dir=None):
    artifact = path.with_name(receipt["artifact"])
    if hashlib.sha256(artifact.read_bytes()).hexdigest() != receipt["artifact_sha256"]:
        raise ValueError("Prediction does not match its completion receipt")
    with np.load(artifact, allow_pickle=False) as archive:
        values = {key: archive[key] for key in archive.files}
    if any(v.dtype.hasobject or not np.isfinite(v).all() for v in values.values()):
        raise ValueError("Nonfinite or unsupported captured output")
    for index, x in enumerate(values["coordinates"]):
        if not np.array_equal(x, values[f"full/{index}/atom_coordinate"]):
            raise ValueError("Published coordinate copies disagree")
        for name in ("token_has_frame", "token_asym_id", "atom_to_token_idx", "atom_is_polymer"):
            if not np.array_equal(values[f"full/{index}/{name}"], values[f"full/0/{name}"]):
                raise ValueError("Input topology metadata changed between ensemble samples")
    if structure_dir is not None:
        metadata = read_json(structure_dir / (receipt["artifact_sha256"] + ".json"))
        exported = structure_dir / (receipt["artifact_sha256"] + ".npz")
        if (
            metadata["raw_sha256"] != receipt["artifact_sha256"]
            or hashlib.sha256(exported.read_bytes()).hexdigest() != metadata["sha256"]
        ):
            raise ValueError("Serialized structure differs from its derivation receipt")
        with np.load(exported, allow_pickle=False) as archive:
            coordinates = archive["coordinates"]
        if coordinates.shape != values["coordinates"].shape or not np.isfinite(coordinates).all():
            raise ValueError("Invalid serialized structure")
        values["coordinates"] = coordinates
    return values


def token_permutation(atoms_to_tokens, permutation):
    mapping = np.asarray(atoms_to_tokens, dtype=int)
    result = np.full(mapping.max() + 1, -1, dtype=int)
    for a, b in zip(mapping, mapping[permutation], strict=True):
        if result[a] not in (-1, b):
            raise ValueError("Atom symmetry splits an output token")
        result[a] = b
    if sorted(result.tolist()) != list(range(len(result))):
        raise ValueError("Invalid token symmetry")
    return result


def structural_pair(x, y, case):
    receptor, ligand, pocket = map(list, (case.receptor, case.ligand, case.pocket))
    best = None
    for raw in case.permutations:
        permutation = np.asarray(raw)
        rotated = aligned(x[permutation], y, receptor)
        protein_error = rmsd(rotated[receptor], y[receptor])
        ligand_error = rmsd(rotated[ligand], y[ligand])
        cost = np.sqrt((protein_error**2 + ligand_error**2) / 2)
        if best is None or cost < best[0]:
            best = cost, permutation, rotated, protein_error, ligand_error
    cost, permutation, rotated, protein_error, ligand_error = best
    a, b = cdist(rotated[pocket], rotated[ligand]), cdist(y[pocket], y[ligand])
    near = (a < 8) | (b < 8)
    contacts_a, contacts_b = a < 4.5, b < 4.5
    locally_aligned = aligned(x[permutation], y, pocket)
    return (
        float(cost),
        permutation,
        {
            "complex_rmsd": rmsd(rotated, y),
            "protein_rmsd": protein_error,
            "ligand_rmsd": ligand_error,
            "pocket_rmsd": rmsd(rotated[pocket], y[pocket]),
            "pocket_aligned_ligand_rmsd": rmsd(locally_aligned[ligand], y[ligand]),
            "interface_rmse": float(np.sqrt(np.mean((a[near] - b[near]) ** 2)))
            if near.any()
            else 0.0,
            "contact_disagreement": float(
                np.count_nonzero(contacts_a ^ contacts_b)
                / max(1, np.count_nonzero(contacts_a | contacts_b))
            ),
        },
    )


def output_metrics(candidate, reference, i, j, permutation):
    metrics = {}
    a_map = candidate[f"full/{i}/atom_to_token_idx"]
    b_map = reference[f"full/{j}/atom_to_token_idx"]
    if not np.array_equal(a_map, b_map):
        raise ValueError("Token topology changed between captured outputs")
    token_order = token_permutation(a_map, permutation)
    excluded = {
        "atom_coordinate",
        "token_has_frame",
        "token_asym_id",
        "atom_to_token_idx",
        "atom_is_polymer",
    }
    for key, value in candidate.items():
        if not key.startswith((f"summary/{i}/", f"full/{i}/")):
            continue
        group, _, name = key.split("/")
        if name in excluded or name == "num_recycles":
            continue
        target = reference[f"{group}/{j}/{name}"]
        if name == "atom_plddt":
            value = value[permutation]
        elif group == "full":
            if name not in {"token_pair_pde", "token_pair_pae", "contact_probs"}:
                raise ValueError(f"Unclassified published output endpoint: {name}")
            value = value[np.ix_(token_order, token_order)]
        difference = np.asarray(value, dtype=float) - np.asarray(target, dtype=float)
        metrics[name] = {
            "max_absolute": float(np.max(np.abs(difference), initial=0)),
            "rmse": float(np.sqrt(np.mean(difference**2))),
            "mean_absolute": float(np.mean(np.abs(difference))),
        }
    return metrics


def diversity(values, case):
    coordinates = values["coordinates"]
    errors = [
        structural_pair(x, y, case)[2]["ligand_rmsd"]
        for i, x in enumerate(coordinates)
        for y in coordinates[:i]
    ]
    return np.sort(errors)


def compare(a, b, case):
    for name in ("token_has_frame", "token_asym_id", "atom_to_token_idx", "atom_is_polymer"):
        if not np.array_equal(a[f"full/0/{name}"], b[f"full/0/{name}"]):
            raise ValueError("Input topology metadata changed between predictions")
    pairs = [[structural_pair(x, y, case) for y in b["coordinates"]] for x in a["coordinates"]]
    rows, columns = linear_sum_assignment([[p[0] for p in row] for row in pairs])
    matches = []
    for i, j in zip(rows, columns, strict=True):
        _, permutation, metrics = pairs[i][j]
        matches.append(
            {
                "sample": int(i),
                "reference_sample": int(j),
                **metrics,
                "model_outputs": output_metrics(a, b, i, j, permutation),
            }
        )
    return {
        "coordinates_exact": bool(np.array_equal(a["coordinates"], b["coordinates"])),
        "all_arrays_exact": set(a) == set(b) and all(np.array_equal(a[k], b[k]) for k in a),
        "matches": matches,
        "diversity_error": float(
            np.max(np.abs(diversity(a, case) - diversity(b, case)), initial=0)
        ),
    }


def native_metrics(values, case, truth):
    indices = np.asarray(truth["indices"])
    y = np.asarray(truth["coordinates"])
    positions = {atom: i for i, atom in enumerate(indices)}
    receptor = [positions[i] for i in case.receptor if i in positions]
    ligand = [positions[i] for i in case.ligand]
    pocket = [positions[i] for i in case.pocket if i in positions]
    results = []
    for x in values["coordinates"]:
        alternatives = []
        for permutation in case.permutations:
            observed = x[np.asarray(permutation)[indices]]
            rotated = aligned(observed, y, receptor)
            local = aligned(observed, y, pocket)
            alternatives.append(
                {
                    "observed_complex_rmsd": rmsd(rotated, y),
                    "observed_protein_rmsd": rmsd(rotated[receptor], y[receptor]),
                    "ligand_rmsd": rmsd(rotated[ligand], y[ligand]),
                    "pocket_aligned_ligand_rmsd": rmsd(local[ligand], y[ligand]),
                }
            )
        results.append(min(alternatives, key=lambda m: m["ligand_rmsd"]))
    return results


def comparisons(rows):
    index = {(r["session"], r["round"]): r for r in rows}
    for mode in ("stock", "deterministic"):
        initial = index.get((mode + "-0", 0))
        if initial is None:
            continue
        for key, other in index.items():
            session, round_id = key
            if not session.startswith(mode + "-") or key == (mode + "-0", 0):
                continue
            same = other["seed"] == initial["seed"]
            group = f"{mode}_{'same_seed' if same else 'changed_seed'}_{'within' if session.endswith('-0') else 'across'}_process"
            yield group, other, initial
        if mode == "stock":
            for session in ("deterministic-0", "steps-100", "steps-20"):
                if (other := index.get((session, 0))) is not None:
                    yield f"{session}_versus_stock", other, initial
        else:
            for session in ("steps-100", "steps-20"):
                if (other := index.get((session, 0))) is not None:
                    yield f"{session}_versus_deterministic", other, initial


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--panel", type=Path, default=Path("benchmarks/study-20261204"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--partition", choices=("calibration", "validation"), default="calibration")
    parser.add_argument("--locked-policy", type=Path)
    args = parser.parse_args()
    if args.partition == "validation" and args.locked_policy is None:
        parser.error("Validation analysis requires a previously frozen policy artifact")
    cases = {r["id"]: Case.from_dict(r) for r in read_json(args.panel / "cases.json.gz")}
    truths = {
        r["id"]: r
        for r in read_json(args.panel / "experimental.json.gz")
        if r["partition"] == args.partition
    }
    records = {}
    paths, adjudication = selected_receipts(args.root)
    for path in paths:
        row = read_json(path)
        if row["case"] not in truths:
            continue
        session = path.parent.parent.name
        key = (session, row["case"], row["round"])
        if key in records:
            raise ValueError(
                "Multiple completed attempts require explicit, outcome-independent adjudication"
            )
        records[key] = row | {"path": path, "session": session}
    report = {
        "schema": 1,
        "partition": args.partition,
        "thresholds_approved": False,
        "attempt_selection": adjudication,
        "planned_targets": len(truths),
        "completed_jobs": len(records),
        "completed_structures": sum(
            r["arrays"]["coordinates"]["shape"][0] for r in records.values()
        ),
        "matching": "Receptor Kabsch alignment; chirality-preserving atom symmetries; Hungarian matching minimizing equal-weight protein/ligand RMSD. Confidence outputs do not influence matching.",
        "excluded_from_fidelity": {
            "num_recycles": "implementation metadata; changing cycle count is permitted",
            "atom_coordinate": "verified duplicate of coordinates",
            "token and atom topology arrays": "input metadata, checked separately",
        },
        "chemical_limits": "provisional diagnostics, not approved acceptance criteria",
        "runs": [],
        "comparisons": [],
    }
    for case_id, truth in sorted(truths.items()):
        rows = [r for r in records.values() if r["case"] == case_id]
        loaded = {r["run_id"] + r["session"]: load_prediction(r, r["path"]) for r in rows}
        case = cases[case_id]
        for row in rows:
            data = loaded[row["run_id"] + row["session"]]
            report["runs"].append(
                {
                    "case": case_id,
                    "session": row["session"],
                    "round": row["round"],
                    "seed": row["seed"],
                    "artifact_sha256": row["artifact_sha256"],
                    "external_research_seconds": row["external_research_seconds"],
                    "chemical_errors": [
                        geometry_errors(x, case, Thresholds()) for x in data["coordinates"]
                    ],
                    "experimental": native_metrics(data, case, truth),
                }
            )
        for group, a, b in comparisons(rows):
            result = compare(
                loaded[a["run_id"] + a["session"]], loaded[b["run_id"] + b["session"]], case
            )
            feature_keys = set(a["features"]) | set(b["features"])
            report["comparisons"].append(
                {
                    "case": case_id,
                    "group": group,
                    "candidate": [a["session"], a["run_id"]],
                    "reference": [b["session"], b["run_id"]],
                    "cpu_rng_matches": a["cpu_rng"] == b["cpu_rng"],
                    "cuda_rng_matches": a["cuda_rng"] == b["cuda_rng"],
                    "feature_differences": [
                        k
                        for k in sorted(feature_keys)
                        if a["features"].get(k) != b["features"].get(k)
                    ],
                    **result,
                }
            )
    report["group_counts"] = dict(Counter(r["group"] for r in report["comparisons"]))
    report["completed_targets"] = len({r["case"] for r in report["runs"]})
    if args.locked_policy:
        report["locked_policy_sha256"] = hashlib.sha256(args.locked_policy.read_bytes()).hexdigest()
    atomic_json(args.output, report)
    print(
        json.dumps({k: v for k, v in report.items() if k not in {"runs", "comparisons"}}, indent=2)
    )


if __name__ == "__main__":
    main()
