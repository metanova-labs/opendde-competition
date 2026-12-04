# Architecture

The initial controller serializes evaluations on one dedicated worker. An inbox adapter accepts completed upload events, verifies and freezes each archive, and puts a job in SQLite. A running evaluation snapshots the incumbent generation. All roles receive the same freshly selected challenge, including seeds, sample count, input order, and output schema.

```mermaid
flowchart LR
    U[Upload event] --> A[Verify and freeze archive]
    A --> Q[Durable queue]
    Q --> H[Fresh hidden batch]
    H --> D[Pinned default]
    H --> I[Incumbent]
    H --> C[Challenger]
    D --> F[Independent fidelity checks]
    I --> F
    C --> F
    F --> T[Paired timing decision]
    T --> P[Atomic incumbent promotion]
    T --> E[Private evidence]
```

## Submission protocol

A tar or compressed tar archive contains `submission.json` and its code/data. The manifest is exact JSON:

```json
{"schema":1,"entrypoint":["/opt/python/current/bin/python","/submission/main.py"]}
```

Entrypoints are argument vectors, never interpolated shell commands. A participant may use a different executable, vendored dependencies, model, weights, precision, or algorithm within the configured resource envelope. The organizer supplies a pinned runtime image; entrants cannot inject Docker flags, mounts, networking, or daemon access. The entrypoint may prepare dependencies in bounded scratch space before readiness. Network installs and participant Docker builds are not part of the current execution contract.

The long-lived entrypoint loads its model and performs public warm-up, then writes exactly one readiness line to stdout:

```json
{"type":"ready","schema":1}
```

The controller starts a monotonic timer immediately before writing one newline-terminated challenge to stdin. That challenge includes a fresh nonce, jobs, model inputs, required atom order, metric shapes, seeds, and sample count. It contains no judge outputs. The entrypoint emits one result envelope and exits successfully:

```json
{"type":"result","output":{"schema":1,"nonce":"received-nonce","predictions":{"job-id":[{"atoms":["A:1:CA"],"coordinates":[[0,0,0]],"metrics":{"confidence":0.8}}]}}}
```

This abbreviated example illustrates the shape only. A real result must contain every contracted atom, metric, job, and sample. Diagnostics go to stderr, which has a separate byte limit. Multiple JSON objects, trailing non-JSON text, duplicate keys, malformed numeric arrays, or extra/missing fields fail validation.

## Timing

The primary measurement is externally observed prediction latency: hidden-input delivery, all input-dependent preprocessing, computation, output serialization and transport, and successful process exit. Preparation is recorded separately. Model-owned timers cannot alter the score. GPU completion is required to materialize valid coordinates; destroying the container removes remaining descendants and queued work before reuse.

The default policy makes three runs for each of default, incumbent, and challenger. Incumbent/challenger order alternates from a randomized starting order, and reference placement also alternates. Promotion requires all fidelity checks, timing coefficient of variation at most 0.1, all three challenger times below their paired incumbent times, and median improvement greater than both 5% and 10 ms. These are development defaults, not statistically calibrated contest rules.

Operational watchdogs bound preparation and prediction separately. They stop hung or runaway work; they are not an optimization allowance. All runs use fresh containers and scratch caches. Loading, public warm-up, and its compilation may be excluded; compilation specific to hidden input shapes remains timed.

## Fidelity

Every output is validated against the trusted case definition. Comparisons align the receptor using a proper rotation and preserve ligand position relative to it. Explicit organizer-vetted chemical and identical-chain permutations are considered; per-atom and per-chain confidence tensors are permuted consistently. A one-to-one assignment matches complete prediction ensembles without reusing a reference sample.

The gate checks protein, complex, ligand, interface distances, contact agreement, ligand ensemble diversity, required model metrics, and available bond/chirality/clash constraints. Chemistry constraints and legal symmetry mappings belong to the trusted case construction, not participant assertions. The stock adapter captures the summary confidence metrics and atom-level pLDDT used by the configured panel; other output tensors must be explicitly added to a new contract.

Reference repetitions must first pass against the first default ensemble. Reference instability invalidates the entire evaluation. Incumbent ineligibility also freezes promotion. Passing fidelity means agreement with the specified default model; it does not establish biological accuracy or binding affinity.

## Durable state

SQLite uses WAL and full synchronous commits. Event redelivery is idempotent; one owner submitting the same archive again does not create another job. Different owners remain distinct. Evaluation claiming and promotion use transactions, a worker lock, and incumbent-generation checks. A daemon-wide Docker lock additionally prevents another controller from cleaning a live container.

Before a decision commits, it is written as `decision.prepared.json`. The database atomically records the result and any incumbent change; only then is `result.json` published. Recovery reconstructs result files from committed database state and marks unfinished work interrupted. Explicit retry creates a new attempt without rewriting history. A changed incumbent generation requires reevaluation.

The contract digest covers the reference package, runtime specification, case pool, thresholds, batch bounds, sample count, and timing policy. Promotion additionally requires a local organizer approval record matching that digest. Calibration generates proposals and evidence, never approval.
