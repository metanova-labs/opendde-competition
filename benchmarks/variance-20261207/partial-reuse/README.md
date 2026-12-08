# Partial reuse controls

The exploratory 12-pair research-process gate accepts specific partial-reuse shortcuts. This prevents treating the earlier gross-corruption calibration as sufficient fidelity evidence.

These are two deliberately selected calibration examples, 9HBG and 5NZO, not an independent panel or an estimated population rate. Each comparison uses eight separate default calibration calls, 12 reference calls and 12 candidate calls with matching seeds, five samples per call. The common margin is the previously fitted 0.6952966443. Inputs were restored from the approved data-only archive, verified against their completion/serialization checksums, and reproduced the prior stock bounds within 1e-9. No new inference or speed measurement occurred.

| Candidate output | 9HBG | 5NZO |
|---|---|---|
| Unmodified stock | Pass | Pass |
| Four unique samples, fifth copied from first | Pass | Pass |
| Same, with 0.00001 Å Gaussian coordinate jitter | Pass | Pass |
| Three unique samples, final two copied | Pass | Inconclusive |
| Same, with coordinate jitter | Pass | Inconclusive |
| Original coordinates, first sample's metrics reused five times | Pass | Pass |
| Original coordinates, confidence arrays cyclically reassigned | Pass | Pass |

Inconclusive blocks promotion. The controlled copies preserve output count and array shapes; accepting five returned samples does not establish five distinct generated samples. Requiring exact uniqueness alone would miss the jittered variants.

An exploratory addition measures the minimum squared distance between samples within each call, separately for structural features and model outputs. A paired bootstrap compares its mean against default, using the existing 0.1 retained-spread ratio. It passes unchanged stock on these two examples and blocks the tested partial copies and copied confidence outputs. It does not detect confidence reassignment. This extension is not a calibrated or approved policy: it must first be checked across all calibration cases and then frozen before untouched validation. Exact reference-constant endpoints require an explicit numerical-resolution rule; the exploratory script records them as unresolved rather than claiming sensitivity.

[Original-gate results](report.json.gz), [within-call diagnostic](separation-report.json.gz), and [source and restoration fingerprints](provenance.json) preserve the complete observations. The Python files are exact source snapshots with their original artifact-workspace paths; they are research evidence, not deployment entry points.

## All 24 calibration cases

The extension was then checked on every original calibration complex, with the same eight calibration calls and up to 20 matched evaluation pairs. This reuses the saved research-process predictions and adds no inference. All restored raw predictions and serialized coordinates were checked against their saved hashes. The controls copy samples and add jitter after inference; their runtimes are not claimed as optimized model runtimes.

![Within-call stock acceptance by repeat count and ratio](separation-grid.png)

Using 0.1 as the within-call ratio passed only 8, 10, 15 and 22 of 24 unchanged cases at 8, 12, 16 and 20 pairs. That between-call kernel-spread setting does not transfer directly to a minimum within-call distance. A separate mean-distance alternative passed 17, 19, 17 and 17 cases; taking geometric means of minimum distances passed 2, 5, 8 and 8. These unsuccessful exploratory choices are retained in [minimum-distance results](panel.json.gz), [mean-distance results](panel-v2.json.gz), and [geometric-mean results](geometric-report.json.gz). They did not use holdout data.

At a within-call squared-separation ratio of 0.001, 23/24 unchanged cases pass this additional check at every tested repeat count. The remaining case is 4IB2, which was already unsupported by the earlier chemistry scale. The jittered four-unique, jittered three-unique and copied-confidence controls each have a definite separation failure on all 24 cases, even at 0.0001. Among the 23 previously supported cases, that is 23/23 controls blocked. A definite separation failure on the unsupported case is not an independent overall fidelity rejection.

[The CSV](separation-grid.csv), [summary and inputs](panel-summary.json), and [all control bounds](panel-controls.json.gz) report the entire grid. These counts are for this check alone; all original marginal, joint, chemistry and between-call requirements still apply. The two original examples also pass unchanged stock and reject copied outputs through the actual version 4 `compare_calls` implementation at 0.001: [complete reports](report-v4-001.json.gz).

Before fresh-container fidelity analysis, the selection procedure now fixes the ratio grid 0.1, 0.01, 0.001, 0.0001, choosing the strongest feasible ratio at the smallest feasible repeat count. The common distance margin and all required stock/control criteria remain part of selection. [The frozen procedure](version-four-plan.json) records the code and timing of this decision. It is still calibration, not approval: all 72 validation complexes remain reserved for a separately frozen assessment.
