# Saved-data reference-cluster investigation

This CPU-only investigation reused all saved predictions from three 72-case studies and the 24-case confirmation. It took 5 minutes 11 seconds and bought no additional inference. The exploratory alternative accepts a compatible, chemically valid group of three after five default calls instead of requiring four. All already eligible references, structural bounds and output tolerances remain identical.

| Saved panel | Original eligible | Alternative eligible | Additional stock replays passing |
| --- | --- | --- | --- |
| First 72 cases | 34 | 40 | 8/12 |
| Second 72 cases | 41 | 49 | 13/16 |
| Third 72 cases | 39 | 47 | 16/16 |
| 24-case confirmation | 10 | 12 | 2/2 |
| Total | 124/240 | 148/240 | 39/46 |

All 648 required damaged-output controls on the 24 additional cases were rejected. Of their 46 stock replays, 45 had valid chemistry. More coverage therefore does not establish equally reliable references: some added default clusters disagree with subsequent stock predictions. For example, the additional 8G62 replay places the ligand over 23 Å from experiment; its rejection is meaningful. Two 4X3L replays disagree with the calibrated protein bound despite accurate ligand placement.

**The alternative has not been adopted.** This analysis is exploratory and cannot relabel the failed confirmation as passing. It reuses outcomes already inspected, rather than providing an untouched validation set. The production evaluator and original reports are unchanged.

The four JSON reports contain the newly eligible cases, exact calibration groups, full assessments and source/output hashes. Their partial JSONL logs, the analysis script, plan and execution receipt are retained for reproducibility. Previously eligible cases reuse their preserved baseline results and are not counted as new trials.
