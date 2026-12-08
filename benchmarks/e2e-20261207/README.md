# Upload-to-decision acceptance

Work in progress on isolated A100 staging; no live Nova Services changes. Scientific policy approval is still pending.

## Completed fixture campaign

`fixture-50f874fdfe58` exercised the three repositories over verified HTTPS, real PostgreSQL, MinIO, a real public Finney future-block draw and fresh Docker executions. A generated hotkey signed actual upload requests. Its ownership lookup was a test fixture; no real wallet credits were used.

Three immutable submissions and three duplicate retries produced exactly three debits and three queue entries. The results were `promoted`, `not_faster`, and `challenger_fidelity_failed`. The 27 executions used deterministic fixture predictions. These are orchestration and decision tests, not OpenDDE fidelity or speed measurements.

Both campaign databases were dumped and restored into separate databases. Every table's row count and content checksum matched. All 43 referenced objects were downloaded, restored to a separate bucket and verified by checksum. A compressed backup is retained privately outside the expiring GPU host. Test-account reconciliation and resource removal will be recorded at campaign close.

Evidence: [outcomes](fixture-result.json), [full history](fixture-history.json), [upload receipts](fixture-upload-receipts.json), [frozen contract](fixture-contract.json), [backup/restore](fixture-backup-restore.json).

## Actual inference

`model-13b417234bc6` completed nine actual stock-model executions on three previously tested complexes: 135 scored structures, plus 45 warm-up structures. All nine cleanups were confirmed. The API saved 8,802 measurements. Setup ranged from 44.72 to 49.45 seconds and external three-complex prediction time from 85.90 to 89.19 seconds. These are nine batch times on one A100, not per-structure times or a hardware comparison.

Its old fixed-threshold contract was explicitly unapproved. Stock failed against stock and the recorded outcome was `reference_unstable_or_invalid`; no promotion occurred. Both databases and all 44 referenced objects then passed a separate restore/checksum check. [Outcome](model-result.json), [history](model-history.json), [contract](model-contract.json), [backup/restore](model-backup-restore.json).

The frozen 24-target reference-variance collection completed 1,200 calls and 6,000 structures; [matched-seed and fresh-container calibration](../variance-20261207/README.md) remain in progress. Final acceptance must repeat the flow with the validated policy; successful execution under the old gate is not scientific readiness.

## Interrupted worker and delivery outage

`fixture-3413e5080ab8` used the candidate repeated-call gate with deterministic fixture outputs. Accepted uploads stayed queued during a forced delivery connection failure. After restarting delivery, the worker was killed during an active execution and restarted from its saved state. It confirmed cleanup, created one automatic retry, and reused the original challenge exactly. Three uploads plus three duplicate requests still produced only three debits. The history contains one interrupted evaluation and three completed decisions: promoted, fidelity failed, and not faster. All 55 executions have cleanup receipts.

Both databases and all 74 referenced objects passed restore checks. [Recovery events](recovery-recovery-events.json), [history](recovery-history.json), [outcomes](recovery-result.json), [backup/restore](recovery-backup-restore.json). These are fixture controls, not scientific gate validation.

## Actual timing and endpoint plots

![Nine fresh sandbox executions](figures/actual-timing.png)

Each bar is a three-complex batch on the same A100. Setup includes loading and warm-up; the prediction interval starts with input delivery and ends after the complete output and process exit. The model, inputs and hardware were the same for all roles.

![Matched structural variation](figures/actual-structural-repeatability.png)

![All model output differences](figures/actual-model-endpoints.png)

The eight non-reference calls are compared to the first stock ensemble. Each plotted value summarizes five matched samples with allowed symmetry and receptor alignment. The interface RMSE here uses the union of reference/candidate contacts within 8 angstroms; the candidate ensemble gate separately uses full pocket-ligand distances. Heatmap colors are normalized within each endpoint row; the printed values retain the row's native units. Full matched medians are in [the CSV](actual-matched-errors.csv). These descriptive plots do not establish equivalence or experimental accuracy.

## Current regression checks

