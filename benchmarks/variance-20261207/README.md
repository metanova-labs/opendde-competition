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
