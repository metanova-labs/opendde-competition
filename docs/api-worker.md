# API-backed coordinator

The coordinator uses the separate [competition API](https://github.com/metanova-labs/opendde-competition-api) for its queue, immutable run records, measurements and incumbent history. PostgreSQL and object-store credentials stay with that service. A scoped evaluation key belongs to the trusted coordinator and is never passed to a submission container.

The local SQLite controller remains a development fixture. Use `ApiEvaluator` for the persistent service workflow. `opendde-worker` runs on a dedicated persistent Docker-capable GPU host. Each execution gets a fresh restricted container; package processes, scratch state and GPU contexts must be cleaned before another run. An optional EC2 adapter remains available, but a disposable machine per run is not required.

## Configure a persistent worker

Use a dedicated Linux GPU machine and an organizer-owned JSON configuration:

```json
{
  "api_url": "https://competition-api.example",
  "api_key_env": "OPENDDE_API_KEY",
  "state": "/srv/opendde/state/worker",
  "resource_id": "isolated-development-worker",
  "docker": {
    "image": "sha256:INSPECTED_IMAGE_ID",
    "gpu_uuid": "GPU-DEVICE_UUID",
    "assets": [["/srv/opendde/assets", "/assets/opendde"]],
    "limits": {
      "cpus": 6,
      "memory_bytes": 34359738368,
      "tmp_bytes": 8589934592,
      "input_bytes": 268435456,
      "stdout_bytes": 268435456,
      "setup_seconds": 600,
      "prediction_seconds": 1800
    }
  }
}
```

Replace placeholders with the actual immutable runtime and GPU. Supply the API key through the coordinator's secret mechanism. HTTPS certificate verification is mandatory; `ca_file` can name a private CA bundle. An explicit `loopback_http: true` permits only loopback HTTP for isolated tests. Environment proxies and redirects are disabled. The API contract must match the complete profile printed by:

```sh
opendde-worker profile --config /etc/opendde/worker.json
opendde-worker once --config /etc/opendde/worker.json
opendde-worker serve --config /etc/opendde/worker.json
```

The profile includes the observed GPU model, UUID, driver, memory, compute mode, power limit and application clocks. Changing these requires runtime requalification; a driver update cannot silently reuse a scientific acceptance bound only to an unchanged device UUID.

Use the API's [`public-block-v2` selection contract](https://github.com/metanova-labs/opendde-competition-api/blob/codex/end-to-end/docs/public-block-draw.md). The worker prepares the fixed future block receipt, waits for finality, and replays the resulting selection. No publication executable or signer is needed. Legacy anchored contracts still accept an explicit `publication_command`.

## Execution and recovery

The coordinator saves its claim identity and lease token before sending a claim. It renews a short lease independently of inference. A monotonic local deadline cancels execution if heartbeats stop; lease expiry alone never clears the API's resource fence.

Each execution is registered before package code starts. Readiness precedes input revelation. External timing includes input delivery, computation, required output materialization and process exit. Setup is recorded separately. The runner verifies cleanup before the next role can start. Its persisted execution identity supports reconciliation after coordinator loss.

Outputs, logs, setup time, inference time and runtime provenance are uploaded after each run. Fidelity assessments are appended afterwards. Cleanup and failed-entrypoint diagnostics are preserved independently of a successful prediction. The API checks endpoint completeness and the declared timing rule again before applying an incumbent change in one transaction.

The launch candidate uses [single-structure evaluation](single-evaluation.md): bounded default-only calibration, a saved qualified workload, then one answer per complex from each competitor. Assessments retain chemistry errors, aligned protein and ligand RMSD, all required model-output errors, calibrated limits and the selected reference/symmetry. Default calibration and competitor acceptance are separate records. Historical fixed-threshold and ensemble contracts retain their original diagnostics and are replayable; their older numerical rules do not govern a single-structure contract.

On restart, the coordinator reconciles outstanding executions, uploads surviving forensic evidence and interrupts the attempt. It requests at most one automatic retry after all cleanup is confirmed and the contract/incumbent still match. That retry retains the original draw and queue priority. Further retries require an operator action. A lost final response is replayed from the saved decision. Failed cleanup keeps the queue fenced until verified recovery; never remove a quarantine marker merely to resume the queue.

The private local spool holds in-flight delivery receipts, not the competition's authoritative history. Keep it on durable private storage for coordinator restart recovery. A terminal API acknowledgement is saved before the current-attempt marker is removed. Before claiming another job, the worker removes those acknowledged local copies and its package cache; every next attempt downloads immutable packages again. Unacknowledged attempts are preserved and block a new claim. Each coordinator needs its own state directory. Cache exhaustion is an infrastructure interruption, never an invalid-package decision.

After host loss, an administrator must reconcile provider resources before releasing the API fence. Retention and object-store backup policies also need to cover uploaded evidence.

## Current acceptance boundary

The [current evidence index](../benchmarks/launch-20261208/README.md) distinguishes executed integration checks, actual predictions, numerical calibration and outstanding acceptance. The single-structure policy still requires passing independent validation and a complete real upload-to-result rehearsal. Earlier fixed-threshold and ensemble campaigns remain historical evidence, including stock-versus-stock failures. Fresh containers on a persistent host share the host kernel and GPU driver; they do not establish a disposable-machine security boundary. The optional [L4 disposable-model acceptance](../benchmarks/ec2-model-acceptance-20261204/README.md) is historical work, not a prerequisite for the persistent-GPU deployment.

The [systemd service](../deploy/opendde-contest.service) runs the polling worker with state under `/srv/opendde/state`. Put the configuration at `/etc/opendde/worker.json` and the scoped API key in `/etc/opendde/worker.env`, readable only by the service administrator. Current three-repository upload, recovery and real-inference evidence is in [the staging report](../benchmarks/e2e-20261207/README.md).
