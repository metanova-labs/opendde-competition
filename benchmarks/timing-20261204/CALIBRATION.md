# Timing calibration controls

Four complete calibration trials ran 36 fresh containers on the same A100 host. Each execution used the same three-complex panel, five structures per complex, and unchanged stock code. This accounts for 540 scored structures and 180 public warm-up structures. The two validation trials remain separate.

The challenger/incumbent median-time ratios ranged from **0.99884 to 1.01008**. The largest within-role coefficient of variation was **1.42%**. No unchanged-code challenger qualified under the frozen rule: three repetitions, median improvement greater than both 5% and 10 ms, every paired repetition faster, and maximum timing CV at most 10%.

That rule is retained unchanged for the validation check. No threshold was fitted here, and no production policy is approved. Four trials on one host cannot establish a low false-promotion rate, and local Docker timings do not calibrate disposable-machine SSH transport. The original broad 10% variability ceiling remains provisional; observing CV below 1.42% does not justify extrapolating it to other hardware or workloads.

`calibration/measurements.csv` contains every scored interval and preparation time. `calibration/receipts.json.gz` preserves complete metadata, logs, GPU telemetry, cleanup receipts and output digests. `calibration/summary.json` records all decisions recomputed by the actual scoring function. No validation timing values were opened before `calibration-decision.json` was recorded.

Reproduce the analysis from the repository root:

```sh
uv run python scripts/analyze_timing_study.py \
  --bundle benchmarks/timing-20261204/calibration/receipts.json.gz \
  --output /tmp/opendde-timing-calibration
```
