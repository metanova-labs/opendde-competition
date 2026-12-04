import contextlib
import fcntl
import hashlib
import os
import shlex
import subprocess
import tempfile
import time
import uuid
from dataclasses import asdict
from pathlib import Path

from .artifacts import Artifact
from .cli import pack
from .codec import atomic_json, loads
from .ec2_instances import HOST_KEY_BOOTSTRAP
from .runner import (
    DockerConfig,
    InfrastructureUnavailable,
    Limits,
    Quarantined,
    Run,
    RunFailure,
    docker_command,
    exchange,
)

ATTEST = """import hashlib,json,subprocess
from pathlib import Path
p=Path('/etc/opendde-worker.json');raw=p.read_bytes();manifest=json.loads(raw)
root=Path('/assets/opendde')
for name,expected in manifest['assets'].items():
 path=(root/name).resolve()
 if not path.is_relative_to(root) or path.stat().st_size!=expected['bytes']:raise ValueError('Asset identity differs')
 digest=hashlib.sha256()
 with path.open('rb') as stream:
  for chunk in iter(lambda:stream.read(1024**2),b''):digest.update(chunk)
 actual=digest.hexdigest()
 if actual!=expected['sha256']:raise ValueError('Asset checksum differs')
image=subprocess.check_output(['docker','image','inspect',manifest['image'],'--format','{{.Id}}'],text=True).strip()
gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,uuid,driver_version,memory.total','--format=csv,noheader,nounits'],text=True).strip().splitlines()
active=subprocess.check_output(['nvidia-smi','--query-compute-apps=pid','--format=csv,noheader'],text=True).strip()
if active or len(gpu)!=1:raise ValueError('GPU is not exclusively idle')
print(json.dumps({'manifest_sha256':hashlib.sha256(raw).hexdigest(),'image':image,'gpu':[v.strip() for v in gpu[0].split(',')]}))
"""


