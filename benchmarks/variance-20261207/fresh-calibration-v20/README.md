# Expanded analysis of the same fresh-container collection

The 300-container [version 16 collection](../fresh-calibration-v16/README.md) continues unchanged. Version 20 is a source bundle for subsequent Linux regression tests and expanded calibration analysis, not a new prediction campaign or an approved policy.

The [version four procedure](../partial-reuse/version-four-plan.json) was fixed before opening fresh-container fidelity outputs. It adds partial-copy controls and a separate within-call separation threshold. The expanded reports retain the previous distance and between-call comparisons, so an additional legacy analysis is unnecessary. Its unstarted launcher was preserved and replaced, and the obsolete waiting selector was stopped. The [sequencing receipt](analysis-supersession.json) records exactly that change; the active collector, frozen protocol and original outputs were not modified.

The local queue waits for collection completion before uploading the [checksummed source bundle](source.json). Staging then verifies the archive, waits for the data archive to finish, runs the API/evaluator regression suites, analyzes all four repeat counts, and selects a candidate gate with explicit calibration reanalysis. Only scorer/analysis source differences are allowed; the original collector and runtime sources must still match. This prepares a gate for untouched validation and does not launch the holdout automatically.

At preparation, the local evaluator passed 201 tests with six Linux Docker skips, and the API model tests passed 24. Those are local invocations. The queued Linux checks and scientific selection have not completed merely because these scripts exist. Production and live submissions remain untouched.
