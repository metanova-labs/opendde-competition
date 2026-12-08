"""Select one common calibrated margin; only untouched validation can approve it."""

import argparse
import copy
import hashlib
import math
from pathlib import Path

from analyze_equivalence import REUSE_CONTROLS, analysis_provenance, scale_bounds
from analyze_study import read_json
from validate_equivalence import CONTROLS, CRITERIA, numerical_environment, sources
from validation_runs import inventory, read_plan, timing_controls

from opendde_competition.codec import atomic_json, digest
from opendde_competition.equivalence import MAX_DISTANCE

SAMPLE_RATIOS = (0.1, 0.01, 0.001, 0.0001)


def separation_passes(row, ratio):
    if row is None:
        return True
    if ratio is None or "lower" not in row:
        return row["status"] == "pass"
    return math.isfinite(row["lower"]) and row["lower"] > ratio


def score(endpoints, sample_ratio=None):
    if not endpoints or any(
        not math.isfinite(row["upper"]) or row["upper"] < 0 for row in endpoints.values()
    ):
        raise ValueError("Every endpoint needs a finite nonnegative upper bound")
    if any(
        not row["reference_supported"]
        or (row.get("spread") and row["spread"]["status"] != "pass")
        or not separation_passes(row.get("sample_separation"), sample_ratio)
        for row in endpoints.values()
    ):
        return math.inf
    return max(row["upper"] for row in endpoints.values())


def separation(rows, controls, sample_ratio=None):
    required = set(controls) | {"stock"}
    if not rows or any(not required <= row["comparisons"].keys() for row in rows):
        raise ValueError("Missing required calibration controls")
    values = {
        kind: sorted(score(row["comparisons"][kind], sample_ratio) for row in rows)
        for kind in required
    }
    n = len(rows)
    stock_required = math.ceil(n * CRITERIA["minimum_stock_pass_fraction"])
    allowed = n - math.ceil(n * CRITERIA["minimum_damage_block_fraction"])
    lower = values["stock"][stock_required - 1]
    upper = min(MAX_DISTANCE, *(v[allowed] for k, v in values.items() if k != "stock"))
    margin = (lower + upper) / 2 if lower < upper else None
    return {
        "cases": n,
        "minimum_stock_passes": stock_required,
        "maximum_passes_per_damage_control": allowed,
        "stock_boundary": lower if math.isfinite(lower) else None,
        "damage_boundary": upper,
        "margin": margin,
        "passes": {kind: sum(v < margin for v in scores) for kind, scores in values.items()}
        if margin is not None
        else None,
    }


