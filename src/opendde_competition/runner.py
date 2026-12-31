import contextlib
import fcntl
import os
import selectors
import subprocess
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from .artifacts import Artifact
from .codec import atomic_json, dumps, finite, loads

GPU_MAX_START_C = 65
GPU_COOLDOWN_SECONDS = 120


class RunFailure(Exception):
    def __init__(self, message, stderr=""):
        super().__init__(message)
        self.stderr = stderr


class InfrastructureUnavailable(RunFailure):
    pass


class Quarantined(RunFailure):
    pass


@dataclass(frozen=True)
class Limits:
    setup_seconds: float = 600
    prediction_seconds: float = 3600
    stdout_bytes: int = 512 * 1024**2
    stderr_bytes: int = 2 * 1024**2
    input_bytes: int = 1024**3
    memory_bytes: int = 16 * 1024**3
    tmp_bytes: int = 4 * 1024**3
    cpus: int = 4
    pids: int = 256

    def __post_init__(self):
        for value in self.__dict__.values():
            if finite(value, minimum=0) == 0:
                raise ValueError("Resource limits must be positive")


@dataclass(frozen=True)
class Run:
    output: dict
    prediction_seconds: float
    setup_seconds: float
    stderr: str
    provenance: dict = field(default_factory=dict)


class Runner(Protocol):
    def run(self, artifact: Artifact, payload: dict) -> Run: ...
    def recover(self) -> None: ...


def exchange(
    process: subprocess.Popen, payload: dict, limits: Limits, cancelled=None, on_stderr=None
) -> Run:
    wire = dumps(payload) + b"\n"
    if len(wire) > limits.input_bytes:
        raise RunFailure("Challenge exceeds input limit")
    start = time.monotonic()
    revealed = None
    stdout, stderr = bytearray(), bytearray()
    sent = 0
    ready = False
    assert process.stdin and process.stdout and process.stderr
    with selectors.DefaultSelector() as selector:
        for stream, tag in ((process.stdout, "out"), (process.stderr, "err")):
            os.set_blocking(stream.fileno(), False)
            selector.register(stream, selectors.EVENT_READ, tag)
        os.set_blocking(process.stdin.fileno(), False)
        while selector.get_map() or process.poll() is None:
            if cancelled is not None and cancelled.is_set():
                raise RunFailure("Execution cancelled by its coordinator")
            now = time.monotonic()
            deadline = (
                start + limits.setup_seconds
                if revealed is None
                else revealed + limits.prediction_seconds
            )
            if now > deadline:
                raise RunFailure(
                    "Preparation watchdog" if revealed is None else "Prediction watchdog"
                )
            for key, _ in selector.select(timeout=min(0.01, max(0, deadline - now))):
                if key.data == "in":
                    try:
                        sent += os.write(key.fd, wire[sent : sent + 65536])
                    except BrokenPipeError as error:
                        raise RunFailure("Input pipe closed before challenge delivery") from error
                    if sent == len(wire):
                        selector.unregister(key.fileobj)
                        process.stdin.close()
                    continue
                chunk = os.read(key.fd, 65536)
                if not chunk:
                    selector.unregister(key.fileobj)
                    continue
                target, cap = (
                    (stdout, limits.stdout_bytes)
                    if key.data == "out"
                    else (stderr, limits.stderr_bytes)
                )
                target.extend(chunk)
                if len(target) > cap:
                    raise RunFailure("Output limit exceeded")
                if key.data == "err" and on_stderr is not None:
                    on_stderr(chunk)
                if key.data == "out" and not ready:
                    if len(stdout) > 1024:
                        raise RunFailure("Readiness message exceeds protocol limit")
                    if b"\n" not in stdout:
                        continue
                    line, rest = bytes(stdout).split(b"\n", 1)
                    if loads(line) != {"type": "ready", "schema": 1} or rest:
                        raise RunFailure("Invalid readiness handshake")
                    stdout.clear()
                    if process.poll() is not None:
                        raise RunFailure("Process exited before receiving challenge")
                    ready = True
                    revealed = time.monotonic()
                    selector.register(process.stdin, selectors.EVENT_WRITE, "in")
        code = process.wait(timeout=5)
        end = time.monotonic()
    if not ready or sent != len(wire) or code != 0:
        raise RunFailure(
            "Entrypoint failed or did not finish the protocol",
            stderr.decode("utf-8", errors="replace"),
        )
    try:
        message = loads(stdout)
        if (
            not isinstance(message, dict)
            or set(message) != {"type", "output"}
            or message["type"] != "result"
        ):
            raise ValueError("Invalid result message")
    except (ValueError, RecursionError) as error:
        raise RunFailure("Invalid bounded result JSON") from error
    return Run(
        message["output"],
        end - revealed,
        revealed - start,
        stderr.decode("utf-8", errors="replace"),
    )


