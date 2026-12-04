# API-backed coordinator

The coordinator uses the separate [competition API](https://github.com/metanova-labs/opendde-competition-api) for its queue, immutable run records, measurements and incumbent history. PostgreSQL and object-store credentials stay with that service. A scoped evaluation key belongs to the trusted coordinator and is never passed to a submission container.

The local SQLite controller remains a development fixture. Use `ApiEvaluator` for the persistent service workflow. `opendde-worker` supports the Docker development adapter and an EC2 adapter that destroys a separate machine after each execution. Follow the [disposable-worker guide](disposable-workers.md) to configure its image, network, independent expiry and provider credentials. The CLI refuses Docker outside explicit development mode.

## Configure a development worker

Use a dedicated disposable Linux machine and an organizer-owned JSON configuration:

```json
{
  "api_url": "https://competition-api.example",
  "api_key_env": "OPENDDE_API_KEY",
  "state": "/srv/opendde/worker",
  "resource_id": "isolated-development-worker",
  "publication_command": ["/srv/opendde/bin/publish-commitment"],
  "docker": {
    "image": "sha256:INSPECTED_IMAGE_ID",
    "gpu_uuid": "GPU-DEVICE_UUID",
    "assets": [["/srv/opendde/assets", "/assets/opendde"]],
    "limits": {
      "cpus": 6,
      "memory_bytes": 34359738368,
      "tmp_bytes": 8589934592,
      "setup_seconds": 600,
      "prediction_seconds": 1200
    }
  }
}
```

Replace placeholders with the actual immutable runtime and GPU. Supply the API key through the coordinator's secret mechanism. HTTPS certificate verification is mandatory; `ca_file` can name a private CA bundle. An explicit `loopback_http: true` permits only loopback HTTP for isolated tests. Environment proxies and redirects are disabled. The API contract must match the complete profile printed by:

```sh
opendde-worker profile --config /srv/opendde/worker.json --development
opendde-worker once --config /srv/opendde/worker.json --development
opendde-worker serve --config /srv/opendde/worker.json --development
```

The trusted publication executable receives the prepared commitment as JSON on stdin. It must publish the exact commitment bytes in the fixed publication window and return `{"anchor":{"height":123,"hash":"0x..."},"extrinsic":0}`. The API independently verifies inclusion and finality with its configured RPC providers. The API repository supplies an [optional durable publisher](https://github.com/metanova-labs/opendde-competition-api/blob/main/docs/publication.md), tested against a private development chain. The signer stays outside execution machines. No public-chain signer or live submission-service connection has been configured.

## Execution and recovery

The coordinator saves its claim identity and lease token before sending a claim. It renews a short lease independently of inference. A monotonic local deadline cancels execution if heartbeats stop; lease expiry alone never clears the API's resource fence.

Each execution is registered before package code starts. Readiness precedes input revelation. External timing includes input delivery, computation, required output materialization and process exit. Setup is recorded separately. The runner verifies cleanup before the next role can start. Its persisted execution identity supports reconciliation after coordinator loss.

Outputs, logs, setup time, inference time and runtime provenance are uploaded after each run. Fidelity assessments are appended afterwards. Cleanup and failed-entrypoint diagnostics are preserved independently of a successful prediction. The API checks endpoint completeness and paired timing rules again before applying an incumbent change in one transaction.

Each matched sample also records receptor-aligned pocket RMSD, pocket-aligned ligand RMSD where the pocket defines a nondegenerate alignment, and RMSE/mean absolute error for every model endpoint after the same chemical, chain and token permutation used by the maximum-error check. These additional measurements are diagnostics: their limit and pass/fail fields are null. The existing versioned gate still uses its declared maximum-error thresholds. An underdetermined pocket alignment is explicitly null in the assessment report and has no invented numeric value in the database.

On restart, the coordinator reconciles outstanding executions, uploads surviving forensic evidence and interrupts the attempt. It does not repeat an already revealed challenge automatically. A lost final response is replayed from the saved decision. An explicit API retry retains the original draw. Failed cleanup keeps the queue fenced until verified recovery; never remove a quarantine marker merely to resume the queue.

The private local spool holds in-flight delivery receipts, not the competition's authoritative history. Keep it on durable private storage for coordinator restart recovery. A terminal API acknowledgement is saved before the current-attempt marker is removed. Before claiming another job, the worker removes those acknowledged local copies and its package cache; every next attempt downloads immutable packages again. Unacknowledged attempts are preserved and block a new claim. Each coordinator needs its own state directory. Cache exhaustion is an infrastructure interruption, never an invalid-package decision.

After host loss, an administrator must reconcile provider resources before releasing the API fence. Retention and object-store backup policies also need to cover uploaded evidence.

## Current acceptance boundary

The completed [A100 model lifecycle](../benchmarks/protocol-acceptance-20261204/README.md) saved nine actual OpenDDE executions, 135 scored structures, all 19 model endpoints and cleanup receipts through verified HTTPS, PostgreSQL and object storage. Its reference failed the unapproved fidelity rule and no champion was promoted. Its containers do not establish a disposable-machine security boundary. The [L4 disposable-model acceptance](../benchmarks/ec2-model-acceptance-20261204/README.md) remains a separate pending test. The current `fixed-thresholds-v1` adapter is a development contract: no scientifically approved production thresholds exist yet.
