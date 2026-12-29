import argparse
import os
import signal
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .api import ApiClient, ApiError, ApiUnavailable
from .artifacts import ArchiveLimits, ArtifactStore, StorageUnavailable
from .codec import dumps, loads
from .runner import DockerConfig, DockerRunner, Limits, Quarantined, RunFailure
from .worker import ApiEvaluator


def build(config, development):
    api = ApiClient(
        config["api_url"],
        os.environ[config.get("api_key_env", "OPENDDE_API_KEY")],
        ca_file=config.get("ca_file"),
        loopback_http=config.get("loopback_http", False),
    )
    root = Path(config["state"]).resolve()
    runtime = config["docker"]
    docker = DockerConfig(
        image=runtime["image"],
        limits=Limits(**runtime.get("limits", {})),
        gpu_uuid=runtime.get("gpu_uuid"),
        runtime=runtime.get("runtime", "runc"),
        assets=tuple((Path(source), target) for source, target in runtime.get("assets", [])),
    )
    runner = DockerRunner(docker, root / "runtime")
    artifacts = ArtifactStore(root / "packages", ArchiveLimits(**config.get("archive_limits", {})))
    return ApiEvaluator(
        api,
        runner,
        artifacts,
        root / "spool",
        config["resource_id"],
        development=development,
        log_dir=config.get("log_dir"),
    )


def _seconds_until_utc(hour: int, minute: int) -> float:
    now = datetime.now(UTC)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return max(1.0, (target - now).total_seconds())


def main():
    parser = argparse.ArgumentParser(description="Authenticated OpenDDE competition validator")
    parser.add_argument("command", choices=("run-batch", "serve-daily", "once", "serve", "profile"))
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--development", action="store_true")
    parser.add_argument("--poll-seconds", type=float, default=5)
    parser.add_argument("--daily-utc", default="00:00", help="Daily UTC cutoff HH:MM for serve-daily")
    parser.add_argument("--run-on-start", action="store_true", help="Run a batch immediately on startup")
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
        worker.runner.recover()
        if args.command == "run-batch":
            summary = worker.run_batch()
            print(dumps({"event": "batch_completed", "result": summary}).decode(), flush=True)
            return
        if args.command == "serve-daily":
            hour, minute = (int(part) for part in args.daily_utc.split(":", 1))
            if not (0 <= hour <= 23 and 0 <= minute <= 59):
                parser.error("--daily-utc must be HH:MM in 24-hour UTC")
            first = args.run_on_start
            while not worker.stopping.is_set():
                if not first:
                    wait_s = _seconds_until_utc(hour, minute)
                    worker._log_validator(f"Sleeping {wait_s:.0f}s until next daily UTC batch ({args.daily_utc} UTC)")
                    if worker.stopping.wait(wait_s):
                        break
                first = False
                try:
                    summary = worker.run_batch()
                    print(dumps({"event": "batch_completed", "result": summary}).decode(), flush=True)
                except Quarantined:
                    print(dumps({"event": "worker_quarantined"}).decode(), flush=True)
                    raise
                except (ApiUnavailable, RunFailure, StorageUnavailable):
                    print(dumps({"event": "batch_interrupted", "recovery_pending": True}).decode(), flush=True)
                    worker.stopping.wait(60)
            if worker.current.exists():
                worker.recover()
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
