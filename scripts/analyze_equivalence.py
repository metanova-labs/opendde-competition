"""Calibration-only repeated-call diagnostics; never approves a competition policy."""

import argparse
import hashlib
import inspect
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import scipy
from analyze_study import load_prediction, native_metrics, read_json, selected_receipts
from scipy.spatial.distance import cdist
from validation_runs import case_calls, inventory

from opendde_competition.challenge import Case
from opendde_competition.codec import atomic_json
from opendde_competition.equivalence import (
    EquivalencePolicy,
    bounds,
    call_kernel,
    features,
    separation_bounds,
    spread_bounds,
)
from opendde_competition.fidelity import Thresholds

REUSE_CONTROLS = ("four_unique_jitter", "three_unique_jitter", "copied_metrics")


def samples(values, case):
    result = []
    for i, coordinates in enumerate(values["coordinates"]):
        metrics = {}
        for endpoint, shape in case.metric_shapes.items():
            keys = [f"{group}/{i}/{endpoint}" for group in ("summary", "full")]
            available = [values[key] for key in keys if key in values]
            if len(available) != 1 or available[0].shape != tuple(shape):
                raise ValueError("Captured metric does not match the case schema")
            metrics[endpoint] = np.asarray(available[0], dtype=np.float64)
        result.append((coordinates, metrics))
    return result


def scale_bounds(endpoint):
    if endpoint == "joint":
        return 1.0, 1.0
    if endpoint in {"protein_local", "ligand_local"}:
        return 0.05, 5.0
    if endpoint in {"protein_chirality", "ligand_chirality"}:
        return 0.01, 2.0
    if endpoint in {"complex", "protein", "pocket"}:
        return 0.05, 50.0
    if endpoint in {"ligand", "interface", "diversity"}:
        return 0.1, 100.0
    if endpoint == "contacts":
        return 0.02, 1.0
    if endpoint in {"chemistry", "model:has_clash"}:
        return 0.1, 1.0
    if endpoint == "model:plddt":
        return 0.5, 100.0
    if any(name in endpoint for name in ("pae", "pde")):
        return 0.05, 50.0
    return 0.005, 100.0 if endpoint == "model:ranking_score" else 1.0


def altered(call, case, kind, rng):
    if kind == "copied_metrics":
        return [(sample[0], call[0][1]) for sample in call]
    if kind in {"four_unique_jitter", "three_unique_jitter"}:
        unique = 4 if kind == "four_unique_jitter" else 3
        if len(call) != 5:
            raise ValueError("Partial reuse controls require five samples")
        return [
            *call[:unique],
            *[(x + rng.normal(0, 1e-5, x.shape), metrics) for x, metrics in call[: 5 - unique]],
        ]
    if kind == "collapse":
        return [call[0]] * len(call)
    if kind == "confidence_shuffle":
        return [(sample[0], call[(i + 1) % len(call)][1]) for i, sample in enumerate(call)]
    result = []
    for coordinates, metrics in call:
        x = coordinates.copy()
        metrics = {key: value.copy() for key, value in metrics.items()}
        if kind == "ligand_noise_1":
            x[list(case.ligand)] += rng.normal(size=(len(case.ligand), 3)) / 3**0.5
        elif kind.startswith("ligand_"):
            x[list(case.ligand)] += [float(kind.split("_")[1]), 0, 0]
        elif kind == "protein_noise_1":
            x[list(case.receptor)] += rng.normal(size=(len(case.receptor), 3)) / 3**0.5
        elif kind.startswith("metric:"):
            key = kind.removeprefix("metric:")
            value = metrics[key]
            if key == "has_clash":
                metrics[key] = 1 - value
            elif "pae" in key or "pde" in key:
                metrics[key] = value + 5
            elif key == "ranking_score":
                metrics[key] = value - 0.1
            else:
                maximum, change = (100, 10) if key == "plddt" else (1, 0.1)
                metrics[key] = np.where(value <= maximum - change, value + change, value - change)
        elif kind == "confidence":
            for key in metrics:
                if key == "plddt":
                    metrics[key] = np.maximum(0, metrics[key] - 10)
                elif "plddt" in key or "ptm" in key:
                    metrics[key] = np.maximum(0, metrics[key] - 0.1)
                elif "pae" in key or "pde" in key:
                    metrics[key] += 5
                elif key == "ranking_score":
                    metrics[key] -= 0.1
                elif key == "has_clash":
                    metrics[key] = 1 - metrics[key]
                elif key in {"contact_probs", "disorder"}:
                    metrics[key] = np.minimum(1, metrics[key] + 0.1)
                else:
                    raise ValueError("No declared perturbation for " + key)
        else:
            raise ValueError(kind)
        result.append((x, metrics))
    return result


