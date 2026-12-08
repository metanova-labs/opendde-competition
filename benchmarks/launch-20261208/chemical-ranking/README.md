# Chemistry-aware ranking diagnostic

This investigates the failed release validation; it does not approve a revised gate. Generation remains the stock model, five samples, unchanged weights and inference settings. The exploratory alternative selects the highest stock-ranked **chemically admissible** answer among those five. It uses the existing input-derived chemistry checks, never native coordinates. If no valid answer exists, the invalid stock-ranked answer and its failure remain recorded.

First, reuse the completed six-case sampling diagnostic rather than buying more inference. In its 18 five-sample calls, chemistry-aware selection changes three invalid top-ranked answers to valid alternatives (one each for 6SJ8, 4J93 and 4I9H). Valid selected outputs increase from 12/18 to 15/18, and three-call reference eligibility from 2/6 to 3/6. All five candidates remain invalid for every 8CHJ call; ranking cannot fix that case. The saved [reuse report](reuse-report.json) is exploratory on deliberately selected prior cases, not a population estimate. The original analysis was replayed with chemistry selection disabled and every prior comparison, timing, summary and observation field reproduced exactly.

For those three changed answers, native pocket-aligned ligand RMSD changes from 1.959 to 2.113 Å (6SJ8), 4.408 to 0.396 Å (4J93), and 1.158 to 1.129 Å (4I9H). Chemical validity improves in each; experimental pose agreement does not improve universally. The selection rule never sees these experimental coordinates.

The completed follow-up retains all five outputs on all sixteen release-validation cases excluded for insufficient chemically valid default calls, plus two eligible controls per size stratum, chosen by canonical case-ID digest. It has 22 previously observed complexes, three independent calls each, 330 generated structures and 18 fresh containers. The [plan](plan.json) and [freeze receipt](freeze-receipt.json) bind the inputs, source and package before collection; the case selection was independently replayed locally. This is diagnostic selection after observing a failure, not untouched validation. No collection source, chemistry requirement or numerical tolerance changed during the study.

| Size stratum | Cases | Calls | Valid stock-ranked answers | Valid filtered answers | Initial eligible, stock → filtered |
| --- | ---: | ---: | ---: | ---: | ---: |
| Small | 5 | 15 | 8 | 12 | 2 → 3 |
| Medium | 5 | 15 | 8 | 11 | 1 → 1 |
| Large | 12 | 36 | 10 | 18 | 2 → 4 |
| Total | 22 | 66 | 26 | 41 | 5 → 8 |

The [paired report](results/report.json) verifies that both analyses use identical predictions, timings and source identities. Fifteen invalid top-ranked answers have a valid alternative; every changed answer originally failed chirality. Twenty-five calls have no valid candidate among their five outputs, so filtering cannot repair them. All 18 cleanup checks passed. Summed externally measured prediction and setup intervals were 1,941.48 and 506.79 seconds, respectively; post-hoc filtering itself was not timed in this diagnostic.

![Paired chemical selection and experimental agreement](results/paired-selection.png)

Experimental ligand agreement improves in ten changed calls and worsens in five. The largest degradation is 9F14, from 4.60 to 16.19 Å pocket-aligned native RMSD in one call; its reference remains ineligible after three calls because the filtered outputs disagree. New initial eligibility is gained for 4HA1, 6Q1P and 7FC4. Even the newly stable 6Q1P has native ligand RMSD around 2.9 Å: chemically valid, repeatable answers are not necessarily experimentally accurate. The report records the atom-mapping convention; these native comparisons never determine selection or eligibility.

Decision: advance chemistry-aware selection as a **candidate reference** for the separately reserved, fresh 72-case validation. It addresses a demonstrated selection failure while preserving the stock generator and all numerical tolerances, chemistry checks and release acceptance criteria. This selected diagnostic does not approve launch or establish full-pool coverage. The failed v1 report remains unchanged.

All predictions, full public inputs, logs and run receipts are preserved in the 638,545,920-byte data-only archive: [inventory](results/archive-files.json), [manifest](results/archive-manifest.json) and [verified private S3 receipt](results/archive-receipt.json). Server-side length, SHA-256 and encryption were checked. The archive has the approved 30-day retention and excludes source code, credentials and submission packages. The paired post-processing report and chart are also committed here.

Proceed only if this clarifies an actual selection failure. A useful result still needs a clear reference-selection contract, appropriate controls and fresh independent validation before release. Do not relax chirality or accuracy limits to force coverage.

The candidate adapter now supports opt-in `chemical_ranking`, disabled in the default example settings. `scripts/package_reference.py --chemical-ranking` includes the evaluator's shared chemistry implementation in the immutable archive. The delivered inputs include input-derived bond/stereochemistry constraints and atom roles; experimental pocket labels and coordinates remain absent. Selection retains the corresponding sample's confidence outputs, breaks tied scores by original index and preserves an invalid highest-ranked answer when all candidates fail. The live diagnostic's frozen source and the failed v1 reference remain unchanged.

Local verification passed 235 core tests (six Docker checks skipped locally), followed by 16 targeted package/selection/validation tests after the packaging integration. A saved-data regression compared the shared checks with the preceding implementation on 108 real predictions and 324 original, rigidly moved and collapsed variants; every error list matched. The paired summarizer independently reproduced the earlier six-case counts. These are code checks, not approval of the proposed reference selection.
