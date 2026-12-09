# Smaller reference rule: saved-data evidence

This is exploratory reuse of **240 previously observed cases**, with **no new inference**. It does not turn the failed 24-case confirmation into an independent pass. The candidate is implemented as explicit `policy.reference_mode: "consensus"`; omitted mode retains historical behavior. Contract identity changes when the new mode is selected. Numerical approval remains pending.

The candidate requires three compatible valid defaults, initially from three calls or, if needed, from five. It prefers the largest compatible cluster. Pairwise eligibility bounds and chemical checks are unchanged. Acceptance uses the existing published maximum errors for structure and required outputs, except contact probabilities retain their existing bounded calibration. Experimental alternatives and their strict structural thresholds are unchanged. This avoids treating the maximum discrepancy among three or four samples as a reliable estimate of every future error.

| Saved panel | Reference package | Eligible cases | Stock passes / all replays | Stock passes / chemically valid replays | Required damage controls rejected |
| --- | --- | --- | --- | --- | --- |
| First 72 cases | Historical stock ranking | 40/72 | 74/80 | 74/79 | 1,080/1,080 |
| Second 72 cases | Current chemistry-aware ranking | 49/72 | 94/98 | 94/98 | 1,323/1,323 |
| Third 72 cases | Current chemistry-aware ranking | 47/72 | 94/94 | 94/94 | 1,269/1,269 |
| Prior 24-case confirmation | Current chemistry-aware ranking | 12/24 | 12/12 | 12/12 | 324/324 |

The current reference package is `a1bbce7d263a9eaff4a793f3076d97caa3b1dae4ff37c1305ffc424bb3d4d7c8`, selected before this investigation. Across its 168 saved cases, 108 qualify and 200/204 stock replays pass. Each of these three panels meets the original descriptive coverage, per-stratum coverage, stock-acceptance and corruption criteria under the candidate. This is evidence for a bounded fresh confirmation, not a claim of statistical or biological accuracy. Repeated predictions within a case and its artificial corruptions are dependent; the 2,916 damage controls are not 2,916 independent complexes.

The older reference package `7a09813ecd6449bc8dfaeed568d6bec13443b03bad58ee03b5eb072620b3a98c` still misses the 95% chemically valid stock criterion. That failure remains visible; it does not approve that reference package. Whole-batch acceptance is also less reliable than a per-case rate, since every selected case must pass.

## Why keep the contact bound?

Using every maximum bound unchanged accepted an erased protein–ligand contact matrix for **1MBX**: its measured weighted discrepancy was 0.09662, below the 0.1 cap. Retaining the original calibrated 0.05 bound rejects that erasure. It costs one additional current-reference replay failure, **2F8P**, with contact error 0.08534 against 0.05627. Two historical **6NNN** replays also fail the retained bound. These are recorded tradeoffs, not discarded observations or reasons to change the acceptance criteria.

The complete fixed-cap comparison is preserved alongside the contact-preserving candidate. Two-angstrom ligand shifts remain boundary diagnostics; they are not counted among required damage controls. Rigid transforms and identical answers pass for every eligible case.

## Verification and cost

The initial CPU comparison took 26 minutes 53 seconds. Candidate verification took **3 minutes 16 seconds** by reusing results correctly: every default calibration was recomputed with the new production code; reference groups and pairwise evidence matched. Assessment, symmetry, chemistry and metric functions were byte-for-byte unchanged. A passing witness still inside the tighter contact bound proves acceptance, and tightening a bound cannot reverse an existing rejection. Only four uncertain witnesses required assessment recomputation. The reports distinguish these methods explicitly rather than claiming thousands of fresh executions.

Production changes passed **279 local core tests** (six Docker opt-ins skipped here, previously exercised on Linux) and **33 API model tests**, including unchanged historical contract identity and rejection of stale digests. Existing real integration and recovery evidence remains [separate](../integration-controls/README.md). No live service, active competition contract or participant balance changed.

`summary.json` gives counts and original report hashes. Final reports are gzip-compressed without modifying their bytes. Both analysis scripts, the exact candidate source, execution receipts and logs are retained. The complete local archive also preserves partial logs and its 24-file checksum index. Raw predictions were already preserved in their original campaign archives; no data were regenerated.
