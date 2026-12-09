# Chemistry-aware single-answer validation

The [reservation](reservation.json) fixes 72 new cases before reading the 22-case chemistry-ranking diagnostic. It uses the unchanged deterministic release-pool selector, with 24 cases in each size stratum. All 168 previously inferred cases and their PLINDER protein and ligand clusters are excluded; the new cases also have distinct clusters from one another.

The initial reservation preceded the ranking diagnostic results. The failed first validation remains preserved. Do not substitute cases based on subsequent model behavior.

The subsequent [candidate gate](gate.json) changes only reference output selection: choose the highest-ranked chemically valid stock candidate, retaining the invalid stock answer when none qualifies. The completed [known-case diagnostic](../chemical-ranking/README.md) motivates this change. Protein/ligand/metric limits, eligibility rules, timing margin and validation acceptance criteria are unchanged.

**Frozen before inference:** [plan](plan.json), [prepared selection](selection.json) and [freeze receipt](freeze-receipt.json). All science-source hashes match the committed implementation; the numerical environment matches v1. The reference archive passed the [real adapter check](../chemical-ranking/adapter/README.md), and its source revision passed [245 Linux/Docker core checks and 142 API checks](../runtime-tests/selection-v37/README.md).

The schedule retains twelve six-case batches, seven calls each: three/five default calibration calls and two independent replay calls, for 84 fresh containers and 504 retained answers from 2,520 internal stock candidates. Replays use the same chemistry-aware stock selection, with a separately frozen package. Every failure and exclusion must remain in the analysis. The earlier three/five-call rule, numerical tolerances and release acceptance criteria are byte-for-byte equivalent in meaning; fourth/fifth calls on already eligible targets remain research diagnostics. No warm-up is required.

The frozen study started at 19:12 UTC on December 8 after verifying the pushed freeze commit. Its [execution receipt](execution.json) records bounded collection and follow-up analysis. All 84 executions completed with verified cleanup at approximately 23:03 UTC; the [complete report](results/report.json) passed every precommitted criterion. The subsequent [real upload rehearsal](../launch-e2e/README.md) completed with promotion, insufficient reference coverage and a more accurate stock pose rejected by default agreement; that counterexample prompted the separately frozen experimental-alternative study. A numerical pass is not permission to enable the live competition.

## Result and limits

| Measured endpoint | Result |
| --- | --- |
| Reference eligibility | 42/72 (58.3%); 35 qualified after three calls, seven after five |
| Small / medium / large eligibility | 20/24, 14/24, 8/24 |
| Eligible stock replays | 82/84 passed (97.6%); all 84 chemically admissible |
| Both independent replays pass | 41/42 eligible complexes |
| Identical / rigidly transformed controls | 42/42 accepted for each |
| Required damaged controls | 0/42 accepted for each: 5/20 Å ligand shifts, collapsed ligand, noisy protein and separate corruption of all 19 required metrics |
| Boundary diagnostic: 2 Å ligand shift | 38/42 accepted; not a required rejection |
| Timing health | 12/12 stable; default CV 0.30–1.60%; zero unchanged-stock speed qualifications |
| Measured external prediction / setup total | 11,429.9 / 2,352.5 seconds across 84 containers |

These are point criteria frozen before the study, not claims that population rates exceed the thresholds with 95% confidence. The report's eligibility interval is 46.1–69.8%; the large-case interval is 15.6–55.3%. Replays from one complex are dependent: 84 answers are not 84 independent complexes. The two independent panels also differ in inputs, so their coverage difference is not a paired estimate of the selection change's effect.

Both rejected replays are **2PQL**, a small complex with alternative ligand poses. Four of five calibration answers formed a compatible reference subset; the fifth had already demonstrated an alternative pose. Replays differ from the accepted subset by 2.202 and 2.226 Å against the fixed 2 Å ligand limit. Protein geometry and all 19 output metrics pass. Their experimental pocket-aligned ligand errors are 2.203 and 2.247 Å, versus 0.307–0.445 Å for the accepted calibration subset. Here rejection coincides with worse experimental agreement; it still shows that a bounded default sample cannot guarantee every later stock answer passes. No case-specific exception was introduced.

Seven of the thirty exclusions lacked four chemically valid answers among five: two medium and five large. The other twenty-three lacked a compatible reference subset. Exclusion means this reference cannot reliably judge the case under the frozen rule, not that the molecule is invalid or impossible to predict. Two eligible cases still have median native pocket-aligned ligand error above 2 Å: 1GAR (2.259 Å) and 5E7N (2.613 Å). Stability remains distinct from biological accuracy.

- [All endpoint variation](results/endpoint-variation.png) shows each complex and each required output. It plots maximum pair discrepancy relative to the eligibility bound, not statistical variance; all calibration calls, including excluded outliers, are visible.
- [Structure and replay results](results/structure-and-replays.png) separate default repeatability from experimental agreement.
- [Timing](results/timing.png) includes input delivery, preprocessing, prediction, serialization and successful exit. Setup is recorded separately; no mandatory prediction warm-up was used.

The native diagnostic uses one permitted atom mapping selected by whole-protein-aligned ligand RMSD, then reports the pocket-aligned distance under that same mapping. The fidelity gate instead selects a joint mapping for structure and every required output. [Plot provenance](results/plot-provenance.json) records these conventions.

## Whole-batch reliability

[Fixed-outcome resampling](results/batch-replay-diagnostic.json) of balanced 12–16-case draws from this observed panel qualifies approximately 75–85% of draws. Conditional on qualification, 81–87% pass both preserved stock replays across every selected case; qualification and both passes together occur in 65–72%. A draw containing the failing 2PQL outcome can reject either stock replay. These are diagnostics of 72 observed cases, not a validated full-pool forecast. Twenty thousand resamples per size are not additional experiments; new calibration uncertainty and dependencies between fresh runs are not modeled. No threshold was adjusted from this calculation.

![Observed batch behavior](results/batch-replay-diagnostic.png)

The competition must preserve insufficient-reference and failed-fidelity outcomes, and must not silently redraw until a desired winner appears. The actual upload-to-result rehearsal will retain its first outcomes, including any failure. These operational limits remain material to rollout review even though the candidate passed its frozen numerical criteria.

The complete data-only archive is 909,895,680 bytes: [file inventory](results/archive-files.json), [manifest](results/archive-manifest.json) and [verified private S3 receipt](results/archive-receipt.json). Inputs, all 504 retained answers, run receipts and analysis remain preserved with 30-day expiry. Code, credentials and submission archives are excluded. The failed [v1 study](../validation/README.md) and diagnostic research remain intact.
