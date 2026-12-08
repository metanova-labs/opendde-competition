# Remote queue for fresh-container calibration

The version 16 collection remains unchanged. This replaces the version 20 laptop-dependent queue with a guarded process on the GPU workspace. The old local queue was stopped before it uploaded or deployed its bundle. Version 21 carries the same runtime and analysis code; its smaller archive excludes unrelated historical evidence while retaining the two evidence fixtures required by tests.

The [source manifest](source.json) binds all 209 included files. The remote archive was verified at 495,240 bytes with SHA-256 `2cd8b0a39cc9b18db5ba1edf87409b6ef5c83522c4744de39dd989a70fe14ad0`. The [launch receipt](launch.json) records process 352593 starting at 2026-12-08 06:11:14 UTC.

The queue waits for all 300 executions, their data archive, the recorded analysis supersession, and an idle GPU. It then verifies and extracts the source, runs API and evaluator tests, analyzes all four repeat counts with feature version 4, and runs the frozen calibration selector. It does not start held-out inference or approve a gate. Launch and source verification are not successful test or scientific-validation results.

Keeping the wait and follow-up work on the remote machine removes the laptop connection as a scheduling dependency. The GPU rental still has its existing automatic termination deadline and spending ceiling.
