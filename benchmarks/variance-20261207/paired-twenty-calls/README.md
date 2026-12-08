# Twenty matched seeds per calibration complex

The additional stock session completed 480 target calls and 2,400 structures. Each of the same 24 calibration complexes has 20 seed-matched pairs, five structures per call. The reference calls come from two previously loaded research processes; the candidate calls come from one newly loaded process. Models were reused within each session. These are not fresh competition-container timing observations.

All **480/480** pairs have identical prepared-feature, CPU RNG and CUDA RNG fingerprints. That does not make their predictions identical. After receptor alignment, allowed atom symmetry and structure-based Hungarian sample matching, median call-median protein RMSD ranges from **0.088 Å in 9HBG to 15.286 Å in 1LWV**. The analogous ligand range is **0.029 Å in 9HBG to 14.271 Å in 4IB2**.

![Seed-matched structural differences](paired-structural-errors.png)

Each point is the median across 20 paired-call medians, with five matched samples contributing to each call median. Whiskers are the 5th–95th percentiles across calls, not confidence intervals. The reference is another stock prediction, not an experimental structure.

![Seed-matched model metric errors](paired-model-errors.png)

This plot covers all 19 returned model metrics. Each tensor RMSE is computed after the same atom/token/chain symmetry mapping and structure-based sample assignment, then aggregated at call level as above. Global pLDDT uses 0–100 points; other pLDDT fields use fractions. Zero median error for a binary endpoint does not mean every sample pair agrees.

![Correlation of seed-matched call means](seed-correlation.png)

For a tensor, correlation is the sum of component covariances divided by the square root of the two summed component variances, centering each component across calls. For scalar ipTM it is the ordinary correlation of five-sample call means. Its median across these 24 complexes is 0.375; individual estimates range from −0.330 to 0.954. These descriptive 20-pair correlations have sampling uncertainty and do not identify the source of nondeterminism. Neither equal seeds nor equal prepared tensors justify a zero-variance assumption.

[Matched-error CSV](paired-errors.csv), [variance/covariance CSV](paired-variance.csv), [complete report](report.json.gz), and [figure provenance](provenance.json) preserve the measurements and exact execution/plotting sources. The full 2,229,094,400-byte data-only archive has [verified encrypted remote backups](../paired-archive.json). The fresh-container calibration, damage-control analyses and untouched holdout acceptance remain separate; this report approves no gate.
