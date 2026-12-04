# Held-out confirmation, 4 December 2026

Stock OpenDDE remained variable on both validation panels. Deterministic mode reproduced all captured arrays exactly for the same seed, but its predictions differ from stock and its experimental ligand error was worse on 9 of the 12 independently screened targets. These results do not establish biological noninferiority or approve a competition fidelity gate.

The analysis follows the previously committed [validation plan](../study-20261204/validation-analysis-plan.json). The original holdout contains 27 targets that may be related to calibration targets. The separate panel contains 12 targets screened for protein sequence and ligand similarity against the original panel and each other. Report them separately: neither panel represents the full prepared pool without qualification. All use the recorded A100, pinned stock model, BF16, 10 cycles, five samples and no MSA or templates. Stock uses 200 diffusion steps with `deterministic=False`; deterministic mode is an alternative configuration, not a silent reference replacement.

## Repeatability

Each entry is the median across targets of the median over five one-to-one matched samples. Alignment uses receptor heavy atoms; ligand symmetries preserve chemistry. The assignment uses protein and ligand geometry, not confidence. Units are angstroms. Values measure agreement with a model prediction, not experimental accuracy.

| Comparison | Original holdout complex / ligand | Independent complex / ligand | Exact arrays, original / independent |
| --- | ---: | ---: | ---: |
| Stock, same seed within process | 6.859 / 5.222 | 8.609 / 7.207 | 0/27 / 0/12 |
| Stock, same seed across fresh processes | 8.908 / 8.600 | 8.740 / 6.688 | 0/27 / 0/12 |
| Deterministic, same seed within process | <1e-12 / <1e-12 | <1e-12 / <1e-12 | 27/27 / 12/12 |
| Deterministic, same seed across fresh processes | <1e-12 / <1e-12 | <1e-12 / <1e-12 | 27/27 / 12/12 |
| Deterministic versus stock | 8.959 / 6.767 | 10.157 / 7.465 | 0/27 / 0/12 |
| 100 steps versus stock | 11.781 / 8.530 | 9.648 / 8.235 | 0/27 / 0/12 |
| 20 steps versus stock | 11.644 / 8.690 | 11.167 / 8.172 | 0/27 / 0/12 |

Adding the 29 calibration targets, deterministic same-seed comparisons were exact for all 68 targets within and across the tested processes. This does not establish equivalence across GPU models or software versions. Changed seeds still produce substantially different ensembles. Both reports retain every comparison, matching assignment, prepared-feature/RNG comparison and all 19 model-output endpoints, including individual and aggregate errors.

## Experimental structures

These are paired changes in each target's mean ligand RMSD relative to stock, followed by the median across targets. Positive means worse. The original panel uses the common seeds 101 and 203 (ten structures per target per mode); the independent panel uses seed 101 (five structures). Seeds and samples are not independent targets.

| Configuration | Original median change; better / worse targets | Independent median change; better / worse targets |
| --- | ---: | ---: |
| Deterministic, 200 steps | -0.398 Å; 15 / 12 | +0.614 Å; 3 / 9 |
| Deterministic, 100 steps | -0.119 Å; 15 / 12 | +1.260 Å; 3 / 9 |
| Deterministic, 20 steps | -0.191 Å; 16 / 11 | +1.474 Å; 3 / 9 |

Absolute native errors are large under these no-MSA/template settings. The independent stock median of target-mean receptor-aligned ligand RMSD is 10.996 Å; deterministic mode is 12.570 Å. The difference of these column medians is not the paired effect above. Protein and pocket-aligned ligand measurements, per-target values and provisional chemical diagnostics are in the summaries. Stock itself flags 18/60 independent structures under the development chemical checks; deterministic 200, 100 and 20 steps flag 19/60, 18/60 and 29/60 respectively. A zero-violation gate would reject the current reference.

Reduced-step runs are changed-compute controls. They are not universally worse against experimental structures, so rejecting them alone would not demonstrate that a gate preserves biological accuracy. The separate coordinate and metric perturbation experiment directly measures sensitivity to known changes. Default variation can mask meaningful perturbations; loosening a cutoff to accept that variation does not resolve this problem.

## Evidence and remaining decision

The original validation report covers 540 jobs / 2,700 structures; the independent report covers 120 jobs / 600 structures. Together with calibration, the primary study contains 1,240 jobs / 6,200 structures. An additional interrupted 80-job session remains preserved separately and is not substituted into primary comparisons. Checksums bind the reports, frozen plan and original prediction archives. Failed and interrupted attempts remain in the audit trail.

No threshold was fitted to these held-out results. Neither target-specific stock tolerances nor a small fidelity bonus has demonstrated adequate default acceptance and degradation sensitivity. Deterministic judging would require an explicit reference-profile choice and further validation, including a biological quality target; exact reproducibility alone is insufficient. The engineering acceptance tests therefore retain an unapproved policy and cannot promote a competitive champion.

Reproduce summaries with `scripts/summarize_study.py`, using `--seed 101 --seed 203` for the original report and `--seed 101` for the independent report. Full predictions remain in the checksum-verified private evidence archives rather than Git.
