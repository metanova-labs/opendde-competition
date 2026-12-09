# Requirements and decisions

These are the current requirements, reconciled with the [active launch plan](launch-plan.md). Earlier ensemble and mandatory-repeat requirements remain in Git history and legacy-contract documentation; they do not govern the single-answer launch.

## Scope and authorization

- Work in this private repository and retain the current conversation as the project context.
- Build the competition scaffold, not an optimized OpenDDE submission.
- Keep the running Nova Services submission API untouched. Implement shared-competition uploads on a separate submission API branch and test the complete flow against isolated real services.
- Do not deploy into existing Blueprint competitions or alter their state.
- GPU rental through Lium is authorized for inference, sandbox, evaluator, and mock-submission testing, including a persistent Docker-capable development worker. The cumulative authorized testing cap is $300, including prior campaigns. Set an automatic expiry, track costs, and reconcile cleanup.
- Rewards and payouts are excluded.
- No claim that cheating is impossible: define a threat model, enforce boundaries, and document residual risks.

## Evaluation lifecycle

1. Receive a submission event through an adapter; freeze package digest and enqueue durably. Support duplicate delivery safely.
2. Serialize evaluations initially. Snapshot the incumbent version for an evaluation and use atomic promotion to prevent stale results overwriting newer incumbents.
3. Build and prepare isolated environments with resource limits. Treat builds, dependencies, model files, and outputs as untrusted.
4. Select a fresh hidden protein-ligand batch after freezing the challenger. Randomize batch size within configured bounds and stratify workload complexity. Run bounded default calibration on the candidate draw, then give incumbent and challenger the same qualified cases, order, seed metadata and one required answer per complex.
5. Run a pinned default OpenDDE reference under organizer control. Record release, checkpoint digest, packages, backend, settings, hardware, and input provenance. Keep reference outputs inaccessible to entrants.
6. Entrants load models, optionally perform bounded input-independent warm-up, then signal readiness while remaining alive. Actual test inputs must not be available before the measurement boundary.
7. The trusted worker starts an external monotonic timer at hidden-input delivery. Include input-dependent work, complete output writing, and successful process exit. Do not trust entrant timestamps. Record external setup time; retain loading and warm-up breakdowns as diagnostics in organizer timing studies.
8. Independently validate outputs and evaluate structural and output-metric fidelity under the frozen rule; version 2 may also accept structural accuracy against a pinned experimental reference, and version 3 permits experimentally supported interface probabilities with the same structural requirement. Validate required sample count, identity, atom mapping, finite values, and completeness.
9. Promote a fidelity-qualified challenger only if it beats an eligible incumbent's measured prediction time under the configured speed rule. Reference failure invalidates the evaluation. Incumbent failure, ties, first-incumbent bootstrap, and retry policy must be specified and tested before live use; avoid accidental promotion on infrastructure failure.
10. Persist evidence and clean all processes, queues, GPU work, mounts, and temporary credentials before another evaluation uses the worker.

## Timing and isolation

There is no fixed optimization/search time allowance: entrants naturally exit after prediction. A separate operational watchdog bounds hung or runaway jobs. GPU access is exclusive during measurements; resource allocation and cache/reset policy must be identical and documented. No prior or future job may access or mutate another job's data or leave compute that affects its timing. Validate this behavior experimentally; container exit alone is insufficient evidence.

The primary metric is externally observed prediction latency, not an implementation-specific forward-pass timer. Optional profiling is diagnostic. Use repeated real-GPU studies to justify timing and its promotion margin. Each competitor executes once per challenge; the first three default calls provide a timing-health check, not an estimate of competitor variance.

## Fidelity calibration

Benchmark repeated default inference on actual protein-ligand cases, including fixed and varied seeds, before setting tolerances. The existing protein-only benchmark contains 400 primary structures from 80 successful jobs; it cannot calibrate ligand fidelity.

Judge one answer per complex using valid ligand atom symmetries and supported chain permutations. Preserve ligand placement when aligning the receptor or pocket. Check protein structure, ligand pose, chemical validity and every required model output. Use one consistent mapping for each reference; experimental structural alternatives need their own recorded native mapping. Do not require a competitor to reproduce default sampling diversity or internal steps. Entrant confidence alone is not evidence of correctness.

Separate calibration and held-out validation. Measure default-versus-default false rejection and sensitivity to deliberately degraded or malformed outputs. A small global RMSD or a nearest-reference match alone is insufficient. Keep thresholds versioned and configurable; fail closed or label results noncompetitive until calibration is approved. Default agreement is a correctness proxy, not proof of biological accuracy. Experimental alternatives are bounded engineering criteria; they do not alter default-only eligibility or justify omitting failed validation answers.

## Shared submission integration

Reuse Blueprint upload/archive handling, restricted entry-point execution, output collection, result persistence, and cleanup where verified. The shared upload endpoint must require explicit OpenDDE competition selection, preserve Blueprint behavior, debit the same credit balance exactly once, and save immutable archives in a separate private bucket. A small durable outbox delivers committed uploads to the competition API; the always-running GPU worker polls that API. No webhook or additional queue product is required. Isolated staging may use generated accounts and test credits, with reconciliation at campaign close.

Submission-triggered evaluation means queue promptly and run when resources are free, not unlimited parallel execution. Persist job state, retries, failure classification, and evidence across restarts. Limit feedback and rotate hidden challenges to mitigate adaptive leakage and memorization; random selection alone cannot prove inputs were unseen in training.