def calibration_sources(plan, allow_reanalysis):
    current = sources()
    if plan.get("partition") != "calibration" or plan["analysis_sources"].keys() != current.keys():
        raise ValueError("Reanalysis requires the original calibration source inventory")
    changed = {name for name, sha in current.items() if plan["analysis_sources"][name] != sha}
    if changed and (
        not allow_reanalysis
        or changed - {"equivalence.py", "analyze_equivalence.py", "validate_equivalence.py"}
    ):
        raise ValueError(
            "Only explicitly requested calibration scorer reanalysis is allowed; collection and runtime code must match"
        )
    return {"collection": plan["analysis_sources"], "analysis": current, "changed": sorted(changed)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("analyses", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--feature-version", type=int, choices=(3, 4), default=3)
    parser.add_argument("--reanalyze-calibration", action="store_true")
    args = parser.parse_args()
    plan, cases = read_plan(args.root)
    if (
        plan["partition"] != "calibration"
        or plan["collection"] != "fresh-stock-containers-v1"
        or len(cases) != 24
        or plan["numerical_environment"] != numerical_environment()
    ):
        raise ValueError("Use the complete frozen fresh-container calibration, never holdout data")
    source_evidence = calibration_sources(plan, args.reanalyze_calibration)
    indexed = inventory(args.root, plan, cases)
    protocol_sha256 = hashlib.sha256(
        (args.root / "prepared/protocol.json").read_bytes()
    ).hexdigest()
    template = read_json(args.root / "prepared/gate.json")
    controls = [*CONTROLS, *("metric:" + key for key in cases[0].metric_shapes), "ligand_noise_1"]
    if args.feature_version >= 4:
        controls.extend(REUSE_CONTROLS)
    endpoints = set(template["policy"]["margins"])
    if template["policy"]["scale_bounds"] != {key: list(scale_bounds(key)) for key in endpoints}:
        raise ValueError("Analysis and collection scale bounds differ")
    trials, selected = [], None
    for count in (8, 12, 16, 20):
        root = args.analyses / f"fresh-{count}-v{args.feature_version}"
        scope = read_json(root / "scope.json")
        if any(
            scope.get(k) != v
            for k, v in {
                "approved": False,
                "partition": "calibration",
                "feature_version": args.feature_version,
                "paired_bootstrap": True,
                "minimum_spread_ratio": 0.1,
                **({"minimum_sample_separation_ratio": 0.001} if args.feature_version >= 4 else {}),
                "individual_metric_controls": True,
                "calls_per_group": count,
                "calibration_calls": 8,
                "source_protocol_sha256": protocol_sha256,
                "seed_design": "same seed pairs in fresh competition containers",
                "analysis": analysis_provenance(),
            }.items()
        ):
            raise ValueError("Calibration analysis differs from its declared design or source")
        rows = [read_json(root / f"{case.id}.json") for case in cases]
        if any(
            row["case"] != case.id
            or row["calls"] != count
            or set(row["comparisons"])
            != set(controls) | {"ligand_2", "ligand_5", "confidence_shuffle"}
            or any(set(values) != endpoints for values in row["comparisons"].values())
            or (
                args.feature_version >= 4
                and any(
                    not isinstance(value.get("sample_separation"), dict)
                    for values in row["comparisons"].values()
                    for endpoint, value in values.items()
                    if endpoint not in {"joint", "diversity"}
                )
            )
            for case, row in zip(cases, rows, strict=True)
        ):
            raise ValueError("Incomplete or mismatched calibration analysis")
        sessions = {s["id"]: s for s in plan["sessions"]}
        for row in rows:
            expected = [
                {
                    "session": name,
                    "seed": sessions[name]["case_seeds"][row["case"]][repeat],
                    "output_sha256": indexed[name, row["case"], repeat][0]["output_sha256"],
                }
                for name, n in (
                    ("stock-calibration", 8),
                    ("stock-reference", count),
                    ("stock-candidate", count),
                )
                for repeat in range(n)
            ]
            if row["inputs"] != expected:
                raise ValueError("Calibration analysis inputs differ from the saved run receipts")
        timing = template["timing"] | {"repeats": count}
        observed = timing_controls(indexed, cases, timing)
        analysis_sha = digest({p.name: read_json(p) for p in sorted(root.glob("*.json"))})
        for ratio in SAMPLE_RATIOS if args.feature_version >= 4 else (None,):
            trial = separation(rows, controls, ratio) | {
                "repeats": count,
                "minimum_sample_separation_ratio": ratio,
                "analysis_sha256": analysis_sha,
                "timing": observed,
            }
            trials.append(trial)
            if (
                selected is None
                and trial["margin"] is not None
                and observed["stable_fraction"] >= CRITERIA["minimum_stable_timing_fraction"]
                and observed["unchanged_qualifications"] == 0
            ):
                selected = trial
    report = {
        "approved": False,
        "method": "Smallest feasible repeat count, strongest feasible sample-separation ratio from the declared grid, then midpoint of the common-margin interval meeting all case-level calibration criteria",
        "sample_separation_ratio_grid": list(SAMPLE_RATIOS) if args.feature_version >= 4 else [],
        "scope": "Empirical calibration selection, not a finite-sample error guarantee or held-out acceptance; minor-pose and reassociation controls are descriptive",
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "source_evidence": source_evidence,
        "feature_version": args.feature_version,
        "protocol_sha256": protocol_sha256,
        "trials": trials,
        "selected_repeats": selected["repeats"] if selected else None,
    }
    args.output.mkdir(parents=True, exist_ok=False)
    atomic_json(args.output / "selection.json", report)
    if selected:
        gate = copy.deepcopy(template)
        gate["status"] = "selected on calibration; requires untouched validation"
        gate["policy"]["margins"] = dict.fromkeys(sorted(endpoints), selected["margin"])
        gate["policy"]["minimum_calls"] = selected["repeats"]
        gate["policy"]["feature_version"] = args.feature_version
        if args.feature_version >= 4:
            gate["policy"]["minimum_sample_separation_ratio"] = selected[
                "minimum_sample_separation_ratio"
            ]
        gate["timing"]["repeats"] = selected["repeats"]
        gate["calibration_selection_sha256"] = digest(report)
        atomic_json(args.output / "gate.json", gate)


if __name__ == "__main__":
    main()
