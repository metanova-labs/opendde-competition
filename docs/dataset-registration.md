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

Pool indices have an explicit 8 MiB metadata limit; other metadata requests retain the 2 MiB limit. The command checks the complete index before uploading and refuses larger indices. This accommodates the expanded candidate pool without adding an index service or silently truncating cases. Object definitions use their separate artifact limits.

For large prepared inputs such as alignments, use `.jsonl` or `.jsonl.gz`: one complete case definition per line. Registration validates the entire file and builds a compact sorted index first, then streams each definition through the existing artifact API. It does not keep every alignment in memory. Array-form `.json` and `.json.gz` remain supported for smaller pools. Dataset registration never activates a competition contract or approves fidelity thresholds.

For `single-structure-v2` and `single-structure-v3`, also provide `--experimental /private/dataset/experimental.jsonl` and `--experimental-sha256 PINNED_NATIVE_SHA256`. Every case must have a valid experimental atom mapping. Registration creates a version 2 pool with a separate, checksummed experimental artifact for each case; prediction inputs retain their original contents. The source manifest pins both source files. Only the trusted evaluator receives the selected experimental artifacts, not submission containers. Reference validation completes before any pool becomes selectable.
