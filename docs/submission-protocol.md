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
