# Remaining-runtime forecast

This is a planning estimate, not new inference evidence or a fidelity result. It uses 20 previously completed calls per calibration complex, fresh setup and prediction times from the first 73 executions, and only the input sizes of all 72 reserved validation complexes. No holdout predictions have been opened or generated.

A nonnegative quadratic in token count predicts each complex's research runtime. Leave-one-complex-out absolute relative error has a 5.2% median and 32.9% maximum on the 24 calibration complexes. Fresh execution adds the larger observed per-batch prediction overhead from two workloads and a measured 46.2-second setup median. Only one of those fresh workloads is complete. These errors and extrapolation make the table unsuitable as a cost guarantee.

| Matched calls per role | Holdout executions | Estimated holdout hours | Estimated final three-upload hours |
| --- | ---: | ---: | ---: |
| 8 | 468 | 16.6 | 3.7 |
| 12 | 612 | 21.7 | 5.0 |
| 16 | 756 | 26.8 | 6.4 |
| 20 | 900 | 31.9 | 7.7 |

At the snapshot, the remaining fresh calibration was estimated at 7.6 hours. The [full forecast](forecast.json) includes another three-hour planning allowance for analysis, preservation and accounting. The final flow assumes four stratified complexes per draw; the actual auditable draws contain three to five. Cooling, infrastructure delays and recovery are not measured by this fit.

The $100 cumulative cap, reconciled reserves and automatic GPU termination remain the spending controls. A selected repeat count must be checked against the remaining budget and storage capacity before starting holdout. The calibration selection rule is independent of affordability: runtime estimates must not change its thresholds, choose favorable cases, or relax held-out acceptance criteria. Refresh this forecast after the complete calibration; the current 40-hour rental envelope was not extended by creating it.

A [read-only check of prior analysis timestamps](prior-analysis-duration.json) found approximately 10, 16, 22 and 26 minutes for the four 24-case analyses. They ran two at a time and finished in about 42 minutes overall. The host exposes a 13-CPU quota and an 88 GiB memory limit. This supports checking the existing sequential holdout analysis before adding parallel orchestration; no scorer, collection or runtime code was changed for this forecast.
