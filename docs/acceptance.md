# Acceptance evidence and launch criteria

The implementation has executed evidence for queueing, restricted execution, external timing, scoring mechanics, recovery, real model inference and GPU cleanup. The original [validation report](validation.md) remains a historical record; the completed [scientific study](../benchmarks/validation-20261204/README.md) and [actual API/model lifecycle](../benchmarks/protocol-acceptance-20261204/README.md) supersede its small-panel counts. A scientifically accepted fidelity rule and actual disposable-GPU acceptance remain open. This checklist is not production approval.

| Area | Executed evidence | Remaining launch work |
|---|---|---|
| Immutable ingestion and queue | Archive attack/size/quota tests, duplicate events, authenticated ingestion, durable PostgreSQL history, worker/resource fences and generation checks | Production load sizing; live adapter deliberately excluded |
| Promotion state machine | Faster valid synthetic promotion; ties, slower/noisy results, reference instability, incumbent failure, stale generation and lost-response recovery; actual stock reference correctly withheld promotion | Accepted scientific fidelity/timing policy |
| Container isolation | Linux identity, capabilities, network, mounts and resource checks; watchdog, descendants and malformed-output tests | Complete disposable-GPU acceptance |
| Provider isolation | Actual CPU instances verified blocked egress and DNS, disabled metadata, fresh host identity, independent expiry and instance/disk deletion; EC2 adapter implemented | L4 attempt quarantined and later cleanup reconciled; full GPU acceptance and provider physical-isolation review remain open |
| GPU isolation and timing | Actual CUDA backlog, detached child and OOM failures with cleanup and before/after controls; six completed timing trials, no unchanged-code speed qualifications | Disposable-GPU failure campaign not run; transport/topology noise and margins remain provisional |
| Model fidelity | 6,200 primary structures across 68 targets; independent 12-target panel; all 19 endpoints; native structures, chemistry and 4,176 controlled perturbation comparisons | A rule with demonstrated default acceptance and degradation sensitivity; stock variation still prevents approving the current rule |
| Dataset and draws | Versioned 4,091-case pool, immutable case registration, future-block derivation and independent audit command; signed publication/restart replay on a private chain | Operationally independent production RPC providers and an explicit signer/network configuration; no public transaction in this phase |
| Persistent API | Real PostgreSQL/S3/TLS fixtures and recovery; 135 scored real structures through nine executions with 8,802 persisted measurements | Disposable-L4 attempt quarantined after cleanup confirmation failed; full lifecycle acceptance incomplete |
| Recovery and retention | Restore after source-object deletion; independent-host restore of all 43 real-model objects and complete history; scoped keys, key revocation and interrupted deletion recovery | Deployment-specific backup schedule, retention limits and recovery ownership |
| Operations | Monitoring routes, scoped runtime DB/object permissions, pinned API container, worker CLI and CI templates | CI activation lacks workflow credentials; deployment remains excluded |

API evidence is organized in its private repository: [executions](https://github.com/metanova-labs/opendde-competition-api/tree/main/evidence/executions-20261204), [integration](https://github.com/metanova-labs/opendde-competition-api/tree/main/evidence/integration-20261204), [publication](https://github.com/metanova-labs/opendde-competition-api/tree/main/evidence/chain-20261204), [independent full-history restore](https://github.com/metanova-labs/opendde-competition-api/tree/main/evidence/model-history-restore-20261204), [retention](https://github.com/metanova-labs/opendde-competition-api/tree/main/evidence/retention-20261204) and [monitoring](https://github.com/metanova-labs/opendde-competition-api/tree/main/evidence/operations-20261204). Test counts from overlapping suites are not additive.

## Functional scaffold

- Mock upload events create one durable job despite redelivery; queued jobs survive restart.
- Frozen package and incumbent digests cannot change during evaluation.
- Default, incumbent, and challenger receive the same hidden batch and required sample counts.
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

- Geometrically equivalent rotations/translations, sample reorderings, valid atom symmetries, and identical-chain swaps are handled correctly.
- Wrong binding pose, changed chemistry, missing atoms/samples, duplicated ensemble members, corrupted confidence metrics, and severe clashes are detected appropriately.
- Calibrate baseline-versus-baseline behavior on protein-ligand inputs; validate thresholds on independent cases.
- Report false rejection, degradation sensitivity, per-case behavior, and uncertainty. Do not infer adequate statistical power from a few repetitions.

## Staged execution

1. Requirements, threat model, interfaces, durable state machine, mock adapters, and local tests.
2. Hardened execution and real hardware smoke tests with explicit resource/spend limits.
3. Default-model repeatability campaign and scorer calibration; adversarial mock-submission evaluation.
4. End-to-end recovery, isolation, timing, and promotion acceptance report.
5. User review before live API integration or production rollout.

Completion requires executed evidence for the applicable stage, documented limitations, and a clear distinction between mocked and real-GPU validation. No rewards implementation is required.
