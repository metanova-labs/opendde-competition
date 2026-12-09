# Launch acceptance record

**Implementation is complete enough for the final real-model rehearsal; launch acceptance is still in progress.** The upload, credit, review, queue, restricted execution, persistence and promotion path has run end to end. The [bounded 24-complex confirmation](../benchmarks/launch-20261208/confirmation-interface/README.md) of version 3 is complete: all ten eligible stock replays passed and all 270 required corruptions were rejected, but reference coverage was 10/24 against a required 50%. The original report remains failed and numerical approval remains pending. The final rehearsal, preservation and resource cleanup must finish before a core-readiness claim. No live Nova Services configuration, real participant balance, public release or rewards have changed.

## Buildout

| Requirement | Executed evidence | Remaining acceptance |
| --- | --- | --- |
| Shared upload and credits | Three real test-credit-funded uploads, three retries, exactly three debits; explicit `competition: "opendde"`, immutable archives and separate bucket; 11 upload and 60 Blueprint credit checks | Rehearse the final fidelity contract; real payment-provider calls remain untested |
| Durable queue and worker | Three real jobs persisted; completed work was not claimed again; killed-worker and delivery-outage tests retained the draw and prevented duplicate charges | Final campaign and cleanup receipts |
| Exact-package review | Pending/held packages cannot run; digest-bound approval, concurrent/stale decisions and completed-history behavior tested | Hosted Claude account/connector setup and an actual remote routine run require the user; rehearsal uses the normal API for explicit test approval |
| Auditable challenge | Three first future-block draws from the 10,412-case pool, covering 45 distinct complexes; no discretionary redraw; receipts retained | Retain equivalent final-contract receipts |
| Hidden-input timing | External timer from input delivery through complete output and exit; exact N5 reference warm-up study completed; unchanged-stock timing controls had no false promotion | Final-contract timing comparison |
| Isolation | Fresh non-root containers, no network, read-only mounts, resource/output limits; six Docker boundary checks and 11 CUDA cleanup probes passed | Retain cleanup receipts for final executions; these checks do not establish immunity to kernel or GPU-driver exploits |
| Durable results and atomic promotion | Real promotion and inconclusive outcomes persisted; 37 result artifacts retrieved through the authenticated API and checksum verified | Final-contract assessment and user-facing readback |
| Recovery and backup | Both prior real-model campaigns restored both databases and every object; restored API history and artifact readbacks verified | Final campaign backup, exact prepared-input and native-reference API readback, then test-resource cleanup |
| Deployable code | Final production source passed 271 Linux/core checks and 149 API checks; two explicit API opt-ins skipped; API image passed non-root/read-only health and authentication checks | Final acceptance and private-branch review; GitHub workflow activation and deployment configuration remain rollout work |
| Budget | $300 cumulative cap; reported charges separated from cloud/storage reserves; GPU rental has an expiry | Final cost accounting, temporary-key/credit cleanup and GPU release |

The [first real-model rehearsal](../benchmarks/launch-20261208/launch-e2e/README.md) recorded a promotion, insufficient default coverage and an incumbent fidelity failure. All fifteen executions were retained and cleaned. Its strict control suite did not pass. A separate known-case slower control passed. The final rehearsal must preserve its first outcomes too; it must not redraw until it obtains preferred results.

## Fidelity and timing

The product is one usable protein–ligand prediction with the required outputs, delivered faster. The [version 3 evaluator](single-evaluation.md) checks chemical validity, protein and ligand structure, and required outputs. Bounded default-only calibration determines eligibility; the pinned experimental alternative prevents rejection solely because an accurate pose differs from a stable but inaccurate default. The challenger must pass and beat the eligible incumbent by both 10% and one second. Incumbent failure or insufficient reference coverage is inconclusive, not automatic promotion.

Two measured counterexamples drove the last corrections: the stock 5SOQ pose was 0.484 Å from experiment while default references were 4.438–4.553 Å away; a 4Q5M replay improved experimental pose and contacts but failed default contact agreement. Sparse-contact controls also exposed dilution by large protein blocks. These are saved-data findings, not grounds to discard their original failures. [The contact investigation](../benchmarks/launch-20261208/contact-acceptance/README.md) preserves the reasoning, controls and all superseded results.

Final production-code replay on the three existing 72-case panels agrees on **4,104 comparisons**, rejects **912 interface corruption controls**, and accepts **65/68, 79/82 and 76/78** eligible stock replays. Default-only eligibility is **34/72, 41/72 and 39/72**. These panels are exploratory for the final correction. Their unequal coverage and remaining stock failures matter: per-case acceptance is not a guarantee that an entire random batch will qualify.

At the user's request, the fourth 72-case study stopped safely after eleven completed calls. The completed confirmation used its first 24 preselected cases and one stock replay per case, with no outcome-based selection or scoring-bound change. Ten calls were reused; fourteen new model starts completed instead of the 73 remaining in the original schedule. The paired timing evidence is reused only after exact package, source, runtime and limit checks. Current timing health passed in all four batches. This is a smaller confirmation, not completion of the abandoned extension or proof of biological accuracy.

The [zero/one/five warm-up experiment](../benchmarks/launch-20261208/warmup-ranked/README.md) measured median total times of **95.57/100.42/101.15 seconds** with prediction CVs below 1.8%. No mandatory warm-up is required. Optional input-independent warm-up reduces first-use overhead inside the scored interval but increases total cost; setup, prediction and total time remain separate. The real delayed-incumbent control was beaten at 111.235 versus 162.270 seconds, and the slower control was rejected at 128.132 versus 85.194 seconds. These are controlled timing tests, not model-optimization claims.

## Explicit launch limitations

- **Population reliability:** stable defaults are not proof of biological accuracy. Reference coverage and whole-batch stock acceptance remain limited. Preserve exclusions and inconclusive outcomes; investigate repeated incumbent failures before accepting further paid work.
- **Public-case caching:** the 10,412-case public pool is precomputable. The measured extrapolation is approximately $59 of prediction rental and 15.35 GB for full outputs; this is affordable, not a computational defense. The cache prohibition, 128 MiB submission limit and exact-package review are required mitigations. Partial or quantized answer caches remain unmeasured.
- **External setup:** hosted reviewer authorization/connection and a real routine run require user setup. Real payment-provider calls have not been tested. Neither is included in the core rehearsal claim.
- **Release:** branches remain private. Live rollout requires review and operator configuration. Multi-GPU scheduling, automatic rentals, public package sharing, rewards and dashboards remain deferred.

Use the [competition rules](rules.md), [worker operations](operations.md), [submission protocol](submission-protocol.md) and [hosted review assignment](hosted-review.md). The [evidence index](../benchmarks/launch-20261208/README.md) retains measured results, failed studies, source identities and forecasts with their original scope.

Review branches: [evaluator](https://github.com/metanova-labs/opendde-competition/pull/1), [competition API](https://github.com/metanova-labs/opendde-competition-api/pull/1), [shared submission API](https://github.com/metanova-labs/submission-api/pull/3).
