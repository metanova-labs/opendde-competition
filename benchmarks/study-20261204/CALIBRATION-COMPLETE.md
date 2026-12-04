# Completed calibration observations

The complete primary campaign contains 1,120 inference jobs. Its calibration partition contains **580 jobs, 2,900 structures and 29 protein–ligand targets**. The separate validation partition has not been analyzed for this report. An additional 80 completed jobs from an interrupted session are retained, giving 1,200 preserved jobs in total. The [previously committed recovery rule](recovery-adjudication.json) selects the first complete attempt; the interrupted session's outputs do not enter primary comparisons.

All configurations use the same pinned OpenDDE v2 checkpoint, A100 runtime, BF16, ten cycles, five structures per job and no MSA or templates. Stock uses 200 diffusion steps with `deterministic=false`. Deterministic mode and the 100/20-step controls are explicit configuration changes, not the current competition reference. Instrumented research timings are not competition speed measurements.

## Reference agreement

Coordinates are aligned on receptor atoms with Kabsch fitting, using permitted chirality-preserving atom symmetries. The five samples are matched using Hungarian assignment based on equally weighted protein and ligand RMSD. Confidence values do not choose the pairing. The table reports the median across comparisons of each comparison's median matched-sample RMSD, in ångströms. Repeated seeds and samples are not independent targets.

| Comparison | Target pairs | Exact equality of all captured arrays | Complex RMSD | Ligand RMSD |
| --- | ---: | ---: | ---: | ---: |
| Stock, same seed within process | 29 | 0/29 | 8.500 | 6.025 |
| Stock, same seed across fresh processes | 29 | 0/29 | 6.948 | 4.960 |
| Deterministic, same seed within process | 29 | 29/29 | numerical fitting error | numerical fitting error |
| Deterministic, same seed across fresh processes | 29 | 29/29 | numerical fitting error | numerical fitting error |
| Deterministic versus stock | 29 | 0/29 | 6.981 | 5.251 |
| 100 steps versus stock | 29 | 0/29 | 9.379 | 7.465 |
| 20 steps versus stock | 29 | 0/29 | 9.007 | 5.997 |

Different seeds produce different structures in both modes. Exact same-seed deterministic reproduction on this hardware does not prove reproduction on another GPU or equivalence of the two output distributions. Even zero target failures in 29 independent observations would leave a one-sided 95% upper failure bound of about 9.8%; this panel also contains related targets.

The [machine-readable summary](calibration-summary.json) includes all 13 comparison groups, six structural endpoints, and all captured model-confidence endpoints. Structural distributions summarize median matched-sample errors; confidence distributions summarize the largest absolute error across matched samples and endpoint elements. The [complete comparison data](calibration-complete.json.gz) retain individual matches and native-reference results. The [manifest](calibration-complete-manifest.json) identifies the full verified input archive and analysis code.

## Experimental structures and chemistry

To compare configurations fairly, the following table uses only shared seeds 101 and 203, choosing the earliest recorded occurrence of each target/seed. Each mode therefore contributes 290 structures. Values are the median across targets of the mean error across both five-sample ensembles. They are descriptive results, not an equivalence test or an acceptance rule.

| Configuration | Protein RMSD | Receptor-aligned ligand RMSD | Pocket-aligned ligand RMSD | Structures with a provisional chemical flag |
| --- | ---: | ---: | ---: | ---: |
| Stock, 200 steps | 14.492 | 12.256 | 10.447 | 63/290 |
| Deterministic, 200 steps | 14.309 | 11.167 | 9.723 | 78/290 |
| Deterministic, 100 steps | 15.640 | 10.990 | 9.653 | 61/290 |
| Deterministic, 20 steps | 15.364 | 10.523 | 9.618 | 81/290 |

Differences between column medians are not paired treatment effects. For example, deterministic mode's median paired target change in ligand RMSD relative to stock is only −0.036 Å; 17 targets improve and 12 worsen. The paired effects and target values are included in the summary.

These no-MSA/no-template predictions have substantial experimental error. Fewer steps are not uniformly worse on this panel, so reduced steps are **changed-computation controls**, not established biological degradation. Conversely, reproducing default outputs does not establish biological accuracy. The provisional geometry checks flag default predictions too; requiring zero flags would reject the reference itself.

No production fidelity threshold is approved by this report. The earlier [controlled perturbation study](PERTURBATIONS.md) also shows how stock variability can mask known coordinate or confidence changes. Independent validation must distinguish reference repeatability, sensitivity to known corruptions, experimental accuracy and chemical validity.

Reproduce the summary:

```sh
python scripts/summarize_study.py benchmarks/study-20261204/calibration-complete.json.gz \
  --seed 101 --seed 203 --output /tmp/calibration-summary.json
```
