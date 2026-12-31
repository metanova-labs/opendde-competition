## NOVA OpenDDE — Inference Optimization Competition

Fast, fidelity-verified protein–ligand structure prediction on the frozen OpenDDE v2 checkpoint (`opendde_v2.pt`).

Competitors optimize inference speed (custom GPU kernels, compilers, runtime quantization, memory layouts, scheduling, or sampling) using the frozen stock weights. Every eligible submission is benchmarked in an isolated GPU container against the reigning champion on freshly drawn protein–ligand complexes from [`Metanova/OpenDDE-Eval-Pool`](https://huggingface.co/datasets/Metanova/OpenDDE-Eval-Pool). To become the new incumbent, a submission must pass the fidelity gate and beat the current incumbent by at least **5%** across two independent confirmation rounds.

### How It Works

1. **Public component pool + future-block draws:** Each round draws **40 complexes** (`20` exact-protein unseen structural analogues + `20` random non-native pairings across `40` strictly disjoint 30%-identity protein clusters) deterministically from a future finalized Bittensor Finney block hash. OpenProteinSet MSAs are delivered frozen inside the challenge input.
2. **Daily batched Round 1:** All eligible submissions for the day share one 40-complex draw, 3 stock reference calls, and 1 incumbent call, then each challenger runs once in an isolated `--network none` GPU container.
3. **Head-to-head Round 2 confirmation:** The fastest qualifying challenger from Round 1 automatically runs a second confirmation round on a fresh, independent 40-complex future-block draw directly against the incumbent. Passing Round 2 promotes the new champion (if #1 fails Round 2, #2 gets a shot, and so on).

See [Competition Rules](docs/rules.md), [Evaluation Spec](docs/evaluation.md), and [Submission Protocol](docs/submission-protocol.md) for exact details.

---

## For Competitors

- **Rules:** Read [docs/rules.md](docs/rules.md) — frozen `opendde_v2.pt` weights (runtime precision/quantization & kernels allowed; no bundled/modified weights or precomputed pool caches).
- **Sandbox runtime:** Submissions run inside **`urdof7/opendde-sandbox:latest`** (read-only root, no network, private `/tmp`, non-root UID `10001`). Preinstalled: Python `3.13.18`, stock `opendde` & `opendde_kernel`, PyTorch `2.12.1+cu130` (cuDNN `9.20.0`), Triton `3.7.1`, `nvcc 13.0.88` / CUDA 13.0 headers (`CUDA_HOME=/opt/cuda`), `g++ 13.3.0`, `cmake 3.28.3`, `ninja`, `einops 0.8.2`, `rdkit 2025.09.6`, `biotite`, `numpy 2.5.4`, `scipy 1.18.1`. See [`sandbox/Dockerfile`](sandbox/Dockerfile) and [`sandbox/requirements.txt`](sandbox/requirements.txt); if your optimization needs an additional standard library in the sandbox, open an issue or contact the NOVA team.
- **Official validator specs:**
  - **GPU:** `1× NVIDIA A100-SXM4-80GB` (`80 GiB` HBM2e, compute cap `8.0` / Ampere `SM80`, `400 W` TDP, `1410 MHz` SM / `1593 MHz` mem, Driver `595.112.07`, Host CUDA `13.2`)
  - **Container limits:** `8` vCPUs (`AMD EPYC 7742`), `64 GiB` RAM (no swap), `16 GiB` `/tmp` (JIT/Inductor/Triton caches), `64 MiB` `/dev/shm`, `600 s` setup/warm-up timeout, `3600 s` prediction timeout, `256` PIDs. Full table in [docs/evaluation.md](docs/evaluation.md#evaluation-hardware--sandbox-specs).
- **Protocol & starter code:** Package `submission.json` + your code as a `.tar.gz` archive (max 128 MiB) following [docs/submission-protocol.md](docs/submission-protocol.md). See `examples/default_opendde/` for the stock baseline adapter.
- **Submitting:** Upload a signed `.tar.gz` archive to `POST https://submission-api.metanova-labs.ai/submit` (interactive API docs: **[submission-api.metanova-labs.ai/docs](https://submission-api.metanova-labs.ai/docs)**; full signing & upload guide in [docs/submission-protocol.md#uploading-a-submission](docs/submission-protocol.md#uploading-a-submission)). Submissions cost **10 credits** (`alpha:68`) per `(hotkey, round)` slot; re-uploading with the same hotkey before the current round starts overwrites your slot for free. Check the live round number, slot allotment, balance, and top-up instructions via `GET https://submission-api.metanova-labs.ai/quote?competition=opendde&hotkey=<HOTKEY>`.
- **Public submission reveal (10-day timelock):** Approved evaluated submissions stay private for **10 days** after upload, then become publicly readable via `GET https://opendde-api.metanova-labs.ai/v1/public/submissions` and downloadable via `GET https://opendde-api.metanova-labs.ai/v1/public/submissions/<SUBMISSION_ID>/archive`.
- **Logs:** Validator and miner run logs are streamed to **[grafana.metanova-labs.ai](https://grafana.metanova-labs.ai)** (**OpenDDE Logs** dashboard), filterable by your `submission_name`, `entry_id` (`<hotkey>@r<round>`), and `stage`. Note that container logs are public — do not print secrets or private code to stderr/stdout.

---

## For Validators

Requires a Linux GPU host with Docker, the NVIDIA Container Toolkit, and an authorized competition API key.

1. Clone the repo and configure `.env`:
   ```bash
   git clone https://github.com/metanova-labs/opendde-competition.git
   cd opendde-competition
   cp .env.example .env
   ```
2. Run the validator (auto-downloads the pinned OpenDDE image/weights on first boot and auto-updates via the bundled Watchtower sidecar):
   ```bash
   docker compose down && docker compose pull && docker compose up -d && docker compose logs -f
   ```

*(Optional log streaming to Grafana/Loki: set `LOKI_URL` + `LOKI_BASIC_AUTH_PASSWORD` in `.env` and add `-f compose/promtail.yml` to your `docker compose` commands.)*
