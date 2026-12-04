# Development and operation

This guide operates a dedicated test worker. It does not connect the running Nova Services API or deploy a public competition.

This page describes the original local SQLite fixture. For the persistent API/PostgreSQL workflow and its recovery contract, use the [API-backed coordinator](api-worker.md).

## Reproduce checks

```sh
uv sync --frozen --group dev
uv run pytest -q
uv run ruff check .
```

The pinned GitHub Actions template is [`deploy/github-tests.yml`](../deploy/github-tests.yml). It has not been activated: the available OAuth token lacks `workflow` scope. With suitable repository credentials, place it at `.github/workflows/tests.yml` to run the CPU and actual Docker checks on pushes and pull requests.

On a disposable Linux worker with Docker, explicitly enable the Docker tests using an inspected image ID:

```sh
docker pull python:3.12-slim
export CONTEST_DOCKER_IMAGE="$(docker image inspect python:3.12-slim --format '{{.Id}}')"
uv run pytest -q --junitxml=artifacts/tests.xml
```

`scripts/run_mock_e2e.py` exercises actual containers, promotion, fidelity rejection, speed rejection, and continuous polling. Its seven-atom outputs are deliberately synthetic. It expects `/workspace/contest-evidence` and the repository as its working directory. `scripts/run_real_calibration.py`, `scripts/run_real_e2e.py`, and `scripts/run_gpu_isolation.py` use the prepared A100 layout described in the validation report.

## Freeze the reference

The reference archive and runtime must be organizer-controlled and content-addressed. For a development state directory:

```python
from pathlib import Path
from opendde_competition.artifacts import ArtifactStore
from opendde_competition.cli import pack

archive = Path('/srv/opendde/reference.tar.gz')
sha = pack(Path('examples/default_opendde'), archive)
ArtifactStore(Path('/srv/opendde/state/artifacts')).ingest(archive, sha)
print(sha)
```

`examples/default_opendde/settings.json` keeps the stock v2 model, five samples, ten cycles, 200 diffusion steps, BF16, and MSA/templates disabled. Preparation verifies the checkpoint hash and loads the model; public ubiquitin warm-up precedes readiness. Each prediction includes the stock dumper's CIF/metric writing plus conversion to the competition's canonical coordinates and metrics.

## Controller configuration

Create an organizer-owned configuration. Replace the two digest placeholders with real immutable digests and the GPU placeholder with the selected GPU UUID. `cases.json` is a private trusted case pool; the public two-case calibration panel is only suitable for development.

```json
{
  "schema": 1,
  "state": "/srv/opendde/state",
  "inbox": "/srv/opendde/inbox",
  "reference": "REFERENCE_ARCHIVE_SHA256",
  "cases": "/srv/opendde/private/cases.json",
  "docker": {
    "image": "sha256:IMAGE_ID",
    "gpu_uuid": "GPU-UUID",
    "assets": [["/srv/opendde/assets", "/assets/opendde"]],
    "limits": {
      "cpus": 6,
      "memory_bytes": 34359738368,
      "tmp_bytes": 8589934592,
      "setup_seconds": 600,
      "prediction_seconds": 1200
    }
  },
  "batch": {"minimum": 2, "maximum": 2, "samples": 5},
  "policy": {"repeats": 3},
  "reference_spec": {
    "source_commit": "19bd569566c62e19879f1fd7cf77b55490336b69",
    "checkpoint_sha256": "7befb64c6007abc3c76bad105e9bb9ab44130eab937e82b85d4f65d4662fe492"
  }
}
```

Add `thresholds.metric_absolute` with a tolerance for every metric in the actual case pool. Missing tolerances fail closed. All structural thresholds and timing rules are configurable, but a changed contract needs new approval. `archive_limits` can override compressed/expanded/file/member/storage bounds for larger models or vendored dependencies. Keep resource allocations identical across roles and allow enough preparation watchdog time for the chosen model.

## Mock submission trigger

An adapter copies a completed archive into the inbox, then atomically publishes an event file such as `upload-123.event.json`:

```json
{
  "schema": 1,
  "event_id": "upload-123",
  "owner": "participant-id",
  "archive": "upload-123.tar.gz",
  "sha256": "ARCHIVE_SHA256"
}
```

Publish the event only after the archive is complete. The adapter, not the participant, establishes owner identity and event ID. The current inbox is organizer-owned; it is not an authenticated upload endpoint. Duplicate delivery is safe, and malformed events produce rejection receipts without blocking other uploads.

```sh
uv run opendde-contest ingest --config /srv/opendde/config.json
uv run opendde-contest once --config /srv/opendde/config.json
uv run opendde-contest serve --config /srv/opendde/config.json --poll-seconds 5
uv run opendde-contest status --config /srv/opendde/config.json
uv run opendde-contest retry --config /srv/opendde/config.json --job JOB_ID
```

`serve` continually ingests completed events and evaluates the queue. SIGTERM/SIGINT stop after the active evaluation; a forcibly interrupted evaluation is preserved as interrupted on restart. Only explicit `retry` starts another attempt. Run one controller per dedicated worker. The Linux service template in `deploy/opendde-contest.service` is an example for this test layout; it is not installed or enabled by the project.

## Calibration approval

The normal state is provisional. `contract` prints the full contract digest. After reviewing an independent validation report, an organizer may create a private approval file:

```json
{
  "schema": 1,
  "approved": true,
  "contract_digest": "REVIEWED_CONTRACT_DIGEST",
  "validation_report_sha256": "REVIEWED_REPORT_SHA256",
  "reviewer": "organizer-identity"
}
```

Point `approval` in the controller configuration at that file. It is an organizer configuration gate, not a cryptographic signature or an online approval workflow. Do not create this approval from the initial two-case report: its held-out comparisons failed. Mock tests generate an explicitly synthetic approval only to verify the promotion state machine.

## Recovery and evidence

The database is the authoritative result/champion record. `evaluations/JOB_ID/` contains the private challenge, contract, each run's timings/output/provenance, a prepared decision, and the committed result. `latest.json` is a convenience view. Back up the SQLite database consistently with its WAL and the referenced immutable archives; copying only the main database file while writes are active is insufficient.

If the worker is quarantined, stop and investigate or replace it. Do not delete the marker just to keep the queue moving. A replacement worker must use the same approved image/assets/resource policy; a different GPU/runtime requires a new contract and validation. Detailed evidence is private and needs a disk quota/retention policy before sustained public use.

## Future Nova Services adapter

The future integration boundary is `event_id + authenticated owner + frozen archive digest + completed archive`. A webhook receiver or a read-only polling adapter can translate service events into this durable inbox. It must handle retries, contest namespacing, archive availability, and authenticated downloads before publishing an event. The existing epoch API is not assumed to offer those semantics. This phase uses fixtures and a local daemon only; connecting or modifying the live service is a separate authorized step.
