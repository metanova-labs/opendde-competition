import argparse
import gzip
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

parser = argparse.ArgumentParser()
parser.add_argument("report", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
raw = args.report.read_bytes()
reports = json.loads(gzip.decompress(raw) if args.report.suffix == ".gz" else raw)
rows = [r for r in reports.values() if isinstance(r, dict) and "comparisons" in r]
assert len(rows) == 24
calls = {r["calls"] for r in rows}
assert len(calls) == 1
n = calls.pop()
endpoints = sorted(k for k in rows[0]["comparisons"]["stock"] if k.startswith("model:"))
fig, ax = plt.subplots(figsize=(12, 10), layout="constrained")
table = []
for index, endpoint in enumerate(endpoints):
    control = "metric:" + endpoint.removeprefix("model:")
    a = np.array([r["comparisons"]["stock"][endpoint]["upper"] for r in rows])
    b = np.array([r["comparisons"][control][endpoint]["upper"] for r in rows])
    for delta, values, color, label in (
        (-0.13, a, "#2877a8", "Unchanged stock"),
        (0.13, b, "#d66b25", "One metric altered"),
    ):
        lo, median, hi = np.quantile(values, [0.05, 0.5, 0.95])
        ax.errorbar(
            median,
            index + delta,
            xerr=[[median - lo], [hi - median]],
            fmt="o",
            capsize=3,
            color=color,
            label=label if index == 0 else None,
        )
        ax.scatter(values, np.full(len(values), index + delta), s=10, color=color, alpha=0.45)
    for r, stock, changed in zip(rows, a, b, strict=True):
        table.append(
            {
                "case": r["case"],
                "endpoint": endpoint,
                "stock_upper": float(stock),
                "altered_upper": float(changed),
                "reference_supported": r["comparisons"]["stock"][endpoint]["reference_supported"],
            }
        )
ax.set(
    yticks=range(len(endpoints)),
    yticklabels=[e.removeprefix("model:") for e in endpoints],
    xlabel="Upper uncertainty bound on call-distribution distance (unitless)",
    title=f"Calibration sensitivity of every model-output endpoint\n24 complexes · {n} calls per compared group · distinct seed groups · feature version 3",
)
ax.set_ylim(len(endpoints) + 0.9, -0.7)
ax.legend(loc="lower right")
ax.grid(axis="x", alpha=0.2)
ax.text(
    0,
    -0.14,
    "Dots: individual complexes. Lines: 5th–95th percentile across complexes; large dots: medians. These are not confidence intervals.\nA stock pass needs a margin above its bound; this endpoint blocks an altered output when its bound reaches that margin.\nChanges: confidence ±0.1, global pLDDT ±10 points, predicted errors +5 Å, ranking −0.1, clash indicator flipped.\nEach altered sample starts from the same measured candidate output. No gate has been selected; stock reproduction is not experimental accuracy.",
    transform=ax.transAxes,
    fontsize=9,
)
args.output.mkdir(parents=True, exist_ok=True)
fig.savefig(args.output / "metric-separation.png", dpi=160, bbox_inches="tight")
plt.close(fig)
(args.output / "metric-separation.json").write_text(
    json.dumps(
        {
            "scope": "calibration diagnostics only; not a selected margin",
            "report_sha256": hashlib.sha256(raw).hexdigest(),
            "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "rows": table,
        },
        indent=2,
    )
    + "\n"
)
