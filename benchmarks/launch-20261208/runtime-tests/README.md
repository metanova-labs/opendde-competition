# Current Linux integration verification

Executed on the isolated A100 workspace's CPU/Docker/PostgreSQL/MinIO services, with no live Nova Services or real participant balances. The archived source snapshot contains all three private repositories; its hashes and the small fixture patch are recorded.

| Suite | Result | Scope |
| --- | --- | --- |
| Core evaluator | 234 passed, no skips | Includes six actual Docker boundary/timeout/output checks and the single-answer evaluator tests |
| Competition API | 142 passed, two explicit skips | Real PostgreSQL, HTTPS, S3-compatible storage, scoped permissions, backup/restore, cleanup fencing, review gate and evaluator integration |
| Shared upload branch | 11 passed | Competition routing, signature binding, upload limits, immutable requests and duplicate-safe shared debits |
| Existing Blueprint credit suite | 60/60 checks passed | Existing overwrite, paid-slot, concurrency, registration and accounting behavior retained |
| Streaming molecular preparation | Three real public complexes matched | Streaming and legacy topology, chemistry and native output definitions were identical |

The two API skips are the optional private-chain publication test and the separately enabled actual-model acceptance test. The public-block launch path needs no publication signer; real revised-policy inference is verified in a separate campaign. These suite totals overlap conceptually and should not be added to claim independent scientific trials. Signatures are real; ownership and payment calls in accounting fixtures are not live payment-provider validation.

Two preparation/test-fixture mistakes are preserved rather than hidden: the initial minimal source transfer omitted two existing benchmark fixtures; after supplying them, all core tests passed. The HTTPS/Docker integration fixture then used the OpenDDE image's Python path with the smaller Python test image. Correcting that fixture to `/usr/local/bin/python` made the full API suite pass. Neither fix changes the model or fidelity policy. The previous failed logs and subsequent complete logs are retained here.

The stock-ranked adapter's actual two-complex inference result is recorded separately in [ranked-adapter](../ranked-adapter/README.md). These integration checks do not approve numerical fidelity limits or replace final real upload-to-result acceptance.

A separate fresh environment installed the frozen lock with the research and AWS extras used by the complete test suite. It again passed all 234 core tests with no skips and passed lint. The [clean-install logs](clean-install/) preserve the installation and test receipts; this repeat verifies the documented setup, not additional independent scientific samples.

The [current API image](api-image/) also built from the hashed dependency lock, started with a non-root user and read-only root filesystem against the disposable test database, returned a healthy response and rejected unauthenticated state access. The image contains the single-answer settings and review migration; all archived source hashes match the current API checkout. The probe used loopback HTTP; verified HTTPS is covered by the integration suite. The original probe iteration label and its source-directory clarification are retained.
