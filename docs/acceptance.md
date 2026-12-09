# Acceptance evidence and launch criteria

The current status is tracked in [the launch readiness record](launch-readiness.md) and [evidence index](../benchmarks/launch-20261208/README.md). Current Linux verification passed 271 core checks and 149 API checks on the version 3 contact revision. Earlier shared-upload and Blueprint credit checks passed 11 and 60 tests respectively. The first real-model upload rehearsal completed with promotion, insufficient reference coverage and rejection of a more accurate experimental pose. Its outputs, database/object restores and API readbacks are preserved. The experimental structural alternative now matches all 2,186 saved exploratory comparisons and passed its fresh, frozen 72-complex study. Follow-up found a contact-probability mismatch and sparse-contact erasure gap; their version 3 corrections need saved-data verification and a new untouched study. Revised-policy end-to-end acceptance and final cleanup remain required. Hosted review account setup and real-payment integration are unverified.

The following table describes earlier implementation checkpoints and the work outstanding at those checkpoints. It is historical evidence, not current launch status. Its older ensemble numerical policy is superseded by [single-structure evaluation](single-evaluation.md); current status belongs in the launch readiness record above.

The implementation has executed evidence for queueing, restricted execution, external timing, scoring mechanics, recovery, real model inference and GPU cleanup. The [current three-repository campaign](../benchmarks/e2e-20261207/README.md) records upload, shared-credit and persistent-worker acceptance. The earlier [scientific study](../benchmarks/validation-20261204/README.md) and [API/model lifecycle](../benchmarks/protocol-acceptance-20261204/README.md) remain historical evidence. Scientific approval is still open. Disposable GPU machines and a signing wallet are not requirements for the current workflow.

| Area | Executed evidence | Remaining launch work |
|---|---|---|
| Immutable ingestion and queue | Shared upload branch, real signed uploads, separate bucket, shared test credits, duplicate-safe outbox and queue; archived full-flow evidence | Delivery outage and worker-interruption recovery passed; live rollout awaits review |
| Promotion state machine | Faster valid synthetic promotion; ties, slower/noisy results, reference instability, incumbent failure, stale generation and lost-response recovery; actual stock reference correctly withheld promotion | Accepted scientific fidelity/timing policy |
| Container isolation | Six real Linux Docker boundary checks passed in the complete 197-test suite; the maximal-output model batch passed under declared resource limits | Requalify deployment changes to the tested image, kernel, driver or configuration |
| Provider isolation | Actual CPU instances verified blocked egress and DNS, disabled metadata, fresh host identity, independent expiry and instance/disk deletion; EC2 adapter implemented | Historical optional adapter; disposable machines are outside the persistent-worker launch requirements |
| GPU isolation and timing | Current A100 passed all 11 CUDA cleanup probes, including backlog, detached child, OOM and a 4 GiB memory canary; post/pre control median ratio 1.0459 | Fresh-container stock timing controls and final-policy end-to-end speed controls; broad cleanup checks do not calibrate competitive timing |
| Model fidelity | Earlier 68-target primary study and independent 12-target panel; new 24-target research collection completed 8,400 structures including 480 matched-seed pairs, with all 19 endpoints and chemistry | Fresh-container calibration, untouched validation and a rule with demonstrated default acceptance and degradation sensitivity; no current policy approval |
| Dataset and draws | Versioned 4,091-case pool, immutable registration, fixed future public Finney block draws and replayable receipts | Verify final campaign receipts; admission history publication is part of rollout |
| Persistent API | Real PostgreSQL/S3/TLS fixtures and recovery; 135 scored real structures through nine executions with 8,802 persisted measurements | Current Linux service invocation passed 109 checks with three explicit skips; complete evaluator suite passed 197 with no skips, including six Docker checks; repeat actual model flow under the validated gate |
| Recovery and retention | Restore after source-object deletion; independent-host restore of all 43 real-model objects and complete history; scoped keys, key revocation and interrupted deletion recovery | Deployment-specific backup schedule, retention limits and recovery ownership |
| Operations | Monitoring routes, scoped runtime DB/object permissions, pinned API container, worker CLI and CI templates | CI activation lacks workflow credentials; deployment remains excluded |

