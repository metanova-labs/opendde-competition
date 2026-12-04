# Persistent dataset registration

The separate private development API registered **4,091 molecular cases** under pool digest `53bd7973e06264f329f1615b4eb92696720e6432f49717027dbf72d316f9ceee`. `registration.json.gz` preserves the sorted immutable pool index and API receipt. No competition contract was activated.

Every case and its source-provenance manifest were downloaded again through certificate-verified HTTPS. All **4,092 artifacts, totaling 366,996,352 bytes**, passed content hashes; every case also passed evaluator topology/chemistry-schema validation and its input/definition digests. This checks storage and schema integrity, not predictive accuracy or scientific gate approval.

The isolated service uses a separate PostgreSQL database and object bucket, with a restricted runtime database role. Test fixtures use a different database and bucket. The disposable development object-store credential is administrative and must be replaced by a bucket-scoped credential before production. No Nova Services connection or live submission change was made.

A consistent database/object backup was exported, copied off the rental to private local storage and fully verified there. Its compressed archive is 62,658,277 bytes; `backup-receipt.json` identifies its digest, database dump and object inventory. The archive and API-key hashes are excluded from Git. Local encryption-at-rest was not verified. Recovery onto replacement infrastructure remains a separate acceptance step; a checksum-valid copy is not a completed disaster-recovery drill.
