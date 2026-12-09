"""Plot the preserved 6AJR diagnostic without changing the frozen assessment."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[1]
rows = json.loads((root / "supported-native-diagnostic.json").read_text())["observations"]
labels = [
    f"Default {row['repeat'] + 1}" if row["role"] == "reference" else row["role"].title()
    for row in rows
]
values = [row["native_agreement"]["pocket_aligned_ligand_rmsd"] for row in rows]
fig, ax = plt.subplots(figsize=(10, 5.5), layout="constrained")
fig.set_layout_engine("constrained", rect=(0, 0.08, 1, 0.92))
bars = ax.barh(labels, values, color=["#b95542" if value > 2 else "#167c72" for value in values])
ax.invert_yaxis()
ax.bar_label(bars, fmt="%.3f", padding=4)
ax.axvline(2, color="#292d34", linestyle="--")
ax.set(
    xlabel="Pocket-aligned ligand RMSD to experiment (Å)",
    xlim=(0, 3.4),
    title="6AJR: rejected stock answers also miss the experimental pose\n"
    "Dashed line: existing 2 Å experimental acceptance bound",
)
fig.text(
    0.01,
    0.02,
    "8 ligand heavy atoms; five default calls and one call per competitor. "
    "Diagnostic atom mapping; see source JSON.",
    fontsize=8,
)
fig.savefig(root / "plots/6ajr-native.png", dpi=160)