API evidence is organized in its private repository: [executions](https://github.com/metanova-labs/opendde-competition-api/tree/main/evidence/executions-20261204), [integration](https://github.com/metanova-labs/opendde-competition-api/tree/main/evidence/integration-20261204), [publication](https://github.com/metanova-labs/opendde-competition-api/tree/main/evidence/chain-20261204), [independent full-history restore](https://github.com/metanova-labs/opendde-competition-api/tree/main/evidence/model-history-restore-20261204), [retention](https://github.com/metanova-labs/opendde-competition-api/tree/main/evidence/retention-20261204) and [monitoring](https://github.com/metanova-labs/opendde-competition-api/tree/main/evidence/operations-20261204). Test counts from overlapping suites are not additive.

## Functional scaffold

- Mock upload events create one durable job despite redelivery; queued jobs survive restart.
- Frozen package and incumbent digests cannot change during evaluation.
- Default-only calibration selects the qualified workload under fixed rules; incumbent and challenger receive the identical qualified cases, seed metadata and one required answer each.
- Ready-to-input handshake excludes preparation without exposing actual inputs early.
- Valid challenger promotion, slower challenger rejection, fidelity failure, tie, missing incumbent, incumbent failure, reference failure, timeout, and crash have explicit tested outcomes.
- Concurrent/stale promotion attempts cannot replace a newer incumbent.
- Every outcome produces a versioned, auditable evidence record.

## Security and isolation

- Test archive path traversal, symlink escape, oversized/decompression-bomb inputs, unsafe output paths, malformed structures, and nonfinite data using bounded defensive fixtures.
- Verify builds and inference cannot access host credentials, Docker control sockets, reference outputs, other submissions, hidden future inputs, or unauthorized networks.
- Verify CPU/RAM/disk/process/GPU bounds and watchdog cleanup with controlled mock workloads.
- Verify descendants and queued GPU work terminate; reset or quarantine workers if readiness cannot be established.
- Re-run a control workload after disruptive fixtures and compare with a clean worker. Document allowed noise and residual driver-level risks.

## Timing correctness

- Preparation delays do not change the scored interval; input-dependent delays and output-writing delays do.
- Fabricated entrant timestamps cannot affect the recorded score.
- Early readiness gives no access to hidden data; early exit cannot receive a valid score with missing outputs.
- Completion includes required asynchronous work and valid materialized outputs.
- Repeat paired real-GPU measurements to quantify noise, cache effects, thermal effects, order bias, and promotion stability.

## Fidelity

- Geometrically equivalent rotations/translations, valid atom symmetries and supported identical-chain swaps are handled correctly. Sample reordering remains relevant only to historical multi-sample contracts.
- Wrong binding pose, changed chemistry, missing or extra atoms/samples, corrupted confidence metrics and severe clashes are detected appropriately. Ensemble-duplication safeguards apply only to replay of historical multi-sample contracts.
- Calibrate baseline-versus-baseline behavior on protein-ligand inputs; validate thresholds on independent cases.
- Report false rejection, degradation sensitivity, per-case behavior, and uncertainty. Do not infer adequate statistical power from a few repetitions.

## Staged execution

1. Requirements, threat model, interfaces, durable state machine, mock adapters, and local tests.
2. Hardened execution and real hardware smoke tests with explicit resource/spend limits.
3. Default-model repeatability campaign and scorer calibration; adversarial mock-submission evaluation.
4. End-to-end recovery, isolation, timing, and promotion acceptance report.
5. User review before live API integration or production rollout.

Completion requires executed evidence for the applicable stage, documented limitations, and a clear distinction between mocked and real-GPU validation. No rewards implementation is required.
