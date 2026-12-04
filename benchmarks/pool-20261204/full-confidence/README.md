# Full confidence topology

All **4,091 cases** were prepared again with explicit atom-to-token mappings and token metric axes. Their identities, molecular inputs, atom roles, chemical constraints, prior metric shapes and experimental coordinates are unchanged. The three added endpoints are `token_pair_pae`, `token_pair_pde` and `contact_probs`; the contract now covers 19 published confidence endpoints.

Every extended case passed evaluator schema and symmetry validation. The largest case has 648 tokens. `manifest.json` identifies the exact preparation source and compressed definitions; `verification.json` identifies the independently downloaded, SHA-verified 58,511,360-byte extension archive and the unchanged experimental-coordinate hash. The original case archive remains preserved separately.

`output-size.json` measures protocol capacity using actual case topology with zero-filled float32 arrays. For five samples from the largest case in each of the three size strata, the compact result occupies **47,899,526 bytes**, below the default 64 MiB output bound. This is a serialization-capacity check, not inference, fidelity or runtime evidence. Small scalar values need additional serialization headroom. Arbitrary larger batches and float64 output can exceed that bound; freeze suitable batch and output limits together before evaluation.

The case inputs support the full output contract. Scientific gate approval, complete actual-model protocol validation and durable registration into the API's case pool remain separate acceptance steps.
