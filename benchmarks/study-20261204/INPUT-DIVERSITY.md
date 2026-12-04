# Input similarity across the frozen split

This audit examines input sequences and CCD ligand chemistry only. It does not read any validation prediction output, alter partitions or replace targets. All 1,540 pairs among 56 prepared cases were compared, including **783 calibration–validation pairs**. Complete measurements and input hashes are in `panel-similarity.json.gz` and `panel-similarity-manifest.json`.

Distinct published cluster identifiers did not eliminate related proteins. The strongest cross-partition match is an **identical 319-residue region** shared by validation case `4c4z__1__1.A__1.C` and calibration case `5ai6__1__1.A__1.F`. It covers 97.9% and 58.1% of their respective sequences. Its global identity is 57.4% when gaps count in the denominator. This is a substantial shared-domain relationship, so this panel is not a strictly independent protein-family holdout.

Two additional cross-partition local alignments have at least 40% identity and cover at least 80% of one sequence:

| Validation case | Calibration case | Local identity | Validation coverage | Calibration coverage |
| --- | --- | ---: | ---: | ---: |
| `4z1q__1__1.A__1.C` | `5dw1__3__1.C__1.G` | 47.5% | 75.6% | 85.0% |
| `4z1q__1__1.A__1.C` | `5uvz__1__1.A__1.B` | 49.5% | 69.3% | 80.7% |

Two cross-partition ligand pairs exceed a chiral fingerprint Tanimoto of 0.5: calibration case `1kht__1__1.B__1.D` versus validation cases `4g0q__1__1.A__1.B` (0.542) and `9cly__1__1.A__1.C` (0.587). Six cross-partition pairs share an identical nonempty ring scaffold. These are descriptive chemical similarities, not binding-affinity measurements or automatic exclusions.

The sequence calculation uses [Biopython pairwise alignment](https://biopython.org/docs/1.88/Tutorial/chapter_pairwise.html): global and local BLOSUM62 scoring with gap-open −10 and gap-extension −0.5. Identity divides exact matches by alignment columns, including gaps; coverage counts paired residues against each full sequence. The first optimal alignment is retained. Ligands use the [RDKit Morgan generator](https://www.rdkit.org/docs/source/rdkit.Chem.rdFingerprintGenerator.html) with radius 2, 1,024 bits and Tanimoto similarity, recording both chiral and achiral variants. Exact nonempty Murcko scaffolds are compared separately. These diagnostics do not prove statistical independence.

Reproduce with the separate research dependency group:

```sh
uv run --group research python scripts/panel_similarity.py \
  benchmarks/study-20261204 --output artifacts/panel-similarity.json
```

The frozen diagnostic study remains useful for repeatability and failure analysis. A subsequent validation panel must explicitly screen full-length and fragment sequence overlap, record chemical similarity, and fix its selections and analysis before examining predictions. The current 27 validation targets must not be presented as proof of broad independent generalization.
