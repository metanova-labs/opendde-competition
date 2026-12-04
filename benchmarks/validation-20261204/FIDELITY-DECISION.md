# Fidelity decision still open

Stock OpenDDE remains the reference. No production cutoff, variance multiplier, equivalence margin or fidelity bonus has been approved. The completed study demonstrates why the original single-ensemble rule fails; it does not establish that an ensemble rule cannot work.

## What the evidence supports

Same-seed stock outputs differed on every one of 68 tested targets, despite identical prepared inputs and traced random draws in the diagnostic cases. Deterministic runtime settings reproduced all captured arrays within and across the tested A100 processes. Those settings also changed predictions relative to stock. Experimental ligand error worsened on nine of twelve independently screened targets in the common-seed comparison, with a median paired increase of 0.614 Å. That small panel does not establish biological equivalence or inferiority at a prespecified margin.

Reference variation is target-dependent. A tolerance based only on reference repeats is preferable to one fitted to challenger results, but it still needs enough independent repetitions and validation of false rejection and degradation sensitivity. The existing perturbation study measures responses to known changes; it did not test a frozen acceptance rule or estimate that rule's power.

## Distribution comparisons

An ensemble discrepancy such as maximum mean discrepancy can compare distributions rather than pairing each prediction with one stochastic draw. That is a candidate method, not a validated competition gate. Kernel and scale choices, atom/chain symmetries, endpoint weighting and the experimental unit must be fixed before validation. [Gretton et al., A Kernel Two-Sample Test](https://www.jmlr.org/papers/v13/gretton12a.html).

A nonsignificant difference does not demonstrate equivalence. A qualifying rule needs a stated practically acceptable discrepancy and an uncertainty bound inside it, with an explicit inconclusive outcome when the data are insufficient. Merely making a two-sample p-value exceed 0.05 would reward low statistical power. [Lakens, Equivalence Tests](https://doi.org/10.1177/1948550617697177).

Conservatively treating each five-sample inference call as one independent experimental unit, three calls per side give only `choose(6,3) = 20` unpaired label assignments. A symmetric discrepancy gives the same value after swapping the two groups, so its smallest exact permutation p-value is at least `2/20 = 0.1`. Such a test cannot reject at 5%, even for separated groups. With seed-paired sign permutations there are only eight assignments and a symmetric statistic has a minimum of `2/8 = 0.25`. These are combinatorial limits, not measured error rates. Treating the five samples as independent requires establishing that assumption rather than multiplying the replication count by five.

## Conditions for a stock-reference rule

1. Keep stock settings and commit the statistical unit, reference replication, endpoint transformations and practical margins before another validation panel is opened.
2. Learn target-specific scale only from default predictions. Never enlarge it in response to a challenger or retry a revealed challenge with fresh randomness.
3. Cover structure, ligand pose, interface, diversity, all required confidence arrays and chemistry. An average confidence or RMSD alone permits losses in individual endpoints to disappear in aggregation.
4. Measure default false rejection and detection of prespecified graded corruptions on independently selected complexes. Report intervals using independent targets/runs, not atoms or shared-reference comparisons as independent observations.
5. Use an inconclusive result when reference instability or sample size prevents a defensible conclusion. A confidence-based speed bonus cannot compensate for failing the required fidelity gate.

An alternative is an explicitly versioned deterministic reference profile. It would still use the default model/checkpoint but would change the execution configuration and must be presented as that choice. It needs matched-hardware acceptance on disposable machines and a documented quality objective. Exact repeatability alone is insufficient to silently replace the current stock reference or assert preserved biological accuracy.

The implementation can store and enforce a newly validated contract without changing its queue, sandbox or audit architecture. The outstanding work is scientific policy validation, not a missing database field or a reason to deploy with permissive placeholder thresholds.
