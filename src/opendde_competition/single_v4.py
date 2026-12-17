"""Single-structure-v4 evaluation: zero experimental coordinates, static caps, unimodal switches,
7 independent core outputs, 3-tier batch acceptance, and 2-stage winner confirmation."""

from __future__ import annotations

import itertools
import statistics
from dataclasses import dataclass, field
from math import isfinite

import numpy as np
from scipy.spatial.distance import cdist

from .chemistry import structure_errors
from .fidelity import aligned, rmsd
from .single import metric_error

CORE_METRICS = (
    "atom_plddt",
    "ptm",
    "iptm",
    "token_pair_pae",
    "token_pair_pde",
    "contact_probs",
)

DEFAULT_PER_COMPLEX_CAPS = {
    "protein_core_rmsd": 3.0,
    "ligand_pocket_rmsd": 2.5,
    "atom_plddt": 0.10,
    "ptm": 0.05,
    "iptm": 0.10,
    "token_pair_pae": 3.0,
    "token_pair_pde": 2.0,
    "contact_probs": 0.08,
}

DEFAULT_BATCH_MEDIAN_CAPS = {
    "protein_core_rmsd": 0.85,
    "ligand_pocket_rmsd": 1.00,
    "atom_plddt": 0.025,
    "ptm": 0.010,
    "iptm": 0.020,
    "token_pair_pae": 0.80,
    "token_pair_pde": 0.35,
    "contact_probs": 0.025,
}


@dataclass(frozen=True)
class PolicyV4:
    per_complex_caps: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_PER_COMPLEX_CAPS))
    batch_median_caps: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_BATCH_MEDIAN_CAPS))
    unimodal_prot_ref_max: float = 3.0
    unimodal_lig_ref_max: float = 2.0
    core_plddt_threshold: float = 0.70
    pocket_cutoff: float = 6.0
    minimum_separation: float = 0.6
    min_chem_valid_frac: float = 0.9375
    min_pass_frac: float = 0.90
    confirmation_stages: int = 2
    decoupled_incumbent: bool = True

    def __post_init__(self):
        required = {"protein_core_rmsd", "ligand_pocket_rmsd", *CORE_METRICS}
        if set(self.per_complex_caps) != required:
            raise ValueError("per_complex_caps must declare exact v4 structural and 6 core metric keys")
        if set(self.batch_median_caps) != required:
            raise ValueError("batch_median_caps must declare exact v4 structural and 6 core metric keys")
        for key in required:
            cap = self.per_complex_caps[key]
            mcap = self.batch_median_caps[key]
            if (
                type(cap) not in (int, float)
                or type(mcap) not in (int, float)
                or not (isfinite(cap) and isfinite(mcap) and 0 < mcap <= cap)
            ):
                raise ValueError(f"Invalid positive bounded caps for {key}")
        if not (0 < self.unimodal_prot_ref_max <= 10 and 0 < self.unimodal_lig_ref_max <= 10):
            raise ValueError("Invalid unimodal reference bounds")
        if not (0 <= self.core_plddt_threshold <= 1 and 2 <= self.pocket_cutoff <= 15):
            raise ValueError("Invalid core pLDDT or pocket cutoff")
        if not (0 < self.minimum_separation <= 2):
            raise ValueError("Invalid minimum physical separation")
        if not (0 < self.min_chem_valid_frac <= 1 and 0 < self.min_pass_frac <= 1):
            raise ValueError("Invalid batch fraction bounds")
        if self.confirmation_stages not in (1, 2):
            raise ValueError("confirmation_stages must be 1 or 2")


def _atom_residue_ids(case) -> list[str]:
    return [":".join(name.split(":")[:2]) for name in case.atoms]


def _ca_indices(case) -> list[int]:
    ca = [i for i in case.receptor if case.atoms[i].split(":")[-1] == "CA"]
    return ca if len(ca) >= 3 else list(case.receptor)


def dynamic_pocket_indices(ref_coords: np.ndarray, case, cutoff: float = 6.0) -> list[int]:
    """Derive pocket alignment anchors purely from the stock reference prediction (zero experimental coords)."""
    rec = np.asarray(case.receptor, dtype=int)
    lig = np.asarray(case.ligand, dtype=int)
    dists = cdist(ref_coords[rec], ref_coords[lig]).min(axis=1)
    res_keys = _atom_residue_ids(case)
    for c in (cutoff, max(cutoff, 8.0), max(cutoff, 10.0)):
        mask = dists <= c
        if mask.sum() >= 12:
            hit_res = {res_keys[rec[i]] for i in np.flatnonzero(mask)}
            pkt = [int(i) for i in case.receptor if res_keys[i] in hit_res]
            if len(pkt) >= 12:
                return pkt
    return _ca_indices(case)


