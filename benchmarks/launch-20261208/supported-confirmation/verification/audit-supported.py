"""Verify actual isolated integration results without converting inconclusive controls to passes."""

import hashlib
import json
import shutil
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from staging_e2e import verify_completed_runs


def read(p):
    return json.loads(p.read_text())


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


root = Path("/workspace/staging")
supervisor = read(root / "supported-confirmation-supervisor.json")
campaign = supervisor["campaign"]
folder = root / "evidence" / campaign
assert (
    supervisor.get("finished_at")
    and supervisor["created_campaigns"] == [campaign]
    and not supervisor["deadline_exceeded"]
)
assert (
    supervisor["plan_sha256"] == "c9f4df39ba2e5bef7c5bf3e5396111a4ced5cf7b8549c50b50793214e4a158aa"
)
out = folder / "integration-audit.json"
assert not out.exists()
history = read(folder / "history.json")
contract = read(folder / "contract.json")
result = read(folder / "result.json")
assert len(history) == 1 and all(r["state"] == "finished" for r in history)
assert contract["approved"] and contract["specification"]["test_contract_approval"] is True
assert (
    result["actual_inference"]
    and result["test_contract_approval"]
    and not result["scientific_gate_validated"]
)
verify_completed_runs(history, contract["specification"])
completion = read(folder / "completion-check.json")
assert (
    completion["fresh_authenticated_claim_returned_no_job"]
    and completion["active_attempts"] == completion["cleanup_pending"] == 0
)
assert result["credit_debits"] == result["accepted_uploads"] == result["duplicate_requests"] == 1
assert Decimal(result["remaining_test_credits"]) == 9
assert (
    result["review"]["pending_uploads_could_not_run"]
    and result["review"]["exact_package_approvals"] == 2
)
assert not result["review"]["hosted_review_connected"]
artifacts = read(folder / "result-artifacts.json")["sha256"]
assert all(sha(folder / "results" / (h + ".json")) == h for h in artifacts)
by_artifact = {r["artifact"]: r for r in history}
controls = {}
for name, wanted in {"fast": {"promoted"}}.items():
    r = by_artifact[sha(root / "private" / campaign / (name + ".tar.gz"))]
    attempt = r["attempts"][-1]
    decision = attempt["decision"]
    controls[name] = {
        "evaluation": r["id"],
        "outcome": decision["outcome"],
        "control_passed": decision["outcome"] in wanted,
        "competitors_executed": {"incumbent", "challenger"} <= {x["role"] for x in attempt["runs"]},
        "reference_qualification": decision["result"].get("reference_qualification"),
        "speed": decision["result"].get("speed"),
        "fidelity_passed": decision["result"].get("fidelity_passed"),
        "promoted": decision["promoted"],
    }
credentials = read(root / "private/credentials.json")
options = dict(
    host="127.0.0.1",
    port=55437,
    user="contest",
    password=credentials["POSTGRES_PASSWORD"],
    row_factory=dict_row,
    options="-c default_transaction_read_only=on -c statement_timeout=10000",
)
database = "e2e_" + campaign.replace("-", "_")
with psycopg.connect(dbname=database, **options) as db:
    state = db.execute("SELECT generation,incumbent,quarantined FROM competition").fetchone()
    promotions = db.execute(
        "SELECT generation,incumbent,previous_incumbent FROM promotions"
    ).fetchall()
    initial = read(folder / "initial-incumbent.json")
    assert not state["quarantined"] and state["generation"] == initial["generation"] + len(
        promotions
    )
    assert len(promotions) == sum(r["promoted"] for r in controls.values())
    if promotions:
        assert len(promotions) == 1 and str(promotions[0]["incumbent"]) == str(state["incumbent"])
        assert str(promotions[0]["previous_incumbent"]) == initial["submission"]
    assert (
        db.execute("SELECT count(*) AS n FROM evaluations WHERE state <> 'finished'").fetchone()[
            "n"
        ]
        == 0
    )
    assert (
        db.execute("SELECT count(*) AS n FROM executions WHERE cleaned_at IS NULL").fetchone()["n"]
        == 0
    )
    assert db.execute(
        "SELECT revoked_at IS NOT NULL AS revoked FROM api_keys WHERE label='staging explicit test approvals'"
    ).fetchone()["revoked"]
with psycopg.connect(dbname=database + "_uploads", **options) as db:
    balances = db.execute("SELECT balance FROM credits").fetchall()
    assert len(balances) == 1 and balances[0]["balance"] == Decimal(9)
    debits = db.execute("SELECT amount FROM credit_ledger WHERE reason='debit'").fetchall()
    assert len(debits) == 1 and all(r["amount"] == -1 for r in debits)
    assert (
        db.execute(
            "SELECT count(*) AS n FROM competition_submissions WHERE delivered_at IS NOT NULL"
        ).fetchone()["n"]
        == 1
    )
for name in (
    "supported-confirmation-start.json",
    "supported-confirmation-supervisor.json",
    "supported-confirmation.log",
):
    assert not (folder / name).exists()
    shutil.copyfile(root / name, folder / name)
confirmation = Path("/workspace/supported-confirmation-v1/report.json")
if confirmation.exists():
    shutil.copyfile(confirmation, folder / "numerical-confirmation.json")
receipt = {
    "audited_at": datetime.now(UTC).isoformat(),
    "campaign": campaign,
    "workflow_records_verified": True,
    "strict_control_suite_passed": all(r["control_passed"] for r in controls.values()),
    "scientific_gate_validated": False,
    "previously_unexecuted_panel": True,
    "controls": controls,
    "credit_debits": 1,
    "duplicate_requests": 1,
    "remaining_test_credits": 9,
    "exact_package_review_approvals": 2,
    "api_retrieved_artifacts_verified": len(artifacts),
    "completed_jobs_not_reclaimable": True,
    "review_key_revoked": True,
    "promotions": len(promotions),
    "initial_generation": initial["generation"],
    "final_generation": state["generation"],
    "source_sha256": sha(Path(__file__)),
    "history_sha256": sha(folder / "history.json"),
}
out.write_text(json.dumps(receipt, indent=2) + "\n")
print(json.dumps(receipt))
