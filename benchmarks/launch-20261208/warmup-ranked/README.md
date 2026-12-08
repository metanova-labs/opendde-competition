# Warm-up confirmation for the ranked reference

The earlier [MSA-enabled warm-up study](../warmup-msa/README.md) used one internal diffusion sample per complex. The launch reference now produces five internal candidates and returns its highest-ranked answer. This confirmation closes that specific configuration gap; it does not change the frozen fidelity rule or consume untouched validation cases.

The [plan](plan.json) uses the same three previously observed complexes, inputs, seeds and six matched condition/case orderings as the earlier study. Eighteen fresh containers compare zero, one and five public warm-up samples. They return 54 answers from 270 internal target candidates, plus 36 computed public warm-up structures. The zero-warm-up package is byte-identical to the frozen validation reference, and the full execution limits also match. The [freeze receipt](freeze-receipt.json) records those checks before any new predictions.

Loading, optional warm-up, externally timed prediction, first-case diagnostics and full runner time remain separate. The analysis still reproduces every existing N1 summary and paired difference exactly. No automatic timing-policy approval is inferred from this research script.

Status: prepared and frozen; inference has not started. Run only after the ongoing validation and its CPU-intensive preservation work finish, on an idle GPU host. Preserve every planned result and report the measured outcome before deciding whether the current zero-required-warm-up policy needs any revision.
