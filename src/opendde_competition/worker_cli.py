import argparse
import os
import signal
from pathlib import Path

from .api import ApiClient, ApiError, ApiUnavailable
from .artifacts import ArchiveLimits, ArtifactStore, StorageUnavailable
from .codec import dumps, loads
from .runner import DockerConfig, DockerRunner, Limits, Quarantined, RunFailure
from .worker import ApiEvaluator, CommandPublisher


def build(config, development):
    if not development:
        raise ValueError(
            "The local Docker adapter is for development; configure a disposable runner through ApiEvaluator for production"
        )
    api = ApiClient(
        config["api_url"],
        os.environ[config.get("api_key_env", "OPENDDE_API_KEY")],
        ca_file=config.get("ca_file"),
        loopback_http=config.get("loopback_http", False),
    )
    runtime = config["docker"]
    docker = DockerConfig(
        image=runtime["image"],
        limits=Limits(**runtime.get("limits", {})),
        gpu_uuid=runtime.get("gpu_uuid"),
        runtime=runtime.get("runtime", "runc"),
        assets=tuple((Path(source), target) for source, target in runtime.get("assets", [])),
    )
    root = Path(config["state"]).resolve()
    runner = DockerRunner(docker, root / "runtime")
    artifacts = ArtifactStore(root / "packages", ArchiveLimits(**config.get("archive_limits", {})))
    return ApiEvaluator(
        api,
        runner,
        artifacts,
        root / "spool",
        config["resource_id"],
        CommandPublisher(config["publication_command"]),
        development=development,
    )


def main():
    parser = argparse.ArgumentParser(description="Authenticated OpenDDE competition worker")
    parser.add_argument("command", choices=("once", "serve", "profile"))
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--development", action="store_true")
    parser.add_argument("--poll-seconds", type=float, default=5)
    args = parser.parse_args()
    if not 0.1 <= args.poll_seconds <= 3600:
        parser.error("Polling interval must be 0.1–3600 seconds")
    worker = build(loads(args.config.read_bytes()), args.development)
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: worker.stopping.set())
    try:
        if args.command == "profile":
            print(dumps(worker.runner.profile).decode())
            return
        while not worker.stopping.is_set():
            try:
                receipt = worker.serve_once()
                if receipt:
                    print(
                        dumps({"event": "evaluation_saved", "receipt": receipt}).decode(),
                        flush=True,
                    )
            except Quarantined:
                print(dumps({"event": "worker_quarantined"}).decode(), flush=True)
                raise
            except (ApiUnavailable, RunFailure, StorageUnavailable):
                print(
                    dumps({"event": "evaluation_interrupted", "recovery_pending": True}).decode(),
                    flush=True,
                )
                if args.command == "once":
                    raise
            except ApiError as error:
                print(
                    dumps({"event": "api_rejected_request", "status": error.status}).decode(),
                    flush=True,
                )
                raise
            if args.command == "once":
                return
            worker.stopping.wait(args.poll_seconds)
        if worker.current.exists():
            worker.recover()
    finally:
        worker.api.close()


if __name__ == "__main__":
    main()
