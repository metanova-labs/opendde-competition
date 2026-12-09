"""Single-structure agreement with bounded, default-only reference calibration."""

import itertools
import statistics
from dataclasses import dataclass
from math import isfinite

import numpy as np

from .chemistry import structure_errors
from .fidelity import aligned, rmsd


@dataclass(frozen=True)
class SinglePolicy:
    protein_rmsd: tuple[float, float]
    ligand_rmsd: tuple[float, float]
    metric_mae: dict[str, tuple[float, float]]
    minimum_separation: float = 0.6
    reference_mode: str = "adaptive"

    def __post_init__(self):
        if self.reference_mode not in ("adaptive", "consensus", "supported"):
            raise ValueError("Unknown reference calibration mode")
        if not self.metric_mae or not 0 < self.minimum_separation <= 2:
            raise ValueError("Explicit output tolerances and a physical separation are required")
        for bounds in (self.protein_rmsd, self.ligand_rmsd, *self.metric_mae.values()):
            if (
                len(bounds) != 2
                or not all(type(v) in (int, float) and isfinite(v) for v in bounds)
                or not 0 < bounds[0] <= bounds[1]
            ):
                raise ValueError("Each endpoint needs a positive floor and finite cap")

    @property
    def bounds(self):
        return {"protein_rmsd": self.protein_rmsd, "ligand_rmsd": self.ligand_rmsd} | {
            "model:" + key: bounds for key, bounds in self.metric_mae.items()
        }


def chemistry(sample, case, policy):
    return structure_errors(sample[0], vars(case), policy.minimum_separation)


def metric_error(value, target, key, case, weighted_contacts=False):
    delta = np.abs(value - target)
    errors = [float(np.mean(delta))]
    weights = None
    if key == "contact_probs" and weighted_contacts:
        weights = np.clip(np.maximum(value, target), 0, 1)
        np.fill_diagonal(weights, 0)
    atom_groups = (case.receptor, case.ligand)
    token_groups = (
        tuple(tuple(sorted({case.atom_to_token[i] for i in group})) for group in atom_groups)
        if case.atom_to_token
        else ()
    )
    chain_groups = tuple((i,) for i in range(len(case.chain_order)))
    for axes, groups in (
        (case.metric_atom_axes.get(key, ()), atom_groups),
        (case.metric_chain_axes.get(key, ()), chain_groups),
        (case.metric_token_axes.get(key, ()), token_groups),
    ):
        for chosen in itertools.product(groups, repeat=len(axes)) if axes else ():
            block = delta
            block_weights = weights
            for axis, indices in zip(axes, chosen, strict=True):
                block = np.take(block, indices, axis=axis)
                if block_weights is not None:
                    block_weights = np.take(block_weights, indices, axis=axis)
            errors.append(float(np.mean(block)))
            if block_weights is not None and block_weights.sum() > 0:
                errors.append(float(np.sum(block * block_weights) / block_weights.sum()))
    if key == "contact_probs":
        contacts = np.maximum(value, target) >= 0.5
        np.fill_diagonal(contacts, False)
        if contacts.any():
            errors.append(float(np.mean(delta[contacts])))
    return max(errors)


def pair_matches(candidate, reference, case, policy, limits=None, weighted_contacts=False):
    if set(policy.metric_mae) != set(case.metric_shapes):
        raise ValueError("Every required output needs an explicit tolerance")
    target, target_metrics = reference
    limits = limits or {key: cap for key, (_, cap) in policy.bounds.items()}
    for symmetry, permutation in enumerate(case.permutations):
        moving = candidate[0][list(permutation)]
        global_aligned = aligned(moving, target, case.receptor)
        pocket_aligned = aligned(moving, target, case.pocket)
        distances = {
            "protein_rmsd": rmsd(global_aligned[list(case.receptor)], target[list(case.receptor)]),
            "ligand_rmsd": rmsd(pocket_aligned[list(case.ligand)], target[list(case.ligand)]),
        }
        chain_map = []
        for chain in case.chain_order:
            mapped = {
                case.atoms[permutation[i]].split(":")[0]
                for i, atom in enumerate(case.atoms)
                if atom.split(":")[0] == chain
            }
            if len(mapped) != 1:
                raise ValueError("Symmetry must map entire chains")
            chain_map.append(case.chain_order.index(mapped.pop()))
        for key in case.metric_shapes:
            value = candidate[1][key]
            for axes, mapping in (
                (case.metric_atom_axes.get(key, ()), permutation),
                (case.metric_chain_axes.get(key, ()), chain_map),
                (case.metric_token_axes.get(key, ()), case.token_permutation(permutation)),
            ):
                for axis in axes:
                    value = np.take(value, mapping, axis=axis)
            distances["model:" + key] = metric_error(
                value, target_metrics[key], key, case, weighted_contacts
            )
        normalized = max(value / limits[key] for key, value in distances.items())
        yield {"distances": distances, "symmetry": symmetry, "normalized": normalized}


