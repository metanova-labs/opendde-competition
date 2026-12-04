# CPU preprocessing repeatability diagnostic

This diagnostic isolates input preparation from model execution. It does not run prediction, measure inference speed, calibrate fidelity thresholds, or demonstrate biological accuracy.

## Observed result

Both existing CCD-input cases (1AZM and 1FKJ) produced matching feature fingerprints and atom identities for seed 101 across two fresh containers. Each container processed both cases in the seed sequence 101, 101, 203, 101. This gives six seed-101 preparations per case, including the reference: five non-self comparisons per case. Seed 203 changed only the reference-position feature relative to seed 101. Returning to seed 101 recovered identical fingerprints. The two cases contained 79 and 78 fingerprinted feature leaves respectively.

## Method

The diagnostic uses the existing panel inputs, stock InferenceFeaturizer, CPU mode, no MSA, no templates, and seed_everything with deterministic=False before each preparation. Tensor and array fingerprints cover dtype, shape, and contiguous bytes; atom identity lists are compared separately. Model inference, warm-up, and GPU kernels are excluded. This narrows the investigation but does not establish preprocessing identity in every execution context or explain the earlier GPU output variation.

Image: aurekaresearch/opendde@sha256:3d283d2cbbef944fe4c428a3ab43f980a5cad03b5cdffcd359c39bdbbfeaafcc. Assets are the second test workspace's downloaded stock assets; their complete content digest has not yet been recorded. Consequently, this result should not be treated as proof that every asset byte matches the first campaign.

Containers used no network, a read-only root, non-root UID/GID 10001, no capabilities, no new privileges, read-only assets, temporary writable compiler caches, four CPUs, a 12 GiB memory limit, and a 512-process limit. No GPU was exposed to this diagnostic. The first attempt exited during import because PyTorch could not resolve a username for its default cache directory; the successful attempt set explicit temporary compiler-cache paths. An earlier oversized launch command was rejected before execution.

## Evidence

- diagnostic.py: exact Python diagnostic, including the two inputs.
- process-1.log and process-2.log: raw logs and JSON fingerprints.
- report.json: comparisons against each case's first seed-101 preparation.
- checksums.json: hashes of the evidence files.

Next diagnostic: capture prepared features alongside repeated GPU executions and compare identical-input model outputs. Do not interpret this CPU test as a passing competition fidelity gate.
