"""Describe experimental pose agreement in saved campaigns; do not change assessments."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import digest
from opendde_competition.experimental import ExperimentalReference
from opendde_competition.fidelity import aligned, rmsd, validate_output


def analyze(folder):
    history = json.loads((folder / "history.json").read_text())
    assert len(history) == 1 and len(history[0]["attempts"]) == 1
    attempt = history[0]["attempts"][0]
    backup = json.loads((folder / "backup-restore.json").read_text())
    objects = {
        row["sha256"]: folder / "backup/objects" / row["bucket"] / row["key"]
        for row in backup["objects"]
    }

    def artifact(checksum):
        raw = objects[checksum].read_bytes()
        assert hashlib.sha256(raw).hexdigest() == checksum
        return json.loads(raw)

    definitions, cases, native = {}, {}, {}
    for job in attempt["draw"]["selection"]["jobs"]:
        key = job["id"]
        definitions[key] = artifact(job["artifact"])
        assert digest(definitions[key]) == job["definition_digest"]
        cases[key] = Case.from_dict(definitions[key])
        native[key] = ExperimentalReference.from_dict(
            artifact(job["experimental"]), cases[key], job["definition_digest"]
        )
        assert native[key].sha256 == job["experimental"]
    reference = next(row for row in attempt["runs"] if row["role"] == "reference")
    calibration = artifact(reference["assessment"]["report"])["cases"]
    rows = []
    for run in attempt["runs"]:
        value = artifact(run["output"])
        ids = list(value["predictions"])
        challenge = Challenge(
            tuple(cases[key] for key in ids), 1, tuple(0 for _ in ids), value["nonce"], schema=2
        )
        decoded = validate_output(value, challenge)
        assessments = (
            artifact(run["assessment"]["report"]) if run["role"] != "reference" else None
        )
        for key, samples in decoded.items():
            case, truth = cases[key], native[key]
            protein = sorted(set(case.receptor) & truth.observed)
            pocket = sorted(set(case.pocket) & truth.observed)
            distances = []
            for permutation in case.permutations:
                moving = samples[0][0][list(permutation)]
                local = aligned(moving, truth.target, pocket)
                whole = aligned(moving, truth.target, protein)
                distances.append(
                    (
                        rmsd(local[list(case.ligand)], truth.target[list(case.ligand)]),
                        rmsd(whole[protein], truth.target[protein]),
                    )
                )
            ligand, receptor = min(distances)
            assessment = assessments[key] if assessments else None
            rows.append(
                {
                    "case": key,
                    "role": run["role"],
                    "repeat": run["repeat"],
                    "output_sha256": run["output"],
                    "experimental_sha256": truth.sha256,
                    "native_ligand_rmsd": ligand,
                    "observed_protein_rmsd": receptor,
                    "protein_fully_observed": len(protein) == len(case.receptor),
                    "native_pose_within_2A": ligand <= 2,
                    "reference_status": calibration[key]["status"],
                    "fidelity_passed": assessment["passed"] if assessment else None,
                    "failures": assessment["failures"] if assessment else None,
                    "chemical_errors": assessment["geometry_errors"] if assessment else None,
                }
            )
    counts = Counter(
        ("within_2A" if row["native_pose_within_2A"] else "outside_2A")
        + ("_accepted" if row["fidelity_passed"] else "_rejected")
        for row in rows
        if row["role"] != "reference"
    )
    return {
        "history_sha256": hashlib.sha256((folder / "history.json").read_bytes()).hexdigest(),
        "frozen_decision": attempt["decision"]["outcome"],
        "drawn_cases": len(cases),
        "predictions": len(rows),
        "competitor_pose_counts": dict(sorted(counts.items())),
        "rows": rows,
    }


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("evidence", type=Path, nargs="+")
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
assert not args.output.exists()
result = {
    "scope": "Post-hoc descriptive analysis of preserved predictions, not a new validation pass. "
    "No original assessment, eligibility, criterion or decision is changed. Pose agreement alone "
    "does not establish confidence accuracy or biological correctness. Counts are per answer; "
    "answers on the same complex are correlated. Do not pool different policies for approval.",
    "mapping": "Minimum heavy-atom ligand RMSD over allowed symmetries after alignment on "
    "observed protein-pocket atoms; observed protein RMSD uses the same symmetry.",
    "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    "campaigns": {str(folder.parent.name): analyze(folder) for folder in args.evidence},
}
args.output.write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps({key: value["competitor_pose_counts"] for key, value in result["campaigns"].items()}))
