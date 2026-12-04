# Actual-model API protocol acceptance

This frozen development test uses the unchanged stock model through verified HTTPS, PostgreSQL, object storage and fresh restricted containers. It is separate from the instrumented persistent-model study. The source package and image are pinned in `protocol.json`; stock `deterministic=false`, 200 diffusion steps, BF16, five samples and the existing no-MSA/no-template profile remain explicit.

The panel contains the largest model atom count among the original calibration targets in each length stratum, selected using inputs only. The three cases have 198, 300 and 560 tokens, including ligand tokens. All 19 confidence endpoints are required. This is a bounded protocol workload, not representative performance or independent scientific validation.

Three repetitions of default, incumbent and an unchanged stock control submission request nine fresh containers and 135 scored structures. Each default adapter also requests five public warm-up structures; their expected total is 45. Timing starts at input revelation and includes input processing, inference, the unchanged model's result dumper, required protocol serialization and process exit. Setup is recorded separately. Every output must be retrieved through the API and match its stored SHA, with complete measurements and cleanup receipts.

The test uses a simulated chain and an unapproved fidelity contract. No promotion is permitted. Reference instability or a fidelity failure is preserved as an outcome, not repaired by loosening thresholds. Successful protocol execution is not scientific policy approval or production isolation acceptance.

The separate API repository contains the explicitly opt-in `tests/test_model_acceptance.py`. Set `TEST_REAL_MODEL_ACCEPTANCE=1` only on the isolated test host after confirming the GPU is idle. Its existing PostgreSQL fixture refuses to truncate any database other than `opendde_api_test`. The test requires `TEST_MODEL_PANEL`, `TEST_MODEL_SOURCE`, `TEST_MODEL_ASSETS`, a new private `TEST_MODEL_EVIDENCE` directory, the pinned `TEST_DOCKER_IMAGE`, and the existing isolated database/object-store settings. Preserve its history, raw outputs and a consistent service backup before reusing that test database.

This document records the planned test. Results are reported separately after execution.
# Executed A100 acceptance

The corrected test passed on 4 December 2026: nine fresh containers completed 135 scored structures and 45 expected public warm-up structures. Verified HTTPS, PostgreSQL and the object store retained all nine runs, 8,802 endpoint measurements and 330,043,008 bytes of prediction outputs. Each execution has a cleanup receipt. A second empty queue claim succeeded and removed acknowledged local work without repeating inference.

The model was unchanged for reference, incumbent and challenger. Prediction time was measured outside the containers, from input delivery through complete output and process exit; setup and public warm-up were separate. Across nine executions, median prediction latency was 83.710 seconds. This is the complete three-case protocol latency, not a pure model-forward measurement. Three repeats alone do not calibrate a speed margin; the separate frozen timing campaign addresses that question.

The provisional checks failed fidelity for all three roles, including the default reference. The final outcome was `reference_unstable_or_invalid`, with no promotion. The apparent challenger speedup was 1.01135, below the provisional 5% promotion margin even if fidelity had passed. These placeholder limits are not scientific acceptance criteria.

`results/` contains every measurement in the compressed history, endpoint failure counts, timings, source fingerprints, both test-attempt logs and backup checksums. Attempt 1 stopped before inference because the test helper supplied noncanonical case order. A focused regression passed before attempt 2 reran the same frozen cases, source and settings. The successful backup contains 43 objects (332,256,932 bytes) and the complete database history; its archive checksum is recorded for independent restore testing.

This test used development containers on the A100 and a simulated block publisher. It does not establish disposable-VM isolation, real chain publication, scientific fidelity, or production readiness. Those have separate acceptance tracks.

