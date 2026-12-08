# Larger-pool audit

The pinned PLINDER 2026-09 metadata replay exactly reproduces the earlier profile, including its input manifest, stage counts and candidate-pool digest. The changed audit removes **only** the experimental-quality predicate (resolution ≤2.5 Å and entry/system validation flags). All single-chain, chemistry, completeness, stereochemistry, contact, size and cluster requirements remain.

| Metadata candidates | Original | Without experimental-quality predicate |
| --- | ---: | ---: |
| Systems before exact input deduplication | 8,330 | 27,881 |
| Distinct sequence–ligand inputs | 4,333 | 13,463 |
| Small / medium / large | 660 / 1,758 / 1,915 | 2,349 / 5,523 / 5,591 |

This is a 3.11× expansion of **metadata candidates**, not a verified 13,463-case inference pool. The original preparation produced 4,091 usable cases from 4,333 candidates. The new candidates still require source retrieval and topology/preparation checks. Removing an experimental-quality filter does not establish model-reference stability or biological accuracy.

Reproduce with `scripts/profile_plinder.py <pinned-metadata> --output <new-directory>` and add `--omit-experimental-quality` for the second profile. Both saved profiles identify every predicate and source digest. The output directory must be new; historical evidence is not overwritten. The query is bounded to two threads, 4 GB working memory and 2 GB spill.

A larger public finite pool raises preparation/storage costs but does not prevent cached answers. Fresh seeds or batch combinations do not solve that problem when the product permits one reasonable answer. The [rules](../../../docs/rules.md) therefore prohibit case-indexed answer lookup, including concealed assets, and exact-package review must enforce that prohibition. Neither review nor pool size is a mathematical guarantee. Functional preparation and a measured cache-cost audit remain outstanding.
