# OpenDDE competition rules

1. **Frozen stock weights.** Load and execute the organizer-mounted read-only stock checkpoint (`opendde_v2.pt`, verified by SHA-256) unchanged. Do not bundle replacement weights, fine-tuned checkpoints, distilled models, LoRA/adapters, or quantized/modified weight tensors. Any language, GPU kernel (CUDA/Triton/CUTLASS/FlashAttention), compiler, memory layout, sampling, or runtime optimization operating on the frozen weights is permitted.
2. **Genuine inference.** Compute predictions from the delivered inputs. No case-indexed answer databases, lookup tables, cached predictions, or fabricated outputs. Explain any non-trivial packaged assets for review.
3. **Fair timing.** Prepare dependencies and load weights before printing `READY`. Optional input-independent warm-up is allowed within the setup limit. Do no challenge-dependent work before input delivery. Scoring uses external wall-clock time from input delivery through complete output and process exit.
4. **Isolation.** No network access, sandbox escapes, credential/host access, persistence across runs, background processes, or interference with evaluation.
5. **Immutable submissions.** Each intentional upload has its own digest and credit charge. Changed code or assets require a new upload and review. Only `ready` packages reach GPU evaluation.
6. **Fidelity, then speed.** Challengers must pass `single-structure-v4` fidelity against stock references and beat the incumbent by the contract speed margin across two independent confirmation rounds to become the new incumbent.
7. **Review holds.** Suspected violations or opaque assets are marked `needs_human_review` with concrete evidence, not automatically disqualified.
