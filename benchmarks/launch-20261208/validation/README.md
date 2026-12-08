# Frozen single-answer validation

This 72-complex panel was selected from the completed 10,412-case release pool before any of its predictions ran. There are 24 cases per protein-size stratum. All 96 previously inferred cases and their PLINDER protein/ligand clusters are excluded; the selected cases also have distinct clusters. The deterministic selection was independently replayed before committing this record. The earlier reserved ColabFold panel remains unrun and is not relabeled as this study.

The [plan](plan.json), [selection](selection.json), [candidate gate](gate.json) and [freeze receipt](freeze-receipt.json) bind the inputs, source, environment, reference package, seeds and acceptance criteria. The gate is identical to the precommitted candidate. Numerical libraries in this runtime are recorded in the plan; a different environment cannot silently reuse its eventual approval.

The schedule contains 84 fresh containers: twelve six-complex batches, each with five potential default-calibration calls and two independent unchanged-stock replays. Each call returns one stock-ranked answer per complex, giving 504 retained answers from 2,520 internal stock candidates. Fourth/fifth default calls are research diagnostics when the first three already qualify; competitors do not need ensembles or repeated predictions in the competition. No prediction warm-up is required.

Status at this commit: preparation and freeze verified; no validation prediction has started. Completion, observed failures, controls, timing and acceptance will be recorded separately. Do not infer scientific approval from this plan.
