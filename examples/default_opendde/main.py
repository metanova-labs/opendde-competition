"""Protocol adapter for the unchanged upstream prediction model and stock dumper."""

import base64
import hashlib
import json
import os
import sys
import time
from pathlib import Path

protocol = os.fdopen(os.dup(sys.stdout.fileno()), "w", buffering=1)
os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
os.environ["OPENDDE_ROOT_DIR"] = "/assets/opendde"
os.environ["OPEN_DDE_KERNEL_CACHE_DIR"] = "/tmp/opendde-kernel"

import numpy as np
import torch
from opendde.data.utils import _repair_terminal_oxt_coordinates
from runner.batch_inference import build_predict_config
from runner.inference import InferenceRunner, opendde_kernel_inference_context


def plain(value, compact=False):
    if isinstance(value, torch.Tensor):
        value = value.detach().float().cpu().numpy()
    data = np.asarray(value)
    if compact and data.size >= 64:
        data = np.ascontiguousarray(data, dtype="<f8" if data.dtype.itemsize > 4 else "<f4")
        return {
            "encoding": "base64",
            "dtype": data.dtype.str,
            "shape": list(data.shape),
            "data": base64.b64encode(data.tobytes()).decode("ascii"),
        }
    return np.asarray(data, dtype=float).tolist()


def identities(atoms):
    return [
        f"{chain}:{int(residue)}:{name}"
        for chain, residue, name in zip(atoms.chain_id, atoms.res_id, atoms.atom_name, strict=True)
    ]


def main():
    settings = json.loads(Path("/submission/settings.json").read_text())
    warmup_samples = settings.pop("warmup_samples", settings["sample"])
    output_samples = settings.pop("output_samples", settings["sample"])
    chemical_ranking = settings.pop("chemical_ranking", False)
    if type(warmup_samples) is not int or warmup_samples not in (0, 1, 5):
        raise ValueError("Unsupported public warm-up sample count")
    if type(output_samples) is not int or output_samples not in (1, settings["sample"]):
        raise ValueError("Return all internal samples or the single stock-ranked answer")
    if type(chemical_ranking) is not bool or (chemical_ranking and output_samples != 1):
        raise ValueError("Chemistry-aware ranking requires one output")
    if chemical_ranking:
        from chemistry import ranked_index, structure_errors
    started = time.perf_counter()
    checkpoint = Path("/assets/opendde/checkpoint/opendde_v2.pt")
    with checkpoint.open("rb") as stream:
        if (
            hashlib.file_digest(stream, "sha256").hexdigest()
            != "7befb64c6007abc3c76bad105e9bb9ab44130eab937e82b85d4f65d4662fe492"
        ):
            raise ValueError("Wrong reference checkpoint")
    checkpoint_seconds = time.perf_counter() - started
    config = build_predict_config(
        out_dir="/tmp/predictions", load_checkpoint_path=str(checkpoint), **settings
    )
    with opendde_kernel_inference_context(config):
        started = time.perf_counter()
        runner = InferenceRunner(config)
        torch.cuda.synchronize()
        loading_seconds = time.perf_counter() - started
        started = time.perf_counter()
        if warmup_samples:
            runner.configs.sample_diffusion.N_sample = warmup_samples
            runner.run_jobs(
                [
                    {
                        "name": "public_warmup",
                        "modelSeeds": [101],
                        "sequences": [
                            {
                                "proteinChain": {
                                    "sequence": "MQIFVKTLTGKTITLEVEPSDTIENVKAKIQDKEGIPPDQQRLIFAGKQLEDGRTLSDYNIQKESTLHLVLRLRGG",
                                    "count": 1,
                                }
                            }
                        ],
                    }
                ]
            )
        torch.cuda.synchronize()
        warmup_seconds = time.perf_counter() - started
        runner.configs.sample_diffusion.N_sample = settings["sample"]
        if runner.model.configs.sample_diffusion.N_sample != settings["sample"]:
            raise ValueError("Target sample count did not update")
        print(
            json.dumps(
                {
                    "event": "opendde_prepare",
                    "checkpoint_seconds": checkpoint_seconds,
                    "loading_seconds": loading_seconds,
                    "warmup_seconds": warmup_seconds,
                    "warmup_samples": warmup_samples,
                    "target_samples": settings["sample"],
                    "output_samples": output_samples,
                    "chemical_ranking": chemical_ranking,
                }
            ),
            file=sys.stderr,
            flush=True,
        )
        print(json.dumps({"type": "ready", "schema": 1}), file=protocol, flush=True)
        challenge = json.loads(sys.stdin.readline())
        if challenge["samples"] != output_samples:
            raise ValueError("Reference sample count differs from challenge")
        collected = {}
        stock_dump = runner.dumper.dump
        requested = {job["id"]: job for job in challenge["jobs"]}

        def capture(**kwargs):
            stock_dump(**kwargs)
            prediction, atoms = kwargs["pred_dict"], kwargs["atom_array"]
            job = requested[kwargs["pdb_id"]]
            names = identities(atoms)
            if names != job["atoms"]:
                raise ValueError("Reference atom topology differs from challenge contract")
            samples = []
            indices = range(len(prediction["coordinate"]))
            coordinates = []
            for index in indices:
                structure = atoms.copy()
                structure.coord = (
                    prediction["coordinate"][index].detach().float().cpu().numpy().copy()
                )
                _repair_terminal_oxt_coordinates(structure)
                coordinates.append(structure.coord)
            if output_samples == 1:
                scores = [float(s["ranking_score"]) for s in prediction["summary_confidence"]]
                if len(scores) != len(indices) or not all(np.isfinite(scores)):
                    raise ValueError("Invalid stock sample ranking")
                index = max(indices, key=scores.__getitem__)
                if chemical_ranking:
                    topology = job["chemistry"] | {"atoms": names}
                    errors = [structure_errors(value, topology) for value in coordinates]
                    selected = ranked_index(scores, errors)
                    print(
                        json.dumps(
                            {
                                "event": "reference_selection",
                                "case": job["id"],
                                "stock_index": index,
                                "selected_index": selected,
                                "geometry_errors": errors,
                            }
                        ),
                        file=sys.stderr,
                        flush=True,
                    )
                    index = selected
                indices = [index]
            for index in indices:
                summary = dict(prediction["summary_confidence"][index])
                summary.update(prediction["full_data"][index])
                samples.append(
                    {
                        "atoms": names,
                        "coordinates": plain(coordinates[index], challenge["schema"] == 2),
                        "metrics": {
                            key: plain(summary[key], challenge["schema"] == 2)
                            for key in job["metric_shapes"]
                        },
                    }
                )
            collected[job["id"]] = samples

        runner.dumper.dump = capture
        for job in challenge["jobs"]:
            started = time.perf_counter()
            model_input = dict(job["input"]) | {"name": job["id"], "modelSeeds": [job["seed"]]}
            runner.run_jobs([model_input])
            torch.cuda.synchronize()
            print(
                json.dumps(
                    {
                        "event": "opendde_job",
                        "case": job["id"],
                        "seconds": time.perf_counter() - started,
                    }
                ),
                file=sys.stderr,
                flush=True,
            )
        torch.cuda.synchronize()
        output = {
            "schema": challenge["schema"],
            "nonce": challenge["nonce"],
            "predictions": collected,
        }
        print(
            json.dumps({"type": "result", "output": output}, allow_nan=False),
            file=protocol,
            flush=True,
        )


if __name__ == "__main__":
    main()
