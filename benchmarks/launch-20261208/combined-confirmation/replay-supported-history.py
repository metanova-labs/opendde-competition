"""Reassess preserved real execution outputs under the explicit candidate policy."""

import importlib.util
import json
import sys
from pathlib import Path

from analyze_single_calibration import checksum, controls, native_subset
from rehearsal_confirmation import artifact

from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import atomic_json, digest
from opendde_competition.experimental import ExperimentalReference, reference_document
from opendde_competition.fidelity import validate_output
from opendde_competition.single_worker import subset

root = Path("/workspace/combined-confirmation-v1")
folder = Path("/workspace/staging/evidence/model-51e4ea4945fe")
candidate = Path("/workspace/staging/single-supported.py")
spec = importlib.util.spec_from_file_location("opendde_competition.candidate", candidate)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)


def read(path):
    return json.loads(path.read_text())


previous, gate = read(root / "report.json"), read(root / "gate.json")
attempt = read(folder / "history.json")[0]["attempts"][0]
selection = attempt["draw"]["selection"]
jobs = selection["jobs"]
raw = {row["id"]: row for row in read(root / "cases.json")}
cases = {job["id"]: Case.from_dict(raw[job["id"]]) for job in jobs}
challenge = Challenge(
    tuple(cases[j["id"]] for j in jobs),
    1,
    tuple(j["seed"] for j in jobs),
    selection["nonce"],
    schema=2,
)
executions = {e["id"]: e for e in attempt["executions"]}
predictions = {role: {} for role in ("reference", "incumbent", "challenger")}
for run in sorted(attempt["runs"], key=lambda r: (r["role"], r["repeat"])):
    batch = subset(
        challenge,
        executions[run["execution"]]["provenance"]["cases"],
        run["repeat"] if run["role"] == "reference" else None,
    )
    for key, values in validate_output(artifact(folder, run["output"]), batch).items():
        predictions[run["role"]].setdefault(key, []).append(values[0])
truths = native_subset(Path("/workspace/expanded-topology/prepared/experimental.jsonl"), set(cases))
old_policy = module.SinglePolicy(**gate["policy"])
policy = module.SinglePolicy(**(gate["policy"] | {"reference_mode": "supported"}))
rows = []
for saved in previous["cases"]:
    key, before = saved["case"], saved["calibration"]
    case, reference = cases[key], predictions["reference"][key]
    assert digest(module.calibrate(reference, case, old_policy, weighted_contacts=True)) == digest(
        before
    )
    calibrated = module.calibrate(reference, case, policy, weighted_contacts=True)
    assert calibrated["status"] == before["status"]
    replays, damaged = {}, {}
    if calibrated["status"] == "eligible":
        assert calibrated["limits"] == before["limits"]
        assert list(calibrated["core_reference_indices"]) == before["reference_indices"]
        native = ExperimentalReference.from_dict(
            reference_document(case, digest(raw[key]), truths[key]), case, digest(raw[key])
        )
        for role in ("incumbent", "challenger"):
            replays[role] = module.assess(
                predictions[role][key][0],
                reference,
                calibrated,
                case,
                policy,
                native,
                interface=True,
            )
        base = reference[calibrated["reference_indices"][0]]
        for name, value in controls(base, case, policy, interface=True):
            damaged[name] = module.assess(
                value, reference, calibrated, case, policy, native, interface=True
            )
    rows.append({"case": key, "calibration": calibrated, "replays": replays, "controls": damaged})
required = set(previous["summary"]["control_passes"]) - {
    "identical",
    "rigid_transform",
    "ligand_shift_2A",
}
report = {
    "scope": "Post-outcome production replay only; original failed confirmation and incumbent "
    "decision remain unchanged. No new predictions, credit debit or live contract change.",
    "candidate_sha256": checksum(candidate),
    "source_sha256": checksum(Path(__file__)),
    "previous_report_sha256": checksum(root / "report.json"),
    "policy": gate["policy"] | {"reference_mode": "supported"},
    "cases": rows,
    "stock_passes": sum(value["passed"] for row in rows for value in row["replays"].values()),
    "stock_total": sum(len(row["replays"]) for row in rows),
    "required_damage_passes": sum(
        value["passed"]
        for row in rows
        for name, value in row["controls"].items()
        if name in required
    ),
    "required_damage_total": sum(name in required for row in rows for name in row["controls"]),
}
out = Path("/workspace/supported-production/combined.json")
assert not out.exists()
atomic_json(out, report)
print(
    json.dumps(
        {
            key: report[key]
            for key in (
                "stock_passes",
                "stock_total",
                "required_damage_passes",
                "required_damage_total",
            )
        }
    )
)
