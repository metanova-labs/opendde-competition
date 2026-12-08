# What the complex identifiers mean

These examples come from the completed 24-complex, 48-call stock study. Each call produced five structures. Names are cross-checked against the deposited PDB entries; ligand identifiers and sequence lengths come from the frozen benchmark inputs. Other molecules in the deposited crystal are not automatically included in our single-protein, single-ligand case.

| Case | Protein and actual benchmark ligand | Input residues | Protein positional RMSF, Å | Ligand positional RMSF, Å | ipTM standard deviation |
| --- | --- | ---: | ---: | ---: | ---: |
| [9HBG](https://www.rcsb.org/structure/9HBG) | Ralstonia fucose-binding lectin; beta-D-fructopyranose (`BDF`) | 91 | 0.811 | 0.185 | 0.00629 |
| [4DVW](https://www.rcsb.org/structure/4DVW) | HIV-1 gp120 core; MAE-II-167 (`0M4`) | 353 | 0.514 | 1.129 | 0.00255 |
| [5NZO](https://www.rcsb.org/structure/5NZO) | Human phosphoglycerate dehydrogenase construct; pyrazole fragment `9EZ` | 195 | 6.032 | 6.308 | 0.14153 |
| [7QK9](https://www.rcsb.org/structure/7QK9) | Human aldehyde dehydrogenase 1A3; ATP | 489 | 16.304 | 11.378 | 0.05313 |
| [4IB2](https://www.wwpdb.org/pdb?id=pdb_00004ib2) | Putative lipoprotein RUMGNA_00858; methionine (`MET`) | 252 | 7.818 | 24.188 | 0.03572 |

An angstrom is 0.1 nanometres. Positional RMSF measures fluctuation around each atom's pooled mean after receptor alignment and allowed symmetry. It is not distance from the experimental structure. ipTM is a model confidence score, not binding affinity. The standard deviations use the population denominator for descriptive summaries; the five samples remain correlated outputs of one call.

The larger gp120 input is much more repeatable here than the smaller PHGDH construct. Length alone therefore cannot set a useful tolerance. These observations do not isolate which biological or computational mechanism causes the difference. Per-complex default reruns estimate the relevant variability, while globally frozen bounds prevent a highly variable reference from granting unlimited tolerance.

In particular, the 9HBG benchmark uses fructose, **not** the calixarene emphasized in that PDB entry's title. The methionine geometry issue in 4IB2 is documented separately in the [bond audit](../methionine-bonds.json); its large variation is not evidence that a 24 Å error should be acceptable for another ligand.

All values can be recovered from [the report](report.json.gz) and [the numeric table](variance.csv). The [experimental comparison](experimental-context.png) answers the separate accuracy question. These named examples do not select a gate or use held-out predictions.
