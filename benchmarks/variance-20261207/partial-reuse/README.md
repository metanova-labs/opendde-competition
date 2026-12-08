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
