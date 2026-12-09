# Experimental-accuracy alternative: saved-data exploration

This analysis reuses the two completed 72-complex validation panels and the first full-pool workflow rehearsal. It buys no further inference, changes no original result, and is **not untouched validation**. Default-only eligibility, chemical validity and all nineteen required output comparisons remain unchanged.

The candidate rule allows each structural endpoint to pass either the existing default-agreement limit or an experimental-accuracy limit equal to the existing endpoint floor: **1 Å protein RMSD or 2 Å pocket-aligned ligand RMSD**. The protein alternative requires complete observed experimental protein atoms; missing atoms cannot conceal an incorrect predicted region. Ligand comparison requires every ligand atom and at least three noncollinear observed pocket anchors. Both experimental endpoints use one allowed atom permutation, while default outputs retain their joint mapping to a single default reference. The original default-agreement route remains available.

Two angstroms is a common ligand-pose benchmark convention, but RMSD alone does not establish physical validity; the retained chemistry checks remain necessary ([PoseBusters paper](https://pubs.rsc.org/en/content/articlehtml/2024/sc/d3sc04185a)). The protein floor is an engineering criterion from the existing policy, not a universal scientific boundary. Experimental structures can also have limitations; this is not a binding-affinity or complete biological-accuracy guarantee.

| Preserved evidence | Original | Experimental alternative |
| --- | ---: | ---: |
| v1 eligible stock replays | 67/70 | 67/70 |
| v2 eligible stock replays | 82/84 | 82/84 |
| Required corruption rejections, 77 eligible cases × 23 controls | 1,771/1,771 | 1,771/1,771 |
| Identity and rigid-transform passes | 154/154 | 154/154 |
| Full-pool incumbent answers | 14/15 | 15/15 |
| Full-pool challenger answers | 7/15 | 7/15 |

All eight real 20 Å displaced-ligand answers remain rejected. The newly accepted stock answer is 5SOQ, with experimental ligand error 0.484 Å. One two-angstrom boundary perturbation, 9IAY, also becomes accepted because its experimental error is 1.894 Å; boundary perturbations were already diagnostics, not required failures. No required confidence corruption becomes acceptable. The first full-pool draw's coverage failure remains unchanged because eligibility is unchanged.

The exact outputs are [v1](v1.json), [v2](v2.json) and [full-pool](full-pool.json), with original input/report hashes and analysis source hash. Cases, repeated predictions and corruption controls are dependent; these counts are descriptive, not independent population trials. The candidate does not claim to admit every answer that is better than default: it admits a differing structure only when the declared experimental accuracy criterion is met.

The initial analysis stopped on missing pocket atoms; the corrected version uses observed anchors and records their coverage. A second CPU-only attempt was stopped to remove repeated work for identical symmetry acceptance masks; the equivalent optimized implementation completed in 392 seconds. All original predictions and diagnostic logs remain preserved. Three local tests cover the better-pose counterexample, retained chemistry/confidence rejection, missing experimental protein atoms and degenerate anchors.

Proceed with a separately versioned evaluator and fresh validation before activation. Do not rewrite the original contracts, enlarge tolerances after opening new predictions, or relabel these already observed cases as a holdout.

## Production implementation check

The candidate is now implemented as `single-structure-v2`, with version 2 pool artifacts binding experimental coordinates to the exact case definition. Coordinates are retrieved only by the trusted evaluator and are not included in submission input. Structural acceptance records whether the actual measured error passed against default or experiment; chemistry and required-output checks are unchanged.

[Production-function replay](implementation/production-replay/supervisor.json) matched every exploratory acceptance decision: 980 comparisons from the first validation, 1,176 from the second, and 30 from the full-pool rehearsal (2,186 total). These are reused predictions and controls, not fresh validation. [All 253 Linux/Docker core checks](implementation/services/service-v40/core.log) passed. [The API suite](implementation/services/service-v40/api.log) passed 144 checks with two explicit opt-in skips; a [supplemental real-PostgreSQL test](implementation/services/service-v41/api-supplement.log) rejects a v2 contract backed by a legacy pool. The integration tests also prove selected-reference access, denial of unrelated artifacts, native-coordinate exclusion from submission input, persisted native measurements and no completed-job rerun.

The production comparison uses the same native symmetry for native structural endpoints and the same default reference and symmetry for required default comparisons. Protein-native acceptance is unavailable when any evaluated protein atom is absent from experiment. Complete ligand atoms and three noncollinear observed pocket anchors are required. Earlier version 1 pool hashes and draw receipts retain their original meaning. Fresh validation remains required before approving this candidate.
