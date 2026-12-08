# Linux regression verification

The complete evaluator suite passed **197 tests, with no skips**, on the isolated A100 host using the version 16 source bundle. This includes six real Docker boundary tests and the molecular comparison tests. The competition API separately passed **109 tests with three explicit skips** against PostgreSQL and verified-TLS MinIO. These overlapping invocations are not additive.

The skipped API checks require the optional private development chain, a separate Docker lifecycle opt-in, and actual-model GPU acceptance. Public-chain full-flow fixture campaigns and model runs are recorded separately; a passing regression suite does not approve fidelity or establish GPU abuse isolation.

The earlier version 14 evaluator attempt had seven fixture-setup errors because the source bundle omitted a tracked research JSON, plus a missing optional dependency. Version 15 restored the fixture and passed 193 tests with one module skipped for RDKit. Version 16 includes every tracked repository file and installs the exact research package versions with hashes from `uv.lock`; all 197 tests pass. The initial missing-pip attempt and all preceding logs are retained.

Each `source-v*.json` identifies the exact source archive; version 16 also records all three repository commits. `profile-v14/result.json` is a read-only observation of the GPU UUID, driver, memory, power/clocks, container limits and Python/NumPy/SciPy versions. It is not a new inference or cleanup acceptance result. The source code is unchanged between the version 15 and version 16 test bundles; version 16 restores the complete tracked test-data inventory.

The downloaded evidence archive has SHA-256 `52c8bb28d17d91d17b74ef95d18aa15a4dd7297ff0c2660b117854f9ee6cb720` and is retained privately. No live service, production account or production database was used.
