# Register a versioned molecular pool

The organizer prepares and validates case definitions before registration. Each definition includes the model input, output topology, chemistry, symmetry and metric shapes. Input selection cannot change these definitions after a challenge commitment.

Use an administrator key on the trusted control plane:

```sh
opendde-contest register-pool \
  --definitions /private/dataset/cases.json.gz \
  --sha256 PINNED_FILE_SHA256 \
  --provenance /private/dataset/provenance.json \
  --release DATASET_RELEASE \
  --receipt /private/dataset/registration.json \
  --api-url https://competition-api.example
```

Supply the key through `OPENDDE_API_KEY`; `--ca-file` supports a private TLS authority. The command validates all cases and the pinned input-file digest before uploading. It stores checksummed definitions and source provenance in the object store through the API, then registers one immutable sorted pool index in PostgreSQL. Save the returned receipt and manifest for independent selection verification. Interrupted uploads can be retried with the identical arguments; no incomplete pool becomes selectable.

The current API limits metadata bodies to 2 MiB. The command checks the complete index before uploading and refuses larger indices. Supporting substantially larger pools requires a versioned chunked-index contract; it is not safe to silently truncate or subsample an oversized index. Object definitions use their separate artifact limits. Dataset registration never activates a competition contract or approves fidelity thresholds.
