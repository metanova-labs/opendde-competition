import fcntl
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath

from .codec import dumps, loads

HEX = re.compile(r"[0-9a-f]{64}\Z")


class StorageUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class ArchiveLimits:
    compressed_bytes: int = 256 * 1024**2
    expanded_bytes: int = 1024**3
    file_bytes: int = 256 * 1024**2
    members: int = 10000
    storage_bytes: int = 32 * 1024**3

    def __post_init__(self):
        if any(type(value) is not int or value <= 0 for value in self.__dict__.values()):
            raise ValueError("Archive limits must be positive integers")


@dataclass(frozen=True)
class Artifact:
    sha256: str
    directory: Path
    entrypoint: tuple[str, ...]


def manifest(directory: Path) -> tuple[str, ...]:
    path = directory / "submission.json"
    try:
        if path.stat().st_size > 16384:
            raise ValueError("Manifest too large")
        data = loads(path.read_bytes())
    except OSError as error:
        raise ValueError("Package manifest is missing or unreadable") from error
    if set(data) != {"schema", "entrypoint"} or data["schema"] != 1:
        raise ValueError("Unsupported submission manifest")
    argv = data["entrypoint"]
    if not isinstance(argv, list) or not 1 <= len(argv) <= 64:
        raise ValueError("Entrypoint must be a bounded argument list")
    if any(not isinstance(arg, str) or not arg or len(arg) > 4096 or "\x00" in arg for arg in argv):
        raise ValueError("Invalid entrypoint argument")
    if not argv[0].startswith("/"):
        raise ValueError("Executable must be absolute in the organizer-approved image")
    return tuple(argv)


class ArtifactStore:
    def __init__(self, root: Path, limits=ArchiveLimits()):
        self.root = root.resolve()
        self.limits = limits
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)

    def ingest(self, source: Path, expected_sha256: str) -> Artifact:
        with (self.root / "ingest.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return self._ingest(source, expected_sha256)

    def clear(self):
        with (self.root / "ingest.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            for path in self.root.iterdir():
                if not (HEX.fullmatch(path.name) or path.name.startswith("stage-")):
                    continue
                if path.is_symlink() or not path.is_dir():
                    raise StorageUnavailable("Unexpected package cache entry")
                for directory, _, _ in os.walk(path, followlinks=False):
                    Path(directory).chmod(0o700)
                shutil.rmtree(path)

    def _ingest(self, source: Path, expected_sha256: str) -> Artifact:
        if not HEX.fullmatch(expected_sha256):
            raise ValueError("Invalid archive digest")
        reserve = (
            min(source.stat().st_size, self.limits.compressed_bytes) + self.limits.expanded_bytes
        )
        used = sum(path.stat().st_size for path in self.root.rglob("*") if path.is_file())
        if (
            used + reserve > self.limits.storage_bytes
            or shutil.disk_usage(self.root).free < reserve + 64 * 1024**2
        ):
            raise StorageUnavailable("Artifact storage quota or free-space reserve exceeded")
        with tempfile.TemporaryDirectory(dir=self.root, prefix="stage-") as temporary:
            stage = Path(temporary)
            packed = stage / "archive.tar"
            hasher = hashlib.sha256()
            total = 0
            with source.open("rb") as reader, packed.open("xb") as writer:
                while chunk := reader.read(1024**2):
                    total += len(chunk)
                    if total > self.limits.compressed_bytes:
                        raise ValueError("Compressed archive limit exceeded")
                    hasher.update(chunk)
                    writer.write(chunk)
            if hasher.hexdigest() != expected_sha256:
                raise ValueError("Archive digest mismatch")
            unpacked = stage / "source"
            unpacked.mkdir(mode=0o755)
            self._extract(packed, unpacked)
            argv = manifest(unpacked)
            destination = self.root / expected_sha256
            if destination.exists():
                return self.get(expected_sha256)
            for path in unpacked.rglob("*"):
                path.chmod(0o555 if path.is_dir() or path.stat().st_mode & 0o111 else 0o444)
            unpacked.chmod(0o555)
            os.rename(stage, destination)
            return Artifact(expected_sha256, destination / "source", argv)

    def get(self, sha256: str) -> Artifact:
        if not HEX.fullmatch(sha256):
            raise ValueError("Invalid artifact digest")
        root = self.root / sha256
        with (root / "archive.tar").open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != sha256:
                raise ValueError("Stored artifact was modified")
        # Re-extract the verified archive for execution, rather than trusting an old work tree.
        return Artifact(sha256, root / "source", manifest(root / "source"))

    def materialize(self, sha256: str, destination: Path) -> Artifact:
        self.get(sha256)
        destination.mkdir(mode=0o755, parents=False, exist_ok=False)
        self._extract(self.root / sha256 / "archive.tar", destination)
        for path in destination.rglob("*"):
            if path.is_dir():
                path.chmod(0o755)
        destination.chmod(0o755)
        return Artifact(sha256, destination, manifest(destination))

    def _extract(self, packed: Path, destination: Path):
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "opendde_competition.unpack",
                    str(packed),
                    str(destination),
                    dumps(asdict(self.limits)).decode(),
                ],
                env={"PATH": os.defpath},
                capture_output=True,
                timeout=30,
            )
        except subprocess.TimeoutExpired as error:
            raise ValueError("Archive parser exceeded wall-time limit") from error
        if result.returncode:
            message = result.stderr[:512].decode("utf-8", errors="replace")
            if result.returncode == 75:
                raise StorageUnavailable(message or "Archive storage is unavailable")
            raise ValueError(message or "Archive parser exceeded resource limits")

    def _extract_bounded(self, packed: Path, destination: Path):
        total = 0
        seen = set()
        with tarfile.open(packed, mode="r|*") as archive:
            for count, member in enumerate(archive, 1):
                if count > self.limits.members:
                    raise ValueError("Archive member limit exceeded")
                name = member.name
                if name in {".", "./"} and member.isdir():
                    continue
                if name.startswith("./"):
                    name = name[2:]
                path = PurePosixPath(name)
                if (
                    not name
                    or name.startswith("/")
                    or "\\" in name
                    or "\x00" in name
                    or any(part in {"..", ".", ""} for part in name.rstrip("/").split("/"))
                    or len(name) > 240
                    or len(path.parts) > 16
                ):
                    raise ValueError("Unsafe archive path")
                normalized = str(path)
                if normalized in seen:
                    raise ValueError("Duplicate archive member")
                seen.add(normalized)
                if not (member.isfile() or member.isdir()) or member.issparse():
                    raise ValueError("Only regular files and directories are allowed")
                total += member.size
                if (
                    member.size < 0
                    or member.size > self.limits.file_bytes
                    or total > self.limits.expanded_bytes
                ):
                    raise ValueError("Expanded archive limit exceeded")
                target = destination.joinpath(*path.parts)
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True, mode=0o755)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
                with archive.extractfile(member) as reader, target.open("xb") as writer:
                    shutil.copyfileobj(reader, writer, length=1024**2)
                target.chmod(0o555 if member.mode & 0o111 else 0o444)
