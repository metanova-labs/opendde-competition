"""Show the six actual CUDA controls without implying competitive precision."""

import csv
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

root = Path(__file__).parent
source = root / "gpu-isolation.json"
report = json.loads(source.read_text())
rows = [
    {"name": r["name"], "prediction_seconds": r["run"]["prediction_seconds"]}
    for r in report["records"]
    if r["name"].startswith(("before-", "after-"))
]
assert len(rows) == 6 and report["broad_cleanup_check_passed"]
fig, ax = plt.subplots(figsize=(8, 5), layout="constrained")
for x, prefix, color in ((0, "before", "#2877a8"), (1, "after", "#e39635")):
    values = [r["prediction_seconds"] for r in rows if r["name"].startswith(prefix)]
    ax.scatter(x + np.linspace(-0.08, 0.08, 3), values, color=color, s=60)
    ax.hlines(np.median(values), x - 0.2, x + 0.2, color=color, lw=3)
before = np.median([r["prediction_seconds"] for r in rows[:3]])
ax.axhline(before * 1.5, ls="--", color="#888888", label="Broad 1.5× cleanup threshold")
ax.set(
    xticks=(0, 1),
    xticklabels=("Before probes", "After probes"),
    xlim=(-0.5, 1.5),
    ylim=(0, before * 1.7),
    ylabel="Externally measured prediction interval (seconds)",
    title=f"CUDA controls after disruptive jobs\nPost/pre median ratio: {report['after_before_ratio']:.3f}",
)
ax.legend(loc="upper right")
ax.grid(axis="y", alpha=0.2)
fig.text(
    0.02,
    -0.065,
    "Three runs per phase; bars mark medians, not confidence intervals.\n"
    "Controlled matrix workload on one A100; not OpenDDE or competitive timing calibration.",
    fontsize=9,
)
fig.savefig(root / "cuda-control-times.png", dpi=160, bbox_inches="tight")
plt.close(fig)
with (root / "cuda-control-times.csv").open("w") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
(root / "plot-provenance.json").write_text(
    json.dumps(
        {
            "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "controls": len(rows),
        },
        indent=2,
    )
    + "\n"
)
