# Runtime repeatability audit, 4 December 2026

The documented deterministic setting reproduced every captured output tensor fingerprint and coordinate exactly for both tested complexes, within a process and across two fresh containers. The ordinary runtime did not. This identifies a reproducibility option to validate on a broader panel; it does not approve a new reference configuration or fidelity tolerance.

This audit completed **200 target structures and 50 public warm-up structures** on an A100-SXM4-80GB. Five configurations each ran two fresh containers; each container predicted two complexes twice, with five structures per job and seed 101. The complexes remain carbonic anhydrase with AZM and Zn (1AZM) and FKBP12 with FK5 (1FKJ). These are the same two public targets used in the initial campaign, not independent validation targets.

All configurations use the pinned v2 checkpoint, 10 cycles, 200 diffusion steps, BF16, no MSA/templates/RNA MSA or guidance, and the recorded image. The configurations are stock settings, fusion disabled, caching disabled, stock settings with diagnostic tracing, and deterministic mode. Deterministic mode additionally sets `CUBLAS_WORKSPACE_CONFIG=:4096:8` before model construction. No other candidate optimization was evaluated.

## Measurements

Each row compares three nonself ensembles with the first ensemble in that configuration. It contains 15 matched structures, not 15 independent targets. Kabsch alignment uses receptor heavy atoms; allowed atom permutations come from the saved case definitions. A one-to-one Hungarian assignment minimizes total complex RMSD over the five samples. Ligand RMSD uses the same receptor alignment and assignment. RMSDs are in angstroms; they measure agreement with model outputs, not experimental accuracy.

| Configuration | Complex | Median complex RMSD | Maximum complex RMSD | Median ligand RMSD |
| --- | --- | ---: | ---: | ---: |
| Stock | 1AZM | 10.064 | 15.362 | 3.760 |
| Stock | 1FKJ | 7.633 | 14.972 | 9.927 |
| Fusion disabled | 1AZM | 10.368 | 19.617 | 5.400 |
| Fusion disabled | 1FKJ | 8.456 | 15.920 | 12.581 |
| Cache disabled | 1AZM | 17.285 | 20.038 | 6.426 |
| Cache disabled | 1FKJ | 6.648 | 14.006 | 9.805 |
| Deterministic | 1AZM | < 1e-12 | < 1e-12 | < 1e-12 |
| Deterministic | 1FKJ | < 1e-12 | < 1e-12 | < 1e-12 |

The tiny deterministic RMSDs are floating-point alignment residuals: the original coordinates are byte-identical. All saved output fingerprints, including the prediction's confidence tensors, also match in these comparisons. This does not establish reproducibility across GPU models, software versions or different seeds.

Prepared input tensors and default CPU/CUDA random-generator states match in all same-seed comparisons. The tracing configuration additionally records **401 `torch.randn` outputs and 200 rotation outputs per target prediction call**. Those draws match across all repeats. Tensors supplied to diffusion already differ (`s_inputs`, `s_trunk`, `pair_z`, and `p_lm`). This narrows the observed divergence to upstream model execution; it does not identify a particular faulty kernel. Disabling fusion or caching individually did not remove it. The hooks copy tensors to CPU and alter execution overhead, so these runs are not speed benchmarks.

## Reproduce

`raw-audits.tar.gz` contains the exact diagnostic scripts, raw logs with coordinates and summary confidence values, tensor fingerprints, available hardware captures, and case definitions. `report.json` contains every ensemble comparison, summary-metric differences and matching assignments. `provenance.json` records the image/checkpoint identity and sample counts. `checksums.json` binds the evidence files.

```sh
mkdir -p artifacts/runtime-replay
tar -xzf benchmarks/runtime-20261204/raw-audits.tar.gz -C artifacts/runtime-replay
uv run python scripts/analyze_runtime_audit.py artifacts/runtime-replay
```

The case symmetry definitions cover the original development panel, not a complete general ligand-automorphism implementation. Recorded chemical errors use existing development bond/clash checks and are not calibrated chemical-validity criteria. Full confidence tensors are fingerprinted; their summary values and coordinates are preserved, while the initial campaign retains the evaluator's complete output envelopes. The whole asset directory has not yet been independently checksummed for this audit. No fidelity thresholds or promotion policy are approved by these results.