@dataclass(frozen=True)
class DockerConfig:
    image: str
    limits: Limits = Limits()
    gpu_uuid: str | None = None
    runtime: str = "runc"
    assets: tuple[tuple[Path, str], ...] = ()

    def __post_init__(self):
        import re

        if not re.fullmatch(r"sha256:[0-9a-f]{64}", self.image):
            raise ValueError("Pin an inspected local image by immutable image ID")
        if self.gpu_uuid is not None and not re.fullmatch(r"GPU-[0-9a-fA-F-]+", self.gpu_uuid):
            raise ValueError("Select a single GPU UUID")
        if self.runtime not in {"runc", "nvidia", "runsc"}:
            raise ValueError("Unsupported runtime")
        for source, target in self.assets:
            if (
                not source.is_absolute()
                or not target.startswith("/assets/")
                or ".." in Path(target).parts
                or "," in str(source) + target
            ):
                raise ValueError("Invalid organizer-controlled read-only asset mount")


def docker_command(config: DockerConfig, artifact: Artifact, name: str):
    if not artifact.directory.is_absolute() or "," in str(artifact.directory):
        raise ValueError("Invalid artifact mount")
    limits = config.limits
    argv = [
        "docker",
        "run",
        "--pull=never",
        "--name",
        name,
        "--label",
        "opendde.contest=worker",
        "--hostname",
        "contest",
        "--runtime",
        config.runtime,
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges:true",
        "--user=10001:10001",
        f"--memory={limits.memory_bytes}",
        f"--memory-swap={limits.memory_bytes}",
        f"--cpus={limits.cpus}",
        f"--pids-limit={limits.pids}",
        "--ulimit=nofile=1024:1024",
        "--ulimit=core=0:0",
        "--ipc=private",
        "--shm-size=64m",
        "--log-driver=none",
        "--tmpfs",
        f"/tmp:rw,exec,nosuid,nodev,size={limits.tmp_bytes},mode=1777",
        "--workdir=/submission",
        "--env=HOME=/tmp",
        "--env=USER=contest",
        "--env=LOGNAME=contest",
        "--env=TORCHINDUCTOR_CACHE_DIR=/tmp/torchinductor",
        "--env=TRITON_CACHE_DIR=/tmp/triton",
        "--env=XDG_CACHE_HOME=/tmp/cache",
        "--env=PYTHONDONTWRITEBYTECODE=1",
        "--env=PYTHONUNBUFFERED=1",
        "--env=NVIDIA_DRIVER_CAPABILITIES=compute,utility",
        "--mount",
        f"type=bind,src={artifact.directory},dst=/submission,readonly",
        "--interactive",
    ]
    if config.gpu_uuid:
        argv += ["--gpus", f"device={config.gpu_uuid}"]
    for source, target in config.assets:
        argv += ["--mount", f"type=bind,src={source},dst={target},readonly"]
    return argv + ["--entrypoint", artifact.entrypoint[0], config.image, *artifact.entrypoint[1:]]


