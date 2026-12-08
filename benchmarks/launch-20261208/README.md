# Revised launch evidence

The authoritative execution scope is [docs/launch-plan.md](../../docs/launch-plan.md). UTC timestamps in evidence are machine-recorded; the user-approved handoff was received on December 7 in America/New_York.

## Preserved checkpoint

[checkpoint.json](checkpoint.json) records the administrative stop at 2026-12-08 08:35 UTC. The active execution completed, its container was removed and GPU idleness was verified before the next execution was prevented from starting. The resulting lock failure is administrative, not model failure. No completed prediction was discarded and no `complete.json` was manufactured.

- 133 completed fresh-container executions; 515 complex-level calls; 2,575 target structures, five per call.
- All saved output and receipt checksums verified. Collection source and frozen protocol were unchanged.
- Obsolete queued ensemble analyses and image checks cancelled before starting. The 72-complex untouched validation partition has not run.
- Data-only partial archive: 2,612,817,920 bytes, three checksum-addressed chunks. Private encrypted S3, 30-day expiry, within the approved 48 GiB reservation. See `partial-archive-receipt.json` and `partial-archive-manifest.json`.
- [billing.json](billing.json) distinguishes reported GPU charges from AWS/storage reserves and the remaining rental ceiling. The revised $300 cap includes all prior spending.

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

Local large artifacts remain under ignored `artifacts/`; source snapshots and logs remain on the test host and selected local evidence folders. Research S3 excludes code, credentials and participant archives. Preserve the verified source snapshots and older Git commits when simplifying code.

## Revised launch work

- `review-gate/`: 119 real PostgreSQL/API checks passed, three unrelated optional checks skipped; 207 Linux/Docker core checks passed at that source checkpoint. Exact frozen-package review gates queue claims. Hosted account connection remains user setup.
- [warmup/](warmup/README.md): all 18 real executions complete; zero/one/five warm-up samples compared, raw outputs verified and charted. No mandatory warm-up is the measured launch direction, subject to final integrated timing acceptance.
- [pool/](pool/README.md): exact strict-profile replay and 13,463 relaxed metadata candidates. Full preparation and practical cache costs remain open.
- [single/](single/README.md): small single-answer evaluator, 384-call saved-data replay and meaningful corruption controls. Only 1/24 no-MSA references qualifies; numerical policy remains unapproved. The revised worker and API qualification path is now implemented and tested with protocol fixtures.
- [msa/](msa/README.md): completed 18-run matched MSA/no-MSA diagnostic, including experimental structure comparisons on three previously studied targets. These selected examples motivate broader calibration; they are not general accuracy validation.
- `calibration/plan.json`: frozen 24-case MSA-enabled calibration/replay study. Reuses nine completed predictions, schedules 159 additional single-output predictions in 42 containers, and leaves the 72-case untouched partition unused.
- [upload-review-rehearsal/](upload-review-rehearsal/README.md): completed real upload/storage/review/queue/recovery rehearsal with CPU protocol predictions. Three debit-funded submissions, explicit ready approvals and all execution cleanup receipts retained. Final real-model single-output acceptance remains required.
