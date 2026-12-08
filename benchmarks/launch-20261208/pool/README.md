# Larger-pool audit

The pinned PLINDER 2026-09 metadata replay exactly reproduces the earlier profile, including its input manifest, stage counts and candidate-pool digest. The changed audit removes **only** the experimental-quality predicate (resolution ≤2.5 Å and entry/system validation flags). All single-chain, chemistry, completeness, stereochemistry, contact, size and cluster requirements remain.

| Metadata candidates | Original | Without experimental-quality predicate |
| --- | ---: | ---: |
| Systems before exact input deduplication | 8,330 | 27,881 |
| Distinct sequence–ligand inputs | 4,333 | 13,463 |
| Small / medium / large | 660 / 1,758 / 1,915 | 2,349 / 5,523 / 5,591 |

This was a 3.11× expansion of **metadata candidates**, not a verified 13,463-case inference pool. The original preparation produced 4,091 usable cases from 4,333 candidates. Subsequent source, topology and alignment checks produced the completed release below. Removing an experimental-quality filter does not establish model-reference stability or biological accuracy.

Reproduce with `scripts/profile_plinder.py <pinned-metadata> --output <new-directory>` and add `--omit-experimental-quality` for the second profile. Both saved profiles identify every predicate and source digest. The output directory must be new; historical evidence is not overwritten. The query is bounded to two threads, 4 GB working memory and 2 GB spill.

A larger public finite pool raises preparation/storage costs but does not prevent cached answers. Fresh seeds or batch combinations do not solve that problem when the product permits one reasonable answer. The [rules](../../../docs/rules.md) therefore prohibit case-indexed answer lookup, including concealed assets, and exact-package review must enforce that prohibition. Neither review nor pool size is a mathematical guarantee. Functional preparation and the measured cache-cost audit are complete.

The [OpenProteinSet](https://registry.opendata.aws/openfold/) public alignment metadata contains exact sequence matches for 11,085 of the expanded cases, spanning 5,653 unique proteins (1,686 small, 4,731 medium, 4,668 large cases). `openproteinset-audit.json` pins the source metadata, full audit digest and the initial three verified alignment probes. Preparation subsequently verified 5,601 downloadable alignments; the completed release below includes only verified inputs. Duplicate-group leaders are not reliable object keys: two pointed to absent directories, while direct matching chain keys worked.

These precomputed inputs are a scalable preparation option, not new predictions or evidence of equivalent model accuracy. Preserve their actual bytes and attribution; the dataset is CC BY 4.0. The bounded research probes used the ColabFold service, whose [guidance](https://github.com/sokrypton/ColabFold/wiki) directs large-scale users to their own search resources. Live service access is not part of the timed inference path.

Input assembly uses gzip level 3. A four-alignment compression probe preserved every decoded byte and took approximately one fifth of level-9 compression time, with roughly 11–17% larger compressed outputs. This is a packaging choice, not a change to sequences, alignments, target selection or fidelity. The unfinished level-9 pool was stopped before any validation selection or predictions; its partial checksum and the [compression measurements](compression-probe.json) are retained.

## Completed functional pool

The [prepared release](preparation-summary.json) contains **10,412 complexes**, 5,417 distinct protein sequences and 6,392 distinct ligand SMILES. Protein-size strata contain 1,618 small (50–150 residues), 4,376 medium (151–300) and 4,418 large (301–600) cases; ligands have 8–100 heavy atoms. Exact-query public alignments are embedded in the frozen inputs, so evaluation requires no live sequence-search service.

Of 13,463 relaxed metadata candidates, 11,085 had matching public alignment metadata. Source/native/topology preparation retained 10,469; alignment verification removed 57 additional cases, leaving 10,412. The [complete input exclusion list](preparation-exclusions.json) distinguishes these preparation failures from model fidelity. The stored definitions occupy 17,883,768,990 compressed bytes and 53,048,114,466 uncompressed bytes. The sixteen largest definitions total 226,473,375 bytes, below the 256 MiB input envelope before the smaller challenge projection. This is an input-size check, not a measured full evaluation.

The [held-out validation plan](../validation/README.md) reserves 72 distinct-cluster cases before inference. This pool is larger than the earlier 4,091-case pool but also changes alignment coverage and deduplication choices; the summary records both case-ID and sequence–ligand overlap. Public inputs remain precomputable. The cache-cost extrapolation must use measured prediction data, and the prohibition/review requirements remain necessary.

The current shared upload endpoint limits compressed OpenDDE archives to 128 MiB; extraction separately limits expanded content to 1 GiB and individual files to 256 MiB. Compare measured answer-cache estimates against these actual limits, not just disk capacity on a rented GPU. A coordinate-only cache omits the required confidence outputs. Neither exceeding a full-cache size estimate nor fitting a coordinate-only estimate establishes whether a practical cheating submission would pass: partial caches, quantization and learned compression remain unmeasured, and prohibited answer data cannot be supplied through permitted model assets.

## Measured cache-cost extrapolation

The [audit](cache-cost.json) uses all 72 validation cases, including excluded or incorrect answers, with seven observed calls each. Pool-weighted size-stratum means estimate 228,444 seconds (63.46 GPU-hours, about **$55.21** at the measured $0.87 hourly rate) to generate one retained stock-ranked answer per public case in batches. A fresh model load per case would add roughly 79.33 hours. Setup, storage, idle time, failures and eligibility retries are excluded from the $55 estimate.

Estimated gzip storage is **14.27 GB** for complete required outputs, or **261.90 MB** for float32 coordinates alone. Both exceed the 128 MiB compressed upload limit, but that is not a lower bound on a malicious compressed/partial cache. The extrapolation assumes the distinct-cluster validation cases represent each size stratum; this assumption is unvalidated. No complete cache attack was executed. Public-pool inference is affordable enough that pool size must not be described as the defense: package inspection, prohibited-cache rules and controlled assets remain essential, imperfect controls.

The later [independent chemistry-aware panel](../validation-next/results/cache-cost.json), using 72 different cases, gives the same practical conclusion: approximately 67.96 GPU-hours and $59.13 of batched prediction rental, 15.35 GB for complete outputs, or 269.40 MB for coordinates alone. These are separate panel-based extrapolations with the same limitations, not a paired cost comparison or an executed cache attack.

## Preserved inputs

The [file inventory](archive-files.json), [chunk manifest](archive-manifest.json) and [verified receipt](archive-receipt.json) bind the 21,337,231,360-byte research archive in the approved private S3 bucket. It contains public inputs and provenance, with 30-day expiry; it excludes source code, credentials and participant packages. Reconstruct the tar stream by fetching `sha256/<sha256>` objects in manifest order, checking each length/hash and concatenating their bytes. Inspect the tar inventory and extract into a new bounded research directory, then verify individual files against the inventory. The full prepared input pool should not be downloaded onto a machine without sufficient space.
