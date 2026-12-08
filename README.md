# OpenDDE Competition

A submission-triggered inference-speed competition with fidelity to organizer-controlled default OpenDDE.

The evaluator runs: immutable package ingestion, a durable queue, fresh hidden batches, external timing, restricted Docker execution, reference fidelity, incumbent promotion, recovery, and a continuously polling API worker. It has been exercised on a rented A100 with actual stock OpenDDE predictions and deliberately adversarial test submissions.

**Competitive promotion remains disabled by default.** The initial protein-ligand repeatability campaign found that stock OpenDDE can disagree substantially with itself. Its proposed fidelity limits failed held-out repeat comparisons. This repository does not contain an approved production calibration or a live submission-service connection.

Participants may change any implementation detail, weights, precision, sampling, or model, provided complete outputs satisfy the independently evaluated fidelity contract. Each challenger competes against the current incumbent on a fresh hidden batch. Fidelity is always measured against default OpenDDE, never against the incumbent.

The [submission protocol](docs/submission-protocol.md) defines the entrypoint, readiness handshake, externally timed interval and complete prediction outputs. Version 2 supports bounded compact arrays for full confidence matrices.

Start with the [current upload-to-decision evidence](benchmarks/e2e-20261207/README.md) and [reference-variance study](benchmarks/variance-20261207/README.md), then the [architecture](docs/architecture.md), [security boundaries](docs/security.md), and [operating guide](docs/operations.md). The [requirements](docs/requirements.md) and [acceptance evidence](docs/acceptance.md) preserve scope and remaining work.

The [API-backed coordinator](docs/api-worker.md) connects to the separate PostgreSQL/object-store service and persists each run before assessment. The original local SQLite controller remains a development fixture.

The expanded work prepared a [4,091-case complex pool](benchmarks/pool-20261204/README.md) and completed [held-out and independent validation](benchmarks/validation-20261204/README.md). The primary study contains 6,200 structures across 68 targets. Deterministic same-seed runs were exact on the tested A100, but changing that setting alters the reference and did not establish biological noninferiority. Stock remains the judge. A separate [API/model acceptance run](benchmarks/protocol-acceptance-20261204/README.md) persisted all nine real executions and correctly withheld promotion under the unapproved fidelity rule.

Use a dedicated persistent Docker-capable GPU host with fresh containers for each execution. The [optional disposable-worker guide](docs/disposable-workers.md) records the earlier EC2 alternative; it is not a prerequisite for this workflow. Current upload-to-decision evidence is in [the staging report](benchmarks/e2e-20261207/README.md).

```sh
uv sync --frozen --group dev --group research --extra aws
uv run --no-sync pytest -q
uv run --no-sync ruff check src tests scripts examples
```

Docker tests require an explicitly enabled isolated Linux worker. The ordinary test command skips them if `CONTEST_DOCKER_IMAGE` is unset. Real inference uses the pinned adapter in `examples/default_opendde`; `examples/mock_submission` is synthetic and only tests orchestration.

The [submission API feature branch](https://github.com/metanova-labs/submission-api/tree/codex/opendde-submissions) adds explicit competition routing and shared credits. Only isolated staging copies are connected; the live Nova Services API and existing Blueprint competitions remain untouched. Rewards are out of scope. GPU containers share a host kernel and driver; see the documented production isolation boundary before accepting hostile public submissions.