class DockerRunner:
    def __init__(self, config: DockerConfig, state: Path):
        self.config = config
        self.state = state
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.marker = state / "QUARANTINED.json"
        self.last_cleanup = None

    @property
    def profile(self):
        return {
            "image": self.config.image,
            "gpu": self.config.gpu_uuid,
            "gpu_configuration": self._gpu_configuration() if self.config.gpu_uuid else None,
            "runtime": self.config.runtime,
            "limits": asdict(self.config.limits),
            "assets": [[str(source), target] for source, target in self.config.assets],
            "isolation": "local-container",
            "gpu_readiness": {
                "maximum_temperature_c": GPU_MAX_START_C,
                "watchdog_seconds": GPU_COOLDOWN_SECONDS,
            }
            if self.config.gpu_uuid
            else None,
        }

    def _command(self, *args):
        return subprocess.run(args, check=True, capture_output=True, text=True, timeout=30)

    @contextlib.contextmanager
    def exclusive(self):
        path = Path("/tmp/opendde-contest-docker.lock")
        fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise RunFailure("Another process owns the Docker evaluation worker") from error
            yield
        finally:
            os.close(fd)

    def _gpu_configuration(self):
        return self._command(
            "nvidia-smi",
            "-i",
            self.config.gpu_uuid,
            "--query-gpu=name,uuid,driver_version,memory.total,compute_mode,power.limit,clocks.applications.graphics,clocks.applications.memory",
            "--format=csv,noheader,nounits",
        ).stdout.strip()

    def _gpu_idle(self):
        if self.config.gpu_uuid:
            profile = self._gpu_configuration()
            profile_path = self.state / "gpu-profile.json"
            if profile_path.exists() and loads(profile_path.read_bytes())["profile"] != profile:
                raise Quarantined("GPU configuration changed between runs")
            if not profile_path.exists():
                atomic_json(profile_path, {"profile": profile})
            result = self._command(
                "nvidia-smi",
                "-i",
                self.config.gpu_uuid,
                "--query-compute-apps=pid",
                "--format=csv,noheader",
            )
            if result.stdout.strip():
                raise Quarantined("GPU still has active compute processes")
            start = time.monotonic()
            while True:
                value = self._command(
                    "nvidia-smi",
                    "-i",
                    self.config.gpu_uuid,
                    "--query-gpu=temperature.gpu",
                    "--format=csv,noheader,nounits",
                ).stdout.strip()
                try:
                    temperature = finite(float(value), minimum=0)
                except ValueError as error:
                    raise Quarantined("GPU temperature could not be verified") from error
                elapsed = time.monotonic() - start
                if temperature <= GPU_MAX_START_C:
                    return {"temperature_c": temperature, "cooldown_seconds": elapsed}
                if elapsed >= GPU_COOLDOWN_SECONDS:
                    raise Quarantined("GPU did not cool to its frozen readiness limit")
                time.sleep(1)

    def _clean(self, name):
        existing = self._command("docker", "ps", "-aq", "--filter", f"name=^/{name}$")
        if existing.stdout.strip():
            self._command("docker", "rm", "-f", "-v", name)
        remaining = self._command("docker", "ps", "-aq", "--filter", f"name=^/{name}$")
        if remaining.stdout.strip():
            raise Quarantined("Container removal could not be confirmed")
        readiness = self._gpu_idle()
        self.last_cleanup = {
            "schema": 1,
            "container": name,
            "removed_ids": existing.stdout.split(),
            "absence_verified": True,
            "gpu_idle_verified": self.config.gpu_uuid is not None,
            "gpu_readiness": readiness,
            "method": "sandbox_destroyed",
            "checked_at": datetime.now(UTC).isoformat(),
        }

    def reconcile(self, execution_id):
        name = "opendde-eval-" + uuid.UUID(execution_id).hex
        with self.exclusive():
            self._clean(name)
        return self.last_cleanup

    def recover(self):
        with self.exclusive():
            self._recover()

    def _recover(self):
        if self.marker.exists():
            raise Quarantined("Worker is quarantined; investigate or replace it")
        try:
            stale = self._command("docker", "ps", "-aq", "--filter", "label=opendde.contest=worker")
            for name in stale.stdout.split():
                self._clean(name)
            self._gpu_idle()
        except Exception as error:
            atomic_json(
                self.marker, {"reason": "recovery_failed", "error_type": type(error).__name__}
            )
            raise Quarantined("Worker recovery failed") from error

    def run(
        self, artifact: Artifact, payload: dict, *, execution_id=None, cancelled=None, on_stderr=None
    ) -> Run:
        with self.exclusive():
            return self._run(artifact, payload, execution_id, cancelled, on_stderr)

    def _run(
        self, artifact: Artifact, payload: dict, execution_id=None, cancelled=None, on_stderr=None
    ) -> Run:
        self.last_cleanup = None
        if self.marker.exists():
            raise Quarantined("Worker is quarantined")
        readiness = self._gpu_idle()
        name = "opendde-eval-" + (uuid.UUID(execution_id).hex if execution_id else uuid.uuid4().hex)
        if self._command("docker", "ps", "-aq", "--filter", f"name=^/{name}$").stdout.strip():
            raise Quarantined("Execution identity already exists; reconcile it before recovery")
        process = subprocess.Popen(
            docker_command(self.config, artifact, name),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            measured = exchange(process, payload, self.config.limits, cancelled, on_stderr)
            inspection = loads(self._command("docker", "container", "inspect", name).stdout)[0]
            if inspection["State"].get("OOMKilled") or inspection["State"]["ExitCode"] != 0:
                raise RunFailure("Container failed or exceeded memory limit")
            return Run(
                measured.output,
                measured.prediction_seconds,
                measured.setup_seconds,
                measured.stderr,
                {
                    "image": inspection["Image"],
                    "gpu": self.config.gpu_uuid,
                    "runtime": self.config.runtime,
                    "container_state": inspection["State"],
                    "gpu_readiness": readiness,
                },
            )
        except RunFailure as error:
            atomic_json(
                self.state / "last-failure.private.json",
                {"error": str(error), "stderr": error.stderr},
            )
            raise
        finally:
            try:
                self._clean(name)
            except Exception as error:
                atomic_json(
                    self.marker,
                    {
                        "reason": "cleanup_failed",
                        "container": name,
                        "error_type": type(error).__name__,
                    },
                )
                raise Quarantined("Cleanup uncertain; worker quarantined") from error
            finally:
                if process.poll() is None:
                    process.kill()
                with contextlib.suppress(subprocess.TimeoutExpired):
                    process.wait(timeout=5)
                for stream in (process.stdin, process.stdout, process.stderr):
                    if stream and not stream.closed:
                        stream.close()
