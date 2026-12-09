"""Archive predictions and run receipts; exclude packages, databases and credentials."""

import argparse
import hashlib
import json
import re
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, "/workspace/release-code-v49/opendde-competition/scripts")
from archive_study import Chunks


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("campaign")
args = parser.parse_args()
assert re.fullmatch(r"model-[0-9a-f]{12}", args.campaign)
root = Path("/workspace/staging/evidence") / args.campaign
supervisor = json.loads(
    Path("/workspace/staging/supported-confirmation-supervisor.json").read_text()
)
assert not supervisor["deadline_exceeded"]
assert (
    supervisor["plan_sha256"] == "c9f4df39ba2e5bef7c5bf3e5396111a4ced5cf7b8549c50b50793214e4a158aa"
)
assert json.loads((root / "gate.json").read_text())["evaluator"] == "single-structure-v3"
completion = json.loads((root / "completion-check.json").read_text())
assert (
    completion["fresh_authenticated_claim_returned_no_job"]
    and completion["active_attempts"] == completion["cleanup_pending"] == 0
)
history = json.loads((root / "history.json").read_text())
assert history and all(row["state"] == "finished" for row in history)
artifacts = json.loads((root / "result-artifacts.json").read_text())["sha256"]
files = {
    root / name
    for name in (
        "history.json",
        "contract.json",
        "completion-check.json",
        "result-artifacts.json",
        "input-source.json",
    )
}
for name in (
    "result.json",
    "campaign-audit.json",
    "focused-control-audit.json",
    "native-failure-diagnostic.json",
    "gate.json",
    "initial-incumbent.json",
    "scope.json",
    "integration-audit.json",
    "numerical-confirmation.json",
    "supported-confirmation-start.json",
    "supported-confirmation-supervisor.json",
):
    if (root / name).exists():
        files.add(root / name)
if (root / "corrected-acceptance.json").exists():
    files.add(root / "corrected-acceptance.json")
for checksum in artifacts:
    path = root / "results" / (checksum + ".json")
    assert sha(path) == checksum
    files.add(path)
assert all(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root) for p in files)
assert sum(p.stat().st_size for p in files) < 4 * 1024**3
out = Path("/workspace") / (args.campaign + "-data-archive")
out.mkdir(exist_ok=False)
index = out / "files.json"
index.write_text(
    json.dumps(
        {
            "scope": "Generated predictions, assessments and run receipts only. No source code, database dumps, credentials or submission archives. Public inputs and experimental references are preserved in the separate verified public-pool archive.",
            "campaign": root.name,
            "files": [
                {"path": str(p.relative_to(root)), "bytes": p.stat().st_size, "sha256": sha(p)}
                for p in sorted(files)
            ],
        },
        indent=2,
    )
    + "\n"
)
sink = Chunks(out)
try:
    with tarfile.open(fileobj=sink, mode="w|") as archive:
        for path in sorted(files):
            archive.add(path, arcname=path.relative_to(root), recursive=False)
        archive.add(index, arcname="files.json", recursive=False)
finally:
    sink.close()
(out / "manifest.json").write_text(json.dumps(sink.rows, indent=2) + "\n")
print(
    json.dumps(
        {
            "files": len(files) + 1,
            "chunks": len(sink.rows),
            "bytes": sum(row["bytes"] for row in sink.rows),
        }
    )
)
