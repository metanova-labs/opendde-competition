# Actual single-answer adapter check

The current three-file reference package completed a real two-complex execution on the pinned A100 runtime. Both cases, 4DVW and 5AM6, were already inspected calibration inputs; this is a protocol check, not independent fidelity validation.

The stock model generated five internal samples and returned one highest-ranked answer per complex, with all 19 required outputs. External setup was 70.99 seconds and prediction-through-exit was 67.19 seconds. Public dataset preparation was active on the host, so these observations are not used to calibrate timing noise or speed margins. Cleanup was verified.

The archive hash matches a fresh package built from exactly `main.py`, `settings.json` and `submission.json`, with canonical settings serialization. Packaging explicit source files excludes incidental Python bytecode caches. The unchanged replay package differs only in its description; internal model settings remain identical.

`verification.json` records output counts, metrics, package identity and cleanup. `plan.json`, `environment.json` and the data-only archive manifest/receipt retain provenance. Independent release-pool validation and full real upload-to-result acceptance remain separate work.
