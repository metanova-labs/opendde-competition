"""Coordinator-side timing for a disposable worker supplied by a trusted provisioner."""

import contextlib
import shlex
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from .artifacts import Artifact
from .cli import pack
from .runner import DockerConfig, Limits, Quarantined, Run, docker_command, exchange


class WorkerLease(Protocol):
    def prepare(self, archive: Path) -> DockerConfig:
        """Provision approved image/assets, unpack the validated archive at /workspace/submission."""
        ...

    def command(self, shell_command: str) -> list[str]:
        """Return an SSH command with host-key verification and no agent forwarding."""
        ...

    def destroy_and_verify(self) -> None:
        """Terminate the entire worker through its provider and confirm absence."""
        ...


class DisposableRemoteRunner:
    def __init__(self, lease: Callable[[], WorkerLease], limits: Limits):
        self.lease = lease
        self.limits = limits
        self.quarantined = False

    def recover(self):
        if self.quarantined:
            raise Quarantined("A prior worker's destruction is unconfirmed")

    def run(self, artifact: Artifact, payload: dict) -> Run:
        self.recover()
        worker = self.lease()
        process = None
        try:
            with tempfile.TemporaryDirectory(prefix="contest-transfer-") as temp:
                archive = Path(temp) / "submission.tar.gz"
                pack(artifact.directory, archive)
                config = worker.prepare(archive)
            remote_artifact = Artifact(
                artifact.sha256, Path("/workspace/submission"), artifact.entrypoint
            )
            command = shlex.join(docker_command(config, remote_artifact, "contest-single-run"))
            process = subprocess.Popen(
                worker.command(command),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            measured = exchange(process, payload, self.limits)
            return Run(
                measured.output,
                measured.prediction_seconds,
                measured.setup_seconds,
                measured.stderr,
                {
                    "image": config.image,
                    "gpu": config.gpu_uuid,
                    "timing": "coordinator-observed, including transport",
                    "worker_reuse": False,
                },
            )
        finally:
            try:
                worker.destroy_and_verify()
            except Exception as error:
                self.quarantined = True
                raise Quarantined("Worker destruction unconfirmed; stop evaluations") from error
            finally:
                if process:
                    if process.poll() is None:
                        process.kill()
                    with contextlib.suppress(subprocess.TimeoutExpired):
                        process.wait(timeout=5)
                    for stream in (process.stdin, process.stdout, process.stderr):
                        if stream and not stream.closed:
                            stream.close()
