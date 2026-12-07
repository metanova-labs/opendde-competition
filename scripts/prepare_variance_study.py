"""Freeze new calibration targets and reserve an unopened validation panel."""

import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "opendde-fidelity-calibration-20261207-v1:"


def read(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def main():
    pool_path = ROOT / "artifacts/study-20261204/full-metrics-pool/cases.json.gz"
    cases = {row["id"]: row for row in read(pool_path)}
    metadata = {row["system_id"]: row for row in read(ROOT / "artifacts/study-panel/eligible.json")}
    known = {row["system_id"] for row in read(ROOT / "artifacts/study-panel/study-candidates.json")}
    known |= {
        row["id"] for row in read(ROOT / "artifacts/study-20261204/independent-panel/cases.json.gz")
    }
    known |= {row["id"] for row in read(ROOT / "artifacts/e2e-20261207/model-cases.json.gz")}
    proteins = {metadata[k]["protein_cluster"] for k in known if k in metadata}
    ligands = {metadata[k]["ligand_cluster"] for k in known if k in metadata}
    selected, counts = [], Counter()
    for identity in sorted(cases, key=lambda k: hashlib.sha256((DOMAIN + k).encode()).hexdigest()):
        row = metadata[identity]
        stratum = row["stratum"]
        if (
            counts[stratum] >= 32
            or row["protein_cluster"] in proteins
            or row["ligand_cluster"] in ligands
        ):
            continue
        selected.append(
            {k: row[k] for k in ("system_id", "stratum", "protein_cluster", "ligand_cluster")}
            | {"partition": "calibration" if counts[stratum] < 8 else "validation"}
        )
        proteins.add(row["protein_cluster"])
        ligands.add(row["ligand_cluster"])
        counts[stratum] += 1
    assert dict(counts) == {"small": 32, "medium": 32, "large": 32}, counts
    prepared = ROOT / "artifacts/variance-20261207/prepared"
    prepared.mkdir(parents=True, exist_ok=False)
    training = [cases[row["system_id"]] for row in selected if row["partition"] == "calibration"]
    raw = json.dumps(training, sort_keys=True, separators=(",", ":")).encode()
    (prepared / "cases.json").write_bytes(raw)
    seeds = [
        int.from_bytes(hashlib.sha256((DOMAIN + "seed:" + str(i)).encode()).digest()[:4], "big")
        % 2**31
        for i in range(48)
    ]
    protocol = {
        "schema": 1,
        "status": "calibration collection; final gate not approved",
        "cases_sha256": hashlib.sha256(raw).hexdigest(),
        "samples_per_job": 5,
        "sessions": [
            {
                "id": f"stock-{i}",
                "mode": "stock",
                "deterministic": False,
                "steps": 200,
                "seeds": seeds[i * 16 : (i + 1) * 16],
            }
            for i in range(3)
        ]
        + [
            {
                "id": "same-seed-diagnostic",
                "mode": "stock",
                "deterministic": False,
                "steps": 200,
                "seeds": [seeds[0], seeds[0]],
            }
        ],
        "selection_domain": DOMAIN,
        "pool_sha256": hashlib.sha256(pool_path.read_bytes()).hexdigest(),
        "partitions": selected,
        "selection_uses_prediction_outputs": False,
        "reference_policy": "Unchanged stock checkpoint, bf16, 10 cycles, 200 steps, five samples, no MSA/templates. One call is a statistical unit.",
        "validation_policy": "Do not execute or inspect validation predictions until gate, practical margins, repeat counts, stopping rule, and error-rate criteria are frozen. Old inspected panels are never new holdouts.",
        "purpose": "Estimate target-specific default variability and develop a bounded distribution-equivalence gate across geometry, all 19 confidence endpoints and chemistry. Test perturbations without counting them as inference.",
        "failure_policy": "Preserve failures and exact attempts. No target replacement or favorable reruns. Stop on infrastructure failure for diagnosis.",
        "timing_scope": "Loaded-model research sessions only; competition speed is separately measured externally through fresh sandboxes.",
    }
    text = json.dumps(protocol, sort_keys=True, indent=2) + "\n"
    (prepared / "protocol.json").write_text(text)
    evidence = ROOT / "benchmarks/variance-20261207"
    evidence.mkdir(exist_ok=True)
    (evidence / "protocol.json").write_text(text)
    (evidence / "selection.json").write_text(json.dumps(selected, indent=2) + "\n")
    (evidence / "README.md").write_text(
        "# New default-variance calibration\n\n24 new calibration complexes (eight per size stratum), 48 varied-seed stock calls and two same-seed diagnostics per target: 1,200 calls and 6,000 structures planned. These are not completed results. Three fresh model processes split the varied-seed calls; a fourth supplies diagnostics. Calls, rather than the five correlated samples, are the statistical units.\n\n72 other complexes are reserved for untouched validation, separated from calibration and previous panels by published protein and ligand clusters. This does not assert a measured sequence-identity bound. Predictions for these targets must remain unopened until the final gate and validation criteria are frozen.\n\nCollection measures stock behavior. Research session timings do not establish competition speed, and repeatability does not establish experimental accuracy.\n"
    )
    print(
        json.dumps(
            {
                "calibration_targets": len(training),
                "reserved_validation_targets": 72,
                "planned_calls": 1200,
                "planned_structures": 6000,
                "prepared": str(prepared),
            }
        )
    )


if __name__ == "__main__":
    main()
