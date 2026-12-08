# Executed A100 resource and cleanup checks

Both checks passed on the dedicated persistent A100 workspace using the frozen version-15 source. [Source fingerprints](source.json) and the exact executed scripts accompany the receipts. No scientific fidelity policy was approved by these checks.

## Largest output batch

The five predeclared largest-output cases from the frozen pool produced all **25 target structures**, plus five public warm-up structures. None belongs to the reserved validation panel. The cases are 7EIJ, 7X7I, 6J0P, 1N5U and 6J1F; [the challenge](challenge.json) preserves their complete identities and seeds.

| Measurement | Observed value |
| --- | ---: |
| Preparation, including loading and warm-up | 89.64 seconds |
| External prediction interval for the entire five-case batch | 342.70 seconds |
| Complete encoded output | 157.61 MiB, below the 192 MiB limit |
| Observed peak GPU memory, sampled approximately once per second | 27.24 GiB on the 80 GiB GPU |
| Peak coordinator resident memory | 2.85 GiB |
| Cleanup | Container absence and idle GPU confirmed |

The coordinator memory figure does not measure the container's host-memory peak, and sampled GPU usage can miss brief peaks. This was a resource/protocol check, with CPU analysis work also running. Its timings are not competitive noise calibration or a representative pool average. Fresh-container timing collection waits for those analyses to finish.

[The result](model-envelope.json) includes exact byte counts, runtime limits, reference digest, device configuration and cleanup evidence. The full private local archive contains the actual compressed predictions; both archive and prediction checksums were verified after download. [Preservation receipt](archive.json).

## Disruptive CUDA jobs

All **11 executions** have confirmed container and GPU-context cleanup: three initial controls, queued CUDA work, a detached GPU child, an out-of-memory request, a 4 GiB canary write/read pair, and three subsequent controls. The two hanging workloads hit their prediction watchdogs; the oversized allocation produced the expected CUDA out-of-memory error. The subsequent allocation found no canary words in its tested 4 GiB region. Every cleanup query reported 0 MiB of device memory in use.

![Actual control intervals](cuda-control-times.png)

The post/pre median ratio was **1.0459**, below the predeclared broad 1.5 threshold. Six matrix-workload controls can detect substantial carryover; they do not establish that a 5% competition speed threshold is reliable. The upcoming repeated stock batches test that separately. These probes also do not prove resistance to unknown kernel/driver exploits or complete sanitization of every physical memory location.

[Full probe receipts](gpu-isolation.json), [execution log](gpu-isolation-v15.log), [control CSV](cuda-control-times.csv), and [plot provenance](plot-provenance.json) preserve the executed evidence.
