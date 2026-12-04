# Executed research source

These are the exact files used by the active study, preserved separately from later formatting or generalization of the maintained scripts. Session receipts include their hashes. The study protocol and prepared cases remain those committed in `dcfa7b2` before inference.

Two initial attempts failed during preparation, before any target prediction: PyTorch required a username/cache directory for the nonroot UID, then Triton required executable scratch space for generated libraries. The third attempt adds explicit `USER`/`LOGNAME`, a temporary compiler cache and an executable scratch tmpfs. The root filesystem remains read-only, networking is disabled, capabilities are dropped, and the process runs as UID 65532. The failed attempts remain on the test host and will be included with the final execution evidence.

No running session script was overwritten when these copies were saved.
