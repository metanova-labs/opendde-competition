# New default-variance calibration

24 new calibration complexes (eight per size stratum), 48 varied-seed stock calls and two same-seed diagnostics per target: 1,200 calls and 6,000 structures planned. These are not completed results. Three fresh model processes split the varied-seed calls; a fourth supplies diagnostics. Calls, rather than the five correlated samples, are the statistical units.

72 other complexes are reserved for untouched validation, separated from calibration and previous panels by published protein and ligand clusters. This does not assert a measured sequence-identity bound. Predictions for these targets must remain unopened until the final gate and validation criteria are frozen.

Collection measures stock behavior. Research session timings do not establish competition speed, and repeatability does not establish experimental accuracy.

## First eight calls per target

The first completed descriptive slice contains 192 calls and 960 structures across all 24 calibration cases. The [structural plot](first-eight-calls/structural-variance.png), [27-endpoint plot](first-eight-calls/all-endpoint-variance.png), [variance decomposition](first-eight-calls/variance-decomposition.png), and [numeric table](first-eight-calls/variance.csv) use stock-serialized coordinates. They cover the initial feature version; the subsequent version adds two local protein-geometry endpoints. No held-out predictions are included and these plots are not acceptance limits.

For example, receptor-aligned ligand positional RMSF is 0.190 Å in 9HBG, 0.963 Å in 4DVW and 22.231 Å in 4IB2. Protein positional RMSF ranges from 0.506 Å in 4DVW to 16.021 Å in 7QK9. A larger protein is not necessarily less stable: 4DVW has 353 residues, while several smaller targets vary much more. Tensor plots report RMS standard deviation across elements, not the standard deviation of a scalar average confidence. All reported variances use the population denominator for descriptive decomposition; calls remain the statistical units for inference.

## Serialization audit during calibration

The collection preserves raw model tensors before the stock dumper. The initial adapter called the stock dumper but then returned those raw tensors. Inspection of the pinned release showed that the structure writer repairs invalid terminal OXT coordinates on a copy; those changes are absent from raw tensor coordinates. This affects receptor termini and the amino-acid ligand in 4IB2. Raw 4IB2 had 32 of its first 40 C–OXT distances above 5 Å; this is not a claim about the serialized stock CIF files.

The adapter now applies that same pinned repair before returning coordinates. `scripts/export_study_structures.py` reconstructs and fingerprints the original CCD reference features, derives repaired coordinates without new inference, and checks the first sample of each case against upstream CIF serialization to within 0.00051 Å (decimal rounding). Raw archives remain unchanged. Each derived coordinate file has a receipt linking its source checksum, repair-function checksum, changed atom identities and maximum displacement. Analysis opts in explicitly with `--structures`; reports identify raw versus serialized coordinates. Confidence outputs are unchanged.

No case has been excluded or replaced based on this discovery. The original 24 calibration and 72 untouched validation targets remain fixed. Tokenization alone is not treated as a reason to exclude a valid complex. Old raw-coordinate diagnostics remain historical evidence, not validation of the corrected reference contract.

Exploratory kernel scales were also broadened after finding that tight upper caps could saturate distances on highly variable stock cases. These are still unapproved exploratory choices. Runtime comparison now returns an unsupported-reference result if the reference scale exceeds the configured validated range. Final bounds, margins and repeat counts must be frozen before the holdout is opened.

## Additional calibration and numerical checks

The [paired protocol](paired-protocol.json) schedules 480 additional calls on the same 24 calibration complexes in a fresh model process, reusing 20 evaluation seeds per target. This measures covariance under the competition's common-seed design. It adds no validation targets and leaves the original study intact. Its status is planned/running until a completion receipt is recorded.

The [analytic bootstrap check](analytic-bootstrap-check.json) uses an exactly calculable Gaussian example, 500 trials for each of 16 combinations of sample size, correlation and shift. The five samples in each call are deliberately identical, so they cannot inflate the independent sample count. Two-sided interval coverage reached as low as 92.4% at nominal 95%; the method has no exact small-sample guarantee. This check verifies numerical/statistical behavior and is not OpenDDE fidelity evidence. Real stock acceptance and degradation tests remain required on untouched complexes.

The completed four-call exploratory comparison used distinct seeds in the two groups and paired resampling of their call differences. Seven of 24 stock comparisons still had an upper distance bound beyond the call kernel's maximum meaningful margin. The retained-spread check flagged a single repeated cached ensemble on all 24 cases and produced no definite spread failures on stock. This is calibration evidence for insufficient four-call precision and a specific control, not an approved gate. The forthcoming fresh-process study matches actual seeds.

The [eight-call comparison](eight-call-calibration.json.gz) is complete for all 24 cases and eight comparison types. The largest stock upper bound across all 30 endpoints ranges from 0.4434 to 0.8934 by case, below the mathematical ceiling of 1.1244. This only establishes improved precision; no practical fidelity margin has been selected. The chemistry scale of 4IB2 remains outside the exploratory range, making its joint endpoint unsupported too. These groups use distinct seeds; paired resampling here must not be confused with the forthcoming same-seed fresh-process experiment. The compressed report includes source hashes, all individual bounds, spread checks and input prediction checksums.

The private data archive's server checksums and encryption were verified for both chunks of the first completed 384-call session. One actual five-structure prediction (1LWV, seed 566249577) was restored from that archive, opened without pickle, and matched to its original SHA-256. [Restore receipt](archive-restore.json). The archive has a 30-day research retention window covered by the spending reserve; this is separate from competition history retention.
