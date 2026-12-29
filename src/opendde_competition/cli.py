import argparse
import gzip
import hashlib
import io
import os
import tarfile
from pathlib import Path

from .codec import dumps, loads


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
    parser = argparse.ArgumentParser(description="OpenDDE competition packaging and pool CLI")
    commands = parser.add_subparsers(dest="command", required=True)
    package = commands.add_parser("pack")
    package.add_argument("source", type=Path)
    package.add_argument("destination", type=Path)
    pool = commands.add_parser("register-pool")
    pool.add_argument("--definitions", type=Path, required=True)
    pool.add_argument("--sha256", required=True)
    pool.add_argument("--provenance", type=Path, required=True)
    pool.add_argument("--release", required=True)
    pool.add_argument("--receipt", type=Path, required=True)
    pool.add_argument("--api-url", required=True)
    pool.add_argument("--key-env", default="OPENDDE_API_KEY")
    pool.add_argument("--ca-file")
    pool.add_argument("--loopback-http", action="store_true")

    hf_pool = commands.add_parser("register-hf-pool")
    hf_pool.add_argument("--repo", default="Metanova/OpenDDE-Eval-Pool")
    hf_pool.add_argument("--revision", required=True)
    hf_pool.add_argument("--receipt", type=Path, required=True)
    hf_pool.add_argument("--api-url", required=True)
    hf_pool.add_argument("--key-env", default="OPENDDE_API_KEY")
    hf_pool.add_argument("--ca-file")
    hf_pool.add_argument("--loopback-http", action="store_true")

    args = parser.parse_args()
    if args.command == "pack":
        print(pack(args.source, args.destination))
        return
    from .api import ApiClient

    api = ApiClient(
        args.api_url,
        os.environ[args.key_env],
        ca_file=args.ca_file,
        loopback_http=args.loopback_http,
    )
    try:
        if args.command == "register-hf-pool":
            from .hf_pool import register_hf_pool

            result = register_hf_pool(api, args.repo, args.revision, args.receipt)
            print(dumps(result).decode())
            return
        from .pool import register_pool

        result = register_pool(
            api,
            args.definitions,
            args.sha256,
            loads(args.provenance.read_bytes()),
            args.release,
            args.receipt,
            progress=lambda done, total: (
                print(
                    dumps({"event": "pool_upload", "completed": done, "cases": total}).decode(),
                    flush=True,
                )
                if done % 100 == 0 or done == total
                else None
            ),
        )
        print(dumps(result).decode())
    finally:
        api.close()


if __name__ == "__main__":
    main()
