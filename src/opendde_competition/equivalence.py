"""Call-level ensemble equivalence with reference-only scaling and explicit uncertainty."""

from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations

import numpy as np
from scipy.spatial.distance import cdist, pdist

from .fidelity import aligned, ensemble_distance, geometry_errors, pair_metrics

MAX_DISTANCE = (2 * (1 - np.exp(-1))) ** 0.5


@dataclass(frozen=True)
class EquivalencePolicy:
    margins: dict[str, float]
    scale_bounds: dict[str, tuple[float, float]]
    alpha: float = 0.05
    bootstrap: int = 1999
    minimum_calls: int = 8
    calibration_calls: int = 8
    feature_version: int = 1
    paired: bool = False
    minimum_spread_ratio: float = 0
    minimum_sample_separation_ratio: float = 0

    def __post_init__(self):
        if type(self.feature_version) is not int or self.feature_version not in (1, 2, 3, 4):
            raise ValueError("Unsupported ensemble feature version")
        if type(self.paired) is not bool:
            raise ValueError("Paired resampling must be explicit")
        if not np.isfinite(self.minimum_spread_ratio) or not 0 <= self.minimum_spread_ratio < 1:
            raise ValueError("Invalid minimum retained ensemble spread")
        if (
            not np.isfinite(self.minimum_sample_separation_ratio)
            or not 0 <= self.minimum_sample_separation_ratio < 1
        ):
            raise ValueError("Invalid minimum sample separation ratio")
        if self.feature_version < 4 and self.minimum_sample_separation_ratio:
            raise ValueError("Sample separation requires feature version four")
        if self.feature_version >= 4 and (
            not self.paired
            or not self.minimum_spread_ratio
            or not self.minimum_sample_separation_ratio
        ):
            raise ValueError(
                "Within-call separation requires paired calls and positive retained spread and sample separation"
            )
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
            if endpoint == "joint" and (low, high) != (1, 1):
                raise ValueError("Joint endpoint uses unit standardized bandwidth")
            if (
                not np.isfinite([margin, low, high]).all()
                or not 0 < margin < MAX_DISTANCE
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


@lru_cache(maxsize=16)
def local_indices(atoms, receptor):
    residues = {}
    for i in receptor:
        chain, residue, name = atoms[i].split(":")
        residues.setdefault((chain, int(residue)), {})[name] = i
    pairs, centers = [], []
    for (chain, residue), group in residues.items():
        pairs.extend(combinations(sorted(group.values()), 2))
        following = residues.get((chain, residue + 1), {})
        if "C" in group and "N" in following:
            pairs.append((group["C"], following["N"]))
        if all(name in group for name in ("CA", "N", "C", "CB")):
            centers.append(tuple(group[name] for name in ("CA", "N", "C", "CB")))
    return tuple(pairs), tuple(centers)


@lru_cache(maxsize=16)
def ligand_indices(bonds, ligand):
    neighbors = {atom: set() for atom in ligand}
    pairs = set()
    for a, b, *_ in bonds:
        if a in neighbors and b in neighbors:
            neighbors[a].add(b)
            neighbors[b].add(a)
            pairs.add(tuple(sorted((a, b))))
    for group in neighbors.values():
        pairs.update(combinations(sorted(group), 2))
    return tuple(sorted(pairs))


def local_geometry(coordinates, pairs, centers):
    distances = (
        np.linalg.norm(
            coordinates[np.asarray(pairs)[:, 0]] - coordinates[np.asarray(pairs)[:, 1]], axis=1
        )
        if pairs
        else np.zeros(1)
    )
    if not centers:
        return distances, np.zeros(1)
    x = coordinates[np.asarray(centers)]
    vectors = x[:, 1:] - x[:, :1]
    normalized = vectors / np.maximum(np.linalg.norm(vectors, axis=2, keepdims=True), 1e-12)
    return distances, np.linalg.det(normalized)


def features(samples, anchor, case, alignment_limits, version=1):
    if len(samples) < 2:
        raise ValueError("Ensemble fidelity requires at least two samples per call")
    result = {}
    for sample in samples:
        if version >= 2:
            candidates = [
                (p, aligned(sample[0][list(p)], anchor[0], case.receptor))
                for p in case.permutations
            ]
            permutation, coordinates = min(
                candidates, key=lambda pair: np.square(pair[1] - anchor[0]).sum()
            )
        else:
            permutation = pair_metrics(sample, anchor, case, alignment_limits)[1]["permutation"]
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
        if version >= 2:
            pairs, centers = local_indices(case.atoms, case.receptor)
            values["protein_local"], values["protein_chirality"] = local_geometry(
                coordinates, pairs, centers
            )
        if version >= 3:
            pairs = ligand_indices(case.bonds, case.ligand)
            centers = tuple(row[:4] for row in case.chirality if set(row[:4]) <= set(case.ligand))
            values["ligand_local"], values["ligand_chirality"] = local_geometry(
                coordinates, pairs, centers
            )
        for endpoint, value in values.items():
            result.setdefault(endpoint, []).append(value)
    result = {key: np.stack(value) for key, value in result.items()}
    result["diversity"] = ensemble_distance(samples, case)[None, :]
    return result


def call_kernel(calls, bandwidth):
    """RBF on empirical sample embeddings: invariant to within-call sample order."""
    if not isinstance(bandwidth, dict):
        calls, bandwidth = [{"endpoint": value} for value in calls], {"endpoint": bandwidth}
    counts = np.array([max(len(value) for value in call.values()) for call in calls])
    offsets = np.r_[0, counts.cumsum()[:-1]]
    squared = np.zeros((counts.sum(), counts.sum()))
    for key, scale in bandwidth.items():
        values = [call[key] for call in calls]
        sizes = [len(value) for value in values]
        if any(size not in (1, count) for size, count in zip(sizes, counts, strict=True)):
            raise ValueError("Joint features must preserve the complete sample associations")
        x = np.concatenate(values)
        x = (x - x[:1]) / (x.shape[1] ** 0.5 * scale)
        norm = np.einsum("ij,ij->i", x, x)
        distances = np.maximum(norm[:, None] + norm[None, :] - 2 * (x @ x.T), 0)
        indices = np.concatenate(
            [
                np.repeat(start, count) if size == 1 else np.arange(start, start + size)
                for start, size, count in zip(
                    np.r_[0, np.cumsum(sizes)[:-1]], sizes, counts, strict=True
                )
            ]
        )
        squared += distances[np.ix_(indices, indices)] / len(bandwidth)
    inner = np.add.reduceat(np.add.reduceat(np.exp(-squared / 2), offsets, axis=0), offsets, axis=1)
    inner /= counts[:, None] * counts[None, :]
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
    if policy.paired:
        if len(candidate) != m:
            raise ValueError("Paired resampling requires complete seed pairs")
        differences = reference + candidate - kernel[:m, m:] - kernel[m:, :m]
        uncertainty = radius(differences, policy.alpha, policy.bootstrap, rng)
    else:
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
        "resampling": "paired_calls" if policy.paired else "separate_call_radii",
    }


