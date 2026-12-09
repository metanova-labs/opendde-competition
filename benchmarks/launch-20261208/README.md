# Revised launch evidence

The authoritative execution scope is [docs/launch-plan.md](../../docs/launch-plan.md); the [launch acceptance record](../../docs/launch-readiness.md) maps requirements to evidence and remaining work. UTC timestamps in evidence are machine-recorded; the user-approved handoff was received on December 7 in America/New_York.

## Preserved checkpoint

[checkpoint.json](checkpoint.json) records the administrative stop at 2026-12-08 08:35 UTC. The active execution completed, its container was removed and GPU idleness was verified before the next execution was prevented from starting. The resulting lock failure is administrative, not model failure. No completed prediction was discarded and no `complete.json` was manufactured.

- 133 completed fresh-container executions; 515 complex-level calls; 2,575 target structures, five per call.
- All saved output and receipt checksums verified. Collection source and frozen protocol were unchanged.
- Obsolete queued ensemble analyses and image checks cancelled before starting. The 72-complex untouched validation partition has not run.
- Data-only partial archive: 2,612,817,920 bytes, three checksum-addressed chunks. Private encrypted S3, 30-day expiry, within the approved 48 GiB reservation. See `partial-archive-receipt.json` and `partial-archive-manifest.json`.
- [billing.json](billing.json) distinguishes reported GPU charges from AWS/storage reserves and the remaining rental ceiling. The revised $300 cap includes all prior spending.

The later [billing checkpoint](billing-progress.json) retains that distinction while validation runs. A [read-only AWS cleanup recheck](aws-cleanup-recheck.json) confirmed no remaining nonterminated instances, tagged disks/snapshots, recorded worker images/snapshots or billable capacity reservations in the two retired test campaigns. The earlier $35 AWS allocation remains a reserve, not a claimed settled charge.

A [verified private local archive](closed-staging-preservation.json) preserves 834 saved files from 36 closed staging evidence folders, including their existing test-database backups, logs and organizer test packages. Every member was checked against its original SHA-256 without extraction. This archive is separate from research S3; the active final rehearsal and any unsaved live test-database state remain outside this checkpoint and must be preserved before host cleanup.

## Existing evidence retained

| Evidence | Location | Interpretation |
| --- | --- | --- |
| Original stock GPU campaign | Workspace `baseline/results/`; repository `benchmarks/organizer-20261204/` | Protein-only baseline and subsequent 68-complex study; not approval of launch fidelity |
| Prepared public pool | `benchmarks/pool-20261204/`; `benchmarks/study-20261204/profile.json` | 4,091 prepared cases and PLINDER filtering provenance; finite public pool remains precomputable |
| 24-complex research | `benchmarks/variance-20261207/` | 8,400 target structures before this checkpoint; raw stock/paired sessions archived separately |
| Partial fresh-container research | `/workspace/fresh-calibration`; this checkpoint and S3 receipt | 133 completed executions, retained as partial research |
| Ensemble controls and plots | `benchmarks/variance-20261207/partial-reuse/`, paired reports | Superseded launch approach; preserved for interpretation/replay |
| Old runtime forecast | `benchmarks/variance-20261207/runtime-forecast/` | Estimate for the superseded ensemble allocation, not measured launch duration |
| Upload, recovery, isolation, backup tests | `benchmarks/e2e-20261207/` | Executed component/staging evidence; final revised-policy acceptance still required |

Local large artifacts remain under ignored `artifacts/`; source snapshots and logs remain on the test host and selected local evidence folders. Research S3 excludes code, credentials and participant archives. Preserve the verified source snapshots and older Git commits when simplifying code. A [local storage receipt](local-evidence-storage.json) verifies all 3,753 indexed historical checkpoint files after converting 3,106 duplicate copies to independent APFS copy-on-write clones. No path or prediction byte was removed; logical sharing did not yield material observed free-space recovery. The final private backup will avoid a second local copy of the separately verified public pool.

## Revised launch work

