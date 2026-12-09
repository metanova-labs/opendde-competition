"""Preserve verified research data as checksum-addressed tar chunks."""

import argparse
import hashlib
import json
import tarfile
from pathlib import Path


def research_files(root, session):
    folder = root / "runs" / session
    completed = json.loads((folder / "complete.json").read_text())
    if completed["status"] != "complete":
        raise ValueError("Archive only completed immutable sessions")
    attempt = folder / f"attempt-{completed['attempt']}"
    protocol = json.loads((root / "prepared/protocol.json").read_text())
    cases = json.loads((root / "prepared/cases.json").read_text())
    plan = next(r for r in protocol["sessions"] if r["id"] == session)
    expected = {
        (r["id"], i, seed)
        for r in cases
        for i, seed in enumerate(plan.get("case_seeds", {}).get(r["id"], plan["seeds"]))
    }
    files = {
        root / "prepared/cases.json",
        root / "prepared/protocol.json",
        folder / "complete.json",
        attempt / "session.json",
    }
    seen = set()
    for path in sorted(attempt.glob("*.result.json")):
        row = json.loads(path.read_text())
        identity = row["case"], row["round"], row["seed"]
        if (
            identity in seen
            or identity not in expected
            or Path(row["artifact"]).name != row["artifact"]
        ):
            raise ValueError("Duplicate or unexpected call")
        seen.add(identity)
        raw = path.with_name(row["artifact"])
        if (
            raw.suffix != ".npz"
            or hashlib.sha256(raw.read_bytes()).hexdigest() != row["artifact_sha256"]
        ):
            raise ValueError("Raw prediction changed")
        derived = root / "serialized" / (row["artifact_sha256"] + ".npz")
        metadata = json.loads(derived.with_suffix(".json").read_text())
        if (
            metadata["raw_sha256"] != row["artifact_sha256"]
            or hashlib.sha256(derived.read_bytes()).hexdigest() != metadata["sha256"]
        ):
            raise ValueError("Derived structure changed")
        files.update((path, raw, derived, derived.with_suffix(".json")))
    if seen != expected or completed["jobs_completed"] != len(expected):
        raise ValueError("Incomplete session inventory")
    return files


def fresh_files(root):
    from validation_runs import inventory, read_plan

    plan, cases = read_plan(root)
    if plan.get("collection") != "fresh-stock-containers-v1":
        raise ValueError("Expected a completed stock-container study")
    indexed = inventory(root, plan, cases)
    files = {root / "prepared" / name for name in ("cases.json", "protocol.json", "gate.json")} | {
        root / "complete.json",
        root / "environment.json",
    }
    outputs = {path: row for row, path, _ in indexed.values()}
    for path, row in outputs.items():
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != row["output_sha256"]:
                raise ValueError("Saved prediction changed before archiving")
        receipt = path.with_suffix("")
        files.update((path, receipt, receipt.with_suffix(".started.json")))
    return files


def inventory(root, session):
    if session == "fresh-partial-containers":
        files = partial_files(root)
    elif session == "fresh-containers":
        files = fresh_files(root)
    else:
        files = research_files(root, session)
    if any(
        p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(root.resolve())
        for p in files
    ):
        raise ValueError("Research data must be regular files within the study")
    return sorted(files)


def partial_files(root):
    stop = json.loads((root / "administrative-stop.json").read_text())
    if (
        (root / "complete.json").exists()
        or stop["status"] != "administratively_stopped_at_completed_execution_boundary"
        or not stop["gpu_idle"]
        or not stop["worker_containers_removed"]
        or stop["completed_executions"] != len(stop["outputs"])
        or hashlib.sha256((root / "prepared/protocol.json").read_bytes()).hexdigest()
        != stop["protocol_sha256"]
    ):
        raise ValueError("Partial collection needs a verified administrative checkpoint")
    files = {root / "prepared" / name for name in ("cases.json", "protocol.json", "gate.json")} | {
        root / "administrative-stop.json",
        root / "environment.json",
        root / "progress.json",
    }
    for row in stop["outputs"]:
        for name, sha in (
            (row["receipt"], row["receipt_sha256"]),
            (row["output"], row["output_sha256"]),
        ):
            if Path(name).name != name:
                raise ValueError("Invalid checkpoint filename")
            path = root / "calls" / name
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
                    raise ValueError("Partial research data changed after checkpoint")
            files.add(path)
        files.add(root / "calls" / Path(row["receipt"]).with_suffix(".started.json"))
    for row in stop["administrative_failure"]:
        name = row["name"]
        if Path(name).name != name or not name.endswith(".failure.json"):
            raise ValueError("Invalid administrative failure filename")
        path = root / "calls" / name
        if json.loads(path.read_text()) != {k: v for k, v in row.items() if k != "name"}:
            raise ValueError("Administrative failure changed after checkpoint")
        files.update((path, path.with_name(name.removesuffix(".failure.json") + ".started.json")))
    if set((root / "calls").iterdir()) != {p for p in files if p.parent == root / "calls"}:
        raise ValueError("Unindexed partial research files")
    return files


class Chunks:
    def __init__(self, directory, limit=1024**3):
        self.directory, self.limit = directory, limit
        self.rows = []
        self.stream = None

    def write(self, data):
        total = len(data)
        while data:
            if self.stream is None:
                self.path = self.directory / f"archive.part{len(self.rows):04d}"
                self.stream = self.path.open("xb")
                self.size, self.sha = 0, hashlib.sha256()
            piece, data = data[: self.limit - self.size], data[self.limit - self.size :]
            self.stream.write(piece)
            self.sha.update(piece)
            self.size += len(piece)
            if self.size == self.limit:
                self.close()
        return total

    def close(self):
        if self.stream is not None:
            self.stream.close()
            self.rows.append(
                {"name": self.path.name, "sha256": self.sha.hexdigest(), "bytes": self.size}
            )
            self.stream = None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("session")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    files = inventory(args.root, args.session)
    args.output.mkdir(parents=True, exist_ok=False)
    sink = Chunks(args.output)
    try:
        with tarfile.open(fileobj=sink, mode="w|") as archive:
            for path in files:
                archive.add(path, arcname=path.relative_to(args.root), recursive=False)
    finally:
        sink.close()
    (args.output / "manifest.json").write_text(json.dumps(sink.rows, indent=2) + "\n")
    print(
        json.dumps(
            {
                "session": args.session,
                "files": len(files),
                "chunks": len(sink.rows),
                "bytes": sum(r["bytes"] for r in sink.rows),
                "contents": "public prepared inputs and generated predictions/receipts only; no source code, credentials, or participant archives",
            }
        )
    )


if __name__ == "__main__":
    main()
