# Fidelity sensitivity on actual predictions

The frozen plan produced **4,176 comparisons**: 72 controls for each of 29 calibration targets in two execution modes. Each comparison matches five structures. These are synthetic alterations of existing actual OpenDDE outputs, not 4,176 new inference runs. Validation predictions were not opened and no acceptance threshold was selected.

The substrate is seed-101 round 1, compared with round 0 from the same stock or deterministic session. The matching uses receptor Kabsch alignment, valid ligand atom symmetries and Hungarian assignment minimizing equal-weight protein/ligand RMSD. Confidence does not influence matching. This is the research matcher, not the provisional threshold-dependent production matcher.

`perturbations-121409.jsonl.gz` preserves every target, matched sample, structure endpoint, confidence error and diagnostic chemical flag. Its metadata identifies the frozen plan, protocol and analysis source. `perturbation-summary.json.gz` records all 144 aggregate groups. Values below are medians across targets of the median across five matched structures, in angstroms unless specified.

| Alteration | Stock ligand RMSD | Deterministic ligand RMSD |
| --- | ---: | ---: |
| None | 6.025 | numerical zero |
| Translate ligand by 0.25 Å | 6.034 | 0.250 |
| Translate ligand by 0.5 Å | 6.000 | 0.500 |
| Translate ligand by 1 Å | 6.017 | 1.000 |
| Translate ligand by 2 Å | 6.047 | 2.000 |
| Translate ligand by 5 Å | 6.917 | 5.000 |
| Coordinate noise, σ=0.1 Å per axis | 5.996 | 0.170 |
| Coordinate noise, σ=0.5 Å per axis | 6.045 | 0.854 |
| Coordinate noise, σ=1 Å per axis | 6.125 | 1.729 |
| Mirror ligand | 6.731 | 3.224 |
| Double the first ligand bond displacement | 6.026 | 0.309 |
| Collapse ligand to its centroid | 6.059 | 3.426 |
| Repeat the first complete ensemble sample | 7.105 | 6.517 |

Stock variability can mask an imposed change or make its aggregate distance smaller. A single loose ligand-RMSD cutoff therefore cannot be justified by these summaries. The deterministic comparison removes this source of reference variation in the tested environment, but does not establish a biologically acceptable error or equivalence to the stock output distribution.

For confidence controls, each endpoint is shifted independently by a registered fraction of its documented scale and clipped to its range. Related confidence fields are deliberately left unchanged. The following uses the 5% shift and reports median matched-sample **maximum absolute** error, then its median across targets.

| Endpoint | Stock unaltered | Stock altered | Deterministic altered |
| --- | ---: | ---: | ---: |
| Summary pLDDT, 0–100 | 0.527 | 5.144 | 5.000 |
| Atom pLDDT, 0–1 | 0.118 | 0.139 | 0.050 |
| Token PAE, Å | 11.176 | 11.970 | 1.600 |
| Token PDE, Å | 10.176 | 10.146 | 1.600 |
| Contact probability, 0–1 | 0.511 | 0.469 | 0.050 |

The complete data cover all 18 numeric endpoints at 1%, 5% and 10%, plus the binary clash-flag reversal. All unaltered deterministic confidence errors are zero. These diagnostics do not measure a gate's false-positive rate or statistical power.

Both invariance controls passed on all 29 targets in both modes: a whole-complex rigid transform and reversal of complete sample order preserve the unaltered errors. The largest difference across geometry, diversity and confidence summaries was 5.25e-14. Eleven focused analysis tests passed before running this campaign.

Chemical diagnostics flag 31/145 unaltered stock samples (30 chirality, one interface clash) and 37/145 deterministic samples (chirality). All 29 calibration experimental structures satisfy the same signed-volume stereochemical constraints; `native-chirality-audit.json` records that input check. Doubling a ligand bond, collapsing a ligand, or adding σ≥0.5 Å coordinate noise flags every sample in both modes. These flags remain diagnostics: an absolute zero-violation gate would reject some default predictions. The relationship between chemical validity, default reproduction and inconclusive reference results must be resolved explicitly before policy approval.

The reference remains stock `deterministic=false`. Reduced-step actual-model controls, held-out tests of a frozen candidate rule, competitive timing and independent hardware validation remain separate requirements. These results do not warrant calling any synthetic alteration worse experimental accuracy.

To reproduce from the verified checkpoint and calibration delta:

```sh
python scripts/analyze_perturbations.py <checkpoint-root> --output perturbations.jsonl.gz
python scripts/summarize_perturbations.py perturbations.jsonl.gz --output summary.json
```
