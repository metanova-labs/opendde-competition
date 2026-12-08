# Reading the fidelity results

The study measures how well another implementation reproduces stock OpenDDE. Agreement with stock and agreement with an experimental structure are separate measurements. Neither confidence scores nor agreement with stock measure binding affinity.

## What was actually rerun

| Collection | Complexes | New inference calls | New target structures | Use |
|---|---:|---:|---:|---|
| Three primary stock processes | 24 | 1,152 | 5,760 | 48 varied-seed calls per complex |
| Same-seed diagnostic process | 24 | 48 | 240 | One repeated-seed pair per complex |
| Additional matched-seed process | Same 24 | 480 | 2,400 | 20 candidate calls matched to existing primary calls |
| Total completed research collection | 24 unique | 1,680 | 8,400 | Loaded models reused within each process |

The 8/12/16/20-call comparisons reuse these predictions. The coordinate and metric perturbations are edits to saved outputs, not new inference. Fresh-container calibration, hardware acceptance and upload-to-decision campaigns have their own receipts and counts; they are not included in this table. The 72 reserved validation complexes are a different partition.

## Model outputs

These definitions follow the [pinned stock implementation](https://github.com/aurekaresearch/OpenDDE/blob/19bd569566c62e19879f1fd7cf77b55490336b69/opendde/model/sample_confidence.py). The inspected file's SHA-256 is `22b640c5ab83de56fce5bb862954a0ed2728ed9367fca46f9abce0684ae33dee`.

| Outputs | Meaning and units |
|---|---|
| `plddt` | Mean atom confidence, multiplied by 100 |
| `atom_plddt`, `chain_plddt`, `chain_pair_plddt` | Local-confidence fractions at atom, chain and chain-pair resolution |
| `ptm`, `chain_ptm` | Predicted global/chain structural-confidence scores |
| `iptm`, `chain_iptm`, `chain_pair_iptm`, `chain_pair_iptm_global` | Interface-confidence summaries, with distinct chain aggregation rules |
| `token_pair_pae`, `token_pair_pde` | Predicted aligned/distance errors in Å; matrices, not observed experimental errors |
| `gpde`, `chain_gpde`, `chain_pair_gpde` | Contact-probability-weighted predicted distance errors in Å |
| `contact_probs` | Token-pair contact probabilities |
| `has_clash` | Stock clash indicator |
| `disorder` | Always zero in this pinned implementation |
| `ranking_score` | `0.8 × iptm + 0.2 × ptm + 0.5 × disorder − 100 × has_clash` |

These are 19 outputs, not 19 independent sources of evidence. Some are related by construction. A clash can therefore dominate ranking-score variance. Zero disorder variance reflects its implementation, not evidence that every target lacks disorder. Full tensors are retained and compared; their averages alone would hide localized changes.

## Variance, distance and uncertainty

- **Standard deviation** describes the observed spread, in the original unit. Variance is its square. The heatmap uses the root mean of component variances for tensors, so a large matrix is not reduced to the variability of its overall mean.
- **Within-call spread** describes differences among the five generated samples. **Between-call spread** describes changes in their five-sample mean across reruns. The descriptive decomposition uses population denominators. One call remains the statistical unit; 20 calls are not 100 independent runs.
- **Structural RMSF** describes positional spread around the sample mean after receptor alignment and allowed symmetries. **Paired RMSD** describes differences between two structure sets, with structure-based sample matching. Both use Å, but they answer different questions. One Å is 0.1 nanometres.
- **Metric RMSE** describes differences between aligned, matched metric arrays. Its unit is the metric's unit. Scalar ipTM RMSE and global pLDDT RMSE should not be compared numerically without their units.
- **Paired correlation** measures how strongly matched calls vary together. Matching seeds does not ensure matching coordinates or a correlation of one. The paired report uses 20 calls per group and states its tensor aggregation.
- **Gate distance** is a separate, dimensionless distribution comparison. Default-only calibration sets bounded scales independently for each complex and endpoint. A frozen common margin then applies to those normalized comparisons. It is not a universal RMSD cutoff in Å.
- **Uncertainty bounds** determine pass, fail or inconclusive. Descriptive 5th–95th percentiles show the spread of observed outcomes; they are not confidence intervals. Five correlated samples never inflate the independent-call count.

The [named examples](all-48-calls/named-examples.md) show why protein size alone is insufficient: local geometry, whole-protein rearrangement, ligand placement and confidence can vary differently. Reference-only scaling accommodates measured target variability within declared bounds. An unsupported reference does not grant a wider tolerance; it blocks qualification.

Use the [48-call descriptive plots](README.md#completed-48-call-analysis-and-diagnostics) for overall spread, the [20-pair plots](paired-twenty-calls/README.md) for seed-matched differences, and the [repeat-count comparison](distinct-repeat-counts/README.md) for exploratory gate feasibility. None substitutes for untouched validation or demonstrates sensitivity to every possible degraded submission.
