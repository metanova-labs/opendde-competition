# Real upload-to-result integration controls

**All three first-draw controls passed.** This isolated campaign exercised real test-credit uploads, immutable package storage, exact-package approval, the PostgreSQL queue, a persistent worker, public-block selection, actual OpenDDE predictions, fidelity checks, atomic promotion and authenticated result retrieval. The numerical contract received explicitly marked test approval; this is software acceptance on a known 42-case panel, not population validation or scientific approval.

| Uploaded control | Challenger time | Incumbent time | Persisted outcome |
| --- | --- | --- | --- |
| Stock model against delayed stock incumbent | 96.19 s | 142.69 s | Promoted |
| Delayed stock model | 142.26 s | 97.00 s | Not faster |
| Stock model with a 20 Å ligand shift | 85.46 s | 84.73 s | Challenger fidelity failed |

Times are externally measured input delivery through complete output and successful exit. The delay is an intentional test control, not an inference optimization. Each competitor ran once; its timing variance is unmeasured. Default timing CVs were 1.29%, 0.40% and 5.10%, all within the fixed 10% health bound. Promotion required both more than 10% improvement and more than one second, plus complete fidelity acceptance.

The campaign ran from **2026-12-09 10:18:29 to 11:03:23 UTC**, or **44 minutes 54 seconds**. It used fifteen executions: nine default and three each for incumbent and challenger. Each challenge drew six candidates; three qualified cases were scored. There were 18 drawn case occurrences covering 17 distinct complexes, nine scored occurrences covering eight distinct complexes, and 72 returned predictions. The reference and test packages each generated five internal candidates per returned answer and used zero warm-up samples. The larger pool was already exercised by the preserved earlier full-pool campaign; this smaller control panel avoids repeating its one-time registration cost and does not replace its population results.

Measured setup totaled 431.8 seconds and timed prediction 1,993.7 seconds. Default prediction accounted for 1,345.3 seconds; competitor prediction accounted for 648.3 seconds. Chain finality, orchestration, registration and result handling account for the remaining wall time. See [measured summary](measured-summary.json), [complete history](history.json) and [independent audit](integration-audit.json).

Three accepted uploads and three transport retries produced exactly three credit debits; the generated test account ended at seven credits from ten. Four digest-bound approvals include the initial test incumbent. Pending uploads could not run. There was exactly one promotion, from generation one to two, and completed jobs could not be claimed again. All fifteen executions have cleanup receipts. Thirty-nine result artifacts were downloaded through the authenticated API and checksum verified. The temporary review key was revoked.

Both databases and every stored object were restored and compared byte-for-byte or by table fingerprints. The restored API returned all three histories and verified 61 artifact reads, including an exact prepared input and pinned experimental reference. The temporary read key was revoked and could not claim GPU work. The complete private backup is verified locally: **150,100,921 bytes**, 170 content files plus their index. It includes test packages and database dumps and is excluded from research S3. See [restore evidence](backup-restore.json), [API readback](restored-api-readback.json) and [local backup verification](private-backup-verification.json).

Generated predictions, assessments and run receipts are separately preserved in the approved private research bucket: **140,410,880 bytes**, with server checksums and encryption [verified](backup-verified.json). Source code, package archives, credentials and database dumps are excluded. The existing 30-day retention and 48 GiB cap apply.

The generated hotkey's chain ownership lookup and initial credits were test fixtures; real payment-provider calls and the unconnected hosted reviewer were not tested. Reviews used the normal API and exact frozen package identities. Production code matches the v45-tested modules; the v47 change was confined to the staging approval option. Numerical approval remains false. The [original failed confirmation](../confirmation-interface/README.md) is unchanged, and final test-resource cleanup remains pending.
