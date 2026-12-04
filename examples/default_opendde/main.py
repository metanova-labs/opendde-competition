"""Protocol adapter for the unchanged upstream prediction model and stock dumper."""

import hashlib
import json
import os
import sys
from pathlib import Path

protocol = os.fdopen(os.dup(sys.stdout.fileno()), "w", buffering=1)
os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
os.environ["OPENDDE_ROOT_DIR"] = "/assets/opendde"
os.environ["OPEN_DDE_KERNEL_CACHE_DIR"] = "/tmp/opendde-kernel"

import numpy as np
import torch
from runner.batch_inference import build_predict_config
from runner.inference import InferenceRunner, opendde_kernel_inference_context


def plain(value):
    if isinstance(value, torch.Tensor):
        return value.detach().float().cpu().numpy().tolist()
    return np.asarray(value, dtype=float).tolist()


def identities(atoms):
    return [
        f"{chain}:{int(residue)}:{name}"
        for chain, residue, name in zip(atoms.chain_id, atoms.res_id, atoms.atom_name, strict=True)
    ]


def main():
    settings = json.loads(Path("/submission/settings.json").read_text())
    checkpoint = Path("/assets/opendde/checkpoint/opendde_v2.pt")
    with checkpoint.open("rb") as stream:
        if (
            hashlib.file_digest(stream, "sha256").hexdigest()
            != "7befb64c6007abc3c76bad105e9bb9ab44130eab937e82b85d4f65d4662fe492"
        ):
            raise ValueError("Wrong reference checkpoint")
    config = build_predict_config(
        out_dir="/tmp/predictions", load_checkpoint_path=str(checkpoint), **settings
    )
    with opendde_kernel_inference_context(config):
        runner = InferenceRunner(config)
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
        print(json.dumps({"type": "ready", "schema": 1}), file=protocol, flush=True)
        challenge = json.loads(sys.stdin.readline())
        if challenge["samples"] != settings["sample"]:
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
            for index, coordinates in enumerate(prediction["coordinate"]):
                summary = dict(prediction["summary_confidence"][index])
                summary["atom_plddt"] = prediction["full_data"][index]["atom_plddt"]
                samples.append(
                    {
                        "atoms": names,
                        "coordinates": plain(coordinates),
                        "metrics": {key: plain(summary[key]) for key in job["metric_shapes"]},
                    }
                )
            collected[job["id"]] = samples

        runner.dumper.dump = capture
        for job in challenge["jobs"]:
            model_input = dict(job["input"]) | {"name": job["id"], "modelSeeds": [job["seed"]]}
            runner.run_jobs([model_input])
        torch.cuda.synchronize()
        output = {"schema": 1, "nonce": challenge["nonce"], "predictions": collected}
        print(
            json.dumps({"type": "result", "output": output}, allow_nan=False),
            file=protocol,
            flush=True,
        )


if __name__ == "__main__":
    main()