- `review-gate/`: 119 real PostgreSQL/API checks passed, three unrelated optional checks skipped; 207 Linux/Docker core checks passed at that source checkpoint. Exact frozen-package review gates queue claims. Hosted account connection remains user setup.
- [warmup/](warmup/README.md): all 18 real executions complete; zero/one/five warm-up samples compared, raw outputs verified and charted. No mandatory warm-up is the measured launch direction, subject to final integrated timing acceptance.
- [pool/](pool/README.md): completed input-only preparation of 10,412 complexes with frozen public alignments, from 13,463 relaxed metadata candidates. The 72-case cache-cost extrapolation is recorded; a larger public pool is not a computational defense against precomputation.
- [single/](single/README.md): small single-answer evaluator, 384-call saved-data replay and meaningful corruption controls. Only 1/24 no-MSA references qualifies; numerical policy remains unapproved. The revised worker and API qualification path is now implemented and tested with protocol fixtures.
- [msa/](msa/README.md): completed 18-run matched MSA/no-MSA diagnostic, including experimental structure comparisons on three previously studied targets. These selected examples motivate broader calibration; they are not general accuracy validation.
- [calibration/](calibration/README.md): completed 24-case, 168-prediction MSA-enabled study, including nine reused predictions. The fixed 2 Å ligand candidate passed 27/28 stock replays among 14 eligible cases. This is calibration evidence, not approval.
- [warmup-msa/](warmup-msa/README.md): 18 matched real executions with MSA-enabled inputs; zero required warm-up minimized total time in all six paired blocks. Optional warm-up reduced the scored prediction interval while increasing total cost.
- [warmup-ranked/](warmup-ranked/README.md): completed 18-run zero/one/five confirmation for the exact N5-to-one reference. Median total times were 95.57/100.42/101.15 seconds, with prediction CVs below 1.8%. No mandatory warm-up remains the measured decision; all outputs and cleanup evidence are preserved.
- [sample-count/](sample-count/README.md): six previously observed cases, three seeds, 108 structures. Retain stock five internal samples and return its highest-ranked answer; neither stability nor additional sampling guarantees accuracy.
- [ranked-adapter/](ranked-adapter/README.md): the earlier stock-ranked reference package returned one stock-ranked answer and all required outputs for two real complexes, with verified cleanup and data-only backup.
- [runtime-tests/](runtime-tests/README.md): 234 core/Linux checks, 142 API checks, 11 shared-upload checks and 60 Blueprint credit checks passed. Two optional API paths remain explicitly skipped; numerical acceptance remains separate.
- `validation-inputs/input-coverage.json`: the earlier 72-case ColabFold panel has prepared inputs but no predictions. The [release validation](validation/README.md) completed 84 executions on 72 previously untouched distinct-cluster cases. It failed coverage (35/72 overall; 6/24 large), while eligible stock replay, corruption and timing criteria passed. The failed report, plots and diagnosis are preserved. The earlier panel remains unrun and is not relabeled.
- [upload-review-rehearsal/](upload-review-rehearsal/README.md): completed real upload/storage/review/queue/recovery rehearsal with CPU protocol predictions. Three debit-funded submissions, explicit ready approvals and all execution cleanup receipts retained. Final real-model single-output acceptance remains required.
- [chemical-ranking/](chemical-ranking/README.md): completed 22-case, 330-structure diagnostic on previously observed cases. Filtering existing stock candidates raised valid answers from 26/66 to 41/66 and initial eligibility from 5/22 to 8/22; experimental agreement improved in ten changed calls and worsened in five. Raw data are backed up. The optional adapter passed an actual two-complex GPU check and 245 Linux/Docker plus 142 API checks; [fresh validation](validation-next/README.md) completed all 84 executions on 72 reserved distinct-cluster cases, with unchanged numerical tolerances and acceptance criteria. It passed those criteria: 42/72 eligible and 82/84 stock replays accepted. Whole-batch limitations remain documented; the [real upload-to-result rehearsal](launch-e2e/README.md) completed with promotion, insufficient reference coverage and an incumbent fidelity failure. The last was a better experimental pose, exposing a material scientific blocker. The separate known-case slower control and database/object restore drills passed.

- [Final preservation](launch-e2e/preservation/verification.json): all four final/recovered test campaigns have verified database dumps and objects. Full-pool and focused restored API readbacks passed; private archives are verified locally, and generated-result archives separately verified in the approved research bucket. Final resource cleanup remains.

- [Experimental-accuracy alternative](native-acceptance/README.md): saved-data exploration rescues the more accurate 5SOQ pose and still rejects all 1,771 required corruption controls. Version 2 production-code replay agrees on all 2,186 comparisons; 253 core checks, 144 API checks and a supplemental contract-rejection test passed. This is implementation verification, not independent numerical acceptance.

- [Experimental-reference validation](validation-experimental/README.md): a third 72-case panel excludes all 284 observed cases and their protein/ligand clusters. The evaluator, native source and unchanged numerical criteria were committed before inference. All 10,412 input reference mappings passed; the updated non-root/read-only API image passed health and authentication checks. All 84 executions completed: 40/72 references qualify, 77/80 stock replays pass, and 920/920 required corruption controls are rejected. The frozen numerical criteria pass. Failure inspection nevertheless exposes an accurate 4Q5M pose rejected only for contact-probability disagreement with an inaccurate default pose; that product mismatch remains under investigation. Raw outputs and receipts are backed up.

- [Contact acceptance and sparse-contact correction](contact-acceptance/README.md): existing predictions demonstrate that 4Q5M improves both experimental pose and contact probabilities, and that whole-complex averaging can hide interface erasure. Version 3 addresses both; 271 core checks and 149 API checks passed. Final saved-data verification matches all 4,104 decisions, blocks all 912 interface controls and retains the full coverage and stock-failure accounting. Fresh validation and revised-policy E2E remain required.

- [Interface-acceptance validation freeze](validation-interface/README.md): 72 new distinct-cluster cases exclude all 356 previously observed inputs; the symmetry-corrected version 3 source and expanded corruption criteria are frozen before prediction. Both input-only superseded freezes are retained. Collection started December 9 at 08:29 UTC after the final saved-data verification completed.
