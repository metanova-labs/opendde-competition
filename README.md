# OpenDDE Competition

An inference-speed competition for protein–ligand structure prediction using the frozen stock OpenDDE v2 checkpoint (`opendde_v2.pt`). Submissions pass automated compliance review on arrival and are evaluated in **daily batches** that share the 3 stock reference calls and incumbent run across all ready challengers, followed by independent Round 2 confirmation for the fastest winner.

## Docs

- [Competition rules](docs/rules.md) — frozen weights, genuine inference, timing, isolation, and review.
- [Submission protocol](docs/submission-protocol.md) — package manifest, `READY` handshake, and compact schema v2 outputs.
- [Evaluation spec](docs/single-evaluation.md) — `single-structure-v4` scoring, 40-complex disjoint draw, batch caps, daily batching, and 2-round confirmation.

## Commands

```sh
uv sync --frozen --group dev
uv run --no-sync pytest -q
uv run --no-sync ruff check src tests scripts examples
```

Package a submission or register a `schema_version=3` evaluation pool:

```sh
uv run opendde-contest pack ./my_submission ./submission.tar.gz
uv run opendde-contest register-pool --definitions pool.jsonl.gz --sha256 <SHA> \
  --provenance provenance.json --release v4-prod --receipt receipt.json \
  --api-url https://<api-host>
```

Run a daily batch on the GPU worker (freezes all ready submissions, shares Round 1 references/incumbent, runs Round 2 confirmation on the fastest qualifier, then exits):

```sh
uv run opendde-worker profile --config worker.json
uv run opendde-worker run-batch --config worker.json
```

`examples/default_opendde` is the stock reference adapter (`scripts/package_reference.py` builds its archive). `examples/mock_submission` is a synthetic fixture for orchestration tests.
