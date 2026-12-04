# Full endpoint diagnostic check

The production comparator processed 58 captured actual OpenDDE jobs: one stock and one deterministic seed-101 job for each of the 29 calibration targets. No new inference was run and no validation output was opened. The 19-endpoint pool definitions have the same model inputs and atom identities as the frozen study; their compressed pool SHA is recorded in the receipt.

Self-comparison produced **18,908 measurements**, including 11,600 diagnostic-only measurements. All geometric and model-output differences were below 1e-10; all 19 endpoints had zero maximum, RMSE and mean-absolute error. Chemical flags are preserved separately and were not required to vanish. This is an endpoint-coverage and numerical-invariance check, not evidence that the default model is chemically valid or that an acceptance threshold is calibrated.

`captured-diagnostics.json.gz` includes every self-comparison, input artifact SHA and tested runtime source hash. `check-captured-diagnostics.py` is the exact executed harness. Run it from the repository root with the verified calibration checkpoint and full-metrics pool at the documented artifact paths. The comparator's added diagnostics are also covered by focused pose, sparse-array-error and underdetermined-pocket tests; the local suite passed 108 tests with six Docker-only skips.

The real API/PostgreSQL/S3 integration suite separately passed 66 tests and persisted these diagnostic field types through the complete fixture promotion flow. No new gate or production activation was introduced.
