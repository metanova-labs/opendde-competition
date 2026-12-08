# Matched MSA diagnostic

All 18 planned fresh-container predictions completed: three previously studied complexes × three seeds × MSA enabled/disabled. Each call produced one actual diffusion sample. Both conditions received the same pinned alignments; `use_msa` was the only model-setting difference. Stock weights, ten cycles, 200 steps, BF16, no templates, no public warm-up, hardware and isolation limits were held fixed. No untouched-validation subject was used.

The historical reference explicitly disabled MSAs. The pinned upstream `build_predict_config` enables them by default. Upstream documents [precomputed or public-service protein alignments](https://github.com/aurekaresearch/OpenDDE/blob/19bd569566c62e19879f1fd7cf77b55490336b69/docs/msa_template_pipeline.md). This probe supplies frozen alignments offline during timed input delivery; inference containers have no network. It tests the consequence of this documented configuration difference, not a missing RNG initialization.

| Case | Condition | Median pLDDT | Median protein RMSD to experiment | Median pocket-aligned ligand RMSD to experiment |
| --- | --- | ---: | ---: | ---: |
| 5WID | No MSA | 40.25 | 15.29 Å | 9.08 Å |
| 5WID | MSA | 92.89 | 1.08 Å | 0.71 Å |
| 5NZO | No MSA | 71.11 | 7.02 Å | 0.89 Å |
| 5NZO | MSA | 96.89 | 1.09 Å | 0.58 Å |
| 4DVW | No MSA | 94.15 | 0.96 Å | 2.13 Å |
| 4DVW | MSA | 91.81 | 0.94 Å | 0.44 Å |

Each row contains three predictions. Protein RMSD uses common observed heavy atoms after protein alignment; native coverage is 96.15%, 99.93% and 96.93% for 5WID, 5NZO and 4DVW respectively. Ligand RMSD uses complete ligand heavy atoms with chemical symmetry and alignment on observed pocket atoms. Native source digests and full-protein-aligned ligand results are also retained in `report.json`. One Å is 0.1 nanometres. Lower RMSD means closer coordinates; higher reported confidence alone would not prove better accuracy.

![MSA confidence and native comparisons](msa-comparison.png)

The matched results support MSA availability as a substantial contributor on these subjects. All nine MSA-enabled predictions passed the basic ligand chemistry/clash checks. Two of three no-MSA 4DVW predictions failed chirality. MSA-enabled 5NZO and 4DVW satisfy the exploratory three-call reference rule; 5WID requests further calibration because full-protein repeat RMSD reaches 2.26 Å. Native agreement uses only experimentally observed atoms, whereas repeatability compares all predicted atoms; those measurements are not interchangeable.

This is a deliberately selected mechanistic diagnostic, not a random accuracy benchmark or launch validation. It does not establish general performance, broad reference eligibility, or unchanged-answer acceptance on unseen targets. The numerical fidelity policy remains unapproved. The next step is MSA-enabled calibration over the broader previously selected panel, followed by policy freezing and untouched validation. The operational reference must explicitly document its sample count: this probe uses one, while the upstream CLI normally requests five.

`plan.json` was frozen before collection. Alignments contain 8,237, 17,135 and 11,760 rows respectively; their content and query hashes are recorded. The public service's underlying sequence database was not version-pinned, so replay uses these preserved A3M bytes, not a fresh service query. Raw predictions, prepared inputs and receipts are preserved in local `artifacts/e2e-20261207/msa-data.tar.gz` and test-host `/workspace/staging/msa-data.tar.gz`: 19,952,649 bytes, SHA-256 `fb5970f4d8122b29981b9dc9bff2ceb2131faa72159caa238d4003a9dad5b3c1`. Source packages and credentials are excluded. The raw service response and sequence/query receipts remain in local `artifacts/msa-probe-20261208`.

Reproduce the analysis with `scripts/analyze_msa_probe.py <extracted-data> <experimental.json> <exploratory-policy.json> <output>`. This analysis does not approve a production contract.

`component-audit.json` preserves the subsequent molecule-aware confidence and backbone-validity reanalysis of the same outputs. All nine MSA predictions still pass these geometry checks. The no-MSA 5NZO prediction at seed 20261210 additionally fails the broad backbone bond check; two no-MSA 4DVW chirality failures remain. The original report is retained unchanged. This added check catches local chain breaks that global RMSD can conceal; it does not validate every protein bond or biological correctness.
