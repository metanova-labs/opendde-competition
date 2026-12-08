# Upload, review and recovery rehearsal

This completed rehearsal used the actual submission API branch, signatures, immutable object storage, shared test-credit accounting, PostgreSQL queue, exact-package review API, persistent polling worker, public Finney block selection and Docker execution. Predictions were CPU protocol fixtures, not OpenDDE. The scientific gate was not approved and this is not final real-model launch acceptance.

- Three unique uploads and three duplicate transport requests produced three debits, leaving seven of ten isolated test credits. Duplicate delivery did not add jobs or charges.
- Every upload initially remained pending review with zero execution attempts. Three exact-package approvals through a restricted review key released the work. That key was revoked when the harness exited; hosted Claude review was not connected.
- An API connection outage left accepted uploads durable. A worker was killed during execution, recovered cleanup, and retried the original draw without selecting a different challenge or charging again.
- Four evaluation histories remain: three finished and one interrupted parent of a retry. All 28 execution resources have recorded cleanup. Final outcomes were `promoted`, `challenger_fidelity_failed` and `not_faster`.
- All user-facing history was fetched through the API and preserved in `history.json`. Upload, review and recovery receipts are adjacent. The live Nova Services deployment and real participant balances were untouched.

The source snapshot and exact harness override are in `source.json`. The preceding isolated Linux test run passed 120 API tests and 222 core/Docker tests; three optional API checks were skipped. The subsequent single-output implementation has additional PostgreSQL tests, but was not used in this rehearsal. Test databases and residual test credits remain in the isolated workspace pending final archival/cleanup; retaining this evidence is not a claim they were removed.
