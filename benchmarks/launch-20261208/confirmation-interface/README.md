# Bounded interface-rule confirmation

The user requested faster completion and less repeated validation. The original 72-case extension stopped safely after 11 completed executions; all outputs and its incomplete status remain preserved. This confirmation uses **24 cases**, eight per stratum, selected as the first four batches in the already frozen order. No prediction outcomes were inspected to choose this prefix, and no fidelity bound or acceptance criterion was changed.

The schedule has five default calls and **one** stock replay per case. Ten exact completed calls are reused, leaving **14 new model starts**, compared with 73 remaining in the original schedule. The unused second stock replay remains in the parent archive. Eligibility still uses three defaults, or four compatible answers out of five; extra defaults on early qualifiers remain diagnostics. The fixed small schedule avoids adding another adaptive research scheduler. Production calibration already limits extra calls to unresolved cases.

Paired timing is reused from the completed third study only after checking identical model packages, GPU/runtime profile, limits, timing policy and inference-path source. Current default timing health is checked independently on all four new batches. This reuse does not treat old timing measurements as new observations. The 216-case saved-data exploration and all earlier native/corruption evidence remain part of the review; this smaller confirmation has less statistical precision than the original 72-case extension.

The source and exact plan are frozen before any additional prediction. The 21 targeted confirmation/source-binding checks passed on the target host. Production evaluator, API and upload source modules are byte-identical to the previously tested v45 snapshot (271 core and 149 API checks, two explicit API opt-ins skipped). The new tooling changes only research allocation and reporting, not scoring or production features.

## Completed result

Collection ran from **2026-12-09 09:07:55 to 09:43:55 UTC**; analysis finished at **09:45:46 UTC**. All fourteen missing executions completed normally. The original report has `accepted: false`: only the predeclared overall reference-coverage criterion failed.

| Check | Observed | Required |
| --- | --- | --- |
| Default-only reference coverage | 10/24 (41.7%) | At least 50% |
| Coverage by stratum | Small 3/8; medium 4/8; large 3/8 | At least one third in each |
| Stock replay acceptance | 10/10 eligible cases | At least 90% overall and 95% among chemically valid replays |
| Required damaged-output controls | 270/270 rejected | At least 95% rejected per control |
| Identity/rigid-transform controls | 20/20 accepted | All accepted |
| Current default timing health | 4/4 batches pass; CV below 1.8% | At least 95% pass, each CV at most 10% |
| Reused paired timing | 12/12 stable; no unchanged-stock speed qualification | At least 95% stable; zero false speed qualifications |

The [coverage diagnosis](coverage-diagnostic.json) uses saved measurements only. Five excluded cases have fewer than four chemically valid default calls; the other nine lack a mutually compatible four-call reference cluster. Ligand placement is the most frequent structural restriction; some cases also vary in protein structure or confidence outputs. No thresholds, selections or original results were changed. The 2 Å ligand-shift diagnostic passes in 9/10 cases; it is a predeclared boundary diagnostic, not one of the mandatory damage controls.

The exact descriptive 95% intervals are 22.1–63.4% for reference coverage and 69.2–100% for eligible stock acceptance. Twenty-four cases and ten eligible replays do not establish population reliability. The failed point criterion remains failed; these intervals are not a reason to relabel it. Likewise, successful corruption checks are dependent controls, not 270 independent molecular trials.

![Default endpoint variation by complex](plots/endpoint-variation.png)

The heatmap divides each maximum default-pair discrepancy by that endpoint's eligibility half-cap. These are discrepancies, not statistical variances. It includes all calibration pairs, including chemistry-invalid calls and outliers; the actual eligibility rule may select a compatible subset. Protein RMSD uses protein alignment; ligand RMSD uses pocket alignment with allowed chemical symmetry. Confidence errors follow each output's declared mapping and scale.

![Structural repeatability and experimental comparison](plots/structure-and-replays.png)

The native scatter uses the diagnostic mapping recorded in [plot provenance](plots/plot-provenance.json), rather than claiming a separately minimized pocket mapping. An eligible default can still be experimentally inaccurate; 3AJG illustrates that distinction. The replay decision also permits the frozen experimental alternatives and checks chemistry and all required outputs.

![Current timing health and reused paired evidence](plots/timing.png)

The 14 new executions consumed 399.8 seconds of setup and 1,747.5 seconds of externally timed prediction. The full confirmation contains 144 returned answers from 24 executions (720 internally generated stock candidates); 60 returned answers came from the ten reused calls. The new collection took about 36 minutes. Prior inference and reused paired timing are not counted as newly measured or newly purchased work.

All 24 confirmation calls and all 11 completed parent calls are preserved in the [verified data-only archive](backup-verified.json), 634,030,080 bytes. Ten calls overlap; the parent's extra second replay remains diagnostic. The parent 72-case extension remains incomplete. No code, database dump, credentials or submission archive was uploaded to the research bucket.

This result does not approve the numerical contract. The final real upload-to-result rehearsal, exact-input/native restore checks, test-resource cleanup and rollout review remain outstanding. No further GPU study was started in response to this failure.
