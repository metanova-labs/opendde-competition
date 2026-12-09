"""Plot the preserved first full-pool campaign, including inconclusive outcomes."""

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("history", type=Path)
args = parser.parse_args()
root = Path(__file__).resolve().parent
audit = json.loads((root / "campaign-audit.json").read_text())
assert hashlib.sha256(args.history.read_bytes()).hexdigest() == audit["history_sha256"]
history = {row["id"]: row for row in json.loads(args.history.read_text())}
rows, identities = [], set()
for name in ("fast", "slow", "bad"):
    control = audit["controls"][name]
    attempt = history[control["evaluation"]]["attempts"][-1]
    result = attempt["decision"]["result"]
    order = result["order"]
    identities.update(order[0]["cases"])
    qualification = result["reference_qualification"]
    runs = attempt["runs"]
    failures = [
        {"role": run["role"], "case": item["case_id"], "endpoint": item["endpoint"],
         "value": item["value"], "limit": item["threshold"]}
        for run in runs if run["role"] != "reference"
        for item in run["measurements"] if item["passed"] is False
    ]
    rows.append({
        "submission": name, "outcome": control["outcome"],
        "drawn": qualification["drawn"], "eligible": qualification["eligible"],
        "required": qualification["drawn"] // 2,
        "selected": len(qualification["selected"]),
        "executions": len(runs), "returned_answers": sum(len(call["cases"]) for call in order),
        "reference_calls": sum(run["role"] == "reference" for run in runs),
        "prediction_seconds": {role: sum(run["prediction_seconds"] for run in runs if run["role"] == role)
                               for role in ("reference", "incumbent", "challenger")},
        "setup_seconds": sum(run["setup_seconds"] for run in runs), "failures": failures,
    })
supervisor = audit["original_harness"]
elapsed = (datetime.fromisoformat(supervisor["finished_at"]) - datetime.fromisoformat(supervisor["started_at"])).total_seconds()
summary = {
    "history_sha256": audit["history_sha256"], "rows": rows,
    "distinct_drawn_complexes": len(identities), "drawn_complex_slots": sum(r["drawn"] for r in rows),
    "executions": sum(r["executions"] for r in rows),
    "returned_answers": sum(r["returned_answers"] for r in rows),
    "internal_stock_candidates": 5 * sum(r["returned_answers"] for r in rows),
    "setup_seconds": sum(r["setup_seconds"] for r in rows),
    "prediction_seconds": sum(sum(r["prediction_seconds"].values()) for r in rows),
    "campaign_seconds_including_initial_registration": elapsed,
    "initialization_seconds_until_first_queued_upload": (
        min(datetime.fromisoformat(row["created_at"]) for row in history.values())
        - datetime.fromisoformat(supervisor["started_at"])
    ).total_seconds(),
    "scope": "Three first public-block draws from 10,412 cases. One prediction per selected complex and competitor. Not independent evidence of a production success rate. The initial incumbent contains deliberate delay; no model optimization is demonstrated.",
}
(root / "observed-outcomes.json").write_text(json.dumps(summary, indent=2) + "\n")

plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
fig, axes = plt.subplots(1, 3, figsize=(14, 5.1), gridspec_kw={"width_ratios": [1, 1.2, 1]})
x = np.arange(3)
labels = ["Stock", "Delayed stock", "Displaced ligand"]
axes[0].bar(x, [r["drawn"] for r in rows], color="#e2e8f0", label="Drawn")
axes[0].bar(x, [r["eligible"] for r in rows], color="#238b8d", label="Default eligible")
axes[0].scatter(x, [r["required"] for r in rows], color="#111827", marker="_", s=450, linewidth=2, label="Required")
for i, row in enumerate(rows):
    axes[0].text(i, row["drawn"] + .4, f'{row["eligible"]}/{row["drawn"]}', ha="center")
axes[0].set(title="Reference qualification", ylabel="Complexes", ylim=(0, 19))
axes[0].legend(frameon=False, fontsize=8, loc="upper left")

bottom = np.zeros(3)
for key, label, color in (("reference", "Default calibration", "#64748b"), ("incumbent", "Incumbent", "#238b8d"), ("challenger", "Challenger", "#d97706"), ("setup", "Setup", "#cbd5e1")):
    values = np.array([r["setup_seconds"] if key == "setup" else r["prediction_seconds"][key] for r in rows]) / 60
    axes[1].bar(x, values, bottom=bottom, color=color, label=label)
    bottom += values
axes[1].set(title="Measured execution cost", ylabel="Summed minutes", ylim=(0, max(bottom) * 1.25))
axes[1].legend(frameon=False, fontsize=8, loc="upper left")
axes[1].text(1, bottom[1] + 1, "No competitors run", ha="center", fontsize=8)

width = .3
for offset, role, color in ((-width / 2, "incumbent", "#238b8d"), (width / 2, "challenger", "#d97706")):
    for i, row in enumerate(rows):
        if not row["selected"]:
            continue
        failed = len({f["case"] for f in row["failures"] if f["role"] == role})
        axes[2].bar(i + offset, failed / row["selected"], width, color=color)
        axes[2].text(i + offset, failed / row["selected"] + .04, f'{failed}/{row["selected"]}', ha="center", fontsize=8)
axes[2].text(1, .25, "Not run", ha="center", color="#64748b")
axes[2].set(title="Cases failing fidelity", ylabel="Fraction of selected cases", ylim=(0, 1.22))
axes[2].set_yticks([0, .5, 1], ["0%", "50%", "100%"])
for ax in axes:
    ax.set_xticks(x, labels, rotation=18, ha="right")
fig.suptitle("First full-pool rehearsal: promotion, insufficient reference, incumbent failure", fontsize=14)
fig.text(.5, .015, "One A100 80 GB • 15 fresh executions • all cleanups verified • loading/setup excluded from scored inference\nGray drawn cases include unresolved reserves, not biological failures. Initial pool registration is excluded from the cost bars.", ha="center", fontsize=9)
fig.tight_layout(rect=(0, .09, 1, .94))
fig.savefig(root / "observed-outcomes.png", dpi=180)
plt.close(fig)
diagnostic = root / "native-failure-diagnostic.json"
if diagnostic.exists():
    native = json.loads(diagnostic.read_text())
    observations = [r for r in native["observations"] if r["role"] != "challenger"]
    values = [r["native_agreement"]["pocket_aligned_ligand_rmsd"] for r in observations]
    fig, ax = plt.subplots(figsize=(8, 4.8))
    ax.bar(range(4), values, color=["#64748b"] * 3 + ["#238b8d"])
    for i, value in enumerate(values):
        ax.text(i, value + .12, f"{value:.3f} Å", ha="center")
    ax.set_xticks(range(4), ["Default 1", "Default 2", "Default 3", "Incumbent\nrejected by gate"])
    ax.set(ylabel="Experimental ligand RMSD (Å; lower is better)", ylim=(0, 5.5), title="5SOQ: the current gate rejected the better pose")
    fig.text(.5, .025, "Saved predictions; no rerun. Pocket alignment under one symmetry mapping chosen by\nwhole-protein-aligned ligand error. One observed failure, not a population estimate.", ha="center", fontsize=9)
    fig.tight_layout(rect=(0, .1, 1, 1))
    fig.savefig(root / "native-counterexample.png", dpi=180)
    plt.close(fig)
print(json.dumps({key: value for key, value in summary.items() if key != "rows"}, indent=2))
