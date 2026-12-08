# Security boundaries

Submitted archives, entrypoints, dependencies, weights, logs, and results are untrusted. The organizer controls the controller, reference package, runtime image, case construction, policy, calibration approval, and infrastructure. The test worker and private evidence directory are not participant-facing services.

## Enforced controls

- Only an exact frozen package marked `ready` can reach GPU evaluation. Pending and held packages are skipped without blocking later eligible work. Scoped review decisions bind the archive digest and observed prior status; an interrupted or stale review cannot approve by default. Review complements the execution boundary and follows the shared [rules](rules.md).
- Archives are content-addressed and rehashed before execution. Extraction rejects traversal, symlinks, hard links, devices, FIFOs, sparse files, duplicate paths, and excessive sizes/member counts. A bounded subprocess parses archives with CPU, memory, open-file, wall-time, and file-size limits on Linux. Artifact storage has a quota and free-space reserve.
- Every execution gets a fresh copy from the verified archive, a new non-root container, and ephemeral scratch. The root filesystem, submission, and organizer assets are read-only. All capabilities are dropped; `no-new-privileges`, private IPC, the selected Docker runtime's default seccomp policy, and CPU/RAM/process/file-descriptor limits apply.
- Network access is disabled. No Docker socket, provider credentials, host directories, case pool, reference outputs, or other submissions are mounted. Only the selected GPU UUID is exposed. Scratch is `nosuid,nodev` but executable because Triton compiles and loads shared libraries there.
- Input arrives only after readiness. The external controller bounds stdout/stderr, validates a complete result, and ignores participant timing claims. There are no participant-selected output paths on the host.
- Cleanup removes the entire container and its volumes, confirms container absence, checks for GPU compute processes, waits for temperature at or below the frozen 65 °C start limit (up to 120 seconds), and compares the GPU's configuration with its recorded profile. Cleanup uncertainty quarantines the worker and halts evaluation. Restart recovery handles stale labeled containers before claiming another job.
- Evidence and state directories are private to the organizer. Do not expose the detailed results or logs as participant feedback; they contain hidden inputs and reference-derived measurements.

## What the Docker tests establish

The tests exercise the actual configured container boundary: user identity, capabilities, privilege escalation flags, read-only mounts, denied networking, absence of known host credentials and daemon sockets, bounded scratch/logs/processes/RAM, watchdog termination, and descendant cleanup. CUDA probes test backlog, descendant GPU work, out-of-memory failure, and post-failure control runs. These are controlled defensive fixtures, not a proof that every exploit is impossible.

Docker and an NVIDIA GPU share the worker's kernel and driver. A driver or kernel exploit could compromise that worker. Non-root execution does not eliminate that risk, and a GPU UUID is not a VRAM quota. The entire GPU is assigned exclusively; host RAM limits do not constrain device memory. Temperature, power management, and hardware state can also affect later measurements even without a surviving process. The readiness fence records temperature and waiting time before reuse; it does not claim identical clocks or temperature during an entrant's own warm-up and inference. Paired timing controls still measure the residual noise.

## Production boundary

Use a dedicated persistent GPU execution host, with fresh restricted containers per execution. Keep the submission API, credit ledger, PostgreSQL and durable object store on separate trusted services. The worker has a scoped evaluation key; submission processes receive no service credentials. Keep container tooling, kernel and NVIDIA driver patched. Verify process, GPU-context and scratch cleanup before reuse; quarantine uncertain cleanup instead of clearing the marker to continue.

This boundary assumes the host kernel, driver and trusted worker remain intact. It cannot prove resistance to unknown kernel or GPU-driver exploits. A suspected host compromise requires rebuilding the host and revoking its worker key. Persistent hardware does not mean persistent participant containers or shared writable caches. The optional `EC2Runner` is retained for deployments that choose machine-level replacement; its historical acceptance work is not a requirement for the persistent-worker workflow.

The separate API implements authenticated size-limited ingestion, retention, backup/restore and essential monitoring. The submission API feature branch is tested with isolated databases, private buckets and test identities. Public publication and the live Nova Services deployment remain outside this phase. Blueprint supplies development patterns; the concrete GPU controls are verified independently.

## Hidden data and feedback

Freeze packages, a versioned diverse pool, the sampling algorithm and the future-block rule before selecting a challenge. Derive the draw and seeds from the committed future block, with no discretionary redraw. The pool may be public: selected cases become reproducible when the block is known, and the committed package must then run without external access. A large pool reduces guessing but cannot prevent a participant from precomputing public cases; do not describe it as a proof against caching or training overlap. Runtime resource limits and an adequate workload distribution remain necessary.

Do not return reference structures or detailed per-case distances as live participant feedback. Public development cases in this repository are not unseen validation cases. Repeated score feedback can leak information, so define submission/rate limits and coarse feedback before connecting a public API.

The running Nova Services API and existing competitions are unchanged. The staged adapter uses the real upload endpoint and delivery process, with generated test identities and credits.
