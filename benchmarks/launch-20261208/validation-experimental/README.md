# Experimental-reference validation

This is the third untouched 72-complex panel, validating evaluator `single-structure-v2`. It excludes all 284 previously observed cases and their PLINDER protein and ligand clusters; the selected cases also have distinct clusters from one another, with 24 small, 24 medium and 24 large complexes. The [selection](selection.json) uses the same deterministic release-pool sampler. No inference outcome or experimental accuracy influenced selection.

The [frozen plan](plan.json) changes only structural acceptance: a candidate may meet the existing floor against experiment when it does not agree with default. Default-only eligibility, reference generation, all required output/chemical checks, numerical floors/caps, speed margins and validation criteria are unchanged. The same chemistry-aware five-sample stock reference and separate unchanged-stock replay package are reused. Neither the previous failed gate nor the more accurate 5SOQ counterexample is erased.

The [freeze receipt](freeze-receipt.json) was created at 02:53:55 UTC on December 9 before any predictions. Every scientific source hash matches the committed implementation. [Input-only validation](experimental-pool-preflight.json) checked all 10,412 pool reference mappings without failures; the complete experimental source hash is frozen in this study. Native references stay outside submission inputs.

There are 84 fresh executions: twelve six-complex batches, five calibration calls and two independent stock replays per batch. That is 504 returned answers from 2,520 internal stock candidates. Fourth/fifth calls on already eligible cases remain research diagnostics, not extra required production calls. No warm-up prediction is mandatory. Collection took 3 hours 48 minutes 2 seconds, followed by 3 minutes 38 seconds of analysis.

The precommitted point criteria remain at least 50% overall reference coverage, one third within each stratum, 95% admissible-stock acceptance, 90% all-stock acceptance, 95% required-damage rejection, 95% stable timing batches and zero unchanged-stock speed qualifications. These are engineering release criteria, not population confidence guarantees. All exclusions, failed answers and boundary controls are retained. No threshold will be refitted after observing this panel.

The production implementation matched all 2,186 [saved exploratory decisions](../native-acceptance/README.md), passed 253 Linux/Docker checks and 144 API checks, plus a supplemental missing-reference rejection test. The [updated API image](api-image-results.json) started non-root/read-only, passed health checks and denied unauthenticated state access. These tests do not replace the fresh numerical study or the subsequent real-model upload rehearsal.

The [execution receipt](execution.json) records collection from 02:56:48 to 06:44:50 UTC on December 9; analysis finished at 06:48:28. The unchanged [full report](results/report.json.gz) passed every precommitted point criterion. This is not a claim of production readiness.

| Endpoint | Measured result |
| --- | --- |
| Eligible references | 40/72 (55.6%); small 14/24, medium 17/24, large 9/24 |
| Stock replay acceptance | 77/80 (96.25%); all 80 chemically admissible |
| Both replays accepted on a case | 37/40 (92.5%); the two answers per case are dependent observations |
| Required corruption rejection | 920/920, 23 controls per eligible case |
| Identity and rigid-body controls | 40/40 each accepted |
| 2 Å ligand-shift boundary diagnostic | 35/40 accepted; not a required negative control |
| Stable timing | 12/12 batches; maximum default CV 3.29%; no unchanged-stock speed qualifications |

### Failure inspection

The [three failed replays](results/failure-review.json) remain failures of this frozen rule. Two exceeded the protein RMSD limits: 8QIY at 1.527 Å against 1.192 Å, and 6S7M at 2.440 Å against 2.226 Å. Experimental protein errors did not meet the independent 1 Å floor.

**4Q5M exposes a remaining product mismatch.** Its first stock replay has a chemically valid experimental ligand error of 0.896 Å under the acceptance witness, while the three eligible default poses have native diagnostic errors of 10.97–11.01 Å. The structural experimental alternative accepts the better pose, but the replay fails only `contact_probs`: disagreement 0.2065 against a 0.05 limit. The separate historical native diagnostic finds 0.275 Å under another valid symmetry; it must not be confused with the acceptance witness. A fourth research-only default also finds an accurate pose, but production stops calibration when the first three qualify; that extra call cannot be selected after seeing a challenger fail.

This is a reason to investigate required-output semantics before final launch, not to erase the passing numerical study or silently widen its thresholds. Repeatability and passing corruption controls do not establish biological accuracy. The native-accuracy alternative was used on two of 80 replay answers: 6LO0 passes; 4Q5M still fails its contact endpoint.

![Default variation by endpoint](results/endpoint-variation.png)
![Native agreement and replay outcomes](results/structure-and-replays.png)
![Externally measured timing](results/timing.png)

### Preservation

All 84 output files, receipts, selected public inputs, frozen plan, analysis, and execution records are preserved in the [data-only archive](results/archive-files.json): 264 files, 922,920,960 bytes. The [manifest](results/archive-manifest.json) and [server checksum verification](results/archive-receipt.json) identify the private encrypted research backup with the approved 30-day retention. It contains no code, credentials, databases or participant packages. The full report SHA-256 is `afc03084b2793b2ed28f671385c33965d8d2a737b4ecddb4f661b790eaeffdb2`.
