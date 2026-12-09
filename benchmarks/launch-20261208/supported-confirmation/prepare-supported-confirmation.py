import json
import shutil
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from analyze_single_calibration import checksum
from confirm_single import timing_evidence
from validate_single import CRITERIA, numerical_environment, sources

from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import atomic_json, digest, dumps


def read(path):
    return json.loads(path.read_text())


workspace = Path("/workspace")
parent = workspace / "release-validation-v4-final"
previous = workspace / "release-confirmation-v1"
root = workspace / "supported-confirmation-v1"
original = read(parent / "plan.json")
stop = read(parent / "administrative-stop.json")
assert original["collection"] == "single-answer-untouched-v1"
assert (
    stop["plan_sha256"] == digest(original)
    and stop["gpu_idle"]
    and stop["worker_containers_removed"]
)
assert checksum(parent / "cases.json") == original["cases_sha256"]
assert checksum(parent / "selection.json") == original["selection_sha256"]
remaining = {key for task in original["runs"] if task["batch"] >= 4 for key in task["cases"]}
observed = set()
provenance = []
for path in sorted(workspace.glob("*/calls/*/started.json")):
    value = read(path)
    identities = value.get("cases", []) + ([value["case"]] if value.get("case") else [])
    observed.update(identities)
    provenance.append({"path": str(path), "sha256": checksum(path), "cases": identities})
for path in sorted((workspace / "staging/evidence").glob("model-*/history.json")):
    identities = set()
    for item in read(path):
        for attempt in item["attempts"]:
            draw = attempt.get("draw")
            if draw and draw.get("selection"):
                identities.update(j["id"] for j in draw["selection"]["jobs"])
    observed.update(identities)
    provenance.append({"path": str(path), "sha256": checksum(path), "cases": sorted(identities)})
remaining -= observed
definitions = [r for r in read(parent / "cases.json") if r["id"] in remaining]
assert len(definitions) == 24
assert Counter(r["stratum"] for r in definitions) == dict.fromkeys(("small", "medium", "large"), 8)
assert not remaining & observed, sorted(remaining & observed)
gate = read(previous / "gate.json")
assert gate["evaluator"] == "single-structure-v3"
gate["policy"]["reference_mode"] = "supported"
gate["scope"] = (
    "Supported-reference candidate frozen for prospective confirmation after exact saved-data verification. Default-only stable core and unchanged limits; valid default answers passing that core can witness acceptance. No prior scientific approval; test-only contract approval remains explicit."
)
proof = read(workspace / "supported-production/execution.json")
assert proof["complete"]
assert proof["candidate_sha256"] == checksum(
    Path(__file__).resolve().parents[1]
    / "release-code-v49/opendde-competition/src/opendde_competition/single.py"
)
replayed = read(workspace / "supported-production/combined.json")
assert replayed["stock_passes"] == replayed["stock_total"] == 24
assert replayed["required_damage_passes"] == 0 and replayed["required_damage_total"] == 324
root.mkdir(exist_ok=False)
atomic_json(root / "cases.json", definitions)
atomic_json(root / "gate.json", gate)
atomic_json(
    root / "observed-input-audit.json",
    {
        "unique_observed_cases": len(observed),
        "unseen_cases": sorted(remaining),
        "overlap": [],
        "sources": provenance,
    },
)
for name in (
    "prior-timing-report.json",
    "prior-timing-plan.json",
    "prior-timing-gate.json",
    "environment.json",
):
    shutil.copyfile(previous / name, root / name)
shutil.copyfile(workspace / "staging/launch-code-v49.json", root / "source-manifest.json")
cases = [Case.from_dict(r) for r in definitions]
largest = sorted(cases, key=lambda c: len(dumps(c.model_input)), reverse=True)[:24]
envelope = Challenge(tuple(largest), 1, (2**31 - 1,) * 24, "f" * 64, schema=2)
assert len(dumps(envelope.payload())) < original["limits"]["input_bytes"]
plan = {
    "collection": "single-answer-e2e-confirmation-v1",
    "frozen_at": datetime.now(UTC).isoformat(),
    "purpose": "One prospective test-credit upload verifies the explicit supported-reference policy and current code on all 24 remaining unseen panel cases. Preserve the first outcome without redraw. Reuse completed timing/control studies and do not repeat the three-control suite.",
    "parent_plan_sha256": digest(original),
    "remaining_selection": "All 24 still-unexecuted cases remaining from the frozen parent study after the prior combined draw; exclude previously executed identities only, never prediction outcomes. Verify against all saved starts and histories. The normal public-block mechanism supplies ordering and seeds, eight cases per stratum.",
    "cases_sha256": checksum(root / "cases.json"),
    "observed_input_audit_sha256": checksum(root / "observed-input-audit.json"),
    "source_manifest_sha256": checksum(root / "source-manifest.json"),
    "pool_sha256": original["pool_sha256"],
    "native_sha256": original["native_sha256"],
    "gate_sha256": digest(gate),
    "sources": sources(),
    "numerical_environment": numerical_environment(),
    "criteria": CRITERIA,
    "image": original["image"],
    "packages": original["packages"],
    "limits": original["limits"],
    "timing_report_sha256": checksum(root / "prior-timing-report.json"),
    "pool_cases": 24,
    "batch": [24, 24],
    "selected_stock_cases": 12,
    "submissions": ["fast"],
    "slow_incumbent": True,
    "maximum_executions": 7,
    "default_calls": {"initial": 3, "cap": 5},
    "competitor_repeats": 1,
    "mandatory_warmup_samples": 0,
    "execution_deadline_seconds": 4800,
    "rental_expiry": "2026-12-09T18:00:00+00:00",
    "scientific_gate_validated_before_rehearsal": False,
    "analysis": "Recompute default eligibility and both real stock assessments against the persisted worker decisions. Run the original damage controls on eligible cases using saved predictions. Unselected eligible reserves do not count as stock successes. Retain the original acceptance criteria and report uncertainty. Reuse twelve prior paired unchanged-stock timing trials only under matching source, package, environment and resource bindings; check current default timing health independently. The original test-only approval remains false for prior scientific validation even if the subsequent numerical report passes.",
}
assert plan["native_sha256"] == checksum(
    workspace / "expanded-topology/prepared/experimental.jsonl"
)
timing_evidence(root, plan, gate)
atomic_json(root / "plan.json", plan)
print(
    json.dumps(
        {
            "plan_sha256": digest(plan),
            "unseen_pool_cases": 24,
            "drawn": 24,
            "stock_cases": 12,
            "maximum_executions": 7,
            "frozen_at": plan["frozen_at"],
        }
    )
)
