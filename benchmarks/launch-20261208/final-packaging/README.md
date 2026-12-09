# Final focused packaging checks

After the combined GPU confirmation completed, the added Docker test installed a bundled wheel offline into a private temporary virtual environment, loaded packaged model weights before readiness, and predicted from delivered input. It passed in **3.89 seconds**: **3.699 seconds** preparation and **0.0468 seconds** externally measured prediction. This verifies entrant preparation mechanics, not molecular model fidelity. The existing isolation limits and cleanup were retained.

The current competition API image was built from frozen v48 source and checked for the exact model-file checksum, packaged review migration, explicit consensus policy support, non-root/read-only execution, healthy database connection and rejection of unauthenticated state access. Its image digest and HTTP results are in `service-images/results.json`. The temporary container and environment file were removed. No live service changed and no new molecular inference ran.
