# Repeated-call fidelity

`ensemble-equivalence-v1` is a candidate evaluator, not an approved scientific policy. It requires a validation report and frozen margins before a production contract can be approved. Existing fixed-threshold contracts remain replayable.

The worker runs additional stock calls for reference calibration, then the same evaluation seed list for stock, incumbent and challenger. Two further stock calls repeat a diagnostic seed. The diagnostic differences are saved but do not impose a fixed coordinate cutoff. Seed lists are derived from the recorded challenge; retries cannot redraw them. Five samples from a call are not treated as five independent calls.

Each endpoint compares distributions of complete five-sample ensembles. Coordinates are aligned on the receptor with permitted atom/chain symmetries. Protein, ligand, pocket, full interface distances, contacts, chemistry, ensemble diversity and every configured model output are included. Ligand displacement cannot disappear merely because both structures have empty contact sets. Atom, token and chain output arrays follow the same symmetry mapping.

Chemistry preserves separate bond, chirality and interface-clash flags plus the largest normalized bond-bound violation, rather than merging all errors into one boolean. Output units also differ: stock global `plddt` uses 0–100, but `atom_plddt`, `chain_plddt` and `chain_pair_plddt` use fractions. Predicted distance/aligned errors use angstroms. These units must be respected when choosing scale bounds and constructing perturbations; endpoint names alone are not sufficient.

Reference calibration selects each endpoint's kernel bandwidth within globally fixed bounds. Challengers cannot enlarge the tolerances. A kernel on unordered sample embeddings measures differences between calls. A bootstrap uncertainty radius is computed separately for each role and combined conservatively; this does not assume independence between roles using paired seeds. Pass requires the upper distance bound below the frozen practical margin; fail requires the lower bound above it. Other results are inconclusive. Every endpoint and case must pass before speed can promote a challenger.

The uncertainty construction is inspired by [Kernel Tests of Equivalence](https://arxiv.org/html/2603.10886v1) and kernel mean embeddings. Bootstrap coverage is asymptotic, not a finite-sample guarantee. Small-call calibration, held-out default acceptance and degradation sensitivity must be measured. Nonsignificance is never an equivalence pass. Matching stock also does not establish experimental accuracy.

Per-run database assessments point to the same ensemble report. They are repeated references to one statistical assessment, not independent observations. Reference endpoint zeros represent identity with the source, not an independently measured stock-equivalence result; its report labels this explicitly and includes separate same-seed diagnostics.
