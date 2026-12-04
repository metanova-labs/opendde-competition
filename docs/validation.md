# Validation report — A100 development campaign, December 4, 2026

The scaffold completed actual Docker queue/promotion tests, a continuously polling mock-upload evaluation, a real OpenDDE reference/incumbent/challenger evaluation, and bounded GPU cleanup tests. **The initial fidelity calibration failed its held-out repeat checks. No competitive calibration was approved, no live submission API was used, and no production service was deployed.**

Machine-readable reports, full predictions, test evidence, package versions, and source provenance are in [`benchmarks/a100-20261204`](../benchmarks/a100-20261204). The [raw evidence archive](../benchmarks/a100-20261204/raw-evidence.tar.gz) is approximately 9.3 MB; its SHA-256 is `a1bc6f44bd5ba89af72ff3f9865e664fd2a4e522e4adf1e6af03a0a4c14ce199`.

## Environment and exact reference

One Lium A100-SXM4-80GB worker ran Docker with NVIDIA driver 580.126.09. Each inference container had six CPU cores, 32 GiB host RAM, 8 GiB scratch, and exclusive access to the selected GPU. Containers were non-root, network-disabled, capability-free, and read-only except for bounded scratch. Preparation and inference ran in fresh containers with no shared writable compilation cache.

The upstream image was pinned by manifest digest `aurekaresearch/opendde@sha256:3d283d2cbbef944fe4c428a3ab43f980a5cad03b5cdffcd359c39bdbbfeaafcc`; the inspected image ID was `sha256:29ea221fa69de67528ba6822ba6e8b17f32349f53d66495364d86496a1bf41f7`. Every reference process verified checkpoint SHA-256 `7befb64c6007abc3c76bad105e9bb9ab44130eab937e82b85d4f65d4662fe492`.

The source audit compared 110 installed Python files against tag v2.0.0, commit `19bd569566c62e19879f1fd7cf77b55490336b69`. Three files differed: the image defaults to FP32 while the tag defaults to BF16, plus corresponding help/environment text. The [complete diff](../benchmarks/a100-20261204/source-differences.patch) is saved. The adapter explicitly specifies BF16, so those default-value differences do not select a different precision in this campaign. The image itself, rather than the source tag alone, identifies the measured software. No inference implementation or weights were optimized.

Settings were five samples per input, ten cycles, 200 diffusion steps, BF16, TF32 enabled, stock auto-selected triangle kernels, and MSA/templates/TFG guidance disabled. Each process loaded its model and predicted five public ubiquitin warm-up structures before readiness. The timed interval includes hidden-input delivery, featurization, prediction, the stock dumper, canonical output serialization, and process exit. It is not a CUDA-forward-pass-only timer.

## Real protein-ligand panel

