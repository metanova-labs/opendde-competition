# Acceptance evidence and launch criteria

The development scaffold has executed evidence for queueing, restricted Docker execution, timing, scoring mechanics, recovery, real model inference, and GPU cleanup. The [validation report](validation.md) distinguishes real inference from synthetic orchestration tests and records the failed calibration. The checklist below retains the full launch criteria; an item being listed is not a claim that a production deployment is approved.

| Area | Executed evidence | Remaining launch work |
|---|---|---|
| Immutable ingestion and queue | Archive attack/size/quota tests, duplicate events, persisted jobs, authenticated API ingestion, PostgreSQL history, worker locks and generation checks | Sustained-load/retention testing; future live submission adapter remains excluded |
| Promotion state machine | Faster valid synthetic promotion, fidelity failure, tie/slower/noisy outcomes, reference instability, incumbent failure, stale generation, commit failure | Approved scientific fidelity/timing policy |
| Actual container isolation | Linux Docker identity/capabilities/network/mount/resource tests; watchdog and descendant cleanup | Production coordinator separation and provider isolation review |
| GPU isolation | Real CUDA backlog, detached child and OOM failures; zero remaining device memory/processes; before/after controls | Larger timing campaign; real disposable-worker implementation and tests |
| Model fidelity | Real two-case protein-ligand repeatability and full nine-execution evaluator; symmetry/chemistry/metric unit tests | Broader private panel, independent targets, graded degradation controls, accepted false-rejection behavior |
| Continuous trigger | Actual CLI daemon consumed a newly published mock upload | Nova Services integration, deliberately untouched in this phase |
| Persistent API | 52 passing real PostgreSQL/S3 checks; complete verified-TLS and six-container fixture lifecycle; raw runs saved before assessments; lost-response and coordinator-crash recovery | Production disposable-worker adapter, independent object-store backup/restore and retention |
| Operations | CLI, evidence persistence, interrupted-job recovery, database backup/restore drill, example Linux service, pinned CI template | CI activation requires workflow scope; independent object backups, monitoring and feedback policy; deployment remains excluded |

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
