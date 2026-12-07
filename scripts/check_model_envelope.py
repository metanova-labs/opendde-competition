"""Run the stock adapter once on the five largest declared output workloads."""

import argparse
import gzip
import hashlib
import resource
import subprocess
import threading
from dataclasses import asdict
from pathlib import Path

from analyze_study import read_json
from run_study import IMAGE

from opendde_competition.artifacts import ArtifactStore
from opendde_competition.challenge import Case, Challenge
from opendde_competition.cli import pack
from opendde_competition.codec import atomic_json, dumps
from opendde_competition.fidelity import validate_output
from opendde_competition.runner import DockerConfig, DockerRunner, Limits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--pool", type=Path, required=True)
    parser.add_argument("--envelope", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--assets", type=Path, required=True)
    args = parser.parse_args()
    envelope = read_json(args.envelope)
    if (
        hashlib.sha256(args.pool.read_bytes()).hexdigest() != envelope["pool_sha256"]
        or envelope["reserved_validation_overlap"]
    ):
        raise ValueError("Use the frozen resource-only cases without opening reserved holdouts")
    pool = {r["id"]: r for r in read_json(args.pool)}
    cases = tuple(Case.from_dict(pool[r["case"]]) for r in envelope["largest_cases"])
    seeds = tuple(
        int.from_bytes(hashlib.sha256(("resource-check:" + c.id).encode()).digest()[:4], "big")
        % 2**31
        for c in cases
    )
    challenge = Challenge(cases, 5, seeds, "resource-envelope-20261207", schema=2)
    image = subprocess.check_output(
        ["docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"], text=True
    ).strip()
    gpu = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True
    ).strip()
    limits = Limits(
        cpus=6, memory_bytes=32 * 1024**3, tmp_bytes=8 * 1024**3, stdout_bytes=192 * 1024**2
    )
    args.root.mkdir(parents=True, exist_ok=False)
    archive = args.root / "reference.tar.gz"
    checksum = pack(args.source, archive)
    artifact = ArtifactStore(args.root / "packages").ingest(archive, checksum)
    runner = DockerRunner(
        DockerConfig(image, limits, gpu_uuid=gpu, assets=((args.assets, "/assets/opendde"),)),
        args.root / "runtime",
    )
    runner.recover()
    readings, errors = [], []
    stop = threading.Event()

    def observe():
        while not stop.is_set():
            try:
                value = subprocess.check_output(
                    [
                        "nvidia-smi",
                        "-i",
                        gpu,
                        "--query-gpu=memory.used",
                        "--format=csv,noheader,nounits",
                    ],
                    text=True,
                    timeout=10,
                )
                readings.append(float(value.strip()))
            except Exception as error:
                errors.append(type(error).__name__)
            stop.wait(1)

    observer = threading.Thread(target=observe, daemon=True)
    observer.start()
    atomic_json(args.root / "challenge.json", challenge.evidence())
    try:
        run = runner.run(artifact, challenge.payload())
        validate_output(run.output, challenge)
        stop.set()
        observer.join(timeout=15)
        encoded = dumps(run.output)
        output = gzip.compress(encoded, mtime=0)
        (args.root / "predictions.json.gz").write_bytes(output)
        atomic_json(
            args.root / "result.json",
            {
                "status": "passed",
                "scope": "One maximal-output batch; resource and output protocol acceptance, not fidelity validation",
                "cases": [c.id for c in cases],
                "structures": len(cases) * 5,
                "reference_archive_sha256": checksum,
                "runtime": runner.profile,
                "prediction_seconds": run.prediction_seconds,
                "setup_seconds": run.setup_seconds,
                "output_bytes": len(encoded),
                "compressed_bytes": len(output),
                "output_sha256": hashlib.sha256(output).hexdigest(),
                "observed_peak_gpu_memory_mib": max(readings, default=None),
                "gpu_observation_errors": errors,
                "coordinator_peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                * 1024,
                "cleanup": runner.last_cleanup,
                "provenance": run.provenance,
                "limits": asdict(limits),
            },
        )
        print((args.root / "result.json").read_text())
    except BaseException as error:
        atomic_json(
            args.root / "failure.json",
            {
                "status": "failed",
                "error_type": type(error).__name__,
                "reason": str(error),
                "cleanup": runner.last_cleanup,
                "observed_peak_gpu_memory_mib": max(readings, default=None),
            },
        )
        raise
    finally:
        stop.set()
        observer.join(timeout=15)


if __name__ == "__main__":
    main()
