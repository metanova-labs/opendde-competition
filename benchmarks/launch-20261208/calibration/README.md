# MSA-enabled calibration

All 24 previously observed calibration complexes completed seven stock, single-sample predictions each: **168 predictions**, including nine reused predictions whose inputs, image and package matched exactly. The other 159 predictions ran in 42 fresh containers. No untouched validation predictions were opened. These deliberately balanced strata are not a random sample of all protein–ligand systems.

The first three default calls determine eligibility. If necessary, calls four and five test the fixed compatible-cluster rule. Calls six and seven are replay controls on the same previously studied targets. Every reference call, exclusion, metric, chemical check and native comparison is retained. Pairwise observations are dependent, and repeated calls are not additional independent complexes.

| Policy candidate | Eligible complexes | Passing stock replays | Complexes passing both replays |
| --- | ---: | ---: | ---: |
| Initial adaptive ligand tolerance, 0.75–2 Å | 14/24 | 24/28 | 11/14 |
| Fixed 2 Å ligand tolerance | 14/24 | 27/28 | 13/14 |

Both policies are **unapproved**. Coverage is 5/8 small, 4/8 medium and 5/8 large complexes. Exclusion is based only on default stability and chemistry, not competitor failures. It means this reference cannot reliably judge that input under the declared rule; it does not establish that the target is biologically invalid.

Three initial replay failures were chemically admissible ligand poses 1.68–1.79 Å from their experimental counterparts after pocket alignment. The initial adaptive reference-distance limit was too tight for the intended product. The fixed 2 Å candidate accepts these. Its remaining failed replay, 4J93, has incorrect ligand stereochemistry, a roughly 4.4 Å native ligand error and disagreements in nine confidence outputs. Two angstrom is a familiar docking-accuracy convention, but distance from a model reference is a different quantity and requires its own validation.

Identical outputs and rigid coordinate transforms pass for all 14 eligible targets. Five- and twenty-angstrom ligand translations, collapsed ligands, one-angstrom independent protein-atom noise, and independent corruption of each of the 19 required model outputs are rejected for all 14. The 2 Å translation is a boundary diagnostic: **11/14 pass** under the fixed 2 Å candidate. This is not evidence that every incorrect pose is rejected.

Native ligand coordinates pass the same bond and stereochemistry checks for all 24 targets (`native-chemistry-audit.json`). This reduces concern about a systematic ligand-mapping error in the repeated stock chemistry failures. Stability still does not establish experimental accuracy: eligible 5AM6 predictions have median native ligand RMSD around 2.39 Å, and 5A0F has median native protein RMSD around 3.71 Å. Native comparison uses experimentally observed protein atoms; fidelity compares the complete predicted atom contract.

`initial-policy/` and `product-policy/` retain complete reports and endpoint plots. Blue targets in the variation plot qualify; orange targets do not. The endpoint heatmap includes rejected outliers, so its maximum is diagnostic rather than the compatible-cluster decision rule. Model confidence values are predictions, not independent experimental measurements.

The data-only archive contains 234,485,760 bytes, SHA-256 `c6a08f4d172af2ed2a793034783ffb6fe58cb029d88e3d9caadbe6a9dc5e502a`. `archive-manifest.json` and `archive-receipt.json` bind the private encrypted research backup, with the approved 30-day expiry. Raw local data are under `artifacts/single-calibration-results-20261208`; reused raw predictions are under `artifacts/msa-results-20261208`. Package/source snapshots remain separately preserved; they are not in the research bucket.

The collection uses MSA inputs, ten cycles, 200 diffusion steps, BF16, no templates and **N_sample=1**. Upstream normally samples five structures. A separate six-target diagnostic compares one sample with the highest stock-ranked answer from five before choosing the final reference configuration. Competitors will still be asked for one answer per complex. Neither that diagnostic nor this calibration replaces untouched validation.
