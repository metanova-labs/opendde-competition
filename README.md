# OpenDDE Competition

Private Meta Nova Labs workspace for a submission-triggered inference-speed competition with fidelity to organizer-controlled default OpenDDE.

The scaffold runs: immutable package ingestion, a durable queue, fresh hidden batches, external timing, restricted Docker execution, reference fidelity, incumbent promotion, recovery, and a continuously polling mock adapter. It has been exercised on a rented A100 with actual stock OpenDDE predictions and deliberately adversarial test submissions.

**Competitive promotion remains disabled by default.** The initial protein-ligand repeatability campaign found that stock OpenDDE can disagree substantially with itself. Its proposed fidelity limits failed held-out repeat comparisons. This repository does not contain an approved production calibration or a live submission-service connection.

Participants may change any implementation detail, weights, precision, sampling, or model, provided complete outputs satisfy the independently evaluated fidelity contract. Each challenger competes against the current incumbent on a fresh hidden batch. Fidelity is always measured against default OpenDDE, never against the incumbent.

Start with the [measured validation report](docs/validation.md), then the [architecture](docs/architecture.md), [security boundaries](docs/security.md), and [operating guide](docs/operations.md). The [requirements](docs/requirements.md) and [acceptance evidence](docs/acceptance.md) preserve scope and remaining work.

The [API-backed coordinator](docs/api-worker.md) connects to the separate PostgreSQL/object-store service and persists each run before assessment. The original local SQLite controller remains a development fixture.

```sh
uv sync --frozen --group dev
uv run pytest -q
uv run ruff check .
```

Docker tests require an explicitly enabled disposable Linux worker. The ordinary test command skips them if `CONTEST_DOCKER_IMAGE` is unset. Real inference uses the pinned adapter in `examples/default_opendde`; `examples/mock_submission` is synthetic and only tests orchestration.

The Nova Services API and existing Blueprint competitions were not accessed or modified. Rewards are out of scope. GPU containers share a host kernel and driver; see the documented production isolation boundary before accepting hostile public submissions.
