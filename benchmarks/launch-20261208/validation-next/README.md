# Next independent validation reservation

The [reservation](reservation.json) fixes 72 new cases before reading the 22-case chemistry-ranking diagnostic. It uses the unchanged deterministic release-pool selector, with 24 cases in each size stratum. All 168 previously inferred cases and their PLINDER protein and ligand clusters are excluded; the new cases also have distinct clusters from one another.

The initial reservation preceded the ranking diagnostic results. The failed first validation remains preserved. Do not substitute cases based on subsequent model behavior.

The subsequent [candidate gate](gate.json) changes only reference output selection: choose the highest-ranked chemically valid stock candidate, retaining the invalid stock answer when none qualifies. The completed [known-case diagnostic](../chemical-ranking/README.md) motivates this change. Protein/ligand/metric limits, eligibility rules, timing margin and validation acceptance criteria are unchanged.

**Frozen before inference:** [plan](plan.json), [prepared selection](selection.json) and [freeze receipt](freeze-receipt.json). All science-source hashes match the committed implementation; the numerical environment matches v1. The reference archive passed the [real adapter check](../chemical-ranking/adapter/README.md), and its source revision passed [245 Linux/Docker core checks and 142 API checks](../runtime-tests/selection-v37/README.md). The validation has not yet approved the candidate.

The schedule retains twelve six-case batches, seven calls each: three/five default calibration calls and two independent replay calls, for 84 fresh containers and 504 retained answers from 2,520 internal stock candidates. Replays use the same chemistry-aware stock selection, with a separately frozen package. Every failure and exclusion must remain in the analysis. The earlier three/five-call rule, numerical tolerances and release acceptance criteria are byte-for-byte equivalent in meaning; fourth/fifth calls on already eligible targets remain research diagnostics. No warm-up is required.

The frozen study started at 19:12 UTC on December 8 after verifying the pushed freeze commit. Its [execution receipt](execution.json) records bounded collection and follow-up analysis. This is a start receipt, not a completed or passing result. Final end-to-end acceptance remains gated on the complete report.
