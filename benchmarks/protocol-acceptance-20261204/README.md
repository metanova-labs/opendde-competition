# Actual-model API protocol acceptance

This frozen development test uses the unchanged stock model through verified HTTPS, PostgreSQL, object storage and fresh restricted containers. It is separate from the instrumented persistent-model study. The source package and image are pinned in `protocol.json`; stock `deterministic=false`, 200 diffusion steps, BF16, five samples and the existing no-MSA/no-template profile remain explicit.

The panel contains the largest model atom count among the original calibration targets in each length stratum, selected using inputs only. The three cases have 198, 300 and 560 tokens, including ligand tokens. All 19 confidence endpoints are required. This is a bounded protocol workload, not representative performance or independent scientific validation.

Three repetitions of default, incumbent and an unchanged stock control submission request nine fresh containers and 135 scored structures. Each default adapter also requests five public warm-up structures; their expected total is 45. Timing starts at input revelation and includes input processing, inference, the unchanged model's result dumper, required protocol serialization and process exit. Setup is recorded separately. Every output must be retrieved through the API and match its stored SHA, with complete measurements and cleanup receipts.

The test uses a simulated chain and an unapproved fidelity contract. No promotion is permitted. Reference instability or a fidelity failure is preserved as an outcome, not repaired by loosening thresholds. Successful protocol execution is not scientific policy approval or production isolation acceptance.

The separate API repository contains the explicitly opt-in `tests/test_model_acceptance.py`. Set `TEST_REAL_MODEL_ACCEPTANCE=1` only on the isolated test host after confirming the GPU is idle. Its existing PostgreSQL fixture refuses to truncate any database other than `opendde_api_test`. The test requires `TEST_MODEL_PANEL`, `TEST_MODEL_SOURCE`, `TEST_MODEL_ASSETS`, a new private `TEST_MODEL_EVIDENCE` directory, the pinned `TEST_DOCKER_IMAGE`, and the existing isolated database/object-store settings. Preserve its history, raw outputs and a consistent service backup before reusing that test database.

This document records the planned test. Results are reported separately after execution.
