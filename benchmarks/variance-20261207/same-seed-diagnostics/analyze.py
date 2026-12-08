import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from analyze_equivalence import analysis_provenance
from analyze_study import compare, load_prediction, read_json, selected_receipts

from opendde_competition.challenge import Case
from opendde_competition.codec import atomic_json

root = Path("/workspace/variance-study")
while not (root / "runs/same-seed-diagnostic/complete.json").exists():
    if datetime.now(UTC) > datetime.fromisoformat("2026-12-08T03:30:00+00:00"):
        raise TimeoutError("Diagnostic collection incomplete")
    time.sleep(30)
plan = read_json(root / "prepared/protocol.json")
allowed = {r["system_id"] for r in plan["partitions"] if r["partition"] == "calibration"}
cases = [Case.from_dict(r) for r in read_json(root / "prepared/cases.json")]
assert {c.id for c in cases} == allowed
session = next(s for s in plan["sessions"] if s["id"] == "same-seed-diagnostic")
assert len(session["seeds"]) == 2 and len(set(session["seeds"])) == 1
paths, adjudication = selected_receipts(root)
rows = [(read_json(p), p) for p in paths if p.parent.parent.name == "same-seed-diagnostic"]
assert len(rows) == len(cases) * 2
while not all((root / "serialized" / (r["artifact_sha256"] + ".json")).exists() for r, p in rows):
    if datetime.now(UTC) > datetime.fromisoformat("2026-12-08T03:45:00+00:00"):
        raise TimeoutError("Diagnostic structure export incomplete")
    time.sleep(30)
report = {
    "analysis": analysis_provenance(),
    "scope": "One same-seed pair in the same stock process per calibration complex; descriptive diagnostics, not a variance estimate or GPU-arithmetic attribution",
    "protocol_sha256": hashlib.sha256((root / "prepared/protocol.json").read_bytes()).hexdigest(),
    "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    "adjudication": adjudication,
    "cases": [],
}
for case in cases:
    pair = sorted(
        [(r, p) for r, p in rows if r["case"] == case.id], key=lambda item: item[0]["round"]
    )
    assert len(pair) == 2 and [r["round"] for r, p in pair] == [0, 1]
    assert [r["seed"] for r, p in pair] == session["seeds"]
    a, b = [load_prediction(r, p, root / "serialized") for r, p in pair]
    comparison = compare(b, a, case)
    report["cases"].append(
        {
            "case": case.id,
            "stratum": case.stratum,
            "seed": session["seeds"][0],
            "inputs": [r["artifact_sha256"] for r, p in pair],
            **{
                k + "_equal": pair[0][0][k] == pair[1][0][k]
                for k in ("features", "cpu_rng", "cuda_rng")
            },
            **comparison,
        }
    )
output = Path("/workspace/staging/evidence/same-seed-diagnostics.json")
atomic_json(output, report)
print(
    json.dumps(
        {
            "cases": len(cases),
            "exact_serialized_coordinates": sum(r["coordinates_exact"] for r in report["cases"]),
            "maximum_call_median_protein_rmsd": max(
                float(np.median([m["protein_rmsd"] for m in r["matches"]])) for r in report["cases"]
            ),
            "maximum_call_median_ligand_rmsd": max(
                float(np.median([m["ligand_rmsd"] for m in r["matches"]])) for r in report["cases"]
            ),
        }
    )
)