def spread_bounds(kernel, reference_count, policy, rng):
    n = reference_count
    if len(kernel) != 2 * n:
        raise ValueError("Spread comparison requires complete call pairs")
    reference, candidate = kernel[:n, :n], kernel[n:, n:]
    r, c = max(0, 1 - reference.mean()), max(0, 1 - candidate.mean())
    if r < 1e-4:
        return {
            "status": "pass",
            "reference": float(r),
            "candidate": float(c),
            "reason": "reference spread below practical resolution",
        }
    weights = rng.multinomial(n, np.full(n, 1 / n), size=policy.bootstrap) / n
    rr = np.maximum(1 - np.einsum("bi,ij,bj->b", weights, reference, weights), 0)
    cc = np.maximum(1 - np.einsum("bi,ij,bj->b", weights, candidate, weights), 0)
    ratios = cc / np.maximum(rr, 1e-12)
    lower, upper = np.quantile(ratios, [policy.alpha, 1 - policy.alpha], method="higher")
    status = (
        "pass"
        if lower > policy.minimum_spread_ratio
        else "fail"
        if upper < policy.minimum_spread_ratio
        else "inconclusive"
    )
    return {
        "reference": float(r),
        "candidate": float(c),
        "ratio": float(c / r),
        "lower": float(lower),
        "upper": float(upper),
        "minimum": policy.minimum_spread_ratio,
        "status": status,
    }


