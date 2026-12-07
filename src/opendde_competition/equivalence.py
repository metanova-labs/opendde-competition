"""Call-level ensemble equivalence with reference-only scaling and explicit uncertainty."""

from dataclasses import dataclass

import numpy as np
from scipy.spatial.distance import cdist

from .fidelity import aligned, ensemble_distance, geometry_errors, pair_metrics


@dataclass(frozen=True)
class EquivalencePolicy:
    margins: dict[str, float]
    scale_bounds: dict[str, tuple[float, float]]
    alpha: float = 0.05
    bootstrap: int = 1999
    minimum_calls: int = 8
    calibration_calls: int = 8

    def __post_init__(self):
        if any(
            type(value) is not int
            for value in (self.bootstrap, self.minimum_calls, self.calibration_calls)
        ):
            raise ValueError("Call and bootstrap counts must be integers")
        if not self.margins or set(self.margins) != set(self.scale_bounds):
            raise ValueError("Every endpoint needs a practical margin and reference scale bounds")
        if not 0 < self.alpha < 0.5 or not 999 <= self.bootstrap <= 20000:
            raise ValueError("Invalid uncertainty calibration")
        if not 4 <= self.minimum_calls <= 64 or not 4 <= self.calibration_calls <= 32:
            raise ValueError("Insufficient or excessive independent calls")
        for endpoint, margin in self.margins.items():
            low, high = self.scale_bounds[endpoint]
            if (
                not np.isfinite([margin, low, high]).all()
                or not 0 < margin < 2**0.5
                or not 0 < low <= high
            ):
                raise ValueError("Invalid practical margin or bounded reference bandwidth")


def permuted_metrics(sample, case, permutation):
    chain_map = []
    for chain in case.chain_order:
        mapped = {
            case.atoms[permutation[i]].split(":")[0]
            for i, atom in enumerate(case.atoms)
            if atom.split(":")[0] == chain
        }
        if len(mapped) != 1:
            raise ValueError("Symmetry must preserve complete chains")
        chain_map.append(case.chain_order.index(mapped.pop()))
    metrics = {}
    for endpoint, value in sample[1].items():
        for axes, indices in [
            (case.metric_atom_axes, permutation),
            (case.metric_chain_axes, chain_map),
            (case.metric_token_axes, case.token_permutation(permutation)),
        ]:
            for axis in axes.get(endpoint, ()):
                value = np.take(value, indices, axis=axis)
        metrics["model:" + endpoint] = value.reshape(-1)
    return metrics


def features(samples, anchor, case, alignment_limits):
    if len(samples) < 2:
        raise ValueError("Ensemble fidelity requires at least two samples per call")
    result = {}
    for sample in samples:
        details = pair_metrics(sample, anchor, case, alignment_limits)[1]
        permutation = details["permutation"]
        coordinates = aligned(sample[0][permutation], anchor[0], case.receptor)
        distances = cdist(coordinates[list(case.pocket)], coordinates[list(case.ligand)])
        chemical_errors = geometry_errors(sample[0], case, alignment_limits)
        bond_error = max(
            (
                max(low - distance, distance - high, 0) / ((low + high) / 2)
                for a, b, low, high in case.bonds
                for distance in [np.linalg.norm(sample[0][a] - sample[0][b])]
            ),
            default=0,
        )
        values = {
            "complex": coordinates.reshape(-1),
            "protein": coordinates[list(case.receptor)].reshape(-1),
            "ligand": coordinates[list(case.ligand)].reshape(-1),
            "pocket": coordinates[list(case.pocket)].reshape(-1),
            "interface": distances.reshape(-1),
            "contacts": (distances < 4.5).astype(float).reshape(-1),
            "chemistry": np.array(
                [
                    *[
                        float(kind in chemical_errors)
                        for kind in ("bond_geometry", "chirality", "interface_clash")
                    ],
                    bond_error,
                ]
            ),
        } | permuted_metrics(sample, case, permutation)
        for endpoint, value in values.items():
            result.setdefault(endpoint, []).append(value)
    result = {key: np.stack(value) for key, value in result.items()}
    result["diversity"] = ensemble_distance(samples, case)[None, :]
    return result


