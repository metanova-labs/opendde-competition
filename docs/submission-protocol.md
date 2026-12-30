# Submission protocol

A submission archive (`.tar.gz`) must contain `submission.json` (`{"schema":1,"entrypoint":["/path/to/bin","/submission/main.py"]}`) plus its code/assets. The worker mounts the archive read-only at `/submission`, mounts stock weights read-only at `/assets/opendde`, provides a private `/tmp`, and starts the entrypoint with no network or credentials.

## Handshake & timing

1. Load weights and run any optional input-independent warm-up (logs to `stderr`).
2. Print one JSON line to `stdout`: `{"type":"ready","schema":1}`.
3. External timing starts immediately before the worker writes one challenge JSON line to `stdin`.
4. Compute one predicted structure and the 6 core metrics (`atom_plddt`, `ptm`, `iptm`, `token_pair_pae`, `token_pair_pde`, `contact_probs`) per job.
5. Print one JSON line to `stdout`:
   `{"type":"result","output":{"schema":2,"nonce":"<CHALLENGE_NONCE>","predictions":{"<JOB_ID>":[<SAMPLE>]}}}`
6. Exit with status 0. Timing stops after complete output and exit.

## Challenge & sample schema

The challenge JSON includes `schema` (`2`), `nonce`, `samples` (`1`), and `jobs`. Each job provides `id`, `seed`, `input` (sequence, frozen MSA path/digest, ligand), `atoms`, `metric_shapes`, and `chemistry` (`receptor`, `ligand`, `bonds`, `chirality`).

Each sample has `atoms`, `coordinates` (`[N_atoms, 3]` in Å), and `metrics`. Schema `2` accepts standard JSON arrays or compact base64 float arrays:

```json
{"encoding":"base64","dtype":"<f4","shape":[1,3],"data":"AACAPwAAAEAAAEBA"}
```

Contiguous row-major little-endian `<f4` or `<f8` only. Non-finite values, mismatched shapes/atoms/nonce, extra keys, timeouts, or non-zero exits fail the run.

---

## Uploading a submission

- **Submission API base URL:** `https://submission-api.metanova-labs.ai`
- **Interactive OpenAPI docs:** [https://submission-api.metanova-labs.ai/docs](https://submission-api.metanova-labs.ai/docs)

### 1. Check the live round, slots, and balance

```bash
# Public competition state (current round number, price, slot allotment)
curl -s "https://submission-api.metanova-labs.ai/quote?competition=opendde" | jq

# Personal eligibility, balance, active slot status, and top-up / associate commands
curl -s "https://submission-api.metanova-labs.ai/quote?competition=opendde&hotkey=<YOUR_HOTKEY_SS58>" | jq

# Credit balance and debit/top-up ledger (shared SN68 alpha:68 balance)
curl -s "https://submission-api.metanova-labs.ai/balance?hotkey=<YOUR_HOTKEY_SS58>" | jq
curl -s "https://submission-api.metanova-labs.ai/ledger?hotkey=<YOUR_HOTKEY_SS58>" | jq
```

If `reason` is `owner_unset` or `insufficient_balance`, `/quote` returns the exact `btcli` command to associate your hotkey or top up SN68 `alpha:68` credits.

### 2. Package your archive

Put `submission.json` at the root of a `.tar.gz` archive (maximum **128 MiB** compressed):

```bash
tar -czf submission.tar.gz -C path/to/your_submission .
```

### 3. Sign and upload (`POST /submit`)

OpenDDE uploads require `competition: "opendde"`, a fresh UUID `request_id`, a unique `submission_name`, `code` (standard base64 of the `.tar.gz` bytes), `code_hash` (`"sha256:" + sha256(archive_bytes)`), and an sr25519 hotkey signature over the canonical compact JSON of `{"code_hash","competition","hotkey","request_id"}`:

```python
import base64
import hashlib
import json
import uuid
from pathlib import Path

import httpx
from bittensor_wallet import Wallet  # or `from substrateinterface import Keypair`

API = "https://submission-api.metanova-labs.ai"
ARCHIVE = Path("submission.tar.gz")
SUBMISSION_NAME = "my-fast-opendde-v1"

wallet = Wallet(name="my_wallet", hotkey="my_hotkey")
keypair = wallet.hotkey

raw = ARCHIVE.read_bytes()
code_hash = "sha256:" + hashlib.sha256(raw).hexdigest()
request_id = str(uuid.uuid4())

proof = json.dumps(
    {
        "code_hash": code_hash,
        "competition": "opendde",
        "hotkey": keypair.ss58_address,
        "request_id": request_id,
    },
    sort_keys=True,
    separators=(",", ":"),
).encode("utf-8")
signature = "0x" + keypair.sign(proof).hex()

payload = {
    "competition": "opendde",
    "request_id": request_id,
    "hotkey": keypair.ss58_address,
    "submission_name": SUBMISSION_NAME,
    "code": base64.b64encode(raw).decode("ascii"),
    "code_hash": code_hash,
    "signature": signature,
}

resp = httpx.post(f"{API}/submit", json=payload, timeout=120)
resp.raise_for_status()
print(json.dumps(resp.json(), indent=2))
```

### Slots, retries, and round cutoffs

- **One paid slot per `(hotkey, round)`:** Your first upload in a round charges **10 credits** (`alpha:68`). The response includes `round`, `entry_id` (`<hotkey>@r<round>`), `submission_id`, `charged`, and `balance_after`.
- **Free same-round overwrites:** Re-uploading with the same hotkey (with a new `request_id`) **before the current round starts evaluating** costs **0 credits** (`"free": true`), overwrites your slot, and supersedes your earlier unbatched upload. You may reuse your own `submission_name` when overwriting your active slot in the same open round.
- **Hard round cutoff:** The instant an evaluation round starts, edits and overwrites on that round lock permanently and `round` increments by 1. Any upload after that targets the next round (new paid slot, new unique `submission_name`).
- **Safe network retries:** If a request times out before you receive the response, retry with the **exact same `request_id` and archive** — the server returns the original receipt (`"replayed": true`) without double-charging.

