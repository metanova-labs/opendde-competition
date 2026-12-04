# Additional validation panel

Twelve new cases were selected using the committed `selection-plan.json` before viewing their predictions. Each size stratum contributes four cases. All 56 original study cases remain in their original partitions; none was replaced or removed after a model result.

The selector examined input sequences and CCD chemistry only. It rejected 43 candidate inputs and retained 12 after **738 accepted pair comparisons** against the original panel and previously selected new cases. The maximum global sequence identity among those comparisons is 24.14%; the maximum chiral or achiral Morgan fingerprint Tanimoto is 0.2728. None passes the registered shared-region exclusion or shares a nonempty Murcko scaffold. `selection.json.gz` contains every accepted comparison and each rejection's first failing comparison, including local coverage.

These conservative screens address the overlap found in the original split. They do not prove evolutionary or statistical independence, and twelve targets cannot establish a low population failure rate. This is an additional diagnostic panel, not an approved production validation result.

The frozen protocol requests 120 jobs with five structures each: same-seed repeats, a changed seed, fresh processes, stock and explicitly deterministic configurations, and 100/20-step controls. The stock configuration remains the reference. Research timings include instrumentation and do not establish competition speed. Validation prediction outputs remain reserved until a candidate evaluation policy is frozen.

Input definitions, experimental coordinates and protocol hashes are recorded in `manifest.json`. Reproduce selection with the research dependency group and `scripts/select_independent_panel.py`, passing the pinned full-pool files and original study definitions. The selector refuses a changed pool digest and does not read inference outputs.
