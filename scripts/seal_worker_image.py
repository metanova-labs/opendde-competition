import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

REFERENCE = (
    "aurekaresearch/opendde@sha256:3d283d2cbbef944fe4c428a3ab43f980a5cad03b5cdffcd359c39bdbbfeaafcc"
)


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024**2), b""):
            value.update(chunk)
    return value.hexdigest()


def seal(root, files, image, destination):
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise ValueError("An inspected immutable image ID is required")
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Assets must be a real directory")
    paths = list(root.rglob("*"))
    if any(p.is_symlink() or not (p.is_dir() or p.is_file()) for p in paths):
        raise ValueError("Only regular assets and directories are allowed")
    actual = {p.relative_to(root).as_posix() for p in paths if p.is_file()}
    if actual != set(files):
        raise ValueError("Assets differ from the frozen public file list")
    for name, expected in files.items():
        path = root / name
        if path.stat().st_size != expected["bytes"] or digest(path) != expected["sha256"]:
            raise ValueError(f"Asset checksum differs: {name}")
    manifest = {
        "schema": 1,
        "image": image,
        "reference_manifest": REFERENCE,
        "assets": files,
        "contains_only_public_model_assets": True,
    }
    raw = (json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n").encode()
    with destination.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    destination.chmod(0o444)
    for path in [root, *paths]:
        path.chmod(0o555 if path.is_dir() else 0o444)
    return {"manifest_sha256": hashlib.sha256(raw).hexdigest(), "image": image}


def main():
    parser = argparse.ArgumentParser(
        description="Seal public assets on a trusted GPU image builder"
    )
    parser.add_argument("--assets", type=Path, default=Path("/assets/opendde"))
    parser.add_argument(
        "--spec",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "deploy/reference-assets.json",
    )
    parser.add_argument("--output", type=Path, default=Path("/etc/opendde-worker.json"))
    args = parser.parse_args()
    if os.geteuid() != 0 or args.assets != Path("/assets/opendde"):
        parser.error("Run on a trusted image builder as root with assets at /assets/opendde")
    image = json.loads(subprocess.check_output(["docker", "image", "inspect", REFERENCE]))[0]
    if REFERENCE not in image.get("RepoDigests", []):
        raise ValueError("Docker image does not have the pinned reference manifest")
    files = json.loads(args.spec.read_bytes())["files"]
    receipt = seal(args.assets, files, image["Id"], args.output)
    for path in [args.assets, *args.assets.rglob("*")]:
        os.chown(path, 0, 0)
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
