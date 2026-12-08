# Next independent validation reservation

The [reservation](reservation.json) fixes 72 new cases before reading the 22-case chemistry-ranking diagnostic. It uses the unchanged deterministic release-pool selector, with 24 cases in each size stratum. All 168 previously inferred cases and their PLINDER protein and ligand clusters are excluded; the new cases also have distinct clusters from one another.

This is an input-only reservation, not a revised policy, a complete experimental freeze or a validation result. No predictions have run on these cases. Any revised reference must first be justified, tested and frozen with the full inputs, packages, numerical environment, schedule and acceptance criteria. The failed first validation remains preserved. Do not substitute cases based on subsequent model behavior.

The subsequent [candidate gate](gate.json) changes only reference output selection: choose the highest-ranked chemically valid stock candidate, retaining the invalid stock answer when none qualifies. The completed [known-case diagnostic](../chemical-ranking/README.md) motivates this change. Protein/ligand/metric limits, eligibility rules, timing margin and validation acceptance criteria are unchanged. The candidate still needs its real adapter check and full pre-inference freeze; it is not approved.
