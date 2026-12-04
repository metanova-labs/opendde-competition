"""Measure stock OpenDDE in the actual sandbox; writes evidence, never approves scoring."""

import argparse
import json
import subprocess
import tempfile
from dataclasses import asdict
from pathlib import Path

from opendde_competition.artifacts import ArtifactStore
from opendde_competition.challenge import Case, Challenge
from opendde_competition.cli import pack
from opendde_competition.codec import atomic_json, loads
from opendde_competition.fidelity import Thresholds, compare, validate_output
from opendde_competition.runner import DockerConfig, DockerRunner, Limits
from opendde_competition.store import Store


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=7)
    args = parser.parse_args()
    root = Path("/workspace/contest-evidence/calibration")
    root.mkdir(parents=True, exist_ok=True)
    state = Store(root / "state")
    artifacts = ArtifactStore(root / "artifacts")
    source = Path("/workspace/competition/examples/default_opendde")
    sha = pack(source, root / "default.tar.gz")
    artifacts.ingest(root / "default.tar.gz", sha)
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
    runner = DockerRunner(config, root / "worker")
    cases = tuple(
        Case.from_dict(row)
        for row in loads(Path("/workspace/contest-panel/cases.json").read_bytes())
    )
    atomic_json(
        root / "provenance.json",
        {
            "reference_artifact": sha,
            "image": image,
            "gpu": gpu,
            "settings": loads((source / "settings.json").read_bytes()),
            "runs_requested": args.runs,
            "limitations": [
                "two public protein-ligand cases",
                "single hardware host",
                "not an approved calibration",
            ],
        },
    )
    with state.worker_lock():
        runner.recover()
        for index in range(args.runs):
            destination = root / f"run-{index}.json"
            if destination.exists():
                continue
            seed = 101 if index < 4 else 203
            challenge = Challenge(cases, 5, tuple(seed for _ in cases), nonce=f"calibration-{seed}")
            atomic_json(root / f"challenge-{seed}.json", challenge.evidence())
            print(json.dumps({"starting_run": index, "seed": seed}), flush=True)
            with tempfile.TemporaryDirectory(dir=root) as temp:
                artifact = artifacts.materialize(sha, Path(temp) / "source")
                run = runner.run(artifact, challenge.payload())
            validate_output(run.output, challenge)
            atomic_json(destination, asdict(run))
            print(
                json.dumps(
                    {
                        "completed_run": index,
                        "prediction_seconds": run.prediction_seconds,
                        "setup_seconds": run.setup_seconds,
                    }
                ),
                flush=True,
            )
    broad = Thresholds(
        complex_rmsd=100,
        protein_rmsd=100,
        ligand_rmsd=100,
        interface_rmse=100,
        contact_disagreement=1,
        diversity_error=100,
        metric_absolute={key: 100 for case in cases for key in case.metric_shapes},
    )
    comparisons = []
    for start, stop in ((0, min(4, args.runs)), (4, args.runs)):
        if stop <= start:
            continue
        seed = 101 if start == 0 else 203
        challenge = Challenge(cases, 5, tuple(seed for _ in cases), nonce=f"calibration-{seed}")
        reference = loads((root / f"run-{start}.json").read_bytes())["output"]
        for index in range(start + 1, stop):
            candidate = loads((root / f"run-{index}.json").read_bytes())["output"]
            comparisons.append(
                {
                    "reference_run": start,
                    "candidate_run": index,
                    "partition": "calibration" if start == 0 else "validation",
                    "comparison": compare(candidate, reference, challenge, broad),
                }
            )
    atomic_json(root / "raw-comparisons.json", {"approved": False, "comparisons": comparisons})
    print("Calibration evidence complete; no thresholds approved", flush=True)


if __name__ == "__main__":
    main()
