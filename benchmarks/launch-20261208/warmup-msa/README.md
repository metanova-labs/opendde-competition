# MSA-enabled warm-up confirmation

Frozen before execution: the same three median-size calibration targets, now carrying their saved MSAs. Six condition-order blocks compare zero, one and five public warm-up samples on the actual runner. Each condition returns one prediction per target; 18 containers produce 54 target structures and 36 public warm-up structures. Setup, warm-up, external prediction and total time remain separate.

All 18 executions completed on the same A100 80 GB. Every downloaded prediction checksum verified. This is a timing confirmation on previously observed calibration inputs, not untouched fidelity validation. The original no-MSA warm-up evidence remains unchanged in `../warmup/`.

| Public warm-up samples | Preparation median | Timed prediction median | Full runner median | Prediction range / CV |
| ---: | ---: | ---: | ---: | --- |
| 0 | 27.88 s | 56.53 s | 84.23 s | 55.86–59.39 s / 2.36% |
| 1 | 44.99 s | 46.14 s | 92.09 s | 43.95–47.85 s / 3.26% |
| 5 | 46.11 s | 45.65 s | 92.13 s | 45.35–48.12 s / 2.62% |

Six independent containers contribute to each row. Externally measured prediction includes input-dependent preprocessing, model execution, output serialization/transport and exit. Full runner time includes creation and cleanup; medians are not additive. Trusted diagnostics attribute roughly 18 seconds to model loading and 17–18 seconds to an explicit public warm-up. First-target savings are about 9–13 seconds, depending on target/order. They are diagnostic measurements, not entrant-provided scoring timers.

![MSA-enabled warm-up measurements](warmup-timing.png)

Both warm-up conditions cost more end-to-end in every matched block: 2.84–11.88 extra seconds for one warm-up sample, 4.02–11.75 for five. No warm-up has the lowest median total cost and the lowest observed prediction CV. Six runs do not establish a universal noise bound or a statistically validated promotion margin.

**Timing policy:** require no public prediction warm-up. Keep loading and any optional, input-independent compilation/warm-up in bounded preparation before READY; record it separately. Time everything after hidden-input delivery. An entrant may choose to spend preparation time to reduce first-use overhead. That can improve its scored prediction time while increasing total time, so both are retained in results. The final speed margin still requires unchanged-model and real end-to-end controls. These measurements do not claim every replacement model or internal sample count has identical warm-up behavior.

Raw data-only archive: 196,748,182 bytes, SHA-256 `e982cdd9255c33e28a49aa157a568252a15e72196ce114897ffaa51edf5e94c2`. Local archive: `artifacts/e2e-20261207/msa-warmup-data.tar.gz`; extracted inputs, predictions and receipts: `artifacts/msa-warmup-results-20261208`. The archive excludes code, packages and credentials. `source.json`, `plan.json` and `measurements.json` bind collection, analysis and all observations.