def stock_receipts(root, protocol, case_ids):
    paths, adjudication = selected_receipts(root)
    sessions = {row["id"]: row for row in protocol["sessions"]}
    indexed, seen = defaultdict(list), set()
    for path in paths:
        row = read_json(path)
        session, position = path.parent.parent.name, row["round"]
        declared_session = row.get("session", session)
        row = row | {"session": session}
        identity = (session, row["case"], position)
        if (
            declared_session != session
            or session not in sessions
            or row["case"] not in case_ids
            or type(position) is not int
            or not 0 <= position < len(sessions[session]["seeds"])
            or row["seed"] != sessions[session]["seeds"][position]
            or identity in seen
        ):
            raise ValueError("Receipt differs from the frozen call plan or duplicates a call")
        seen.add(identity)
        if session.startswith("stock-"):
            indexed[row["case"]].append((row, path))
    return indexed, adjudication


def analysis_provenance():
    paths = [
        Path(__file__),
        Path(__file__).with_name("analyze_study.py"),
        Path(inspect.getfile(features)),
        Path(inspect.getfile(Thresholds)),
    ]
    return {
        "source_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        "numpy": np.__version__,
        "scipy": scipy.__version__,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--calls", type=int, default=20)
    parser.add_argument("--case")
    parser.add_argument("--native", type=Path)
    parser.add_argument("--structures", type=Path)
    parser.add_argument("--paired", action="store_true")
    parser.add_argument("--candidate-root", type=Path)
    parser.add_argument("--candidate-structures", type=Path)
    parser.add_argument("--minimum-spread-ratio", type=float, default=0.1)
    parser.add_argument("--individual-metrics", action="store_true")
    parser.add_argument("--feature-version", type=int, choices=(2, 3, 4), default=2)
    args = parser.parse_args()
    if not 4 <= args.calls <= 20:
        parser.error("Use 4–20 independent calls per compared group")
    protocol = read_json(args.root / "prepared/protocol.json")
    fresh = protocol.get("collection") == "fresh-stock-containers-v1"
    allowed = {
        row["system_id"] for row in protocol["partitions"] if row["partition"] == "calibration"
    }
    cases = [Case.from_dict(row) for row in read_json(args.root / "prepared/cases.json")]
    truths = {row["id"]: row for row in read_json(args.native)} if args.native else {}
    if any(case.id not in allowed for case in cases):
        raise ValueError("This exploratory script must not open held-out validation predictions")
    if fresh:
        if any((args.structures, args.candidate_root, args.candidate_structures)):
            parser.error(
                "Fresh-container calibration already includes both roles and stock coordinates"
            )
        indexed, adjudication = inventory(args.root, protocol, cases), []
    else:
        indexed, adjudication = stock_receipts(args.root, protocol, {case.id for case in cases})
    candidate_indexed, candidate_protocol = None, None
    if args.candidate_root:
        if args.candidate_root.resolve() == args.root.resolve() or bool(args.structures) != bool(
            args.candidate_structures
        ):
            parser.error("Use a separate candidate session and matching coordinate semantics")
        candidate_protocol = read_json(args.candidate_root / "prepared/protocol.json")
        if candidate_protocol["cases_sha256"] != protocol["cases_sha256"]:
            parser.error("Paired calibration inputs differ")
        candidate_indexed, _ = stock_receipts(
            args.candidate_root, candidate_protocol, {case.id for case in cases}
        )
    args.output.mkdir(parents=True, exist_ok=True)
    atomic_json(
        args.output / "scope.json",
        {
            "approved": False,
            "partition": "calibration",
            "feature_version": args.feature_version,
            "paired_bootstrap": args.paired,
            "minimum_spread_ratio": args.minimum_spread_ratio,
            "minimum_sample_separation_ratio": 0.001 if args.feature_version >= 4 else 0,
            "individual_metric_controls": args.individual_metrics,
            "seed_design": "same seed pairs in fresh competition containers"
            if fresh
            else "same seed pairs in separate processes"
            if candidate_indexed is not None
            else "distinct seeds in the two calibration comparison groups",
            "analysis": analysis_provenance(),
            "adjudication": adjudication,
            "calls_per_group": args.calls,
            "calibration_calls": 8,
            "scope": "Exploratory bounded bandwidths and uncertainty, not frozen practical margins",
            "source_protocol_sha256": hashlib.sha256(
                (args.root / "prepared/protocol.json").read_bytes()
            ).hexdigest(),
            "perturbations_are_inference": False,
            "coordinate_scope": "stock serialization"
            if args.structures or fresh
            else "raw model tensor",
            "candidate_protocol_sha256": hashlib.sha256(
                (args.candidate_root / "prepared/protocol.json").read_bytes()
            ).hexdigest()
            if args.candidate_root
            else None,
        },
    )
    for case in cases:
        if args.case and args.case != case.id:
            continue
        if fresh:
            grouped, evidence = case_calls(indexed, protocol, case)
            counts = {
                "stock-calibration": 8,
                "stock-reference": args.calls,
                "stock-candidate": args.calls,
            }
            if any(len(grouped[name]) < count for name, count in counts.items()):
                raise ValueError("Fresh calibration has fewer calls than requested")
            calls = [call for name, count in counts.items() for call in grouped[name][:count]]
            inputs = [
                row
                for name, count in counts.items()
                for row in [e for e in evidence if e["session"] == name][:count]
            ]
            rows, paired_rows = [], []
        else:
            rows = sorted(indexed[case.id], key=lambda pair: (pair[0]["session"], pair[0]["round"]))
        required = 8 + args.calls if candidate_indexed is not None else 8 + 2 * args.calls
        if not fresh and len(rows) < required:
            print(
                json.dumps({"case": case.id, "status": "awaiting_calls", "available": len(rows)}),
                flush=True,
            )
            continue
        rows = rows[:required]
        if not fresh:
            calls = [
                samples(load_prediction(row, path, args.structures), case) for row, path in rows
            ]
        paired_rows = []
        if candidate_indexed is not None:
            paired_rows = sorted(
                candidate_indexed[case.id], key=lambda pair: (pair[0]["session"], pair[0]["round"])
            )[: args.calls]
            if [r["seed"] for r, _ in paired_rows] != [r["seed"] for r, _ in rows[8:]]:
                raise ValueError("Candidate calls are not the complete planned seed pairs")
            calls.extend(
                samples(load_prediction(row, path, args.candidate_structures), case)
                for row, path in paired_rows
            )
        alignment = Thresholds(metric_absolute={key: 1 for key in case.metric_shapes})
        anchor = calls[0][0]
        reference_features = [
            features(call, anchor, case, alignment, version=args.feature_version)
            for call in calls[: 8 + args.calls]
        ]
        endpoints = [*reference_features[0], "joint"]
        policy = EquivalencePolicy(
            {key: 1 for key in endpoints},
            {key: scale_bounds(key) for key in endpoints},
            minimum_calls=args.calls,
            feature_version=args.feature_version,
            paired=args.paired,
            minimum_spread_ratio=args.minimum_spread_ratio,
            minimum_sample_separation_ratio=0.001 if args.feature_version >= 4 else 0,
        )
        scales = {}
        for endpoint in reference_features[0]:
            calibration = np.concatenate([row[endpoint] for row in reference_features[:8]])
            distances = cdist(calibration, calibration, "sqeuclidean") / calibration.shape[1]
            typical = float(np.sqrt(np.median(distances[np.triu_indices(len(calibration), 1)])))
            scales[endpoint] = {
                "reference_scale": typical,
                "bandwidth": float(np.clip(typical, *policy.scale_bounds[endpoint])),
                "reference_supported": typical <= policy.scale_bounds[endpoint][1],
                "descriptive_reference_rms_std": float(np.sqrt(np.var(calibration, axis=0).mean())),
            }
        report = {
            "case": case.id,
            "stratum": case.stratum,
            "calls": args.calls,
            "inputs": inputs
            if fresh
            else [
                {
                    "artifact_sha256": row["artifact_sha256"],
                    "seed": row["seed"],
                    "session": row["session"],
                }
                for row, _ in [*rows, *paired_rows]
            ],
            "comparisons": {},
        }
        seed = int.from_bytes(hashlib.sha256(case.id.encode()).digest()[:8], "big")
        controls = [
            "stock",
            "ligand_2",
            "ligand_5",
            "ligand_20",
            "protein_noise_1",
            "confidence",
            "confidence_shuffle",
            "collapse",
            "cached_call",
        ]
        if args.individual_metrics:
            controls.extend("metric:" + key for key in case.metric_shapes)
        if args.feature_version >= 3:
            controls.append("ligand_noise_1")
        if args.feature_version >= 4:
            controls.extend(REUSE_CONTROLS)
        for kind in controls:
            rng = np.random.default_rng(seed)
            candidate = calls[8 + args.calls :]
            if kind == "cached_call":
                candidate = [candidate[0]] * len(candidate)
            elif kind != "stock":
                candidate = [altered(call, case, kind, rng) for call in candidate]
            candidate_features = [
                features(call, anchor, case, alignment, version=args.feature_version)
                for call in candidate
            ]
            results = {}
            for endpoint in endpoints:
                tested = reference_features[8:] + candidate_features
                if endpoint == "joint":
                    kernel = call_kernel(tested, {k: v["bandwidth"] for k, v in scales.items()})
                    metadata = {
                        "reference_scale": 1.0,
                        "bandwidth": 1.0,
                        "reference_supported": all(
                            v["reference_supported"] for v in scales.values()
                        ),
                    }
                else:
                    metadata = scales[endpoint]
                    kernel = call_kernel([row[endpoint] for row in tested], metadata["bandwidth"])
                results[endpoint] = (
                    bounds(kernel, args.calls, policy, np.random.default_rng(seed)) | metadata
                )
                if endpoint in {"protein", "ligand", "interface", "diversity", "joint"}:
                    results[endpoint]["spread"] = spread_bounds(
                        kernel, args.calls, policy, np.random.default_rng(seed)
                    )
                if args.feature_version >= 4 and endpoint not in {"joint", "diversity"}:
                    results[endpoint]["sample_separation"] = separation_bounds(
                        [row[endpoint] for row in tested],
                        metadata["bandwidth"],
                        args.calls,
                        policy,
                        np.random.default_rng(seed),
                    )
            report["comparisons"][kind] = results
            if case.id in truths:
                observed = [
                    native_metrics(
                        {"coordinates": np.stack([s[0] for s in call])}, case, truths[case.id]
                    )
                    for call in candidate
                ]
                report.setdefault("experimental_accuracy", {})[kind] = {
                    "scope": "Descriptive experimental comparison; not a biological noninferiority claim",
                    "calls": observed,
                }
            atomic_json(args.output / (case.id + ".json"), report)
            print(
                json.dumps({"case": case.id, "comparison": kind, "endpoints": len(results)}),
                flush=True,
            )


if __name__ == "__main__":
    main()
