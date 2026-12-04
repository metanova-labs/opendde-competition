# Security boundaries

Submitted archives, entrypoints, dependencies, weights, logs, and results are untrusted. The organizer controls the controller, reference package, runtime image, case construction, policy, calibration approval, and infrastructure. The test worker and private evidence directory are not participant-facing services.

## Enforced controls

- Archives are content-addressed and rehashed before execution. Extraction rejects traversal, symlinks, hard links, devices, FIFOs, sparse files, duplicate paths, and excessive sizes/member counts. A bounded subprocess parses archives with CPU, memory, open-file, wall-time, and file-size limits on Linux. Artifact storage has a quota and free-space reserve.
- Every execution gets a fresh copy from the verified archive, a new non-root container, and ephemeral scratch. The root filesystem, submission, and organizer assets are read-only. All capabilities are dropped; `no-new-privileges`, private IPC, the selected Docker runtime's default seccomp policy, and CPU/RAM/process/file-descriptor limits apply.
- Network access is disabled. No Docker socket, provider credentials, host directories, case pool, reference outputs, or other submissions are mounted. Only the selected GPU UUID is exposed. Scratch is `nosuid,nodev` but executable because Triton compiles and loads shared libraries there.
- Input arrives only after readiness. The external controller bounds stdout/stderr, validates a complete result, and ignores participant timing claims. There are no participant-selected output paths on the host.
- Cleanup removes the entire container and its volumes, confirms container absence, checks for GPU compute processes, and compares the GPU's configuration with its recorded profile. Cleanup uncertainty quarantines the worker and halts evaluation. Restart recovery handles stale labeled containers before claiming another job.
- Evidence and state directories are private to the organizer. Do not expose the detailed results or logs as participant feedback; they contain hidden inputs and reference-derived measurements.

## What the Docker tests establish

The tests exercise the actual configured container boundary: user identity, capabilities, privilege escalation flags, read-only mounts, denied networking, absence of known host credentials and daemon sockets, bounded scratch/logs/processes/RAM, watchdog termination, and descendant cleanup. CUDA probes test backlog, descendant GPU work, out-of-memory failure, and post-failure control runs. These are controlled defensive fixtures, not a proof that every exploit is impossible.

Docker and an NVIDIA GPU share the worker's kernel and driver. A driver or kernel exploit could compromise that worker. Non-root execution does not eliminate that risk, and a GPU UUID is not a VRAM quota. The entire GPU is assigned exclusively; host RAM limits do not constrain device memory. Temperature, power management, and hardware state can also affect later measurements even without a surviving process.

## Production boundary

The persistent A100 is an authorized development environment for organizer-controlled fixtures. It is not a deployment approval for hostile public submissions on a controller host. Put the queue, signing/approval material, provider credentials, case pool, and reference evidence on a separate coordinator. Give execution workers only their current frozen package, common public assets, and current challenge. Destroy a worker at the provider boundary after a potentially hostile execution; verify destruction before reusing capacity.

`EC2Runner` implements a fresh provider machine per execution, credential-free worker provisioning, strict SSH host-key bootstrap, runtime/asset verification, blocked network egress and metadata, a separate expiry watchdog, and provider-confirmed instance/disk destruction. The [worker guide](disposable-workers.md) records configuration and recovery. The CPU infrastructure campaign has executed evidence; actual disposable GPU/model acceptance is still pending. Provider and driver isolation guarantees remain part of the deployment review.

The separate API implements authenticated size-limited ingestion, retention, backup/restore and essential monitoring. Its full real-model history was restored onto independent infrastructure. Network builds, public feedback and the live submission-service adapter remain outside this phase. Existing Blueprint implementations are development references, but their privileges and guarantees must be checked for the actual GPU deployment.

## Hidden data and feedback

Freeze packages, a versioned diverse pool, the sampling algorithm and the future-block rule before selecting a challenge. Derive the draw and seeds from the committed future block, with no discretionary redraw. The pool may be public: selected cases become reproducible when the block is known, and the committed package must then run without external access. A large pool reduces guessing but cannot prevent a participant from precomputing public cases; do not describe it as a proof against caching or training overlap. Runtime resource limits and an adequate workload distribution remain necessary.

Do not return reference structures or detailed per-case distances as live participant feedback. Public development cases in this repository are not unseen validation cases. Repeated score feedback can leak information, so define submission/rate limits and coarse feedback before connecting a public API.

The running Nova Services API and existing competitions are outside this phase. The adapter currently reads organizer-owned fixture files only.