class EC2Runner:
    def __init__(
        self,
        instances,
        *,
        image,
        manifest_sha256,
        gpu_model,
        driver_version,
        watchdog,
        limits=None,
        clients=None,
    ):
        limits = limits or Limits()
        self.instances, self.limits = instances, limits
        self.image, self.manifest_sha256 = image, manifest_sha256
        self.gpu_model, self.driver_version = gpu_model, driver_version
        self.watchdog = watchdog
        if (
            not instances.config.lifetime_seconds
            > limits.setup_seconds + limits.prediction_seconds + 1320
        ):
            raise ValueError(
                "Instance expiry must include provisioning, both watchdogs and cleanup"
            )
        DockerConfig(image, limits)
        if clients is None:
            import boto3

            clients = {
                name: boto3.client(name, region_name=instances.config.region)
                for name in ("events", "lambda")
            }
        self.clients = clients
        self.marker = instances.state / ".quarantined"
        self.last_cleanup = None

    @property
    def profile(self):
        config = self.instances.config
        profile = {
            "isolation": "disposable-instance",
            "provider": "ec2",
            "region": config.region,
            "ami": config.ami,
            "instance_type": config.instance_type,
            "security_group": config.security_group,
            "subnet": config.subnet,
            "coordinator_cidr": config.coordinator_cidr,
            "image": self.image,
            "assets_manifest_sha256": self.manifest_sha256,
            "gpu_model": self.gpu_model,
            "driver_version": self.driver_version,
            "limits": asdict(self.limits),
            "timing": "coordinator-monotonic-including-transport",
        }
        if config.capacity_reservation is not None:
            profile["capacity_reservation"] = config.capacity_reservation
        return profile

    @contextlib.contextmanager
    def exclusive(self):
        fd = os.open(
            self.instances.state / ".execution.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600
        )
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise RunFailure("Another coordinator owns the disposable-worker lease") from error
            yield
        finally:
            os.close(fd)

    def verify_watchdog(self):
        name = self.watchdog["name"]
        rule = self.clients["events"].describe_rule(Name=name)
        targets = self.clients["events"].list_targets_by_rule(Rule=name)["Targets"]
        function = self.clients["lambda"].get_function_configuration(FunctionName=name)
        environment = function["Environment"]["Variables"]
        if (
            rule["State"] != "ENABLED"
            or rule.get("ScheduleExpression") != "rate(1 minute)"
            or not any(t["Arn"] == self.watchdog["arn"] for t in targets)
            or function["State"] != "Active"
            or function["CodeSha256"] != self.watchdog["code_sha256"]
            or environment["CAMPAIGN"] != self.instances.config.campaign
            or float(environment["CAMPAIGN_DEADLINE"])
            < time.time() + self.instances.config.lifetime_seconds
        ):
            raise Quarantined("Independent expiry watchdog does not match its frozen configuration")

    def prepare_execution(self, execution_id):
        with self.exclusive():
            if self.marker.exists():
                raise Quarantined("A disposable worker remains quarantined")
            self.verify_watchdog()
            self.instances.reserve(execution_id, HOST_KEY_BOOTSTRAP)

    def recover(self):
        with self.exclusive():
            if self.marker.exists():
                raise Quarantined("A disposable worker needs provider reconciliation")
            for path in sorted(self.instances.state.glob("*.json")):
                if loads(path.read_bytes())["phase"] != "destroyed":
                    self._destroy(path.stem)

    def reconcile(self, execution_id):
        with self.exclusive():
            receipt = self._destroy(execution_id)
            if all(
                loads(p.read_bytes())["phase"] == "destroyed"
                for p in self.instances.state.glob("*.json")
            ):
                self.marker.unlink(missing_ok=True)
            return receipt

    def _destroy(self, execution):
        try:
            self.last_cleanup = self.instances.destroy(execution)
            return self.last_cleanup
        except Exception as error:
            atomic_json(self.marker, {"execution": execution, "error_type": type(error).__name__})
            raise Quarantined("Disposable instance destruction is unconfirmed") from error

    def _prepare(self, execution, artifact, cancelled):
        self.instances.launch(execution)
        self.instances.wait_for_ssh(execution, cancelled=cancelled)
        self.instances.isolate(execution)
        probe = self.instances.command(
            execution, shlex.join(["sudo", "-n", "python3", "-c", ATTEST]), timeout=120
        )
        observed = loads(probe.stdout)
        if (
            observed["manifest_sha256"] != self.manifest_sha256
            or observed["image"] != self.image
            or observed["gpu"][0] != self.gpu_model
            or observed["gpu"][2] != self.driver_version
        ):
            raise Quarantined("Disposable runtime differs from the frozen execution profile")
        config = DockerConfig(
            self.image,
            self.limits,
            gpu_uuid=observed["gpu"][1],
            assets=((Path("/assets/opendde"), "/assets/opendde"),),
        )
        with tempfile.TemporaryDirectory(prefix="opendde-ec2-transfer-") as temp:
            archive = Path(temp) / "package.tar.gz"
            pack(artifact.directory, archive)
            with archive.open("rb") as stream:
                sha = hashlib.file_digest(stream, "sha256").hexdigest()
                stream.seek(0)
                subprocess.run(
                    self.instances.ssh(execution)
                    + ["umask 077; cat > /tmp/opendde-package.tar.gz"],
                    stdin=stream,
                    check=True,
                    timeout=180,
                    capture_output=True,
                )
        stage = (
            "set -eu; test ! -e /workspace/submission; "
            f"test \"$(sha256sum /tmp/opendde-package.tar.gz | cut -d' ' -f1)\" = {sha}; "
            "sudo -n mkdir -p /workspace/submission; "
            "sudo -n tar --extract --gzip --file=/tmp/opendde-package.tar.gz --directory=/workspace/submission --no-same-owner --no-same-permissions; "
            "sudo -n chmod -R a+rX /workspace/submission; rm /tmp/opendde-package.tar.gz"
        )
        self.instances.command(execution, stage, timeout=120)
        return config, observed

    def run(self, artifact, payload, *, execution_id=None, cancelled=None):
        execution = execution_id or str(uuid.uuid4())
        if not self.instances.path(execution).exists():
            self.prepare_execution(execution)
        with self.exclusive():
            self.last_cleanup = None
            if self.marker.exists():
                raise Quarantined("A prior disposable worker remains quarantined")
            process = None
            started = time.monotonic()
            try:
                try:
                    config, observed = self._prepare(execution, artifact, cancelled)
                except (Quarantined, InfrastructureUnavailable):
                    raise
                except Exception as error:
                    raise InfrastructureUnavailable(
                        f"Disposable worker preparation failed: {type(error).__name__}"
                    ) from error
                if cancelled is not None and cancelled.is_set():
                    raise RunFailure("Preparation cancelled by its coordinator")
                provision_seconds = time.monotonic() - started
                remote = Artifact(
                    artifact.sha256, Path("/workspace/submission"), artifact.entrypoint
                )
                command = ["sudo", "-n", *docker_command(config, remote, "opendde-execution")]
                process = subprocess.Popen(
                    self.instances.ssh(execution) + [shlex.join(command)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
                result = exchange(process, payload, self.limits, cancelled)
                lease = loads(self.instances.path(execution).read_bytes())
                return Run(
                    result.output,
                    result.prediction_seconds,
                    provision_seconds + result.setup_seconds,
                    result.stderr,
                    self.profile
                    | {
                        "instance": lease["instance"],
                        "execution": execution,
                        "gpu_uuid": observed["gpu"][1],
                        "provision_seconds": provision_seconds,
                        "entrypoint_setup_seconds": result.setup_seconds,
                        "worker_reuse": False,
                    },
                )
            finally:
                try:
                    self._destroy(execution)
                finally:
                    if process is not None:
                        if process.poll() is None:
                            process.kill()
                        with contextlib.suppress(subprocess.TimeoutExpired):
                            process.wait(timeout=5)
                        for stream in (process.stdin, process.stdout, process.stderr):
                            if stream is not None and not stream.closed:
                                stream.close()
