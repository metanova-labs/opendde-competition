# Operating the competition

Use the persistent API/PostgreSQL workflow. The original SQLite command is a development fixture. Keep the trusted services separate from the dedicated GPU execution host; submissions receive fresh restricted containers on that host.

## Service layout

1. The [submission API branch](https://github.com/metanova-labs/submission-api/tree/codex/opendde-submissions) accepts `competition: "opendde"` at the shared upload endpoint, charges shared credits once, and stores the immutable archive in its separate private bucket.
2. Its small `delivery.py` process polls committed uploads and registers each event with the competition API. Failed delivery retries the same event. No webhook, Redis service or additional message broker is required.
3. The [competition API](https://github.com/metanova-labs/opendde-competition-api/tree/codex/end-to-end) owns PostgreSQL, one S3-compatible object store, the durable queue and incumbent history.
4. A scoped reviewer approves the exact frozen package or holds it for human review. One continuously running `opendde-worker serve` process claims only ready work, selects the auditable challenge, executes default/incumbent/challenger, and saves each run before assessing the decision.

The [shared-upload instructions](https://github.com/metanova-labs/submission-api/blob/codex/opendde-submissions/COMPETITIONS.md) cover routing, signatures, prices, retries and the delivery service. The [worker guide](api-worker.md) gives its configuration and exact commands. Use the API repository's migration, scoped-key, runtime-role and container instructions for the trusted service.

## Reference and contract

Pin the image by inspected immutable ID and the default archive by content hash. `examples/default_opendde/settings.json` specifies stock v2, five internal samples, ten cycles, 200 steps, BF16, frozen MSA inputs and no templates. The validated reference package additionally enables `chemical_ranking` and returns the highest-ranked chemically valid answer with the stock writer's repaired coordinates and all 19 configured confidence endpoints. It falls back to the unchanged stock top answer when none is valid; it does not repair failures to pass eligibility. Use the exact validated archive and contract, not the unconfigured example template. Preparation verifies the checkpoint hash and loads the model. Prediction warm-up is optional; the reference defaults to zero. Historical ensemble contracts retain their separately frozen archives and settings.

The tested reference runtime is publicly retrievable as `aurekaresearch/opendde@sha256:3d283d2cbbef944fe4c428a3ab43f980a5cad03b5cdffcd359c39bdbbfeaafcc`; its Linux/amd64 manifest resolves to the tested image ID `sha256:29ea221fa69de67528ba6822ba6e8b17f32349f53d66495364d86496a1bf41f7`. The [bootstrap script](../scripts/bootstrap_worker.sh) pins that image and upstream commit, downloads the reference assets and verifies every file against [the asset manifest](../deploy/reference-assets.json) before use. GPU/driver/profile compatibility still requires the normal isolated acceptance on a new production host.

Register the frozen pool and scoring/runtime contract with the API administrator key. Bind the model, input/output schema, complete worker profile, batch bounds, seed rule, fidelity policy and timing rule to that contract. A passing validation report must correspond to the exact policy. A provisional contract records results without competitive promotion. Activating a production contract remains part of the user's rollout review.

On a new competition with no promoted incumbent, the registered reference package is also the initial speed benchmark. Register and activate the contract through the normal administrative API; no direct database insertion or special bootstrap submission is needed. A challenger must still pass fidelity and the speed margin before the first promotion. The delayed incumbents in the timing-control rehearsals are explicitly isolated test fixtures.

Contract activation preserves the incumbent and advances the competition generation. It does not reset the champion, requeue completed submissions or make an interrupted evaluation compatible with new rules. Stop claims and finish cleanup before an upgrade; rehearse the retained incumbent against the proposed contract in isolation. An incumbent fidelity failure records an inconclusive outcome, not an automatic fallback to default or promotion. Investigate repeated failures before accepting more paid work; this release has no automatic incumbent replacement policy.

Use `public-block-v2` with Blueprint's public Finney endpoint and a fixed future finalized height. No chain signer or publication transaction is needed. Publish admission and outcome receipts at rollout so observers can replay the draw and detect selective cancellation. [Draw registration](dataset-registration.md) explains the versioned dataset and audit boundary.

## Persistent GPU worker

Create the `contest-controller` service account, install the locked environment under `/srv/opendde/repository`, and give that account its private state directory under `/srv/opendde/state`. Keep the API key in an administrator-readable mode-0600 environment file under `/etc/opendde`; the key is never mounted into submissions. Record the inspected GPU UUID, image ID and read-only asset paths in `/etc/opendde/worker.json`.

Run `opendde-worker profile`, then an isolated `once` acceptance, before enabling the supplied [systemd unit](../deploy/opendde-contest.service). Its writable paths include the private state directory and `/tmp` for the shared host execution lock. `PrivateTmp=no` keeps all controllers on that host using the same lock. With `ProtectSystem=strict`, writable exceptions must be explicit; see the [systemd documentation](https://freedesktop.org/software/systemd/man/latest/systemd.exec.html). This service account is trusted to control Docker; participant code remains inside the separate restricted container boundary.

Fresh containers exclude model loading and warm-up from the scored interval but repeat that preparation for isolation. Setup is saved separately. Prediction timing includes challenge delivery, required outputs and process exit. CPU, RAM, scratch, process, archive and output limits are identical across roles. Watchdogs stop hangs; they are not a competition time allocation.

## Recovery and history

The API is authoritative. The worker's private spool holds in-flight receipts needed after a restart. Do not delete it while an attempt is unacknowledged. A restarted worker confirms container/GPU cleanup before retrying; one automatic retry retains the original challenge and queue priority. Failed cleanup quarantines the worker and fences the queue. Investigate or rebuild the host and revoke its key if compromise is suspected; do not remove a quarantine marker merely to continue.

Save PostgreSQL and every referenced object consistently. Exercise restoration into separate databases and buckets before relying on a backup. The API preserves submitter identity, immutable package, all selected cases, setup/inference timings, fidelity reports, result disposition and incumbent changes. Its retention routes distinguish retained and discarded raw artifacts; audit records remain. See the API's recovery and retention guides for the concrete commands.

Watch queue age, delivery retries, lease expiry, cleanup failures, object quota and GPU health. The API already exposes essential operations data; a dashboard is optional. Continuous public use also needs the operator's backup schedule and resource limits. Current test deployment and billing records are in [the staging report](../benchmarks/e2e-20261207/README.md).

## Verify changes

```sh
uv sync --frozen --group dev --group research --extra aws
uv run --no-sync pytest -q
uv run --no-sync ruff check src tests scripts examples
```

Docker checks are opt-in on isolated Linux hardware via `CONTEST_DOCKER_IMAGE`; skipped hardware tests do not count as passes. The [acceptance record](acceptance.md) distinguishes fixture tests, real inference, calibration and outstanding validation. The GitHub Actions template is in `deploy/github-tests.yml`; activation requires repository credentials with workflow scope.

No live Nova Services configuration, existing competition, production credit balance or public package sharing has been changed by this work. The branch and parallel staging deployment are for review before rollout.
