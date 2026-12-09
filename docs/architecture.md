# Architecture

The shared submission API authenticates an explicit OpenDDE upload, debits shared credits once, freezes its archive in a separate bucket and saves a durable delivery event. The competition API owns the PostgreSQL queue. A scoped reviewer approves the exact package before the persistent GPU worker can claim it and snapshot the incumbent generation and scoring contract. Review and execution share one queue lifecycle; approval cannot requeue completed work. The original inbox/SQLite controller remains a development fixture.

Before revelation, the API freezes the pool, packages, submission cutoff and future-block rule. The observed head fixes the future draw height before its hash is available. Public RPC finality verification derives complexes and seeds reproducibly, without discretionary redraws. The [dataset guide](dataset-registration.md) and API's public-block protocol define the recorded proof; no signer or transaction is required.

```mermaid
flowchart LR
    U[Upload event] --> A[Verify and freeze archive]
    A --> Q[Durable queue]
    Q --> R[Exact-package review]
    R --> H[Future-block candidate draw]
    H --> D[Bounded default calibration]
    D --> W[Qualified workload]
    W --> I[Incumbent]
    W --> C[Challenger]
    D --> F[Independent fidelity checks]
    I --> F
    C --> F
    F --> T[Matched timing decision]
    T --> P[Atomic incumbent promotion]
    T --> E[Private evidence]
```

## Submission protocol

A tar or compressed tar archive contains `submission.json` and its code/data. The manifest is exact JSON:

```json
{"schema":1,"entrypoint":["/opt/python/current/bin/python","/submission/main.py"]}
```

Entrypoints are argument vectors, never interpolated shell commands. A participant may use a different executable, vendored dependencies, model, weights, precision, or algorithm within the configured resource envelope. The organizer supplies a pinned runtime image; entrants cannot inject Docker flags, mounts, networking, or daemon access. The entrypoint may prepare dependencies in bounded scratch space before readiness. Network installs and participant Docker builds are not part of the current execution contract.

Each execution's entrypoint loads its model, optionally performs input-independent warm-up, then writes exactly one readiness line to stdout:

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

The single-answer contract runs each competitor once on the identical qualified cases, input order and seed metadata. Their execution order comes from the draw. The challenger must pass fidelity and beat the incumbent by the frozen speed margin. The first three default batch times provide a timing-health check; they do not measure competitor variance. Numerical settings require independent validation and belong to the versioned contract, not an implicit controller default. Historical repeated-call contracts retain their original rules.

Operational watchdogs bound preparation and prediction separately. They stop hung or runaway work; they are not an optimization allowance. All runs use fresh containers and scratch caches. Loading, public warm-up, and its compilation may be excluded; compilation specific to hidden input shapes remains timed.

## Fidelity

Every output is validated against the trusted case definition. The launch contract requests one answer per complex. Protein heavy atoms are compared after protein alignment; ligand heavy atoms are compared after pocket alignment. Legal chemical symmetries reorder coordinates and atom/chain/token confidence tensors together. One default reference and symmetry must satisfy the required default comparisons. Version 2 may instead accept structural endpoints against the pinned experiment, using one native symmetry for those endpoints. Each chosen basis, error, limit and reference identity is recorded. Experimental artifacts remain outside submission inputs.

The gate checks protein structure, ligand placement, required model-output errors, and chemical validity. Chemistry constraints and legal symmetry mappings belong to trusted case construction, not participant assertions. The stock adapter generates five internal proposals and returns the highest-ranked chemically valid answer, including all 19 required model endpoints; when none is valid, it returns the stock top answer and preserves the failure. Competitors may use different models or compute fewer proposals. Protocol version 2 encodes arrays compactly with declared dtype, shape and byte bounds.

Three default calls first establish per-case eligibility and bounded tolerances. If needed, unresolved cases receive two more calls. The fixed rule selects qualified cases and reserves using default-only results before either competitor runs; it does not tune on competitor failures. Insufficient coverage records a terminal reference-coverage outcome. Failed incumbent fidelity cannot promote a challenger. The [single-answer policy](single-evaluation.md) defines this mechanism and its evidence requirements. Passing satisfies the frozen structural, chemical and required-output rule. Default agreement remains a proxy, not proof of biological accuracy or binding affinity.

## Durable state

PostgreSQL is authoritative for participants, immutable submissions, attempts, execution starts, measurements, cleanup, decisions and incumbent history. Checksummed packages, predictions and logs live in one S3-compatible object store. Validators use scoped API keys; only the API accesses the database and object store directly. Submission machines receive neither service credentials nor reference outputs.

The coordinator saves an execution identity before provisioning, renews its claim and persists each run before assessment. An expired lease never releases an execution that lacks verified cleanup. A private durable spool recovers uploads and lost replies. Explicit retries preserve the original revealed challenge and history; a changed incumbent or contract makes a retry stale.

The coordinator saves its prepared decision before delivery. The API rechecks required endpoints, the timing rule and incumbent generation, then records the outcome and any promotion atomically. Replaying an identical request returns the original receipt. The versioned contract binds reference, runtime, dataset, output schema, thresholds, batch, sampling and timing. Competitive promotion additionally requires an approved contract with validation evidence. Calibration produces evidence, never automatic approval.