The latest complete Linux evaluator run passed **197 tests with no skips**, including six real Docker boundary checks and the research comparison tests. The competition API passed **109 tests with three explicit opt-in skips**, using PostgreSQL, verified-TLS MinIO, scoped storage permissions, evaluator integration and backup/restore. The submission image passed **11 competition/upload tests and 60 legacy credit checks**. Counts describe separate invocations and are not additive.

[Exact source identities, logs and earlier test-bundle failures](service-regression-v16/README.md) are retained. These checks do not approve the scientific policy. The [executed hardware acceptance](hardware-v15/README.md) passed the maximal-output model batch and all 11 CUDA cleanup probes. Competitive timing calibration remains separate. The [budget reserve](budget.json) includes prior testing and the full unreconciled prior cloud envelope.

The [reported GPU charges](billing-latest.json) are separate from reserved ceilings. A [read-only recheck](prior-aws-cleanup-recheck.json) confirmed no remaining EC2 instances, volumes, images or tagged snapshots for the two earlier AWS campaigns; their known snapshots and capacity reservation are absent too. This does not retrospectively attribute the shared account's bill, so the $35 prior-AWS reserve remains unchanged.

## Recovery rerun with current reference assessment

`fixture-2d2ac6243e6f` repeated delivery-outage and worker-interruption recovery with the revised reference-scale assessment. Three uploads and three duplicate retries caused three debits, followed by promoted, fidelity-failed and not-faster outcomes. Two databases and 74 objects passed restore/checksum verification. The preceding harness attempt failed before uploads because a local endpoint-name variable shadowed submission names; its traceback is preserved. The corrected attempt used a new campaign.

The associated Linux service invocation passed 100 tests with three explicit skips; all six Docker boundary tests passed. [Evidence and exact source snapshot](recovery-v4/) are separate from older runs. This fixture run does not validate scientific thresholds or real GPU isolation.

The next source snapshot passed **106 service tests with three explicit skips**, plus all **six Docker boundary tests**, after adding versioned paired policies, retained-spread settings and the maximum meaningful distance margin. [Version 5 logs and file hashes](service-checks-v5/) identify that invocation. These are regression results, not additional independent inference trials.

Static inspection of the entire frozen 4,091-case pool estimates at most 165,491,800 output bytes for five largest cases under compact float32 encoding, below the configured 192 MiB bound. The largest five input payloads total less than 293 KiB, below 8 MiB. [The envelope](pool-wire-envelope.json) lists assumptions and cases. This is a wire-size preflight, not a real inference or memory result; the five largest cases do not overlap the reserved validation panel.

## Bounded-memory worker and common-seed scheduling

`fixture-9cd21a6dec88` repeated the upload, delivery outage, worker interruption, cleanup and retry flow after the worker began retaining checksummed output files instead of every decoded prediction in memory. Calibration runs precede adjacent default/incumbent/challenger triples with matching seeds; same-seed diagnostics follow them. The worker loads one complex at a time for ensemble assessment. The campaign retained three immutable uploads, three duplicate requests, exactly three debits and all three intended decision outcomes. Both databases and all 74 referenced objects passed independent restore checks. [Evidence](recovery-v11/result.json), [recovery events](recovery-v11/recovery-events.json), [restore receipt](recovery-v11/backup-restore.json).

The same source snapshot passed 109 Linux service tests with three explicit skips and all six Docker boundary tests. The current local evaluator suite passed 190 tests with six Docker-only skips. These overlapping suites are not additive. Exact Linux source fingerprints and logs are in [the version 11 evidence directory](recovery-v11/source.json). This remains fixture acceptance; the scientific policy and real GPU isolation tests are separate.

Both API repository images were also built and started against restored staging databases with non-root users and read-only filesystems. Health checks passed, the competition API required authentication, and the shared upload API returned the OpenDDE quote. The submission image passed 11 competition/upload-limit tests and all 60 legacy credit checks. Its resolved dependency versions are recorded because that existing repository uses version ranges; the competition API uses its hashed lock. [Image identities, probes and source](service-images-v12/results.json), [submission regression log](service-images-v12/submission-pytest.log), [legacy checks](service-images-v12/submission-legacy-credit.log). These were loopback deployment checks; the earlier full-flow campaigns exercised verified HTTPS.
