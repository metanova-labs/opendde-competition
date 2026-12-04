"""Exercise the complete evaluator with stock-model reference, incumbent and challenger."""

import shutil
import subprocess
import tempfile
from pathlib import Path

from opendde_competition.artifacts import ArtifactStore
from opendde_competition.challenge import Case
from opendde_competition.cli import pack
from opendde_competition.codec import atomic_json, loads
from opendde_competition.engine import Evaluator, Policy, ingest_inbox
from opendde_competition.fidelity import Thresholds
from opendde_competition.runner import DockerConfig, DockerRunner, Limits
from opendde_competition.store import Store


def main():
    root = Path(tempfile.mkdtemp(prefix="real-e2e-", dir="/workspace/contest-evidence"))
    store = Store(root / "state")
    artifacts = ArtifactStore(store.root / "artifacts")
    source = Path("examples/default_opendde")
    reference_sha = pack(source, root / "reference.tar.gz")
    artifacts.ingest(root / "reference.tar.gz", reference_sha)
    challenger_source = root / "challenger"
    shutil.copytree(source, challenger_source)
    (challenger_source / "description.txt").write_text(
        "Unmodified stock model: control submission, not an optimization.\n"
    )
    inbox = root / "inbox"
    inbox.mkdir()
    candidate_sha = pack(challenger_source, inbox / "challenger.tar.gz")
    atomic_json(
        inbox / "challenger.event.json",
        {
            "schema": 1,
            "event_id": "stock-control",
            "owner": "organizer-test",
            "archive": "challenger.tar.gz",
            "sha256": candidate_sha,
        },
    )
    ingest_inbox(inbox, store, artifacts)
    image = subprocess.check_output(
        ["docker", "image", "inspect", "aurekaresearch/opendde:v2", "--format", "{{.Id}}"],
        text=True,
    ).strip()
    gpu = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True
    ).strip()
    config = DockerConfig(
        image,
        Limits(
            memory_bytes=32 * 1024**3,
            tmp_bytes=8 * 1024**3,
            cpus=6,
            setup_seconds=600,
            prediction_seconds=1200,
        ),
        gpu_uuid=gpu,
        assets=((Path("/workspace/contest-assets"), "/assets/opendde"),),
    )
    cases = [
        Case.from_dict(row)
        for row in loads(Path("/workspace/contest-panel/cases.json").read_bytes())
    ]
    metrics = {key: (2 if key == "plddt" else 0.05) for case in cases for key in case.metric_shapes}
    evaluator = Evaluator(
        store,
        artifacts,
        DockerRunner(config, root / "worker"),
        reference_sha,
        cases,
        thresholds=Thresholds(metric_absolute=metrics),
        policy=Policy(repeats=3),
        minimum=2,
        maximum=2,
        samples=5,
        reference_contract={
            "image": image,
            "gpu": gpu,
            "source_commit": "19bd569566c62e19879f1fd7cf77b55490336b69",
        },
    )
    result = evaluator.serve_once()
    if result["promoted"] or len(result["order"]) != 9:
        raise AssertionError("Unexpected promotion or incomplete execution")
    if any(
        result["outcome"] == f"{role}_failed" for role in ("reference", "incumbent", "challenger")
    ):
        raise AssertionError(result)
    atomic_json(
        Path("/workspace/contest-evidence/real-e2e.json"), {"root": str(root), "result": result}
    )
    print(
        {
            "complete": True,
            "outcome": result["outcome"],
            "executions": len(result["order"]),
            "promoted": False,
        }
    )


if __name__ == "__main__":
    main()