def pair(candidate, reference, case, policy, limits=None, weighted_contacts=False):
    return min(
        pair_matches(candidate, reference, case, policy, limits, weighted_contacts),
        key=lambda r: r["normalized"],
    )


def calibrate(reference, case, policy, *, weighted_contacts=False):
    if len(reference) not in (3, 5):
        raise ValueError("Reference calibration needs three or five independent calls")
    errors = [chemistry(sample, case, policy) for sample in reference]
    pairs = {
        (a, b): pair(reference[a], reference[b], case, policy, weighted_contacts=weighted_contacts)
        for a, b in itertools.combinations(range(len(reference)), 2)
    }
    required = 3 if len(reference) == 3 or policy.reference_mode != "adaptive" else 4
    clusters = []
    for count in range(len(reference), required - 1, -1):
        for indices in itertools.combinations(range(len(reference)), count):
            if any(errors[i] for i in indices):
                continue
            edges = [pairs[a, b] for a, b in itertools.combinations(indices, 2)]
            scale = max(edge["normalized"] for edge in edges)
            if scale <= 0.5:
                clusters.append((scale, indices, edges))
        if clusters:
            break
    evidence = {
        "calls": len(reference),
        "geometry_errors": errors,
        "pairs": [{"a": a, "b": b, **value} for (a, b), value in pairs.items()],
    }
    if not clusters:
        return evidence | {
            "status": "need_more" if len(reference) < 5 else "excluded",
            "reason": "default_reference_unstable_or_invalid",
        }
    _, indices, edges = min(clusters)
    tolerances = {
        key: cap
        if policy.reference_mode != "adaptive" and key != "model:contact_probs"
        else max(floor, 2 * max(edge["distances"][key] for edge in edges))
        for key, (floor, cap) in policy.bounds.items()
    }
    if policy.reference_mode == "supported":
        core = indices
        evidence["core_reference_indices"] = core
        indices += tuple(
            i
            for i, sample in enumerate(reference)
            if i not in core
            and not errors[i]
            and any(
                pair(sample, reference[j], case, policy, tolerances, weighted_contacts)[
                    "normalized"
                ]
                <= 1
                for j in core
            )
        )
    return evidence | {"status": "eligible", "reference_indices": indices, "limits": tolerances}


