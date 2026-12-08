# Chemistry-selection integration checks

The committed candidate source bundle in [source.json](source.json) passed the Linux test suites on the isolated A100 workspace: **245 core tests**, including all six Docker isolation/resource checks, and **142 API tests**. The two explicit API skips are the optional private development-chain publication test and the separate model-acceptance test. Public-block rehearsal and real model acceptance have their own evidence; these skips are not claimed as passes.

[result.json](result.json), [core log](core.log) and [API log](api.log) bind the code and the two unchanged research test fixtures. Existing dependency locks are unchanged. The current reference packaging, input chemistry metadata, shared physical checks and exact-output selection are covered. Earlier clean-install, shared-upload and Blueprint credit evidence remains applicable to unchanged components; test counts must not be added as independent trials.
