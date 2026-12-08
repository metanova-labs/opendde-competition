# Measured warm-up cost

All 18 planned fresh-container executions completed on the same A100 80 GB. Every output checksum was verified after download. Each execution predicted **one structure for each of three previously observed complexes** (8CHJ, 4IB2, 4DVW), using the stock weights, ten cycles, 200 steps, BF16, and no MSA/templates. The six blocks cover every condition order and every case order. These are timing subjects, not a fidelity-validation panel.

| Public warm-up structures | Preparation median | Timed prediction median | Full runner median | Prediction range |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 27.22 s | 54.37 s | 82.05 s | 53.41–58.09 s |
| 1 | 45.97 s | 44.14 s | 90.48 s | 41.85–45.13 s |
| 5 | 44.85 s | 42.64 s | 87.68 s | 42.28–44.83 s |

Each row has six independent containers. Preparation and prediction are externally measured. Full runner time also includes container creation/cleanup; it is not a sum of separately calculated medians. Trusted adapter diagnostics attribute approximately 10–12 seconds of the no-warm-up overhead to the first target. Checkpoint verification takes about 1.5 seconds, model loading about 18 seconds, and an explicit public warm-up about 18 seconds. These diagnostic subdivisions do not determine competition scores.

![Measured timing distributions](warmup-timing.png)

Five warm-up structures increase total time in all six matched blocks, by 3.04–8.55 seconds. One warm-up structure increases total time in five of six blocks. No warm-up has the lowest median total cost, but its scored prediction interval includes first-use overhead. Prediction CV is 3.4%, 2.7%, and 2.2% for zero, one, and five warm-up structures respectively. These small samples do not prove a universal timing-noise bound or validate a 5% promotion margin.

**Launch direction:** no mandatory public prediction warm-up. Permit input-independent preparation and compilation before READY, with a bounded, separately recorded setup phase. Time all work after hidden-input delivery, including any remaining first-use work. A participant may choose its own input-independent warm-up. This is an explicit product-timing rule, not a claim that warming has no effect. The final reference configuration and promotion margin still require integrated acceptance; these measurements apply to one internal diffusion sample with no MSA, not the older five-sample reference or every replacement model.

`plan.json` freezes the inputs, source digests, condition order and limits. `measurements.json` contains every timing, case order and prediction digest. `source.json` preserves the collection source manifest. Raw outputs and full stderr remain in the verified 49,999,733-byte archive at local `artifacts/e2e-20261207/warmup-data.tar.gz` and the test host's `/workspace/staging/warmup-data.tar.gz` (SHA-256 `7fa2b5177206278b36ff02420c12c06cadea02e584de0a68891df5d46a98eaea`). It contains data and receipts, excluding submitted packages and source code.

Reproduce analysis with `scripts/analyze_warmup.py <extracted-data> benchmarks/launch-20261208/warmup`. Raw data contain 54 target structures and 36 public warm-up structures were generated during preparation. The chart shows individual observations and medians, not confidence intervals.
