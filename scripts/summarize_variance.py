"""Describe stock variation without fitting thresholds or opening validation predictions."""

import argparse
import hashlib
from pathlib import Path

import numpy as np
from analyze_equivalence import analysis_provenance, samples, stock_receipts
from analyze_study import load_prediction, native_metrics, read_json

from opendde_competition.challenge import Case
from opendde_competition.codec import atomic_json
from opendde_competition.equivalence import features
from opendde_competition.fidelity import Thresholds


def summarize(values):
    means = np.stack([row.mean(axis=0, dtype=np.float64) for row in values])
    within = float(np.mean([row.var(axis=0, dtype=np.float64).mean() for row in values]))
    between = float(means.var(axis=0).mean())
    return {
        "calls": len(values),
        "samples_per_call": len(values[0]),
        "within_call_rms_sd": within**0.5,
        "between_call_mean_rms_sd": between**0.5,
        "pooled_rms_sd": (within + between) ** 0.5,
        "minimum": min(float(row.min()) for row in values),
        "maximum": max(float(row.max()) for row in values),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--calls", type=int, default=8)
    parser.add_argument("--native", type=Path)
    parser.add_argument("--structures", type=Path)
    parser.add_argument("--feature-version", type=int, choices=(2, 3), default=2)
    args = parser.parse_args()
    if not 2 <= args.calls <= 48:
        parser.error("Use 2–48 calls per case")
    protocol_path = args.root / "prepared/protocol.json"
    protocol = read_json(protocol_path)
    allowed = {r["system_id"] for r in protocol["partitions"] if r["partition"] == "calibration"}
    cases = [Case.from_dict(r) for r in read_json(args.root / "prepared/cases.json")]
    if any(c.id not in allowed for c in cases):
        raise ValueError("Descriptive exploration must not open validation predictions")
    truths = {r["id"]: r for r in read_json(args.native)} if args.native else {}
    by_case, adjudication = stock_receipts(args.root, protocol, {case.id for case in cases})
    report = {
        "scope": "Descriptive calibration data only; no tolerances or equivalence claims",
        "coordinate_scope": "stock serialization" if args.structures else "raw model tensor",
        "feature_version": args.feature_version,
        "analysis": analysis_provenance(),
        "protocol_sha256": hashlib.sha256(protocol_path.read_bytes()).hexdigest(),
        "experimental_source_sha256": hashlib.sha256(args.native.read_bytes()).hexdigest()
        if args.native
        else None,
        "analysis_sha256": {
            name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in ("summarize_variance.py", "analyze_equivalence.py", "analyze_study.py")
        },
        "adjudication": adjudication,
        "statistical_unit": "inference_call",
        "variance_denominator": "population (ddof=0), descriptive decomposition",
        "coordinate_units": "Scalar coordinate RMS SD in angstroms; positional RMSF is sqrt(3) times this value",
        "tensor_units": "RMS SD over tensor elements in each endpoint's native units; not the SD of an averaged confidence score",
        "cases": [],
    }
    for case in cases:
        rows = sorted(by_case[case.id], key=lambda p: (p[0]["session"], p[0]["round"]))[
            : args.calls
        ]
        if len(rows) != args.calls:
            raise ValueError(f"{case.id} has only {len(rows)} completed calls")
        transformed, native, evidence = [], [], []
        anchor = None
        for row, path in rows:
            captured = load_prediction(row, path, args.structures)
            call = samples(captured, case)
            if anchor is None:
                anchor = call[0]
            transformed.append(
                features(
                    call,
                    anchor,
                    case,
                    Thresholds(metric_absolute={k: 1 for k in case.metric_shapes}),
                    version=args.feature_version,
                )
            )
            if case.id in truths:
                native.append(native_metrics(captured, case, truths[case.id]))
            evidence.append(
                {
                    k: row[k]
                    for k in (
                        "session",
                        "round",
                        "seed",
                        "artifact_sha256",
                        "external_research_seconds",
                    )
                }
            )
            if args.structures:
                evidence[-1]["structure_derivation"] = read_json(
                    args.structures / (row["artifact_sha256"] + ".json")
                )
        report["cases"].append(
            {
                "id": case.id,
                "stratum": case.stratum,
                "atoms": len(case.atoms),
                "ligand_atoms": len(case.ligand),
                "tokens": max(case.atom_to_token) + 1,
                "endpoints": {k: summarize([r[k] for r in transformed]) for k in transformed[0]},
                "experimental": native,
                "calls": evidence,
            }
        )
        atomic_json(args.output, report)
        print(case.id, flush=True)


if __name__ == "__main__":
    main()
