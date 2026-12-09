# Experimental interface-contact diagnostic

The third untouched validation passed its frozen criteria, but [4Q5M replay 1](../validation-experimental/results/failure-review.json) was rejected solely for contact-probability disagreement despite a better experimental ligand pose. This directory preserves the follow-up; it does not modify the frozen study or approve a new rule.

The pinned image's [source and configuration](upstream-source.json) establish the output semantics: OpenDDE v2 uses residue-level pair outputs, predicts a distogram, and sums distance-bin probabilities up to 8 Å. The representative atoms are protein Cβ (Cα for glycine) and individual ligand atoms. These probabilities come from the pair representation, not directly from the sampled coordinates. An accurate pose alone therefore does not prove accurate contact probabilities.

The [seven-call diagnostic](4q5m-contact-diagnostic.json) compares saved probabilities with experimental contact labels, omitting five unobserved protein representatives. It covers 515 observed protein–ligand contacts and 9,187 observed non-contacts in one direction. For the three qualifying defaults, contact-class mean absolute error is 0.673–0.678; the rejected replay's error is 0.168. Non-contact error also improves, from 0.0379–0.0385 to 0.0108. These are probability errors, not distances or claims of calibrated biological confidence. The replay's ligand error is 0.896 Å under the recorded shared structural symmetry witness. No additional inference was needed.

![Saved structure and contact errors](4q5m.png)

## Candidate under investigation

A structurally accepted experimental ligand pose may alternatively supply interface probabilities whose mean absolute errors on both observed contacts and observed non-contacts are no worse than one eligible default. The same reference must satisfy both comparisons. Default agreement remains required for the rest of the contact matrix, missing experimental pairs, and the other eighteen model outputs. Chemistry, eligibility, structural bounds and speed policy remain unchanged. Positive and negative classes are separate so the many non-contacts cannot hide erased real contacts.

The saved-data replay evaluates all three completed validation studies and adds interface-only zero, one, half and flipped-probability controls on each stock replay. Its results are exploratory, not another independent validation. The first analysis attempt stopped on a diagnostic-only single-symmetry construction error; the corrected analysis preserves that attempt separately. The candidate is implemented as `single-structure-v3`; no live contract is changed. Snapshot v42 passed 269 Linux core checks and 149 PostgreSQL/API checks (two explicit integration opt-ins skipped). Its deployable API image also passed non-root/read-only health and authentication checks. Fresh scientific validation and a real upload-to-result rehearsal remain required.


## Sparse-contact correction

The first [unweighted replay](unweighted/) preserves 67/70, 82/84 and 78/80 stock passes across the three studies; the last improves from 77/80 solely by admitting 4Q5M. It also found a pre-existing metric defect: erasing only interface probabilities still passed on 0/70, 4/84 and 16/80 stock outputs. The experimental alternative did not introduce those passes. In the third panel, fourteen accepted erasures removed real high-probability interface contacts; their error was diluted by thousands of unchanged intraprotein contacts. The [erasure diagnostic](contact-erasure-diagnostic.json) retains the examples, including two lower-confidence 1MBX outputs.

Version 3 retains the existing errors and also measures probability-weighted absolute error separately in each protein/protein, protein/ligand, ligand/protein and ligand/ligand block. Each pair is weighted by the larger candidate/reference probability, clipped to [0, 1], excluding the diagonal; divide by the block's total weight. Zero-weight blocks add no term. The reported discrepancy is the largest retained term. The same definition is used during default-only calibration and competitor evaluation. No tolerance is widened. This catches sparse erased contacts without treating every small probability change as a large relative error.

The experimental alternative still requires an accepted native ligand pose and both positive/negative classes to improve against the same eligible default. Unknown experimental pairs and the rest of the tensor keep default comparison, including their weighted errors. The implementation records native and default mappings, class errors, reference bounds and acceptance basis. The final saved-data weighted replay finished on December 9 at 08:28 UTC and matches the independent calculation on all 4,104 tested decisions. Its results are exploratory; all original reports remain unchanged.

The fresh study's frozen source and criteria include interface-only zero, one, half and flipped-probability controls, alongside all previous controls. The predeclared 95% rejection requirement applies to each corruption type. The new 72-complex panel excludes all previously observed cases and their protein/ligand clusters. It started on December 9 at 08:29 UTC; results are pending.

A pre-inference invariance test exposed a separate witness-selection edge case: several chemically equivalent ligand mappings can meet the structural bound, but only one may justify the contact alternative. Version 3 now considers every qualifying native mapping and reuses the default comparisons. The regression verifies that exchanging equivalent ligand atoms and their tensor axes preserves acceptance. Earlier versions retain their original mapping rule. The first input-only fourth-panel freeze is superseded before any prediction; its receipt is retained.

## Completed exploratory replay

The [final v45 results](weighted/verification.json) retain 34/72, 41/72 and 39/72 references, with 65/68, 79/82 and 76/78 stock outputs accepted. All 2,622 required pre-existing corruption controls and all 912 interface-only controls are rejected. All 228 identity/rigid-transform checks pass. These counts reuse two correlated outputs per eligible complex and are not independent population estimates.

![Paired contact-policy comparison](weighted/contact-policy-comparison.png)

The weighted default-only rule excludes one additional case in each panel: 6FTZ, 1A53 and 6YPA. Comparing only common eligible cases, stock acceptance changes from 65/68 to 65/68, 80/82 to 79/82, and 75/78 to 76/78. The new rejection is 2F8P's fifth indexed call: contact disagreement fails, and its experimental ligand error of 2.402 Å lies outside the unchanged 2 Å alternative. The new acceptance is the experimentally supported 4Q5M output. Other stock failures remain: 2Z60 and 3PVF protein errors, 3S0B and both 2PQL ligand errors, and 8QIY and 6S7M protein errors. Full per-output decisions are retained in the three JSON reports.

The first study still falls below the 50% coverage criterion; these exploratory results do not retroactively approve it. The [predecessor analyses](predecessors/README.md), including the administratively stopped duplicate run, remain indexed. Snapshot v45 passed 271 Linux/core and 149 API checks, with two separately enabled integration checks explicitly skipped. The [fourth untouched study](../validation-interface/README.md), final real upload-to-result rehearsal and cleanup remain necessary.
