# OpenDDE Competition

An inference-speed competition for protein–ligand structure prediction using the frozen stock OpenDDE v2 checkpoint (`opendde_v2.pt`). Submissions are private to the organizer (5 credits per submission) and run in **daily batches** that share the 3 stock reference calls and incumbent run across all eligible challengers. To become the new incumbent, a submission must pass `single-structure-v4` fidelity and beat the current incumbent by at least **5%** across two independent confirmation rounds.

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

Package a submission or register the public Hugging Face component pool (`Metanova/OpenDDE-Eval-Pool`):

```sh
uv run opendde-contest pack ./my_submission ./submission.tar.gz
uv run opendde-contest register-hf-pool --repo Metanova/OpenDDE-Eval-Pool --revision v1.0.0 \
  --receipt receipt.json --api-url https://<api-host>
```

Run a daily batch on the GPU worker (freezes all ready submissions, shares Round 1 references/incumbent, runs Round 2 confirmation on the fastest qualifier, then exits):

```sh
uv run opendde-worker profile --config worker.json
uv run opendde-worker run-batch --config worker.json
```

`examples/default_opendde` is the stock reference adapter (`scripts/package_reference.py` builds its archive). `examples/mock_submission` is a synthetic fixture for orchestration tests.