| Public case | Protein | Ligand | Other components | Required atoms |
|---|---|---|---|---:|
| [1AZM](https://www2.rcsb.org/structure/1AZM) | Carbonic anhydrase I, 260 residues | Acetazolamide, CCD AZM, 13 atoms | Zinc | 2,048 |
| [1FKJ](https://www.rcsb.org/structure/1FKJ) | FKBP12, 107 residues | Tacrolimus, CCD FK5, 57 atoms | None | 889 |

RCSB records and their hashes were saved. These two public cases test integration and repeatability; they are not a representative or secret contest pool. The case builder derives atom order from the stock featurizer. Its chemistry checks cover ligand bond ranges and interface clashes; these two fixtures do not provide a complete stereochemistry or energy validator.

## Repeated default inference

Seven independent containers each predicted both cases, five structures per case: **70 target structures**. The first four runs used seed 101; the final three used seed 203. Within each cohort, identical inputs and seeds were repeated in fresh containers. Their 35 public warm-up structures are separate from the 70 targets.

| Measurement | Observed value |
|---|---:|
| Median prediction latency for the ten-structure batch | 29.544 s |
| Prediction range | 28.781–32.004 s |
| Prediction coefficient of variation | 4.39% |
| Median preparation plus warm-up | 42.041 s |

Training comparisons generated a deliberately mechanical proposal from observed maxima plus margin. Even that proposal was very loose: about 19.95 Å protein RMSD, 23.30 Å ligand RMSD, and 12.71 Å interface RMSE. **These are diagnostic observations, not acceptable contest thresholds.** Both held-out default-versus-default comparisons failed the proposal, with carbonic anhydrase contributing the failures. Confidence metrics varied as well as coordinates. The proposal remains unapproved.

The holdout is a different seed cohort on the same two targets, not independent target families. Two failures out of two comparisons do not establish a population false-rejection rate. The report's interval is explicitly descriptive because comparisons share targets and a reference ensemble. Severe ligand shifts, ensemble collapse, and confidence corruption were rejected, but those three gross controls do not establish sensitivity to subtle degradation or reduced model quality.

## Full real evaluation

A second fresh challenge ran three default, three incumbent, and three challenger executions. All used the same unmodified stock model; the challenger package had a different archive digest but no model changes. **Nine executions produced 90 target structures**, plus 45 public warm-up structures. All required outputs were collected and validated. The median observed prediction latency across these nine runs was 31.791 s.

The decision was `reference_unstable_or_invalid`; no promotion occurred. This is the required fail-closed behavior when default repetitions violate the provisional gate. Across the two recorded campaigns there are 160 target structures and 80 warm-up structures. These counts exclude unsuccessful setup experiments and synthetic fixtures.

## Sandbox and orchestration checks

The saved Linux test run passed 72 tests, including six actual Docker cases. Two additional protocol tests cover delayed output and delayed process exit; the final macOS run passed 68 tests and skipped the six Docker cases already exercised on Linux. The GitHub Actions configuration is saved as `deploy/github-tests.yml`; activation was blocked because the available GitHub OAuth token lacks `workflow` scope. CI is not represented as running.

The actual Docker queue test promoted a valid faster synthetic entrant, rejected a displaced-ligand entrant, and retained the champion against a slower entrant. A newly published mock upload was then processed by the long-running CLI daemon. These synthetic cases verify orchestration, not OpenDDE fidelity.

The GPU probes exercised queued CUDA work terminated by a watchdog, a detached child with queued CUDA work, and device-memory exhaustion. Every probe was followed by container removal, no remaining GPU compute process, and reported device memory of 0 MiB. Three matrix-multiplication controls before and three after measured median latency of 0.769 s and 0.784 s, respectively, a ratio of 1.020. This detects gross carryover in the tested conditions; six controls do not calibrate thermal drift, order bias, or competitive timing margins.

Unit/regression tests cover archive attacks and quotas; queue deduplication, restart, retries and stale promotion; crash-safe result publication; sample assignment, atom and chain symmetry, chirality, malformed coordinates and metrics; readiness/watchdog/output boundaries; and remote-lease cleanup failure. The disposable-VM provisioner remains an interface with mocked lifecycle tests, not a deployed or GPU-validated production backend.

## Review before competition launch

The next scientific step is a broader private panel with held-out targets, repeated default ensembles, per-workload error distributions, and graded real-model degradation controls. Choose a fidelity rule that accepts legitimate default variation while detecting quality loss; widening global coordinate thresholds until this small sample passes would not establish that. Calibrate timing margins with repeated paired measurements across order and thermal conditions.

The next infrastructure step is a reviewed coordinator/worker separation and a tested disposable-worker provider integration for hostile submissions, followed by authenticated Nova Services event ingestion and bounded feedback/retention. These are explicitly outside the completed development deployment. See [security](security.md) and [operations](operations.md). Rewards remain out of scope.

## Rental cleanup and cost

The first pilot worker was rented at $0.87/hour with an eight-hour automatic expiry. It was explicitly removed after the evidence was downloaded; its dedicated provider SSH key and local key files were removed, and the pre-existing pods remained present. The provider's closed rental statement reports **$1.0056, approximately $1.01**, within the authorized $100 cap. The scoped [cleanup and cost receipt](../benchmarks/a100-20261204/cleanup-and-cost.json) records this pilot's outcome. A later A100 rental is running the expanded study; its [timestamped spending record](../benchmarks/study-20261204/spending-current.json) includes the prior charge under the same cumulative $100 cap.
