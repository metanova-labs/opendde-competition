# Partial calibration evidence

The verified 10:22:45 UTC checkpoint preserves 338 completed jobs. Analysis here uses only **176 calibration jobs, 880 structures and 29 targets**. The 27 validation targets remain reserved. `calibration-102245-manifest.json` records the raw checkpoint and analysis hashes; `calibration-102245.json.gz` contains the complete endpoint measurements.

For each target, compare the first seed-101 run with its repeat and match the five structures by receptor-aligned protein/ligand geometry, accounting for chemical symmetry. The table reports the median across targets of each target's median matched-sample error. Coordinates use angstroms. Confidence values do not choose the matching.

| Mode | Target pairs | Exact coordinates | Exact captured arrays | Median complex RMSD | Median ligand RMSD |
| --- | ---: | ---: | ---: | ---: | ---: |
| Stock, same seed within one process | 29 | 0/29 | 0/29 | 8.500 Å | 6.025 Å |
| Deterministic, same seed within one process | 29 | 29/29 | 29/29 | Numerical zero | Numerical zero |

All 29 pairs in each row have identical prepared feature hashes. Every recorded coordinate, scalar, vector and pair-confidence array is byte-value identical for the deterministic pairs. The alignment calculation promotes float32 coordinates to float64 before Kabsch fitting so it does not introduce artificial single-precision self-alignment error.

Stock changed-seed comparisons also vary widely: 58 completed target/seed pairs have a median target-pair complex RMSD of 8.693 Å and ligand RMSD of 6.182 Å. Deterministic versus stock seed-101 comparisons have medians of 6.981 Å and 5.251 Å. These are reproduction differences, not experimental accuracy estimates or evidence that one mode is better.

These findings justify continuing the deterministic investigation. They do not approve a new reference profile or a tolerance. Across-process repeats, additional seeds, all reduced-step controls, degradation sensitivity, experimental comparisons and independent validation remain outstanding. Even if these 29 targets were treated as independent draws, zero failures gives a one-sided 95% upper bound of approximately 9.8% on the population failure probability; five structures per job do not multiply the number of independent targets.

Stock `deterministic=false` remains the current reference. Both configurations use the fixed study's no-MSA/no-template inputs. Research timings include instrumentation and persistent model reuse and are not competition speed scores. Provisional chemical diagnostics are preserved in the data and are not approved acceptance thresholds.

## 11:11:42 UTC checkpoint

The next verified archive preserves 509 completed jobs. Calibration-only analysis now includes **265 jobs and 1,325 structures**. All 29 same-seed stock comparisons across fresh processes have identical prepared features but different output arrays; their median target-level complex RMSD is 6.948 Å and ligand RMSD is 4.960 Å. Fifty-eight deterministic changed-seed comparisons have medians of 7.768 Å and 6.157 Å. This confirms meaningful seed-dependent variation despite exact same-seed deterministic repeats within a process. Deterministic repeats across fresh processes have not yet been analyzed.

`calibration-111142.json.gz` and its manifest preserve the measurements and source/checkpoint hashes. The separate [input-similarity audit](INPUT-DIVERSITY.md) found related sequences across the split. No validation prediction output has been examined, and no gate has been approved.
