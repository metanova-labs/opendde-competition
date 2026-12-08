"""Describe same-seed pipeline variability across fresh stock model processes."""

import argparse
import hashlib
from pathlib import Path

import numpy as np
from analyze_equivalence import analysis_provenance, samples, stock_receipts
from analyze_study import compare, load_prediction, read_json

from opendde_competition.challenge import Case
from opendde_competition.codec import atomic_json
from opendde_competition.equivalence import features
from opendde_competition.fidelity import Thresholds


def describe(left, right):
    x, y = np.stack(left), np.stack(right)
    vx, vy = x.var(axis=0, ddof=1).mean(), y.var(axis=0, ddof=1).mean()
    covariance = ((x - x.mean(axis=0)) * (y - y.mean(axis=0))).sum(axis=0).mean() / (len(x) - 1)
    return {
        "pairs": len(x),
        "reference_call_mean_rms_sd": float(vx**0.5),
        "candidate_call_mean_rms_sd": float(vy**0.5),
        "same_seed_call_mean_rms_difference": float(np.sqrt(np.mean((x - y) ** 2))),
        "between_process_mean_rms_shift": float(
            np.sqrt(np.mean((x.mean(axis=0) - y.mean(axis=0)) ** 2))
        ),
        "centered_pair_difference_rms_sd": float(np.sqrt((x - y).var(axis=0, ddof=1).mean())),
        "paired_covariance": float(covariance),
        "paired_correlation": float(covariance / (vx * vy) ** 0.5) if vx * vy > 1e-24 else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--feature-version", type=int, choices=(2, 3), default=2)
    args = parser.parse_args()
    original_path = args.reference / "prepared/protocol.json"
    original = read_json(original_path)
    paired = read_json(args.candidate / "prepared/protocol.json")
    if (
        paired["parent_protocol_sha256"] != hashlib.sha256(original_path.read_bytes()).hexdigest()
        or paired["cases_sha256"] != original["cases_sha256"]
    ):
        raise ValueError("Paired study does not match the original calibration protocol")
    cases = [Case.from_dict(r) for r in read_json(args.reference / "prepared/cases.json")]
    allowed = {r["system_id"] for r in original["partitions"] if r["partition"] == "calibration"}
    if any(c.id not in allowed for c in cases):
        raise ValueError("Do not open held-out predictions for exploratory variance analysis")
    reference, _ = stock_receipts(args.reference, original, {c.id for c in cases})
    candidate, _ = stock_receipts(args.candidate, paired, {c.id for c in cases})
    report = {
        "scope": "Calibration only; fresh-process same-seed pipeline differences, not an attribution to GPU arithmetic alone",
        "units": "RMS across elements of five-sample call means; coordinate values are scalar-component angstroms, not per-sample RMSD",
        "feature_version": args.feature_version,
        "matched_pair_scope": "Receptor alignment and valid atom symmetry; Hungarian sample assignment minimizes equal-weight protein/ligand RMSD. Confidence does not choose matches. Five matches remain one paired call.",
        "analysis": analysis_provenance(),
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cases": [],
    }
    for case in cases:
        rows = {(r["session"], r["round"]): (r, p) for r, p in reference[case.id]}
        anchor_row, anchor_path = min(
            reference[case.id], key=lambda pair: (pair[0]["session"], pair[0]["round"])
        )
        anchor = samples(
            load_prediction(anchor_row, anchor_path, args.reference / "serialized"), case
        )[0]
        candidates = sorted(candidate[case.id], key=lambda pair: pair[0]["round"])
        if len(candidates) != len(paired["paired_reference_calls"]):
            raise ValueError("Paired session is incomplete")
        transformed = [[], []]
        inputs = []
        matched_pairs = []
        for expected, (right, right_path) in zip(
            paired["paired_reference_calls"], candidates, strict=True
        ):
            left, left_path = rows[expected["session"], expected["round"]]
            if left["seed"] != right["seed"] or left["seed"] != expected["seed"]:
                raise ValueError("Mismatched seed pairs")
            inputs.append(
                {
                    "seed": left["seed"],
                    "reference_sha256": left["artifact_sha256"],
                    "candidate_sha256": right["artifact_sha256"],
                    **{
                        key + "_equal": left[key] == right[key]
                        for key in ("features", "cpu_rng", "cuda_rng")
                    },
                }
            )
            loaded = []
            for side, root, row, path in (
                (0, args.reference, left, left_path),
                (1, args.candidate, right, right_path),
            ):
                prediction = load_prediction(row, path, root / "serialized")
                loaded.append(prediction)
                values = features(
                    samples(prediction, case),
                    anchor,
                    case,
                    Thresholds(metric_absolute={k: 1 for k in case.metric_shapes}),
                    version=args.feature_version,
                )
                transformed[side].append({k: v.mean(axis=0) for k, v in values.items()})
            matched_pairs.append({"seed": left["seed"]} | compare(loaded[1], loaded[0], case))
        report["cases"].append(
            {
                "id": case.id,
                "stratum": case.stratum,
                "inputs": inputs,
                "matched_pairs": matched_pairs,
                "endpoints": {
                    k: describe([r[k] for r in transformed[0]], [r[k] for r in transformed[1]])
                    for k in transformed[0][0]
                },
            }
        )
        atomic_json(args.output, report)
        print(case.id, flush=True)


if __name__ == "__main__":
    main()
