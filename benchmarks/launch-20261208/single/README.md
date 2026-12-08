# Single-output exploratory checks

This is an implementation and evidence checkpoint, **not an approved launch policy**. It reuses 384 saved stock-1 calls on 24 previously studied complexes: the highest `ranking_score` answer from each five-sample call. It is not a new one-sample inference campaign and none of these subjects is untouched validation.

The candidate rule has two structure distances (whole-protein heavy-atom RMSD; ligand heavy-atom RMSD after pocket alignment), basic ligand bond/chirality and protein–ligand clash checks, and one mean-absolute-error rule applied to each of the 19 required model outputs. Chemical symmetry, rigid transforms and output tensor identity are handled consistently. It has no diversity, ensemble spread or seed-matching requirement. These geometry checks are not a complete physical-energy or biological-validity test.

Default-only calibration starts with three calls. If all three are admissible and agree within half the frozen caps, it stops. Otherwise it uses five calls and requires an admissible, mutually agreeing group of at least four. The largest group wins, with deterministic score/index ties. Per-case tolerances are twice the largest discrepancy within that group, bounded below by the fixed floors and above by the fixed caps. This is a transparent engineering allowance, **not a confidence interval or proof of equivalence**. Failure at the cap excludes the reference case; it does not classify a contestant as wrong. Candidate agreement must use one consistent reference and chemical mapping across all endpoints.

The exploratory configuration uses 1–3 Å for protein RMSD and 0.75–2 Å for ligand RMSD. Metric bounds retain their own units: overall pLDDT 5–10 points; predicted distance/error arrays 1.5–3 Å; most normalized confidence arrays 0.05–0.1; clash flag MAE 0.01–0.1. These are explicit candidate limits chosen to test useful error sensitivity. They are **not inferred scientific tolerances** and are not loosened here to make the stock runs pass.

Only **1 of 24** no-MSA reference cases qualifies: 9HBG. Its remaining eleven saved calls all pass the exploratory rule. This very low coverage prevents launch approval; it is not evidence that the other 23 targets are intrinsically unpredictable. The separate matched MSA probe investigates the documented difference between the old no-MSA reference configuration and the upstream MSA-enabled default.

![Per-complex reference variation](ranked/reference-variation.png)

The chart shows 3 or 10 dependent pairwise comparisons from three or five calls, respectively. Boxes summarize those pairs; they are not confidence intervals. The full report includes every metric, reference exclusion, comparison and chemical failure. This replay cannot estimate performance on new complexes or an untouched holdout.

Sensitivity controls use one chemically admissible saved answer from each of 21 complexes and three identical copies as a deliberately fixed reference. All 21 unchanged controls pass. All 21 controls in each category fail: ligand translations of 1, 2 or 5 Å, a 5 Å alternating-protein-atom distortion, incorrect confidence arrays, and collapsed ligand coordinates. This verifies sensitivity near a fixed answer; it does **not** show that corrupted answers always fail under real calibrated variability. Actual-reference corruption testing and untouched validation remain required.

The implementation is `src/opendde_competition/single.py`; its 13 focused tests cover symmetry, meaningful corruptions, reference outliers, bounded adaptation, missing outputs and invalid calibration. It is not yet connected to the production worker. The original ensemble implementation remains available for historical replay.

Reproduce with `scripts/analyze_single_fidelity.py <ranked-data> <exploratory-policy.json> <output>`. The reduced-data index under local `artifacts/ranked-fidelity-20261208` pins all 384 source/derived artifacts and the archived stock-1 manifest. Original archives, the first-sample exploratory alternative and all earlier analyses remain preserved.
