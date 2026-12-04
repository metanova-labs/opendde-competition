# Organizer review at the user-requested stop

Work is paused. The evaluator and API are substantial, tested implementations, but the competition is **not production-ready**. The two principal blockers are a scientifically accepted fidelity rule and a completed disposable-GPU acceptance campaign. Production deployment and the live Nova Services submission API were not touched; both repositories remain private.

- [Evaluator and worker repository](https://github.com/metanova-labs/opendde-competition)
- [API and persistence repository](https://github.com/metanova-labs/opendde-competition-api)
- [Detailed acceptance checklist](../../docs/acceptance.md)
- [Scientific policy decision](../validation-20261204/FIDELITY-DECISION.md)

This review summarizes completed measurements. The graphs add no inference runs, fit no thresholds and approve no policy. Small result tables, scripts and provenance are in Git; full prediction archives and verified database/object backups are retained privately outside Git.

**What was measured**

| Campaign | Complexes | Inference jobs/executions | Scored structures | Interpretation |
|---|---:|---:|---:|---|
| Calibration panel | 29 | 580 jobs | 2,900 | Stock repeats, deterministic repeats, changed seeds and reduced-step controls |
| Original holdout | 27 | 540 jobs | 2,700 | Separate targets, but residual similarity to calibration was discovered |
| Additional screened panel | 12 | 120 jobs | 600 | Sequence/ligand screening against the original panel and each other |
| Main scientific study total | 68 | 1,240 jobs | 6,200 | Five structures per job; structures are not 6,200 independent target tests |
| Actual API/model lifecycle | 3 reused targets | 9 fresh containers | 135 | Complete HTTPS/API/PostgreSQL/object-store flow, plus 45 warm-up structures |
| Final timing controls | Same 3 targets | 54 fresh containers, six trials | 810 | Unchanged stock code in every role, plus 270 warm-up structures |

The first two-complex pilot contained 160 scored structures; the separate runtime diagnostic contained 200 target structures and 50 warm-ups. Another 80 interrupted study jobs / 400 structures were retained separately and excluded from primary analysis. The 4,176 controlled perturbation comparisons are analyses of saved predictions, not additional inference jobs. These campaigns have different purposes and overlapping targets; their counts must not be combined into an independent sample-size claim.

The main panel uses one A100-SXM4-80GB, pinned model/image/checkpoint, BF16, 10 cycles, five samples, and no MSA or templates. Stock uses 200 diffusion steps. The deterministic profile changes runtime settings, including the model's deterministic option and `CUBLAS_WORKSPACE_CONFIG=:4096:8`. The 100- and 20-step controls also use deterministic execution, so their differences from stock cannot be attributed solely to step count.

The first 56 cases came from a frozen, stratified selection before inference. Four preparation exclusions were recorded and not replaced. Published cluster IDs did not prevent all cross-partition similarity, so a further 12 cases were screened explicitly using input sequences and ligand chemistry. That screening improves separation; it does not prove statistical independence or make 12 cases representative of all complexes.

**What “variance” means in these results**

These plots show measured repeat-to-repeat discrepancies and their spread across complexes. They are not estimates of a validated conditional variance model, and RMSD is not statistical variance in squared units. No per-target tolerance function has been established from these results.

For the main comparison, the seed is identical and stock runs are in fresh processes on the same A100. Samples are matched one-to-one using geometry with allowed atom symmetries. The protein is rigidly aligned; ligand displacement is measured in that protein frame. Independently fitting the ligand would hide a wrong binding pose. Unless specified otherwise, each plotted structural point is one complex's median over five matched samples. Confidence summaries use the largest absolute element error across those five matches, then report its median across targets. These are deliberately different aggregations and are labeled as such.

Stock same-seed outputs were not exactly equal for any of the 68 tested complexes. The deterministic profile reproduced all captured arrays for all 68, both within and across the tested processes. This establishes repeatability on this configuration, not reproducibility across GPU types and software versions, and not equal biological accuracy.

![Same-seed reproducibility](figures/repeatability.png)

| Same-seed, fresh-process stock comparison | Calibration, 29 | Original holdout, 27 | Additional panel, 12 |
|---|---:|---:|---:|
| Median whole-complex RMSD, Å | 6.948 | 8.908 | 8.740 |
| Median receptor-aligned ligand RMSD, Å | 4.960 | 8.600 | 6.688 |
| Exact captured arrays | 0/29 | 0/27 | 0/12 |
| Deterministic exact captured arrays | 29/29 | 27/27 | 12/12 |

The runtime audit ruled out missing seed initialization in the diagnostic cases: prepared input fingerprints, default CPU/CUDA random-generator states and traced random draws agreed. Model tensors already differed before diffusion. Disabling fusion or caching alone did not resolve it; deterministic execution did. The evidence narrows the source to execution behavior but does not identify a particular faulty kernel.

**How complexes change the result**

![Structural variation by endpoint](figures/structure-spread.png)

| Endpoint | What it measures | Median across all 68 | Observed range |
|---|---|---:|---:|
| Whole-complex RMSD | All scored atoms after protein alignment | 8.438 Å | 0.213–21.655 Å |
| Protein RMSD | Receptor geometry after alignment | 8.436 Å | 0.210–21.674 Å |
| Ligand RMSD | Ligand position/conformation in the protein frame | 6.689 Å | 0.057–21.133 Å |
| Pocket-aligned ligand RMSD | Ligand geometry relative to a local pocket alignment | 7.093 Å | 0.042–21.226 Å |
| Interface RMSE | Difference in pocket–ligand distances within 8 Å in either prediction | 5.112 Å | 0–17.083 Å |
| Contact disagreement | Symmetric difference / union of contacts below 4.5 Å | 0.933 | 0–1 |
| Diversity discrepancy | Largest change between sorted within-ensemble ligand-distance distributions | 4.511 Å | 0.020–25.819 Å |

The table summarizes one same-seed comparison per complex, not per-sample worst cases. Pocket RMSD is also retained in [the structural data](structure-spread.csv) and plotted above.

Concrete examples show why a single average cannot cover every endpoint:

| Case | Protein RMSD | Ligand RMSD | Interpretation of this comparison |
|---|---:|---:|---|
| `5h47__10__1.J__1.PB` | 0.245 Å | 0.057 Å | Very stable protein and ligand placement |
| `5pac__1__1.B__1.E` | 0.243 Å | 0.075 Å | Another stable case in the additional panel |
| `2bwm__1__1.A__1.G` | 0.256 Å | 20.354 Å | Stable protein does not imply stable ligand placement |
| `5ai6__1__1.A__1.F` | 21.674 Å | 10.736 Å | Large receptor variation as well as ligand variation |
| `2pyy__1__1.B__1.E` | 5.922 Å | 21.133 Å | Particularly large ligand and ensemble-diversity discrepancy |

For `2bwm`, median interface RMSE and contact disagreement are both zero despite the large ligand displacement. The implementation returns zero when the relevant close-distance/contact sets are empty. This is a blind spot if those metrics are interpreted alone, and a reason to retain explicit ligand placement and diagnose absent contacts. It is not evidence of a correct interface.

We have demonstrated heterogeneity, not yet explained it with a predictive model of protein length, flexibility or ligand chemistry. No regression establishes those causes. Maximum array error also depends on how many atom/token pairs are examined; comparisons across sizes need care. The prepared pool and stratified panels let a later study investigate these effects without assuming all proteins share one tolerance.

**All 19 model outputs**

![All model endpoint differences](figures/model-endpoints.png)

Each cell is the median across targets of the largest absolute element difference over five matched structures. These are differences between two model predictions, not errors against experimental labels. Colors divide by frozen perturbation-study scales solely for display; they are not acceptance thresholds or probabilities.

- `plddt` is an aggregate on a 0–100 scale. Median peak changes were 0.90, 1.45 and 1.73 points across the three partitions. `atom_plddt`, `chain_plddt` and `chain_pair_plddt` use fractional scales. Atom-level peak differences of roughly 0.13–0.17 can coexist with a small aggregate change, so averaging can hide local disagreement.
- `ptm`, `chain_ptm`, `iptm`, `chain_iptm`, `chain_pair_iptm` and `chain_pair_iptm_global` track different global/interface confidence summaries. Typical median peak changes span about 0.016–0.067 here. Several interface fields coincide in these simple complexes; they are correlated endpoints, not independent evidence.
- `ranking_score` changed by roughly 0.049–0.057. It summarizes other quantities and cannot substitute for direct structural checks.
- `gpde`, `chain_gpde`, `chain_pair_gpde`, `token_pair_pde` and `token_pair_pae` are error-prediction outputs at different resolutions. The token-pair peak changes are large: approximately 11–13 Å for PDE and 13–15 Å for PAE. Those numbers describe changed predicted uncertainty, not coordinate RMSD. GPDE aggregates are substantially less variable than individual pairs.
- `contact_probs` had median peak changes around 0.32–0.38. This array measures predicted contact probability; it is distinct from the geometric contact-disagreement metric computed from coordinates.
- `disorder` and `has_clash` had zero observed differences in all 68 of these same-seed comparisons. They are not proven universally constant. The model's `has_clash` flag is also distinct from external bond/chirality/interface diagnostics.

Every endpoint's per-target peak difference, sample RMSE and sample MAE is preserved in [all-endpoint-errors.csv](all-endpoint-errors.csv). [The summary](all-endpoint-errors-summary.csv) reports medians across targets, and [the spread table](all-endpoint-spread.csv) gives the minimum/median/maximum of peak errors per partition. RMSE and MAE are diagnostics here; an absent threshold is not an endpoint pass.

**Why the initial fidelity limits were not accepted**

The original development limits were whole-complex RMSD 0.75 Å, protein RMSD 0.5 Å, ligand RMSD 1 Å, interface RMSE 0.75 Å, contact disagreement 0.2, and ensemble-diversity discrepancy 0.5 Å. Generic confidence differences started at 0.05; the later actual-model fixture used 2 points for scalar pLDDT and 0.05 for the other required model endpoints. These were placeholders for exercising the evaluator, not validated biological tolerances. In particular, one absolute value across differently scaled arrays is not a scientific policy.

The early two-complex pilot proposed a mechanical relaxation to 1.25 times the largest calibration discrepancy. That produced extremely loose limits: 19.89 Å whole-complex, 19.95 Å protein, 23.30 Å ligand and contact disagreement 1.0. Both held-out batch comparisons still failed. FKBP12 (`1fkj`) passed both case checks under that proposal; carbonic anhydrase (`1azm`) failed both. The holdout changed seed cohorts on the same two targets, so it was not independent family-level validation. Rejecting three severe corruption controls did not establish sensitivity to subtle losses.

The later real-model API exercise used unchanged stock code as reference, incumbent and challenger. All three roles failed the provisional fidelity checks; the final result was `reference_unstable_or_invalid`, so no promotion occurred. The engineering rejection behaved as intended, while the scientific rule was shown unsuitable. Detailed endpoint failure counts are in [the saved API results](../protocol-acceptance-20261204/results/endpoint-counts.json). Those counts share runs/reference samples and are not independent failure-rate observations.

The expanded 68-target analysis was not converted into a new permissive gate. It reports discrepancies, native error and perturbation sensitivity; it does not label every target a production fidelity pass/fail. Exact repeatability is a separate result and does not equal passing chemistry, accuracy or a competition rule.

**Repeatability versus experimental accuracy**

![Experimental structure comparison](figures/native-changes.png)

Each dot is the change in a target's mean receptor-aligned ligand RMSD against its mapped experimental structure. Positive means worse. The original/calibration panels use common seeds 101 and 203; the additional panel uses seed 101. Each seed produces five structures, and seeds/samples are not counted as independent targets.

Deterministic 200-step execution had median paired changes of −0.036 Å on calibration, −0.398 Å on the original holdout, and **+0.614 Å on the additional panel**, where 9/12 targets worsened and 3/12 improved. The independent panel's median target-mean native ligand error was 10.996 Å for stock and 12.570 Å for deterministic execution. These large absolute errors apply to this no-MSA/template workload; the difference of the two medians is not the paired effect.

Reduced-step controls improved some targets and worsened others. They are changed-compute controls, not universally known-bad predictions. A test that rejects them is not automatically a biological quality test. The development chemical checks also flag stock outputs: 18/60 structures in the independent common-seed comparison, versus 19/60, 18/60 and 29/60 for deterministic 200/100/20 steps. A zero-violation rule would reject the current reference, and those chemical limits themselves need calibration.

The resulting decision is to keep stock as the reference and leave production promotion disabled. A deterministic reference would require an explicit profile change and quality validation. Target-specific tolerances derived only from default repeats, or a distribution-level comparison, remain candidate approaches. Neither was validated before the stop. A nonsignificant difference does not establish equivalence; a rule needs practical margins, adequate replication, default false-rejection measurements and sensitivity to predefined degradation on independent cases. A small fidelity bonus was not approved or used to compensate for a failed gate.

**Timing and promotion decisions**

![Timing controls](figures/timing-controls.png)

All six timing trials completed: four calibration and two separately held-out validation trials, three repetitions per role and 54 fresh containers in total. Every role used unchanged stock code on the same three complexes. The calibration decision was saved before validation timings were opened.

| Timing result | Four calibration trials | Two validation trials |
|---|---:|---:|
| Challenger / incumbent median-time ratio | 0.99884–1.01008 | 0.99267–1.00938 |
| Largest within-role CV | 1.42% | 0.78% |
| Unchanged-code speed qualifications | 0/4 | 0/2 |

The provisional rule requires a median improvement greater than both 5% and 10 ms, every paired repetition faster, and timing CV no greater than 10%. The rule was retained unchanged, not fitted to the validation runs. Zero false qualifications in six trials on one host does not certify a low false-promotion rate. The 10% CV ceiling and 5% speed margin remain provisional.

Externally measured prediction time starts with hidden-input delivery and ends after complete output and process exit. It includes preprocessing, model execution, required output serialization and transport. Container/model preparation and public warm-up are separate. This prevents a submission from excluding expensive input-dependent work with its own timer. It is an end-to-end prediction interval, not CUDA forward-only time. The completed three-complex batches took about 84 seconds; preparation took about 41 seconds. Local Docker transport does not validate the noise or overhead of disposable EC2 workers over SSH.

See [complete timing results](../timing-20261204/complete/summary.json), [all timings](../timing-20261204/complete/measurements.csv), and the [frozen calibration decision](../timing-20261204/calibration-decision.json).

**Code delivered and evidence**

| Component | Implemented and exercised | Still needed before launch |
|---|---|---|
| Submission handling | Immutable bounded archives, traversal/symlink/bomb defenses, immediate durable queue, duplicate-event handling | Production load sizing; live service integration intentionally excluded |
| API and persistence | Scoped/revocable keys, PostgreSQL history, one S3-compatible store, validator API access, no sandbox service credentials | Deployment configuration and operating ownership |
| Competition state | Claims/leases, stale-worker fencing, idempotency, atomic incumbent promotion and complete failure history | Accepted fidelity and speed policy |
| Random draws | Versioned 4,091-case prepared pool; committed rules/cutoff/future block; derived cases and seeds; replay and no discretionary redraw | Independent production RPC providers and final signer/network configuration |
| Scoring | Symmetry/sample matching, protein/ligand/pocket/interface/diversity metrics, all 19 model arrays, chemistry diagnostics, corruption checks | Scientifically validated acceptance rule |
| Restricted containers | Non-root, read-only, dropped capabilities, no network, bounded processes/RAM/output/scratch, watchdogs and cleanup | Disposable-GPU acceptance; container restrictions alone are not a complete kernel boundary |
| Disposable worker adapter | Fresh EC2 instance per execution, pinned assets, metadata/egress restrictions, no IAM role, strict host identity, cleanup journal and reaper | Finish actual model lifecycle and GPU failure-isolation tests; improve preservation of original errors when cleanup also fails |
| Recovery and operations | Real PostgreSQL/S3/TLS recovery tests, key revocation, retention, monitoring, backup/restore, operational docs and CI templates | Activate CI with suitable credentials; final schedules/limits and topology-specific acceptance |

The successful real-model API cycle persisted **8,802 measurements**, nine output artifacts totaling **330,043,008 bytes**, and cleanup receipts. This is about 2.44 MB per scored structure including the full confidence arrays and protocol encoding, not coordinates alone. The complete backup held 43 objects plus database history and was independently restored on another host with checksum verification. Real integration tests covered duplicate requests, worker loss, stale attempts, concurrent promotion, outages, interrupted uploads, restart recovery and authorization. Overlapping test-suite counts are not additive.

The private-chain publication/recovery tests used actual signing and extrinsics, but two observer labels resolved to the same node. They do not establish independent production observers. A public dataset plus a future block makes the draw auditable and unknown before that block; it does not mathematically prevent guessing or precomputing a finite dataset.

Actual CPU VM tests exercised egress/DNS/metadata restrictions, host freshness, expiry and deletion. A100 development-container tests exercised CUDA backlog, child-process and OOM cleanup. The separate disposable-L4 model campaign **did not pass**: its first execution ended in `worker_quarantined` because deletion was not confirmed within the runner's wait window. Later provider checks confirmed deletion, and the API retained the initial failure plus a reconciliation receipt without changing the draw. No completed L4 model output was captured. The original execution failure was obscured by cleanup failure, and the nine-instance GPU isolation campaign was not run. These remain genuine blockers, not optional final polish.

**Stop, preservation and spending**

The goal was paused on user request. The A100 rental was removed and its dedicated provider key deleted. Both AWS campaigns reached cleanup completion; the remaining tagged instances were verified terminated, no campaign volumes or images remained, and the L4 capacity reservation was cancelled. [Cleanup receipt](cleanup-verification.json).

Provider-reported Lium charges are **$10.6661 total**, including the earlier rental. That statement ends about 41 seconds before removal, so final settlement may differ slightly. AWS charges are not settled; its $35 campaign envelope is a bound, not a measured bill. The original $100 cumulative cap was retained. [Spending record](spending-at-stop.json).

The main study, independent panel and final timing archives were copied locally and checksum-verified before resource deletion. The previously verified full real-model database/object backup and its independent restore are preserved. A final extra dump of the disposable test database was not obtained after the connection timed out; the later failed-attempt and reconciliation histories are saved separately. Do not describe an empty failed dump as a backup.

Automatic approval review rejected an external public-IP lookup during diagnosis of that final backup connection, citing metadata disclosure. No workaround was attempted. Existing verified backups and saved histories were used for this handoff.

Reproduce review plots without running inference:

```sh
uv run --group research python scripts/plot_validation.py --output benchmarks/organizer-20261204/figures
uv run --group research python benchmarks/organizer-20261204/render_review.py
```

The figure and review manifests bind source files and outputs. The project is ready for code/data review; deployment remains paused pending the scientific and disposable-GPU acceptance work above.