def core_receptor_indices(ref_metrics: dict[str, np.ndarray], case, threshold: float = 0.70) -> list[int]:
    """Well-ordered protein core: receptor atoms with stock reference atom_plddt >= threshold."""
    plddt = ref_metrics["atom_plddt"]
    core = [int(i) for i in case.receptor if float(plddt[i]) >= threshold]
    if len(core) >= max(12, int(0.40 * len(case.receptor))):
        return core
    return list(case.receptor)


def chemistry_v4(sample, case, policy: PolicyV4) -> list[str]:
    """Check ligand bonds, chirality, backbone continuity, and clashes against ALL receptor heavy atoms."""
    definition = vars(case) | {"pocket": case.receptor}
    return structure_errors(sample[0], definition, policy.minimum_separation)


def _compare_pair(candidate, reference, case, policy: PolicyV4, *, enforce_prot=True, enforce_lig=True) -> dict:
    ref_coords, ref_metrics = reference
    core = core_receptor_indices(ref_metrics, case, policy.core_plddt_threshold)
    pocket = dynamic_pocket_indices(ref_coords, case, policy.pocket_cutoff)
    caps = policy.per_complex_caps

    best = None
    for sym_idx, permutation in enumerate(case.permutations):
        moving = candidate[0][list(permutation)]
        core_aligned = aligned(moving, ref_coords, core)
        pocket_aligned = aligned(moving, ref_coords, pocket)
        distances = {
            "protein_core_rmsd": rmsd(core_aligned[core], ref_coords[core]),
            "ligand_pocket_rmsd": rmsd(pocket_aligned[list(case.ligand)], ref_coords[list(case.ligand)]),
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

        for key in CORE_METRICS:
            value = candidate[1][key]
            for axes, mapping in (
                (case.metric_atom_axes.get(key, ()), permutation),
                (case.metric_chain_axes.get(key, ()), chain_map),
                (case.metric_token_axes.get(key, ()), case.token_permutation(permutation)),
            ):
                for axis in axes:
                    value = np.take(value, mapping, axis=axis)
            distances[key] = metric_error(value, ref_metrics[key], key, case, weighted_contacts=True)

        active_keys = list(CORE_METRICS)
        if enforce_prot:
            active_keys.append("protein_core_rmsd")
        if enforce_lig:
            active_keys.append("ligand_pocket_rmsd")
        normalized = max(distances[k] / caps[k] for k in active_keys)
        row = {
            "symmetry": sym_idx,
            "distances": distances,
            "normalized": normalized,
            "core_atoms": len(core),
            "pocket_atoms": len(pocket),
        }
        if best is None or row["normalized"] < best["normalized"]:
            best = row
    return best


def calibrate_v4(references, case, policy: PolicyV4 = PolicyV4()) -> dict:
    """Calibrate unimodal structural switches from 3 varied-seed stock calls. Never discards diffuse complexes."""
    if len(references) != 3:
        raise ValueError("single-structure-v4 calibration requires exactly three independent stock calls")
    missing_metrics = set(CORE_METRICS) - set(case.metric_shapes)
    if missing_metrics:
        raise ValueError(f"Case missing required v4 core metrics: {sorted(missing_metrics)}")

    errors = [chemistry_v4(sample, case, policy) for sample in references]
    valid_indices = [i for i, err in enumerate(errors) if not err]
    pairs = []
    for a, b in itertools.combinations(range(3), 2):
        comp = _compare_pair(references[a], references[b], case, policy)
        pairs.append(
            {
                "a": a,
                "b": b,
                "both_chem_valid": (not errors[a]) and (not errors[b]),
                "protein_core_rmsd": comp["distances"]["protein_core_rmsd"],
                "ligand_pocket_rmsd": comp["distances"]["ligand_pocket_rmsd"],
                "distances": comp["distances"],
            }
        )

    valid_pairs = [p for p in pairs if p["both_chem_valid"]]
    unimodal_prot = len(valid_pairs) == 3 and all(
        p["protein_core_rmsd"] <= policy.unimodal_prot_ref_max for p in valid_pairs
    )
    unimodal_lig = len(valid_pairs) == 3 and all(
        p["ligand_pocket_rmsd"] <= policy.unimodal_lig_ref_max for p in valid_pairs
    )
    return {
        "calls": 3,
        "status": "eligible" if valid_indices else "excluded",
        "reference_indices": tuple(valid_indices),
        "geometry_errors": errors,
        "unimodal_prot": unimodal_prot,
        "unimodal_lig": unimodal_lig,
        "pairs": pairs,
    }


def assess_v4(candidate, references, calibration, case, policy: PolicyV4 = PolicyV4()) -> dict:
    """Assess one candidate pairwise against each valid stock reference (never averaged)."""
    if calibration["status"] != "eligible" or not calibration["reference_indices"]:
        raise ValueError("Cannot assess a complex with zero chemically valid stock references")
    errors = chemistry_v4(candidate, case, policy)
    u_prot = bool(calibration["unimodal_prot"])
    u_lig = bool(calibration["unimodal_lig"])

    matches = []
    for idx in calibration["reference_indices"]:
        comp = _compare_pair(
            candidate, references[idx], case, policy, enforce_prot=u_prot, enforce_lig=u_lig
        )
        matches.append(comp | {"reference": idx})
    best = min(matches, key=lambda row: (row["normalized"], row["reference"]))

    caps = policy.per_complex_caps
    failures = []
    if errors:
        failures.append("chemistry")
    if u_prot and best["distances"]["protein_core_rmsd"] > caps["protein_core_rmsd"]:
        failures.append("protein_core_rmsd")
    if u_lig and best["distances"]["ligand_pocket_rmsd"] > caps["ligand_pocket_rmsd"]:
        failures.append("ligand_pocket_rmsd")
    for key in CORE_METRICS:
        if best["distances"][key] > caps[key]:
            failures.append(key)

    return {
        "passed": len(failures) == 0,
        "chem_valid": len(errors) == 0,
        "geometry_errors": errors,
        "unimodal_prot": u_prot,
        "unimodal_lig": u_lig,
        "match": best,
        "limits": dict(caps),
        "failures": failures,
    }


def assess_batch_v4(case_assessments: dict[str, dict] | list[dict], policy: PolicyV4 = PolicyV4()) -> dict:
    """3-tier batch acceptance: hard chemistry floor + per-complex pass rate + 8 static batch median caps."""
    items = list(case_assessments.values()) if isinstance(case_assessments, dict) else list(case_assessments)
    if not items:
        raise ValueError("Empty batch assessment")
    n = len(items)
    chem_frac = sum(1 for c in items if c["chem_valid"]) / n
    pass_frac = sum(1 for c in items if c["passed"]) / n

    median_checks = {}
    median_failures = []
    for key, mcap in policy.batch_median_caps.items():
        if key == "protein_core_rmsd":
            vals = [c["match"]["distances"]["protein_core_rmsd"] for c in items if c["unimodal_prot"]]
        elif key == "ligand_pocket_rmsd":
            vals = [c["match"]["distances"]["ligand_pocket_rmsd"] for c in items if c["unimodal_lig"]]
        else:
            vals = [c["match"]["distances"][key] for c in items]
        if vals:
            med = float(statistics.median(vals))
            ok = med <= mcap
            median_checks[key] = {"median": med, "limit": mcap, "n": len(vals), "passed": ok}
            if not ok:
                median_failures.append(key)
        else:
            median_checks[key] = {"median": 0.0, "limit": mcap, "n": 0, "passed": True}

    chem_ok = chem_frac >= policy.min_chem_valid_frac
    pass_ok = pass_frac >= policy.min_pass_frac
    passed = chem_ok and pass_ok and not median_failures
    return {
        "passed": passed,
        "batch_size": n,
        "chem_valid_count": sum(1 for c in items if c["chem_valid"]),
        "chem_valid_frac": chem_frac,
        "chem_floor_passed": chem_ok,
        "per_complex_pass_count": sum(1 for c in items if c["passed"]),
        "per_complex_pass_frac": pass_frac,
        "per_complex_bar_passed": pass_ok,
        "median_checks": median_checks,
        "median_failures": median_failures,
    }


def two_stage_decision(
    stage1_fidelity_passed: bool,
    stage1_speed_passed: bool,
    stage1_stable: bool,
    *,
    confirmation_stages: int = 2,
    stage2_fidelity_passed: bool | None = None,
    stage2_speed_passed: bool | None = None,
    stage2_stable: bool | None = None,
    competitive: bool = True,
) -> dict:
    """Resolve 1-stage or 2-stage winner confirmation cleanly."""
    if not stage1_fidelity_passed:
        return {"outcome": "challenger_fidelity_failed", "promoted": False, "stage": 1}
    if not stage1_stable:
        return {"outcome": "timing_inconclusive", "promoted": False, "stage": 1}
    if not stage1_speed_passed:
        return {"outcome": "not_faster", "promoted": False, "stage": 1}
    if confirmation_stages == 1:
        return {
            "outcome": "promoted" if competitive else "provisional_win",
            "promoted": competitive,
            "stage": 1,
        }
    if stage2_fidelity_passed is None:
        return {"outcome": "awaiting_stage2_confirmation", "promoted": False, "stage": 1}
    if not stage2_fidelity_passed:
        return {"outcome": "stage2_fidelity_failed", "promoted": False, "stage": 2}
    if not stage2_stable:
        return {"outcome": "stage2_timing_inconclusive", "promoted": False, "stage": 2}
    if not stage2_speed_passed:
        return {"outcome": "stage2_not_faster", "promoted": False, "stage": 2}
    return {
        "outcome": "promoted" if competitive else "provisional_win",
        "promoted": competitive,
        "stage": 2,
    }
