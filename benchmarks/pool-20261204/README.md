# Prepared complex pool

The frozen PLINDER 2026-09 metadata filters produced 4,333 candidates. Pinned source revision retrieval verified 4,306 systems across 4,254 distinct downloaded structure revisions. Chemical/topology preparation retained **4,091 cases**: 644 small, 1,622 medium and 1,825 large proteins. All 4,091 serialized definitions passed the evaluator's `Case` validation.

`preparation.json` lists every excluded candidate and reason. There are 27 unavailable source revisions and 215 preparation exclusions, including incomplete or mismatched ligand atoms, unavailable CCD components, inconsistent stereochemistry and an explicit symmetry enumeration bound. No prediction result was used for these filters, and exclusions were not replaced selectively.

`eligible.json.gz` preserves all 4,333 metadata candidates. `source-provenance.json.gz` records upstream revision URLs and hashes. `manifest.json` records hashes of the original prepared files and exact preparation scripts. `verification.json` identifies the independently downloaded and checksum-verified 170,035,200-byte archive, which includes the complete case definitions and mapped experimental coordinates. Large coordinates remain outside Git; their durable object-store registration is a separate acceptance item.

This first archive covers atom confidence plus summary and chain confidence fields. The [verified full-confidence extension](full-confidence/README.md) adds explicit atom-to-token mappings and full token-pair confidence matrices for all 4,091 cases. It does not overwrite the frozen 56-case inference study or this archive.

The pool is diverse enough to broaden validation, but pool size alone cannot prevent precomputation. The competition also requires packages and selection rules frozen before the future block, fresh derived seeds, no discretionary redraws, input isolation until readiness and a fidelity rule that is sensitive to meaningful changes. Published cluster labels are retained; a particular pairwise sequence-identity bound is not inferred from their names.

Sources and preparation criteria are documented in the [frozen study](../study-20261204/README.md). Experimental co-occurrence and contact checks do not constitute a calibrated binding-affinity label.
