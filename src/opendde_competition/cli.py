import argparse
import gzip
import hashlib
import io
import signal
import tarfile
import time
from pathlib import Path

from .artifacts import ArchiveLimits, ArtifactStore
from .challenge import Case
from .codec import atomic_json, loads
from .engine import Evaluator, Policy, ingest_inbox
from .fidelity import Thresholds
from .runner import DockerConfig, DockerRunner, Limits
from .store import Store


def build_evaluator(config_path: Path):
    config = loads(config_path.read_bytes())
    if config.get("schema") != 1:
        raise ValueError("Unsupported controller configuration")
    root = Path(config["state"]).resolve()
    docker = dict(config["docker"])
    docker["limits"] = Limits(**docker.get("limits", {}))
    docker["assets"] = tuple((Path(source), target) for source, target in docker.get("assets", ()))
    runtime = DockerConfig(**docker)
    cases = [Case.from_dict(case) for case in loads(Path(config["cases"]).read_bytes())]
    store = Store(root)
    artifacts = ArtifactStore(root / "artifacts", ArchiveLimits(**config.get("archive_limits", {})))
    approval = loads(Path(config["approval"]).read_bytes()) if config.get("approval") else None
    policy = Policy(**config.get("policy", {}), approval=approval)
    evaluator = Evaluator(
        store,
        artifacts,
        DockerRunner(runtime, root / "worker"),
        config["reference"],
        cases,
        Thresholds(**config.get("thresholds", {})),
        policy,
        **config.get("batch", {}),
        reference_contract={
            "docker": config["docker"],
            "reference_spec": config.get("reference_spec", {}),
        },
    )
    return evaluator, Path(config["inbox"])


def pack(source: Path, destination: Path):
    if destination.resolve().is_relative_to(source.resolve()):
        raise ValueError("Package output must be outside the source directory")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with (
        destination.open("wb") as file,
        gzip.GzipFile(filename="", mode="wb", fileobj=file, mtime=0) as compressed,
        tarfile.open(fileobj=compressed, mode="w") as archive,
    ):
        for path in sorted(source.rglob("*")):
            if path.is_symlink():
                raise ValueError("Submission source must not contain symlinks")
            if path.is_file():
                raw = path.read_bytes()
                member = tarfile.TarInfo(str(path.relative_to(source)))
                member.size = len(raw)
                member.mode = 0o555 if path.stat().st_mode & 0o111 else 0o444
                archive.addfile(member, io.BytesIO(raw))
    return hashlib.sha256(destination.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description="Private OpenDDE competition controller")
    commands = parser.add_subparsers(dest="command", required=True)
    package = commands.add_parser("pack")
    package.add_argument("source", type=Path)
    package.add_argument("destination", type=Path)
    for name in ("ingest", "once", "serve", "status", "contract", "retry"):
        command = commands.add_parser(name)
        command.add_argument("--config", type=Path, required=True)
        if name == "serve":
            command.add_argument("--poll-seconds", type=float, default=5)
        if name == "retry":
            command.add_argument("--job", required=True)
    args = parser.parse_args()
    if args.command == "pack":
        print(pack(args.source, args.destination))
        return
    evaluator, inbox = build_evaluator(args.config)
    try:
        if args.command == "status":
            print({"champion": evaluator.store.champion(), "jobs": evaluator.store.jobs()})
        elif args.command == "contract":
            print(evaluator.contract_digest)
        elif args.command == "retry":
            print(evaluator.store.retry(args.job))
        elif args.command == "ingest":
            print(ingest_inbox(inbox, evaluator.store, evaluator.artifacts))
        elif args.command == "once":
            ingest_inbox(inbox, evaluator.store, evaluator.artifacts)
            print(evaluator.serve_once())
        else:
            if not 0.1 <= args.poll_seconds <= 3600:
                raise ValueError("Invalid polling interval")
            stopping = False

            def stop(_signum, _frame):
                nonlocal stopping
                stopping = True

            signal.signal(signal.SIGTERM, stop)
            signal.signal(signal.SIGINT, stop)
            while not stopping:
                ingest_inbox(inbox, evaluator.store, evaluator.artifacts)
                result = evaluator.serve_once()
                if result:
                    atomic_json(evaluator.store.root / "latest.json", result)
                else:
                    time.sleep(args.poll_seconds)
    finally:
        evaluator.store.close()


if __name__ == "__main__":
    main()