def assess(
    candidate,
    reference,
    calibration,
    case,
    policy,
    experimental=None,
    *,
    interface=False,
    weighted_contacts=False,
):
    if interface and experimental is None:
        raise ValueError("Interface acceptance requires a pinned experimental reference")
    if interface:
        weighted_contacts = True
        original = assess(
            candidate, reference, calibration, case, policy, experimental, weighted_contacts=True
        )
        if original["passed"] or original["geometry_errors"]:
            return original
    if calibration["status"] != "eligible":
        raise ValueError("A candidate cannot make its own reference eligible")
    limits = calibration["limits"]
    if set(limits) != set(policy.bounds) or any(
        not floor <= limits[key] <= cap for key, (floor, cap) in policy.bounds.items()
    ):
        raise ValueError("Calibrated tolerances exceed their frozen bounds")
    errors = chemistry(candidate, case, policy)
    matches, comparisons_by_reference, contact_errors = [], {}, {}
    alternatives = (
        experimental.alternatives(candidate, case, policy, all_symmetries=interface)
        if experimental
        else [((), None)]
    )
    if interface and not alternatives:
        return original
    for accepted, native in alternatives:
        selection_limits = limits | dict.fromkeys(accepted, 1e300)
        for index in calibration["reference_indices"]:
            contact = (
                experimental.interface_alternative(
                    candidate, reference[index], case, native["symmetry"]
                )
                if interface and experimental and "ligand_rmsd" in accepted
                else None
            )
            if interface and not contact:
                continue
            cache_key = index, frozenset(accepted)
            if cache_key not in comparisons_by_reference:
                comparisons_by_reference[cache_key] = tuple(
                    pair_matches(
                        candidate,
                        reference[index],
                        case,
                        policy,
                        selection_limits,
                        weighted_contacts,
                    )
                )
            comparisons = comparisons_by_reference[cache_key]
            if not contact:
                comparisons = (min(comparisons, key=lambda row: row["normalized"]),)
            for comparison in comparisons:
                measured = comparison.copy()
                default_distances = measured["distances"]
                distances, thresholds = default_distances.copy(), limits.copy()
                basis = {key: "default" for key in ("protein_rmsd", "ligand_rmsd")}
                for key in accepted:
                    if distances[key] > thresholds[key]:
                        distances[key], thresholds[key] = (
                            native["distances"][key],
                            policy.bounds[key][0],
                        )
                        basis[key] = "experimental"
                if contact:
                    known, unknown, evidence = contact
                    mapping = case.token_permutation(case.permutations[measured["symmetry"]])
                    value = candidate[1]["contact_probs"][np.ix_(mapping, mapping)]
                    target = reference[index][1]["contact_probs"]
                    contact_key = index, measured["symmetry"]
                    if contact_key not in contact_errors:
                        remaining = metric_error(
                            np.where(known, target, value),
                            target,
                            "contact_probs",
                            case,
                            weighted_contacts,
                        )
                        active = unknown & (np.maximum(value, target) >= 0.5)
                        for mask in (unknown, active):
                            if mask.any():
                                remaining = max(
                                    remaining, float(np.abs(value[mask] - target[mask]).mean())
                                )
                                weights = np.clip(np.maximum(value[mask], target[mask]), 0, 1)
                                if weighted_contacts and weights.sum() > 0:
                                    remaining = max(
                                        remaining,
                                        float(
                                            np.sum(np.abs(value[mask] - target[mask]) * weights)
                                            / weights.sum()
                                        ),
                                    )
                        contact_errors[contact_key] = remaining
                    remaining = contact_errors[contact_key]
                    if remaining < distances["model:contact_probs"]:
                        distances["model:contact_probs"] = remaining
                        basis["model:contact_probs"] = "experimental_interface"
                        measured["interface_contacts"] = evidence
                measured |= {"reference": index, "distances": distances}
                if experimental:
                    measured |= {
                        "default_distances": default_distances,
                        "experimental": native,
                        "basis": basis,
                        "thresholds": thresholds,
                    }
                measured["normalized"] = max(
                    value / thresholds[key] for key, value in distances.items()
                )
                matches.append(measured)
    if interface and not matches:
        return original
    best = min(matches, key=lambda row: (row["normalized"], row["reference"]))
    limits = best.get("thresholds", limits)
    result = {
        "passed": not errors and best["normalized"] <= 1,
        "geometry_errors": errors,
        "match": best,
        "limits": limits,
        "failures": [key for key, value in best["distances"].items() if value > limits[key]],
    }
    if experimental:
        result["experimental_reference"] = experimental.sha256
    return result


def qualified_cases(jobs, eligible):
    if set(eligible) != {job["id"] for job in jobs} or any(
        type(v) is not bool for v in eligible.values()
    ):
        raise ValueError("Eligibility must cover every drawn case")
    strata = sorted({job["stratum"] for job in jobs})
    target = max(len(strata), len(jobs) // 2)
    chosen = set()
    for stratum in strata:
        first = next((j["id"] for j in jobs if j["stratum"] == stratum and eligible[j["id"]]), None)
        if first is None:
            raise ValueError("Reference eligibility does not cover every workload stratum")
        chosen.add(first)
    for job in jobs:
        if len(chosen) >= target:
            break
        if eligible[job["id"]]:
            chosen.add(job["id"])
    if len(chosen) < target:
        raise ValueError("Insufficient eligible reference cases in the fixed draw")
    return [job["id"] for job in jobs if job["id"] in chosen]


def speed_decision(challenger, incumbent, reference, timing):
    if len(reference) != 3 or any(
        type(t) not in (float, int) or not isfinite(t) or t <= 0
        for t in (challenger, incumbent, *reference)
    ):
        raise ValueError("Positive observed times and three matched default calls are required")
    cv = statistics.stdev(reference) / statistics.mean(reference)
    margin = max(timing["absolute_margin"], incumbent * timing["relative_margin"])
    stable = cv <= timing["maximum_cv"]
    return {
        "faster": stable and incumbent - challenger > margin,
        "stable": stable,
        "reference_timing_cv": cv,
        "competitor_timing_cv": None,
        "scope": "One execution per competitor; stability check uses three default calls only",
        "challenger_seconds": challenger,
        "incumbent_seconds": incumbent,
        "speedup": incumbent / challenger,
        "required_improvement_seconds": margin,
    }
