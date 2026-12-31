# Evaluation (`opendde-eval-v1`)

## Draw

Each round draws **40 complexes** (`20` exact-protein unseen structural analogues + `20` random non-native pairings) across **40 strictly disjoint 30%-identity protein clusters** (uniform cluster-level sampling balanced across Small / Medium / Large) using `public-block-v2` / `sha256-hf-v1` from [`Metanova/OpenDDE-Eval-Pool`](https://huggingface.co/datasets/Metanova/OpenDDE-Eval-Pool). OpenProteinSet MSAs and OpenDDE CPU featurization run on the fly only for the 40 drawn complexes. No experimental coordinates are used.

## Daily batched Round 1 & head-to-head Round 2

Evaluations run in **daily batches** so all submissions in a day share the 3 stock reference runs and incumbent run:

1. **Cutoff & shared draw:** All eligible queued submissions for the day are frozen into one batch, with their sorted artifact digest committed inside the future-block draw commitment. If no submissions are queued, no GPU work runs.
2. **Shared stock calibration & incumbent (once per batch):** The validator runs **3 independent varied-seed stock OpenDDE v2 calls** (`ref_0`, `ref_1`, `ref_2`, frozen MSAs, `chemical_ranking=True`) and **1 incumbent call** on the 40 drawn complexes.
3. **Challenger screening (1 container per submission):** Every challenger in the batch runs once on the identical 40 complexes and is graded against the shared 3 stock references and shared incumbent timing.
4. **Round 2 confirmation (winner only):** After all Round 1 challengers finish, the **fastest** qualifying challenger automatically runs Round 2 on a **fresh, independent 40-complex future-block draw** (`3` fresh stock refs + `1` incumbent + `1` finalist, randomized head-to-head order). Passing Round 2 atomically promotes the challenger and closes the batch. If #1 fails Round 2, the #2 fastest qualifier gets a Round 2 confirmation attempt, and so on until one promotes or none remain.

## Per-complex grading

1. Derive the **ordered protein core** (`atom_plddt >= 0.70`) and **dynamic 6.0 Å pocket** from each stock reference.
2. Unimodal structural switches: enforce `protein_core_rmsd <= 3.0 Å` when all 3 stock references agree within `3.0 Å`, and `ligand_pocket_rmsd <= 2.5 Å` when all 3 agree within `2.0 Å`. Diffuse complexes remain in the batch and are graded on chemistry, fold, and all 6 confidence/pair outputs.
3. Match each candidate pairwise against the valid stock references across declared chemical symmetries (never averaged).

| Endpoint | Per-complex cap | Batch median cap |
| --- | ---: | ---: |
| `protein_core_rmsd` (unimodal) | 3.0 Å | 0.85 Å |
| `ligand_pocket_rmsd` (unimodal) | 2.5 Å | 1.00 Å |
| `atom_plddt` | 0.10 | 0.025 |
| `ptm` | 0.05 | 0.010 |
| `iptm` | 0.10 | 0.020 |
| `token_pair_pae` | 3.0 Å | 0.80 Å |
| `token_pair_pde` | 2.0 Å | 0.35 Å |
| `contact_probs` | 0.08 | 0.025 |

Physical chemistry checks (ligand bonds, chirality, peptide backbone `1.0–1.9 Å`, min separation `>= 0.6 Å`) apply to every complex.

## Batch gate & speed margin

A round passes fidelity only if:
- Chemistry validity `>= 93.75%`
- Per-complex pass rate `>= 90.0%` (`>= 36/40`)
- All 8 batch median caps pass

A round passes speed only if the 3 reference timings are within `maximum_cv` (`0.10`) and the challenger beats the incumbent by at least **5%** (`relative_margin = 0.05`, `absolute_margin = 1.0 s`): `incumbent - challenger > max(1.0, 0.05 * incumbent)`.

## Evaluation hardware & sandbox specs

All competitors, incumbents, and stock references run on the same dedicated production validator hardware inside **`urdof7/opendde-sandbox:latest`**:

| Component | Production validator spec |
| --- | --- |
| **GPU** | `1× NVIDIA A100-SXM4-80GB` (`81,920 MiB` HBM2e, compute capability `8.0` / Ampere `SM80`, `400 W` TDP, max clocks `1410 MHz` SM / `1593 MHz` mem) |
| **Driver / OS** | NVIDIA Driver `595.112.07`, Host CUDA `13.2`, Ubuntu `24.04.5 LTS` |
| **Host CPU / RAM** | `AMD EPYC 7742` (`16` vCPUs, `118 GiB` RAM) |
| **Sandbox allocation** | `8` vCPUs, `64 GiB` RAM (`memory-swap = 64 GiB`), `16 GiB` writable `/tmp` (`exec` enabled for JIT caches), `64 MiB` `/dev/shm`, `256` PIDs, `1024` open files |
| **Timeouts** | `600 s` setup / warm-up (before `READY`), `3600 s` prediction (per 40-complex round) |
| **Isolation** | `--network=none`, `--read-only` root, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--user=10001:10001` |
| **Python & ML stack** | Python `3.13.18` (`/opt/python/current/bin/python`), PyTorch `2.12.1+cu130`, cuDNN `9.20.0`, Triton `3.7.1`, `opendde`, `opendde_kernel` |
| **JIT / CUDA toolchain** | CUDA Toolkit `13.0` (`nvcc 13.0.88`, `CUDA_HOME=/opt/cuda`), `g++ 13.3.0`, `cmake 3.28.3`, `ninja` |
| **Scientific libs** | `numpy 2.5.4`, `scipy 1.18.1`, `rdkit 2025.09.6`, `einops 0.8.2`, `biotite` |

## Submissions

Submissions cost **10 credits** per `(hotkey, round)` slot. Approved evaluated submissions remain private for a **10-day timelock** from receipt (authorized validators fetch and execute them in isolated sandboxes), after which their archives become publicly downloadable via `GET https://opendde-api.metanova-labs.ai/v1/public/submissions` and `GET https://opendde-api.metanova-labs.ai/v1/public/submissions/{id}/archive` (unapproved packages and overwritten drafts are never published). Re-uploading with the same hotkey before the current round starts overwrites your slot for free; once a round starts, edits on that round are locked and new uploads target the next round. `submission_name` must be unique across rounds and hotkeys (reusing your own name is only allowed when overwriting your active slot in the same open round).
