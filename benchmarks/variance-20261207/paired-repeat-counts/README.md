# Matched-seed repeat-count comparison

Complete feature-version-3 analyses of 24 calibration complexes, with eight reference-only calibration calls and 8/12/16/20 matched calls per compared group. Each call generates five samples. The reference calls come from the primary research collection; the candidates come from the separate matched-seed process. Models remain loaded within these research sessions. This reuses predictions, not new inference or fresh competition containers.

All four analyses include 29 comparison types and 32 endpoints per type. The [source files](sources) are identical across counts. The compressed reports preserve per-case bounds, scales, spread checks, source hashes and exact input prediction fingerprints: [8 calls](paired-8-v3.json.gz), [12 calls](paired-12-v3.json.gz), [16 calls](paired-16-v3.json.gz), [20 calls](paired-20-v3.json.gz).

![Matched-seed calibration tradeoff](repeat-count-tradeoff.png)

The exploratory calculation uses the declared common-margin selection criteria: at least 23/24 unchanged cases pass, and no more than 1/24 altered cases pass for each mandatory damage control. Unsupported references and inconclusive spread checks remain in the denominator. It fits margins to calibration data; these are not held-out error estimates, approved policy choices or competitive timing results.

| Calls per compared group | Stock boundary | Damage boundary | Feasible interval midpoint |
|---:|---:|---:|---:|
| 8 | 0.849671 | 0.733786 | None |
| 12 | 0.687346 | 0.703247 | 0.695297 |
| 16 | 0.636140 | 0.639532 | 0.637836 |
| 20 | 0.558068 | 0.584189 | 0.571129 |

A margin must exceed the stock boundary and stay at or below the damage boundary. The 16-call interval is particularly narrow. These nested matched-pair groups share predictions; they are not independent experiments. They also differ from the earlier distinct-seed grouping, so the apparent improvement cannot be attributed solely to covariance without another controlled comparison.

At each feasible midpoint, 23/24 unchanged cases pass. The chemistry support limit blocks 4IB2 at every count. All gross structural controls, combined confidence corruption and all but three isolated metric controls have zero passes. Isolated `iptm` and `chain_iptm` changes pass for 5WID at 12 and 20 calls and for 5A0F at 16 calls. Isolated `ranking_score` changes pass for 5NZO at all three counts. Each of those controls therefore has one passing case, within the declared empirical criterion, rather than perfect detection.

The additional controls expose substantial limitations: 2 Å ligand shifts still pass on 19/24 cases; 5 Å shifts pass on 12/24 at 12 calls and 11/24 at 16 or 20 calls. Confidence reassignment passes on 23/24. Its one blocked case is the already unsupported 4IB2 reference, so this does not demonstrate reassignment detection on any supported case. Gross-damage sensitivity must not be presented as sensitivity to every smaller pose or confidence-association error. [Complete counts](control-rates.csv).

The [plot provenance](provenance.json) identifies its inputs and plotting/selection sources. The complete 1,470,395-byte report archive passed [local checksum verification](paired-analyses-preserved.json) before fresh-container timing began. The frozen fresh-container study independently evaluates these repeat counts; only a subsequently frozen gate and untouched validation can support policy approval.
