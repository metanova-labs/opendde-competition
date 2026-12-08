import base64
import binascii
import math
from dataclasses import asdict, dataclass, field

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist

from .challenge import Case, Challenge
from .codec import finite


@dataclass(frozen=True)
class Thresholds:
    complex_rmsd: float = 0.75
    protein_rmsd: float = 0.5
    ligand_rmsd: float = 1.0
    interface_rmse: float = 0.75
    contact_disagreement: float = 0.2
    diversity_error: float = 0.5
    metric_absolute: dict[str, float] = field(default_factory=lambda: {"confidence": 0.05})
    minimum_separation: float = 0.6

    def __post_init__(self):
        for name, value in asdict(self).items():
            if name == "metric_absolute":
                if not value:
                    raise ValueError("Metric tolerances are required")
                for tolerance in value.values():
                    if finite(tolerance, minimum=0) == 0:
                        raise ValueError("Tolerances must be positive")
            elif finite(value, minimum=0) == 0:
                raise ValueError("Tolerances must be positive")


def array(value, shape, compact=False):
    if isinstance(value, dict):
        if (
            not compact
            or set(value) != {"encoding", "dtype", "shape", "data"}
            or value["encoding"] != "base64"
            or value["dtype"] not in ("<f4", "<f8")
            or value["shape"] != list(shape)
            or not isinstance(value["data"], str)
        ):
            raise ValueError("Invalid compact numeric array")
        dtype = np.dtype(value["dtype"])
        size = math.prod(shape) * dtype.itemsize
        if len(value["data"]) != 4 * ((size + 2) // 3):
            raise ValueError("Compact array size differs from required shape")
        try:
            raw = base64.b64decode(value["data"], validate=True)
        except (ValueError, binascii.Error) as error:
            raise ValueError("Invalid numeric array encoding") from error
        if len(raw) != size:
            raise ValueError("Compact array byte count differs from required shape")
        a = np.frombuffer(raw, dtype=dtype).reshape(shape)
    else:
        a = np.asarray(value)
    if a.dtype.kind not in "fiu" or a.shape != shape or not np.isfinite(a).all():
        raise ValueError("Wrong numeric shape or nonfinite values")
    a = a.astype(np.float64)
    if np.max(np.abs(a), initial=0) > 1e6:
        raise ValueError("Numeric magnitude exceeds parser limits")
    return a


def validate_output(output: dict, challenge: Challenge):
    if not isinstance(output, dict) or set(output) != {"schema", "nonce", "predictions"}:
        raise ValueError("Invalid output envelope")
    if (
        type(output["schema"]) is not int
        or output["schema"] != challenge.schema
        or output["nonce"] != challenge.nonce
    ):
        raise ValueError("Output belongs to another challenge")
    predictions = output["predictions"]
    if not isinstance(predictions, dict) or set(predictions) != {
        case.id for case in challenge.cases
    }:
        raise ValueError("Missing or unexpected prediction jobs")
    result = {}
    for case in challenge.cases:
        samples = predictions[case.id]
        if not isinstance(samples, list) or len(samples) != challenge.samples:
            raise ValueError("Incorrect ensemble size")
        checked = []
        for sample in samples:
            if not isinstance(sample, dict) or set(sample) != {"atoms", "coordinates", "metrics"}:
                raise ValueError("Invalid prediction sample")
            if sample["atoms"] != list(case.atoms):
                raise ValueError("Atom identities or ordering differ from contract")
            if not isinstance(sample["metrics"], dict) or set(sample["metrics"]) != set(
                case.metric_shapes
            ):
                raise ValueError("Missing or unexpected model metrics")
            coordinates = array(sample["coordinates"], (len(case.atoms), 3), challenge.schema == 2)
            receptor = coordinates[list(case.receptor)]
            if np.linalg.matrix_rank(receptor - receptor.mean(axis=0)) < 2:
                raise ValueError("Degenerate receptor coordinates")
            checked.append(
                (
                    coordinates,
                    {
                        k: array(sample["metrics"][k], shape, challenge.schema == 2)
                        for k, shape in case.metric_shapes.items()
                    },
                )
            )
        result[case.id] = checked
    return result


def aligned(moving, target, receptor):
    moving, target = np.asarray(moving, dtype=float), np.asarray(target, dtype=float)
    x, y = moving[list(receptor)], target[list(receptor)]
    x0, y0 = x.mean(axis=0), y.mean(axis=0)
    if np.linalg.matrix_rank(x - x0) < 2 or np.linalg.matrix_rank(y - y0) < 2:
        raise ValueError("Degenerate receptor alignment")
    u, _, vt = np.linalg.svd((x - x0).T @ (y - y0))
    correction = np.eye(3)
    correction[2, 2] = np.linalg.det(u @ vt)
    return (moving - x0) @ (u @ correction @ vt) + y0


def rmsd(a, b):
    return float(np.sqrt(np.mean(np.sum((a - b) ** 2, axis=-1))))


def geometry_errors(x, case: Case, limits: Thresholds):
    errors = []
    for a, b, low, high in case.bonds:
        distance = np.linalg.norm(x[a] - x[b])
        if not low <= distance <= high:
            errors.append("bond_geometry")
            break
    for a, b, c, d, sign in case.chirality:
        volume = np.linalg.det(np.stack([x[b] - x[a], x[c] - x[a], x[d] - x[a]]))
        if volume * sign <= 1e-6:
            errors.append("chirality")
            break
    if cdist(x[list(case.pocket)], x[list(case.ligand)]).min() < limits.minimum_separation:
        errors.append("interface_clash")
    return errors


def pair_metrics(candidate, reference, case, thresholds):
    target, target_metrics = reference
    best = None
    for permutation in case.permutations:
        original = candidate[0][list(permutation)]
        x = aligned(original, target, case.receptor)
        protein = rmsd(x[list(case.receptor)], target[list(case.receptor)])
        ligand = rmsd(x[list(case.ligand)], target[list(case.ligand)])
        a = cdist(x[list(case.pocket)], x[list(case.ligand)])
        b = cdist(target[list(case.pocket)], target[list(case.ligand)])
        near = (a < 8) | (b < 8)
        interface = float(np.sqrt(np.mean((a[near] - b[near]) ** 2))) if near.any() else 0.0
        contacts_a, contacts_b = a < 4.5, b < 4.5
        union = contacts_a | contacts_b
        contacts = float(
            np.count_nonzero(contacts_a ^ contacts_b) / max(np.count_nonzero(union), 1)
        )
        metrics, metric_rmse, metric_mean_absolute = {}, {}, {}
        chain_permutation = []
        for chain in case.chain_order:
            mapped = {
                case.atoms[permutation[i]].split(":")[0]
                for i, atom in enumerate(case.atoms)
                if atom.split(":")[0] == chain
            }
            if len(mapped) != 1:
                raise ValueError("Symmetry does not map whole chains")
            chain_permutation.append(case.chain_order.index(mapped.pop()))
        for key in case.metric_shapes:
            value = candidate[1][key]
            for axis in case.metric_atom_axes.get(key, ()):
                value = np.take(value, permutation, axis=axis)
            for axis in case.metric_chain_axes.get(key, ()):
                value = np.take(value, chain_permutation, axis=axis)
            for axis in case.metric_token_axes.get(key, ()):
                value = np.take(value, case.token_permutation(permutation), axis=axis)
            difference = value - target_metrics[key]
            metrics[key] = float(np.max(np.abs(difference), initial=0))
            metric_rmse[key] = float(np.sqrt(np.mean(difference**2)))
            metric_mean_absolute[key] = float(np.mean(np.abs(difference)))
        values = {
            "complex_rmsd": rmsd(x, target),
            "protein_rmsd": protein,
            "ligand_rmsd": ligand,
            "interface_rmse": interface,
            "contact_disagreement": contacts,
        }
        ratios = [value / getattr(thresholds, name) for name, value in values.items()]
        ratios.extend(metrics[k] / thresholds.metric_absolute[k] for k in metrics)
        cost = max(ratios)
        if best is None or cost < best[0]:
            best = (
                cost,
                values
                | {
                    "metric_absolute": metrics,
                    "metric_rmse": metric_rmse,
                    "metric_mean_absolute": metric_mean_absolute,
                    "permutation": list(permutation),
                },
            )
    details = best[1]
    original = candidate[0][details["permutation"]]
    x = aligned(original, target, case.receptor)
    details["pocket_rmsd"] = rmsd(x[list(case.pocket)], target[list(case.pocket)])
    try:
        local = aligned(original, target, case.pocket)
        details["pocket_aligned_ligand_rmsd"] = rmsd(
            local[list(case.ligand)], target[list(case.ligand)]
        )
    except ValueError:
        details["pocket_aligned_ligand_rmsd"] = None
    return best


def ensemble_distance(samples, case):
    distances = []
    for i, (x, _) in enumerate(samples):
        for y, _ in samples[:i]:
            distances.append(
                min(
                    rmsd(
                        aligned(x[list(p)], y, case.receptor)[list(case.ligand)],
                        y[list(case.ligand)],
                    )
                    for p in case.permutations
                )
            )
    return np.sort(distances)


def compare(candidate: dict, reference: dict, challenge: Challenge, thresholds: Thresholds):
    tested = validate_output(candidate, challenge)
    expected = validate_output(reference, challenge)
    details = {}
    passed = True
    for case in challenge.cases:
        if not set(case.metric_shapes) <= set(thresholds.metric_absolute):
            raise ValueError("No tolerance configured for a required model metric")
        c, r = tested[case.id], expected[case.id]
        geometry = [geometry_errors(x, case, thresholds) for x, _ in c]
        pairs = [[pair_metrics(x, y, case, thresholds) for y in r] for x in c]
        costs = np.asarray([[p[0] for p in row] for row in pairs])
        # Prefer a complete feasible matching; minimize normalized error within it.
        assignment_cost = costs + (costs > 1) * (challenge.samples * max(float(costs.max()), 1) + 1)
        rows, columns = linear_sum_assignment(assignment_cost)
        diversity = float(
            np.max(np.abs(ensemble_distance(c, case) - ensemble_distance(r, case)), initial=0)
        )
        case_passed = (
            not any(geometry)
            and bool((costs[rows, columns] <= 1).all())
            and diversity <= thresholds.diversity_error
        )
        passed &= case_passed
        details[case.id] = {
            "passed": case_passed,
            "geometry_errors": geometry,
            "diversity_error": diversity,
            "matches": [
                {
                    "candidate": int(i),
                    "reference": int(j),
                    "normalized_error": float(costs[i, j]),
                    **pairs[i][j][1],
                }
                for i, j in zip(rows, columns, strict=True)
            ],
        }
    return {"passed": bool(passed), "cases": details}
