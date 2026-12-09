# Real single-answer workflow rehearsal

Ran from **2026-12-08 23:08 to 2026-12-09 01:08 UTC** on the existing bounded A100 workspace. The complete real workflow produced one promotion and two conservative non-promotions. **The intended strict control suite did not pass.** The [read-only audit](campaign-audit.json) verifies the actual records without substituting outcomes. The live Nova Services deployment and participant balances remain untouched.

The separate v38 source snapshot retains every frozen v2 scientific source hash and adds completion/no-rerun assertions to the staging harness. It requires the accepted independent validation report and verified backups of the release pool and validation predictions before starting. The supervisor stops at 08:30 UTC on December 9, leaving preservation time before the existing rental expiry.

Three organizer-generated submissions use the normal signed upload, test-credit debit, private immutable storage, delivery, exact-package review approval, PostgreSQL queue and continuously polling GPU worker. The challenge comes from a future finalized public Finney block and the full 10,412-case pool. The reference, incumbent and challenger run real inference with one returned answer per selected complex and external timing. The controls are unchanged stock, stock with an artificial input-dependent delay, and stock with a 20 Å ligand displacement.

The initial delayed incumbent is a promotion-control fixture, not an optimization result. The rehearsal expects valid faster promotion, slower rejection and damaged-output rejection, then verifies durable results and that a fresh authenticated claim cannot rerun completed jobs. It preserves the first outcomes; an unexpected result is a failure to investigate, not permission to redraw until it passes.

Test credits and the generated hotkey's ownership lookup are fixtures. Real signatures, the credit ledger/debit, upload, storage, queue, approved-state transition, blockchain draw and model execution are exercised. Hosted Claude approval and real payment-provider calls remain unverified. Backup/restore, artifact retrieval, test-key/credit cleanup and final cost/resource reconciliation follow the completed run.

During the first execution, a [harness bookkeeping error](harness-counter-correction.json) was identified before any decision: contract activation had already advanced the generation to one, so a final promotion must be checked relative to that initial value. The local harness now records and compares the initial generation; the read-only audit verified the actual one-to-two transition. The frozen v38 process was unchanged. It exited earlier at another harness assertion that incorrectly required competitor runs after insufficient reference coverage. The [corrected checker](harness-coverage-check.json) accepted the two complete real histories and rejected four in-memory metadata corruptions. These corrections do not turn unmet controls into passes.

## First observed decisions

At 00:46 UTC on December 9, the first two immutable submissions had finished:

- **Unchanged stock: promoted over the delayed fixture.** Ten of fourteen drawn cases qualified after three default calls; seven were selected. Both competitors passed fidelity. External prediction took 162.270 seconds for the delayed incumbent and 111.235 seconds for the stock challenger, a 1.459× speedup. Default timing CV was 0.97%; all five executions have cleanup receipts. Generation advanced from one to two. This is a timing-control result, not a model optimization.
- **Delayed stock: reference coverage insufficient.** Only three of fifteen drawn cases qualified after the five-call cap. No incumbent or challenger execution occurred, and no promotion occurred. All five default executions completed with cleanup. Their prediction intervals were 315.638, 316.800, 315.438, 281.477 and 281.067 seconds; the final two calls covered only the twelve unresolved cases. This is an inconclusive reference, not a slower-submission rejection or a participant fidelity failure.

- **Displaced ligand: incumbent ineligible.** Nine of sixteen cases qualified after three calls; eight were selected. The unchanged incumbent failed the ligand check on 5SOQ (4.427 Å against 2 Å). Every required output metric and protein check passed. The deliberately displaced challenger failed ligand placement on all eight cases (19.737–20.232 Å), so the damage was detected. Because incumbent failure takes precedence, the final outcome was `incumbent_ineligible`, not the expected `challenger_fidelity_failed`. No promotion occurred.

### Material fidelity counterexample

The subsequent [saved-prediction native comparison](native-failure-diagnostic.json) shows that the rejected 5SOQ incumbent was **more accurate**, not degraded: its pocket-aligned experimental ligand error was **0.484 Å**, versus **4.438–4.553 Å** for all three default references. The protein errors were similar (about 0.73 Å). Thus stable agreement among default outputs excluded a substantially better pose. The deliberately shifted challenger was 22.679 Å from the experimental pose. Atom mapping and alignment conventions are recorded in the diagnostic; no predictions were rerun and no exception was added to the frozen gate.

![Experimental comparison of the rejected pose](native-counterexample.png)

This is a concrete mismatch with the product objective, beyond an abstract warning that stability is not accuracy. The existing numerical validation remains a valid record of its precommitted criteria, but it does not justify claiming the fidelity policy is production-ready. Reuse saved predictions to evaluate a small structural quality rule against experimental evidence, while retaining required outputs, chemical validity, default-based calibration and untouched validation. Any replacement policy must be frozen and independently tested; the first full-pool outcome must remain unchanged.

All three paid uploads and their three transport retries produced exactly three debits; seven of ten test credits remained. Four exact-package approvals included the initial fixture incumbent. All fifteen executions were saved and cleaned, thirty-seven prediction/assessment/log artifacts were retrieved through the authenticated API and verified by SHA-256, and a fresh authenticated claim returned no job. The reviewer key was revoked. Backup/restore has passed; final resource cleanup remains pending.

The [measured summary](observed-outcomes.json) contains **45 distinct drawn complexes, 189 returned answers and 945 internal stock candidates**. Total recorded prediction time was 3,676.1 seconds and setup 424.4 seconds. Full rehearsal elapsed time was 7,218.0 seconds, including 2,860.6 seconds of one-time initialization before the first queued upload: input preflight, full-pool registration and service setup. That initialization is not scored inference and is not repeated for each production submission.

![Observed full-pool outcomes](observed-outcomes.png)

The original strict rehearsal expected every control to reach an interpretable competition decision. Its failure and all first outcomes remain preserved. The separately [frozen focused follow-up](targeted-controls/plan.json) uses every one of the 42 previously default-eligible validation cases, including 2PQL, to exercise only the missing slower-control path. The real damaged-output assessment is reused. This known-case test is not a new holdout or a substitute for full-pool reliability evidence; its isolated contract is deliberately unapproved for promotion.

### Recovery and preservation

The [restore evidence](preservation/verification.json) verifies both databases and all **10,473 objects (53.34 GB)** for the full-pool campaign, plus both databases and 65 objects for the focused follow-up. Normal authenticated API handlers against the separate restored PostgreSQL databases and real TLS object storage reproduced all four saved histories and verified 80 artifact readbacks. Read-only keys could not claim work and were revoked. These are recovery drills, not a deployed production failover; restoring upload intake into differently named buckets requires explicit bucket remapping.

Private local archives preserve database dumps, test packages and non-pool evidence, with every archive member verified. All 10,412 omitted public-pool objects were reconstructed byte-for-byte from the independently backed-up pool before compaction. Two earlier closed fixture campaigns also received verified database/object backups. Generated predictions and run receipts are separately verified in the approved encrypted, expiring research bucket; no database dump, source, credential or participant archive was sent there.