def separation_bounds(calls, bandwidth, reference_count, policy, rng):
    n = reference_count
    if len(calls) != 2 * n or n < policy.minimum_calls or any(len(c) < 2 for c in calls):
        raise ValueError("Sample separation requires complete pairs of independent ensemble calls")
    values = np.array(
        [pdist(call, "sqeuclidean").min() / (call.shape[1] * bandwidth**2) for call in calls]
    )
    reference, candidate = values[:n], values[n:]
    r, c = float(reference.mean()), float(candidate.mean())
    if r < 1e-8:
        return {
            "status": "pass",
            "reference": r,
            "candidate": c,
            "reason": "reference minimum sample separation below numerical resolution",
        }
    weights = rng.multinomial(n, np.full(n, 1 / n), size=policy.bootstrap) / n
    ratios = (weights @ candidate) / np.maximum(weights @ reference, 1e-12)
    lower, upper = np.quantile(ratios, [policy.alpha, 1 - policy.alpha], method="higher")
    return {
        "reference": r,
        "candidate": c,
        "ratio": c / r,
        "lower": float(lower),
        "upper": float(upper),
        "minimum": policy.minimum_sample_separation_ratio,
        "status": "pass"
        if lower > policy.minimum_sample_separation_ratio
        else "fail"
        if upper < policy.minimum_sample_separation_ratio
        else "inconclusive",
    }


def compare_calls(calibration, reference, candidate, case, policy, alignment_limits, seed=0):
    if len(calibration) != policy.calibration_calls:
        raise ValueError("Reference calibration call count differs from the frozen policy")
    anchor = calibration[0][0]
    calibrated = [
        features(call, anchor, case, alignment_limits, policy.feature_version)
        for call in calibration
    ]
    tested = [
        features(call, anchor, case, alignment_limits, policy.feature_version)
        for call in [*reference, *candidate]
    ]
    if any(set(row) != set(policy.margins) - {"joint"} for row in [*calibrated, *tested]):
        raise ValueError("Equivalence policy must cover all structural and model endpoints")
    rng = np.random.default_rng(seed)
    results = {}
    scales, supported = {}, {}
    for endpoint in calibrated[0]:
        values = np.concatenate([row[endpoint] for row in calibrated])
        distances = cdist(values, values, "sqeuclidean") / values.shape[1]
        typical = float(np.sqrt(np.median(distances[np.triu_indices(len(values), 1)])))
        low, high = policy.scale_bounds[endpoint]
        bandwidth = float(np.clip(typical, low, high))
        scales[endpoint], supported[endpoint] = (typical, bandwidth), typical <= high
    for endpoint, margin in policy.margins.items():
        if endpoint == "joint":
            typical, bandwidth = 1.0, 1.0
            reference_supported = all(supported.values())
            kernel = call_kernel(tested, {key: value[1] for key, value in scales.items()})
        else:
            typical, bandwidth = scales[endpoint]
            reference_supported = supported[endpoint]
            kernel = call_kernel([row[endpoint] for row in tested], bandwidth)
        measured = bounds(
            kernel,
            len(reference),
            policy,
            np.random.default_rng(seed) if policy.feature_version >= 2 else rng,
        )
        status = (
            "inconclusive"
            if not reference_supported
            else "pass"
            if measured["upper"] < margin
            else "fail"
            if measured["lower"] > margin
            else "inconclusive"
        )
        spread = None
        if policy.minimum_spread_ratio and endpoint in {
            "protein",
            "ligand",
            "interface",
            "diversity",
            "joint",
        }:
            spread = spread_bounds(
                kernel,
                len(reference),
                policy,
                np.random.default_rng(seed) if policy.feature_version >= 2 else rng,
            )
            if reference_supported and (status == "pass" or spread["status"] == "fail"):
                status = spread["status"]
        separation = None
        if policy.feature_version >= 4 and endpoint not in {"joint", "diversity"}:
            separation = separation_bounds(
                [row[endpoint] for row in tested],
                bandwidth,
                len(reference),
                policy,
                np.random.default_rng(seed),
            )
            if reference_supported and (status == "pass" or separation["status"] == "fail"):
                status = separation["status"]
        results[endpoint] = measured | {
            "margin": margin,
            "status": status,
            "reference_scale": typical,
            "bandwidth": bandwidth,
            "reference_supported": reference_supported,
            "spread": spread,
        }
        if policy.feature_version >= 4:
            results[endpoint]["sample_separation"] = separation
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
        "feature_version": policy.feature_version,
        "reference_supported": all(r["reference_supported"] for r in results.values()),
    }
