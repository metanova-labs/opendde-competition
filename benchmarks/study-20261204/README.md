# Expanded complex study

This is a frozen diagnostic protocol, not an approved competition policy. No prediction from this panel was available when `protocol.json` was written.

The SHA-pinned PLINDER 2026-09 tables contain 1,076,340 ligand rows across 611,929 systems. The documented filters and exact sequence–ligand deduplication retain 4,333 metadata candidates. These cover 2,731 protein sequences and 2,798 ligand SMILES. They are not yet a fully prepared competition pool.

The reproducible selection picks 60 systems: 20 in each protein-length range (50–150, 151–300, 301–600 residues), with one representative per published protein cluster and ligand cluster. The first ten selected in each range are calibration cases and the remainder are validation cases. The published cluster labels do not by themselves prove a particular maximum pairwise sequence identity. Residual homology remains an analysis requirement.

Source revision, sequence, atom identity, CCD availability, complete chemical automorphisms, chirality and experimental atom coverage checks leave **56 cases: 29 calibration and 27 validation**. `preparation.json` records all four exclusions. Excluded candidates are not replaced. The preparation occurred before any inference on the panel.

`cases.json.gz` defines model inputs, atom identities, native-contact pockets and chemical symmetry groups. `experimental.json.gz` preserves mapped experimental coordinates and source hashes. Both gzip files decompress to the exact bytes named by the preparation manifest. Chemical bond bounds based on covalent radii are provisional diagnostics; they are not scientifically approved gate thresholds.

The protocol requests 1,120 target jobs, five structures per job, across stock and deterministic execution and two reduced-step controls. The two reference sessions per mode provide three seed-101 repeats, two seed-203 repeats, two seed-307 repeats and one seed-409 run per case. Warm-up structures are counted separately. Completed and failed jobs will be reported from receipts rather than these planned counts.

Reference agreement is reproducibility, not experimental accuracy. Native-structure comparisons are reported separately, using the same receptor alignment for ligand displacement and accounting for chemically valid atom permutations. Missing native receptor atoms are excluded explicitly from native comparisons. Ligand and receptor share one assembly operator in this panel, so omitting their common rigid transform preserves their relative pose.

Use calibration targets to propose a rule, then freeze the rule before scoring validation targets. A holdout failure is evidence against that rule, not a reason to loosen the threshold on the same holdout. Twenty-seven held-out targets cannot establish a sub-percent population false-rejection rate, even if all pass. Any additional validation study must identify new targets and its analysis before viewing results.

The study captures actual model predictions. Its persistent-session times include diagnostic work and use different serialization from the competitor protocol; they must not be presented as competition speed scores.

The [partial calibration report](CALIBRATION-PARTIAL.md) records same-seed and fresh-process behavior. The [perturbation report](PERTURBATIONS.md) measures all structure/confidence endpoints under registered alterations of actual calibration predictions, with complete per-target data and invariance checks.

The [input-similarity audit](INPUT-DIVERSITY.md) found substantial sequence overlap across the nominal cluster split, including an identical 319-residue region. It did not inspect validation predictions. Treat this as a diagnostic panel; independent family-level validation remains outstanding.

Sources: [PLINDER release documentation](https://plinder-org.github.io/plinder/dataset.html), [2026-09 release](https://cameo3d.org/plinder/PLINDER-2026-09/), and the versioned wwPDB URLs in `source-provenance.json`. The release tables and individual upstream structures are pinned separately. No binding-affinity data are used.
