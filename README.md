# OpenDDE Competition

An inference-speed competition for protein–ligand structure predictions. A submission must satisfy a versioned fidelity contract and beat the current incumbent on the same workload and GPU.

**Launch acceptance is in progress.** The first real-model rehearsal exposed a better experimental pose rejected by default agreement. The experimental structural alternative passed its 72-complex study, but follow-up exposed a contact-output mismatch and sparse-contact dilution. The versioned correction passed its saved-data implementation checks. Its shorter 24-complex confirmation accepted all ten eligible stock replays and rejected all 270 required corruption controls, but qualified only 10/24 references against a planned 50% coverage requirement. Numerical approval remains pending. The original 72-case extension remains preserved as an incomplete study. Competitive promotion requires an explicitly approved contract. See the [requirement-by-requirement status](docs/launch-readiness.md) and [measured evidence](benchmarks/launch-20261208/README.md).

Participants may change the implementation, model, weights, precision or sampling algorithm. Return one structure per requested complex and all required outputs. The competition does not require imitation of default sampling diversity or seed-specific behavior. Case-indexed answer caches are prohibited.

- Read the shared [competition rules](docs/rules.md) and [entrypoint/output protocol](docs/submission-protocol.md).
- Choose `competition: "opendde"` at the [shared upload endpoint](https://github.com/metanova-labs/submission-api/blob/codex/opendde-submissions/COMPETITIONS.md). Uploads use shared credits, immutable archives and duplicate-safe request identities.
- Approved packages enter the existing queue. A continuously running worker draws an auditable public-block challenge, calibrates default-only eligibility, runs incumbent and challenger, and saves the assessment and incumbent decision.
- Preparation precedes readiness. Input-independent warm-up is optional. All input-dependent work is timed externally through complete output and exit; setup and total cost are recorded separately.

The [functional pool](benchmarks/launch-20261208/pool/README.md) contains 10,412 prepared complexes with frozen public alignments. The [single-answer evaluator](docs/single-evaluation.md) uses bounded default calibration and chemical/structural/output checks. Default agreement is a correctness proxy, not proof of experimental accuracy or binding affinity. A public finite pool remains precomputable; rules and exact-package review are part of the boundary.

Operators use one [competition API](https://github.com/metanova-labs/opendde-competition-api), PostgreSQL, an S3-compatible object store and a dedicated persistent Docker-capable GPU worker. Each submission execution gets a fresh restricted container. Start with [operations](docs/operations.md), [architecture](docs/architecture.md), [security](docs/security.md) and the [worker configuration](docs/api-worker.md). The original SQLite controller and disposable-worker alternative remain available for their documented uses.

Install and verify the complete development environment:

```sh
uv sync --frozen --group dev --group research --extra aws
uv run --no-sync pytest -q
uv run --no-sync ruff check src tests scripts examples
```

Docker tests require an isolated Linux host and an explicitly configured `CONTEST_DOCKER_IMAGE`; otherwise they are reported as skipped. `examples/default_opendde` adapts the pinned stock model. `examples/mock_submission` tests orchestration with synthetic outputs and does not establish fidelity.

All branches and staging resources remain private. The live Nova Services API and existing Blueprint competitions are untouched. Hosted reviewer account connection is still user setup; public package sharing, rewards and multi-GPU scheduling are outside this launch scope.
