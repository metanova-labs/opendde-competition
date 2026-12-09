# Experimental-reference validation

This is the third untouched 72-complex panel, validating evaluator `single-structure-v2`. It excludes all 284 previously observed cases and their PLINDER protein and ligand clusters; the selected cases also have distinct clusters from one another, with 24 small, 24 medium and 24 large complexes. The [selection](selection.json) uses the same deterministic release-pool sampler. No inference outcome or experimental accuracy influenced selection.

The [frozen plan](plan.json) changes only structural acceptance: a candidate may meet the existing floor against experiment when it does not agree with default. Default-only eligibility, reference generation, all required output/chemical checks, numerical floors/caps, speed margins and validation criteria are unchanged. The same chemistry-aware five-sample stock reference and separate unchanged-stock replay package are reused. Neither the previous failed gate nor the more accurate 5SOQ counterexample is erased.

The [freeze receipt](freeze-receipt.json) was created at 02:53:55 UTC on December 9 before any predictions. Every scientific source hash matches the committed implementation. [Input-only validation](experimental-pool-preflight.json) checked all 10,412 pool reference mappings without failures; the complete experimental source hash is frozen in this study. Native references stay outside submission inputs.

There are 84 fresh executions: twelve six-complex batches, five calibration calls and two independent stock replays per batch. That is 504 returned answers from 2,520 internal stock candidates. Fourth/fifth calls on already eligible cases remain research diagnostics, not extra required production calls. No warm-up prediction is mandatory. The prior study took about 3 hours 51 minutes; that is a planning comparison, not this study's measured duration.

The precommitted point criteria remain at least 50% overall reference coverage, one third within each stratum, 95% admissible-stock acceptance, 90% all-stock acceptance, 95% required-damage rejection, 95% stable timing batches and zero unchanged-stock speed qualifications. These are engineering release criteria, not population confidence guarantees. All exclusions, failed answers and boundary controls will be retained. No threshold will be refitted after observing this panel.

The production implementation matched all 2,186 [saved exploratory decisions](../native-acceptance/README.md), passed 253 Linux/Docker checks and 144 API checks, plus a supplemental missing-reference rejection test. The [updated API image](api-image-results.json) started non-root/read-only, passed health checks and denied unauthenticated state access. These tests do not replace the fresh numerical study or the subsequent real-model upload rehearsal.

Status at this commit: frozen and verified, inference not started. Collection and analysis must preserve this exact plan and source; a passing report alone does not authorize live rollout.
