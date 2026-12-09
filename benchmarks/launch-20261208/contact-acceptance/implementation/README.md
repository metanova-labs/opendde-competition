# Contact-revision implementation verification

Snapshot v42 passed 269 core and 149 PostgreSQL/API tests; the symmetry-corrected snapshot v44 passed 271 core and 149 API tests. Two API tests require separately enabled private-chain publication and real-model acceptance and are explicitly skipped here. Source manifests bind each snapshot; the shared-upload API remains at its previously tested commit.

The v42 deployable API image passed non-root/read-only startup, health and unauthenticated-request rejection. Its API implementation files are byte-identical to v44; only the API README changed between source archives. The verified image is `sha256:85753008de63acc5146163b9617da2398b398bb3d7c0a2e0f576dfaf29893570`.

A subsequent 25-test v43 run verified the added validation controls before the symmetry correction. These are implementation checks using fixture outputs, not the real-model launch rehearsal or numerical fidelity approval. No live service was changed.

Snapshot v45 reuses numerically identical default/contact comparisons across native symmetry witnesses. It passed 271 core and 149 API tests, with the same two explicit opt-in skips. The API implementation is unchanged. This avoids repeating tensor arithmetic for each native witness; it changes neither acceptance bounds nor the selected validation inputs.