def call_kernel(calls, bandwidth):
    """RBF on empirical sample embeddings: invariant to within-call sample order."""
    size = len(calls)
    inner = np.empty((size, size))
    for i, left in enumerate(calls):
        for j in range(i + 1):
            right = calls[j]
            squared = cdist(left, right, "sqeuclidean") / left.shape[1]
            inner[i, j] = inner[j, i] = np.exp(-squared / (2 * bandwidth**2)).mean()
    distance = np.maximum(np.diag(inner)[:, None] + np.diag(inner)[None, :] - 2 * inner, 0)
    return np.exp(-distance / 2)


def radius(kernel, alpha, bootstrap, rng):
    n = len(kernel)
    weights = (rng.multinomial(n, np.full(n, 1 / n), size=bootstrap) - 1) / n
    distances = np.sqrt(np.maximum(np.einsum("bi,ij,bj->b", weights, kernel, weights), 0))
    return float(np.quantile(distances, 1 - alpha, method="higher"))


def bounds(kernel, reference_count, policy, rng):
    m = reference_count
    if m < policy.minimum_calls or len(kernel) - m < policy.minimum_calls:
        raise ValueError("Too few independent calls for equivalence")
    reference, candidate = kernel[:m, :m], kernel[m:, m:]
    estimate = float(
        np.sqrt(max(reference.mean() + candidate.mean() - 2 * kernel[:m, m:].mean(), 0))
    )
    # Separate radii and a union bound do not assume independence between paired seeds.
    uncertainty = radius(reference, policy.alpha / 2, policy.bootstrap, rng) + radius(
        candidate, policy.alpha / 2, policy.bootstrap, rng
    )
    return {
        "estimate": estimate,
        "lower": max(0, estimate - uncertainty),
        "upper": estimate + uncertainty,
        "uncertainty": uncertainty,
        "reference_calls": m,
        "candidate_calls": len(candidate),
    }


def compare_calls(calibration, reference, candidate, case, policy, alignment_limits, seed=0):
    if len(calibration) != policy.calibration_calls:
        raise ValueError("Reference calibration call count differs from the frozen policy")
    anchor = calibration[0][0]
    calibrated = [features(call, anchor, case, alignment_limits) for call in calibration]
    tested = [features(call, anchor, case, alignment_limits) for call in [*reference, *candidate]]
    if any(set(row) != set(policy.margins) for row in [*calibrated, *tested]):
        raise ValueError("Equivalence policy must cover all structural and model endpoints")
    rng = np.random.default_rng(seed)
    results = {}
    for endpoint, margin in policy.margins.items():
        values = np.concatenate([row[endpoint] for row in calibrated])
        distances = cdist(values, values, "sqeuclidean") / values.shape[1]
        typical = float(np.sqrt(np.median(distances[np.triu_indices(len(values), 1)])))
        low, high = policy.scale_bounds[endpoint]
        bandwidth = float(np.clip(typical, low, high))
        supported = typical <= high
        kernel = call_kernel([row[endpoint] for row in tested], bandwidth)
        measured = bounds(kernel, len(reference), policy, rng)
        status = (
            "inconclusive"
            if not supported
            else "pass"
            if measured["upper"] < margin
            else "fail"
            if measured["lower"] > margin
            else "inconclusive"
        )
        results[endpoint] = measured | {
            "margin": margin,
            "status": status,
            "reference_scale": typical,
            "bandwidth": bandwidth,
            "reference_supported": supported,
        }
    status = (
        "fail"
        if any(r["status"] == "fail" for r in results.values())
        else "pass"
        if all(r["status"] == "pass" for r in results.values())
        else "inconclusive"
    )
    return {
        "status": status,
        "endpoints": results,
        "statistical_unit": "inference_call",
        "bootstrap_seed": seed,
        "reference_supported": all(r["reference_supported"] for r in results.values()),
    }
