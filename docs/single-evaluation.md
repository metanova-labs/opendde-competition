# Evaluation (`single-structure-v4`)

## Draw

Each round draws **40 complexes** (`20` unseen structural analogues + `20` random non-native pairings) across **40 strictly disjoint 30%-identity protein clusters** using `public-block-v2` / `sha256-disjoint-v3` from a registered `schema_version=3` pool. No experimental coordinates are used.

## Per-complex grading

1. Run **3 independent varied-seed stock OpenDDE v2 calls** (`ref_0`, `ref_1`, `ref_2`, frozen MSAs, `chemical_ranking=True`) on all drawn complexes.
2. Derive the **ordered protein core** (`atom_plddt >= 0.70`) and **dynamic 6.0 Å pocket** from each stock reference.
3. Unimodal structural switches: enforce `protein_core_rmsd <= 3.0 Å` when all 3 stock references agree within `3.0 Å`, and `ligand_pocket_rmsd <= 2.5 Å` when all 3 agree within `2.0 Å`. Diffuse complexes remain in the batch and are graded on chemistry, fold, and all 6 confidence/pair outputs.
4. Run incumbent and challenger once each (in block-derived order) on the identical qualified batch. Match each candidate pairwise against the valid stock references across declared chemical symmetries (never averaged).

| Endpoint | Per-complex cap | Batch median cap |
| --- | ---: | ---: |
| `protein_core_rmsd` (unimodal) | 3.0 Å | 0.85 Å |
| `ligand_pocket_rmsd` (unimodal) | 2.5 Å | 1.00 Å |
| `atom_plddt` | 0.10 | 0.025 |
| `ptm` | 0.05 | 0.010 |
| `iptm` | 0.10 | 0.020 |
| `token_pair_pae` | 3.0 Å | 0.80 Å |
| `token_pair_pde` | 2.0 Å | 0.35 Å |
| `contact_probs` | 0.08 | 0.025 |

Physical chemistry checks (ligand bonds, chirality, peptide backbone `1.0–1.9 Å`, min separation `>= 0.6 Å`) apply to every complex.

## Batch gate & two-round confirmation

A round passes fidelity only if:
- Chemistry validity `>= 93.75%`
- Per-complex pass rate `>= 90.0%` (`>= 36/40`)
- All 8 batch median caps pass

A round passes speed only if the 3 reference timings are within `maximum_cv` and `incumbent - challenger > max(absolute_margin, incumbent * relative_margin)`.

Under `confirmation_stages=2` (default):
- **Round 1 pass** records `awaiting_stage2_confirmation` and automatically queues a prioritized Round 2 evaluation for the same submission.
- **Round 2** draws a fresh, independent future-block batch of 40 complexes and re-runs the full check against the same incumbent and contract.
- **Promotion** occurs atomically only if Round 2 also passes fidelity and speed. Any Round 1 or Round 2 failure leaves the incumbent unchanged.
