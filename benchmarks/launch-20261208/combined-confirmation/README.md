# One combined launch confirmation

Frozen before inference at **2026-12-09 11:57:42 UTC**. Completed with **numerical acceptance failed** and **no promotion**. The first outcome is retained; no redraw or inference retry followed it.

## Measured outcome

Seven executions completed and cleaned in **52 minutes 46.5 seconds**. The frozen CPU analysis then took **3 minutes 56.8 seconds**. Three default batches covered all 24 cases; two additional batches covered only the 17 unresolved cases. Incumbent and challenger each predicted the 12 eligible cases once. This produced **130 returned answers / 650 internal stock candidates**, with no warm-up predictions. This measured duration includes preparation, inference, transfer and worker processing; it is not pure GPU kernel time.

The measured split is **46 minutes 56.2 seconds input-to-exit**, **3 minutes 18.0 seconds preparation**, and **2 minutes 32.3 seconds other orchestration**. Removing loading alone would save little relative to reducing unnecessary default calls. The long abandoned repeat campaign was not resumed; this one upload supplied both current-code and numerical evidence.

Default-only eligibility was **12/24**, including **4/8 in every size stratum**. **22/24** competitor answers passed, but this missed the frozen **95% chemically admissible stock acceptance** criterion. Both failures were the same complex, **7B02**; the two role executions share seed metadata and are not independent population samples. All **324 required damage controls** were rejected. Exact-copy and rigid-transform controls passed. Timing health passed, with **1.25%** CV over the first three default batches. The twelve historical paired timing controls were reused under the frozen provenance checks.

7B02's structures passed: incumbent/challenger protein RMSD was **1.192/1.198 Å** against a **3 Å** cap; pocket-aligned ligand RMSD was **0.283/0.893 Å** against **2 Å**. The failures were atom/chain pLDDT errors of approximately **0.1016/0.1009** against **0.1**, and contact-probability errors **0.0727/0.0704** against the default-calibrated **0.06615**. Chemical validity passed. These are the stored best joint matches, not independently chosen favorable references per endpoint. Default agreement does not establish biological accuracy: the same poses are about **34.7 Å** from the pinned experimental ligand reference under the evaluator's pocket alignment.

The challenger was faster (**254.88 vs 370.65 seconds**) than the deliberately delayed stock incumbent, but neither passed fidelity. The persisted outcome was `incumbent_ineligible`; generation remained unchanged. The strict faster-control expectation therefore failed. The software did not crash or bypass the gate.

The normal upload path recorded **one debit**, one duplicate without another charge, exact-package review, seven cleaned executions, durable results and no repeat claim of completed work. Both databases and every stored object were restored and verified; authenticated restore readback checked **30 artifacts**, including prepared input and experimental reference. The complete **246,139,340-byte private backup** was verified locally, including all **150 members**. It was not uploaded to research storage. A separate **232,345,600-byte data-only archive** passed S3 checksum/encryption verification. See `integration-audit.json`, `outcome.json`, the compressed original reports and backup receipts.

![Default variation by endpoint and complex](plots/endpoint-variation.png)

![Structural variation and competitor outcomes](plots/structure-and-replays.png)

![Current timing health and reused paired controls](plots/timing.png)

## Frozen design

- Pool: all 48 remaining cases from batches 4–11 of the stopped frozen parent study, 16 per size stratum. The audit finds no overlap with 311 previously executed case identities across 378 saved starts and real-model histories. No case was removed based on a prediction outcome.
- Normal public-block selection draws 24 cases, eight per stratum. The ordinary worker qualifies references using three calls, at most five. It selects 12 cases under the existing reserve rule, then runs the stock incumbent and one uploaded stock challenger once each. The incumbent has the existing input-dependent delay control. Maximum: seven executions, no mandatory warm-up.
- One real test-credit-funded upload, exact-package approval through the normal review state, PostgreSQL queue and persistent worker. Test-contract approval remains explicit; hosted review and real payment-provider calls are not represented as tested. Live services remain untouched.
- The committed analyzer independently reconstructs default eligibility and both competitor assessments from the authenticated saved artifacts. It applies the existing damage controls and original acceptance criteria, reusing twelve prior paired timing controls under exact source/model/runtime/resource bindings. Unselected eligible reserves are not counted as stock successes.
- Preserve the first draw and outcome, including a failed or inconclusive outcome. There is no automatic retry to obtain a passing scientific result. A later numerical report does not rewrite the original test contract as previously scientifically approved.

Canonical plan digest: `41625373118d9d0b3b4b226c2617e10ff77e24b3744d30ca1763810e7e73a21b`. Candidate gate digest: `30f765f9dc886bc4f63dae0962d060c5a7b12215a429d91dfc1ab69af430047f`. Complete source archive: `bb825dbb6fca3b7ffa7e0827a6f898d84eeee46101c5a883f3538f579a6d158b`. Source commits are recorded in `source-manifest.json`.

The full local freeze archive is verified at SHA-256 `c0045a7755019dfaa3e06dfd2b910fb435a075a234c1087833e815b5c8743143`. It includes the exact 220 MB public prepared inputs, omitted from Git to avoid duplication. `freeze-preservation.json` indexes every original file. The prior timing report is compressed here without changing its decompressed bytes.

Before this run, 293 local core tests and 33 API policy tests passed. Linux independently passed 285 core tests, initially missing two historical test-data files; the remaining eight checks passed after supplying those exact files (11 targeted checks include three already-passing ones). The initial packaging failure and corrective receipts are preserved. Six optional Docker checks were skipped in this unit suite; earlier real isolation evidence remains separate. Source lint and formatting checks pass. No tests or criteria were removed.

## Saved-output diagnosis

`reference-diagnostic.json` compares both rejected 7B02 outputs against every already-generated default with the original thresholds. Both pass against default 0, which was chemically valid but outside the chosen tight calibration core (defaults 1–4). This separates two decisions: which defaults establish stable eligibility, and which valid default answers may witness agreement. It motivates a bounded CPU-only check across the saved panels; it does not change the recorded failure, adopt a new policy or count as untouched confirmation. No additional inference is required for that investigation.
