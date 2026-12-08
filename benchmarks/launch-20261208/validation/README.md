# Frozen single-answer validation

This 72-complex panel was selected from the completed 10,412-case release pool before any of its predictions ran. There are 24 cases per protein-size stratum. All 96 previously inferred cases and their PLINDER protein/ligand clusters are excluded; the selected cases also have distinct clusters. The deterministic selection was independently replayed before committing this record. The earlier reserved ColabFold panel remains unrun and is not relabeled as this study.

The [plan](plan.json), [selection](selection.json), [candidate gate](gate.json) and [freeze receipt](freeze-receipt.json) bind the inputs, source, environment, reference package, seeds and acceptance criteria. The gate is identical to the precommitted candidate. Numerical libraries in this runtime are recorded in the plan; a different environment cannot silently reuse its eventual approval.

The schedule contains 84 fresh containers: twelve six-complex batches, each with five potential default-calibration calls and two independent unchanged-stock replays. Each call returns one stock-ranked answer per complex, giving 504 retained answers from 2,520 internal stock candidates. Fourth/fifth default calls are research diagnostics when the first three already qualify; competitors do not need ensembles or repeated predictions in the competition. No prediction warm-up is required.

**Completed: the frozen rule failed validation.** All 84 executions completed with verified cleanup. The unchanged [report](results/report.json) records 35/72 eligible references (48.6%, below the required 50%). Coverage was 12/24 small, 17/24 medium and 6/24 large; large cases failed the required one-third coverage. No threshold or exclusion was changed during collection.

Among eligible cases, 67/70 independent stock replays passed (95.7%); 32/35 complexes passed both replays. All 70 were chemically admissible. Failures were protein RMSD for 2Z60 (4.452 Å against 1.632 Å) and 3PVF (1.093 Å against 1 Å), and ligand RMSD for 3S0B (2.641 Å against 2 Å). All 19 required metric differences stayed within their limits in those three comparisons. Replays from the same complex are dependent; 70 predictions are not 70 independent complexes.

Identical and rigidly transformed answers passed on all 35 eligible cases. Every required damaged-output control was rejected on all 35: 5/20 Å ligand shifts, collapsed ligand, noisy protein and corruption of each required metric. The 2 Å shift was a boundary diagnostic, not a required rejection. All twelve timing comparisons were stable and none promoted unchanged stock. Summed external prediction time was 10,806.1 seconds; setup was 2,316.2 seconds. These are measured intervals, not a forecast for a complete production evaluation.

The [post-validation diagnosis](results/diagnosis.json) separates chemical failures from unstable structure. Sixteen exclusions lacked four chemically valid calls: three small, three medium and ten large. The other 21 lacked a compatible four-call cluster, predominantly due to protein or ligand variation. All mapped experimental stereocenters agree with the input handedness constraints. This checks the constraint direction; it does not establish that the model's structures are biologically correct.

An exploratory three-support rule, with identical candidate tolerances and chemistry requirements, qualified 40 cases but accepted only 75/80 stock replays. It is **not approved** and does not replace the frozen result. Further development must preserve this failure and use a new untouched panel for any revised rule.

- [Endpoint variation](results/endpoint-variation.png): maximum default pair discrepancy divided by half the endpoint cap, **not statistical variance**; all 3/5 calibration calls are shown, including outliers excluded from an eligible subset.
- [Structures and replays](results/structure-and-replays.png): symmetry-aware ligand distance after pocket alignment, with native structure used only as a diagnostic. Three eligible cases still have median native ligand RMSD above 2 Å; stability does not prove accuracy.
- [Timing](results/timing.png): external elapsed time from input delivery through complete output and exit; three default calls per stability estimate and one call per replay.

Full predictions, inputs, logs and receipts are preserved separately from this compact report. This record is evidence of a failed release candidate, not production approval.
