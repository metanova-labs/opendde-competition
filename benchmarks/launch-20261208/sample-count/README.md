# Stock sampling diagnostic

Six previously inspected, deliberately difficult complexes; three seeds each; paired one-versus-five internal diffusion samples. Both conditions used the same checkpoint, MSA inputs, 10 cycles, 200 steps, BF16, A100 80 GB, isolated runner and zero public warm-up. Six fresh executions produced 108 structures. This is exploratory evidence, not an independent population estimate.

For each call, select one answer by the stock `ranking_score`, with original sample index breaking ties. Experimental coordinates and chemistry checks never select the answer. The plot reports heavy-atom ligand RMSD after aligning the native protein pocket, with ligand symmetry allowed; each point is a seeded call. It is an experimental-structure diagnostic, distinct from the model-reference fidelity gate.

![Stock-ranked outputs](ranked-native-comparison.png)

Both conditions had 12 of 18 chemically valid selected answers. Three-call reference eligibility was 3/6 for one sample and 2/6 for five. Five samples did not universally improve the answer or eliminate invalid chemistry. For 5AM6, however, one-sample ligand RMSD was 2.37–2.62 Å, versus 0.42–0.91 Å for the highest-ranked of five. This is a concrete warning against treating repeatability as accuracy.

The six-case timed batches were 104.03, 105.21 and 105.93 seconds with one internal sample, versus 122.42, 123.84 and 126.34 seconds with five. Timings include input-dependent work through complete output and exit, after separately measured setup. They are matched workload observations, not a universal throughput forecast.

Decision: retain stock five-sample generation for the organizer default, returning its highest-ranked single answer. Competitors still return one answer and may use fewer samples or a replacement model. Validate the frozen candidate gate separately on unseen release-pool cases; do not infer success from this selected six-case diagnostic.

`plan.json` and `report.json` retain every case, seed, output checksum, geometry finding, native comparison and timing. The 143,493,120-byte data archive is preserved locally and verified in the approved private research bucket; see the manifest and receipt. It contains generated predictions, inputs and receipts, not source code, credentials or submission packages.

## Current-policy diagnostic reuse

The frozen consensus candidate was also applied to these saved predictions, without new inference or changes to its rules. Reference selection now uses the highest-ranked chemically valid answer among the five saved candidates, as in the current reference. Three of six cases qualify from the three available default calls; the other three remain unresolved, without buying additional calibration.

| Case | One-sample answers passing | Failures |
| --- | --- | --- |
| 6SJ8 | 1/3 | Two stereochemistry failures |
| 4DVW | 3/3 | None |
| 5AM6 | 2/3 | One ligand-placement failure |

This checks a real reduced-compute method, rather than just deliberately corrupted coordinates. It is a small diagnostic on previously observed subjects, not a new validation set or a successful competitive submission. The historical batch times above include all generated output samples (one versus five), so they must not be presented as a matched one-output launch promotion trial. The final fresh confirmation remains separate and unchanged.

[Assessment](current-policy-assessment.json.gz), [source and environment](current-policy-provenance.json), and [reproduction script](assess-current-policy.py) preserve the nine assessed answers and all unresolved cases. Reproduce with the six-case collection, its pinned native references, and the combined confirmation's gate; the script checks every saved prediction checksum before assessment.
