# Warm-up confirmation for the ranked reference

The earlier [MSA-enabled warm-up study](../warmup-msa/README.md) used one internal diffusion sample per complex. The launch reference now produces five internal candidates and returns its highest-ranked answer. This confirmation closes that specific configuration gap; it does not change the frozen fidelity rule or consume untouched validation cases.

The [plan](plan.json) uses the same three previously observed complexes, inputs, seeds and six matched condition/case orderings as the earlier study. Eighteen fresh containers compare zero, one and five public warm-up samples. They return 54 answers from 270 internal target candidates, plus 36 computed public warm-up structures. The zero-warm-up package is byte-identical to the frozen validation reference, and the full execution limits also match. The [freeze receipt](freeze-receipt.json) records those checks before any new predictions.

Loading, optional warm-up, externally timed prediction, first-case diagnostics and full runner time remain separate. The analysis still reproduces every existing N1 summary and paired difference exactly. No automatic timing-policy approval is inferred from this research script.

**Completed:** all 18 runs and cleanup checks passed. The [measurements](measurements.json) retain every observation, paired difference, checkpoint/load/warm-up breakdown and output checksum.

| Public warm-up samples | Median setup | Median timed prediction | Median full runner time | Prediction CV |
| --- | ---: | ---: | ---: | ---: |
| 0 | 28.36 s | 67.53 s | 95.57 s | 1.79% |
| 1 | 45.82 s | 54.65 s | 100.42 s | 1.42% |
| 5 | 45.73 s | 55.11 s | 101.15 s | 1.41% |

![Exact reference warm-up timing](warmup-timing.png)

Zero warm-up had lower total time than five warm-up samples in all six matched blocks, and lower total time than one sample in five of six. The remaining one-sample block was 0.088 seconds faster in total, a small difference within the observed variation. Optional warm-up consistently shortened the scored prediction interval while adding preparation work. The first-case diagnostic median dropped from 27.46 seconds without warm-up to about 16.3 seconds with it. This is first-use overhead, not an inference accuracy improvement.

Decision: **no mandatory prediction warm-up**. Keep bounded input-independent preparation available to competitors, and report preparation, scored prediction and total cost separately. The default's no-warm-up prediction CV was 1.79%, and its separate twelve six-case validation batches were also stable. These observations support the timing boundary on this runtime; they do not establish stability for every replacement model or validate fidelity. Six matched blocks on three previously observed cases are not a broad performance population.

The [file inventory](archive-files.json), [manifest](archive-manifest.json) and [verified receipt](archive-receipt.json) preserve the 517,201,920-byte data-only archive in the approved private encrypted bucket, with 30-day expiry. It contains inputs, predictions and run receipts; source code, credentials and package archives are excluded.
