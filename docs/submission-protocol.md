# Submission protocol

A frozen archive contains `submission.json` and its code or dependencies. The manifest declares a schema and an argument vector, for example `{"schema":1,"entrypoint":["/opt/python/current/bin/python","/submission/main.py"]}`. The executable must exist in the pinned runtime or package. The runner mounts the archive read-only, supplies a private temporary directory and starts the entrypoint with no network or service credentials.

Prepare dependencies and load weights, then print exactly one JSON line to stdout: `{"type":"ready","schema":1}`. Input-independent warm-up is optional and counts toward bounded preparation. Send logs to stderr. The coordinator begins its externally measured interval immediately before delivering the challenge on stdin. Read that one JSON line, produce every requested sample and endpoint, print one result envelope, and exit successfully. The measured interval includes input delivery, output transport and process exit. Participant timestamps do not affect scoring.

The challenge includes `schema`, a draw-derived `nonce`, the required `samples` count and `jobs`. Every job includes its identity, seed, molecular input, canonical atom names and required metric shapes. Both competitors receive identical qualified jobs and seed metadata. Default calibration uses additional independent seeds and may include reserve cases. The single-structure contract requests one sample per complex; seeds do not require other architectures to reproduce stock sampling behavior. Preparation cannot depend on the unrevealed challenge.

Each job also carries `chemistry`: receptor and ligand atom indices, ligand bond bounds and input stereochemistry constraints. These indices refer to the supplied atom order. They permit input-based chemical validation and output selection. Experimental coordinates and the experimental pocket are not delivered.

Return `{"type":"result","output":{"schema":2,"nonce":"CHALLENGE_NONCE","predictions":{"JOB_ID":[SAMPLE]}}}` with the exact challenge version and nonce. Each sample has `atoms`, `coordinates` and `metrics`. Atom names/order, sample count, job identities and metric keys must match the challenge exactly. Coordinates are angstroms and follow the pinned stock structure writer, including its terminal OXT repair, before CIF decimal rounding. The separate confidence tensors retain the stock model values. Endpoint scales match the pinned default model.

Version 1 accepts ordinary finite numeric arrays. Version 2 additionally accepts compact arrays for coordinates or metric values:

```json
{"encoding":"base64","dtype":"<f4","shape":[1,3],"data":"AACAPwAAAEAAAEBA"}
```

This example represents `[[1,2,3]]`. Bytes are contiguous row-major, little-endian IEEE float32 (`<f4`) or float64 (`<f8`). The required shape determines the exact byte count before decoding. Compressed streams, pickles, object dtypes, nonfinite numbers and extra fields are rejected. Encoding adds no lossy quantization beyond the declared floating-point representation. Ordinary numeric arrays remain valid in version 2.

The pinned reference adapter supplies all required summary, atom and token-pair confidence fields. Chemical symmetry can reorder atoms, tokens and chains consistently during scoring; a token-pair metric requires the same permutation on both axes. Model implementation details such as recycle count are recorded as provenance rather than a fidelity restriction. Participants may change the implementation, model or sampling algorithm while satisfying the configured fidelity contract.

The organizer freezes resource/output bounds and protocol version in the contract. Oversized output, incomplete results, malformed arrays, timeout or failure to exit cannot earn a speed score. The watchdog is an operational limit, not the competition's timed budget. The current scientific gate remains unapproved; this protocol describes submission mechanics, not final fidelity tolerances.
