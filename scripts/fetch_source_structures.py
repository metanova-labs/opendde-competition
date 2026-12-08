import argparse
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import tempfile
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import gemmi


def verify(raw, row):
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as compressed:
        text = compressed.read(100 * 1024**2 + 1)
    if len(text) > 100 * 1024**2:
        raise ValueError("Source structure exceeds the uncompressed size limit")
    block = gemmi.cif.read_string(text.decode()).sole_block()
    if block.find_value("_entry.id").lower() != row["entry_pdb_id"].lower():
        raise ValueError("Source structure entry does not match the candidate")
    major = list(block.find_values("_pdbx_audit_revision_history.major_revision"))
    minor = list(block.find_values("_pdbx_audit_revision_history.minor_revision"))
    expected = row["source_mmcif_major_revision"], row["source_mmcif_minor_revision"]
    if not major or (int(major[-1]), int(minor[-1])) != expected:
        raise ValueError("Source structure revision differs from the pinned release")
    return hashlib.sha256(text).hexdigest()


def atomic_write(path, raw):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(raw)
    os.replace(temporary, path)


def fetch(row, root, previous=None):
    pdb = row["entry_pdb_id"].lower()
    if not re.fullmatch(r"[0-9a-z]{4}", pdb):
        raise ValueError("Unsupported PDB identifier")
    version = f"v{row['source_mmcif_major_revision']}-{row['source_mmcif_minor_revision']}"
    filename = f"{pdb}_{version}.cif.gz"
    path = root / filename
    versioned = f"https://files-versioned.wwpdb.org/pdb_versioned/data/entries/{pdb[1:3]}/pdb_0000{pdb}/pdb_0000{pdb}_xyz_{version}.cif.gz"
    sources = [versioned, f"https://files.rcsb.org/download/{pdb.upper()}.cif.gz"]
    errors = []
    if path.exists():
        raw = path.read_bytes()
        try:
            content_sha = verify(raw, row)
            checksum = hashlib.sha256(raw).hexdigest()
            origin = previous or {}
            return {
                "system_id": row["system_id"],
                "path": filename,
                "source_url": origin.get("source_url")
                if origin.get("sha256") == checksum
                else None,
                "revision": version,
                "bytes": len(raw),
                "sha256": checksum,
                "uncompressed_sha256": content_sha,
                "status": "verified",
            }
        except (OSError, ValueError, RuntimeError, EOFError) as error:
            errors.append({"cache": filename, "error": str(error)})
    for url in sources:
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                raw = response.read(25 * 1024**2 + 1)
            if len(raw) > 25 * 1024**2:
                raise ValueError("Source download exceeds the size limit")
            content_sha = verify(raw, row)
            atomic_write(path, raw)
            return {
                "system_id": row["system_id"],
                "path": filename,
                "source_url": url,
                "revision": version,
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "uncompressed_sha256": content_sha,
                "status": "verified",
            }
        except (OSError, ValueError, RuntimeError, EOFError, urllib.error.URLError) as error:
            errors.append({"url": url, "error": str(error)})
    return {"system_id": row["system_id"], "status": "failed", "errors": errors}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("candidates", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--maximum-cache-bytes", type=int)
    parser.add_argument("--minimum-free-bytes", type=int, default=0)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    rows = json.loads(args.candidates.read_text())
    report_path = args.output / "source-provenance.json"
    previous = (
        {
            row["path"]: row
            for row in json.loads(report_path.read_text())["sources"]
            if row["status"] == "verified"
        }
        if report_path.exists()
        else {}
    )
    groups = {}
    for row in rows:
        key = (
            row["entry_pdb_id"],
            row["source_mmcif_major_revision"],
            row["source_mmcif_minor_revision"],
        )
        groups.setdefault(key, []).append(row)

    def cached(row):
        filename = f"{row['entry_pdb_id'].lower()}_v{row['source_mmcif_major_revision']}-{row['source_mmcif_minor_revision']}.cif.gz"
        return previous.get(filename)

    lock, stopped = threading.Lock(), threading.Event()
    sizes = {p.name: p.stat().st_size for p in args.output.glob("*.cif.gz")}
    occupied = sum(sizes.values())

    def bounded(group):
        nonlocal occupied
        row = group[0]
        with lock:
            if (
                stopped.is_set()
                or shutil.disk_usage(args.output).free < args.minimum_free_bytes + 100 * 1024**2
                or (
                    args.maximum_cache_bytes is not None
                    and occupied + 100 * 1024**2 > args.maximum_cache_bytes
                )
            ):
                stopped.set()
                return {
                    "system_id": row["system_id"],
                    "status": "failed",
                    "errors": [{"error": "Frozen source-cache or free-disk bound reached"}],
                }
        result = fetch(row, args.output, cached(row))
        if result["status"] == "verified":
            with lock:
                occupied += result["bytes"] - sizes.get(result["path"], 0)
                sizes[result["path"]] = result["bytes"]
        return result

    with ThreadPoolExecutor(max_workers=4) as pool:
        unique = list(pool.map(bounded, groups.values()))
    by_system = {
        row["system_id"]: result | {"system_id": row["system_id"]}
        for group, result in zip(groups.values(), unique, strict=True)
        for row in group
    }
    results = [by_system[row["system_id"]] for row in rows]
    report = {
        "gemmi_version": gemmi.__version__,
        "sources": results,
        "verified": sum(row["status"] == "verified" for row in results),
        "requested": len(rows),
        "unique_source_files": len(groups),
    }
    atomic_write(report_path, (json.dumps(report, indent=2) + "\n").encode())
    print(
        json.dumps(
            {
                "verified": report["verified"],
                "requested": report["requested"],
                "failures": [r for r in results if r["status"] == "failed"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
