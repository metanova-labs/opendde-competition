import argparse
import copy
import hashlib
import json
import os
import sys
import time
from pathlib import Path

protocol = os.fdopen(os.dup(sys.stdout.fileno()), "w", buffering=1)
os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
os.environ["OPENDDE_ROOT_DIR"] = "/assets"
os.environ["OPEN_DDE_KERNEL_CACHE_DIR"] = "/tmp/opendde-kernel"


def emit(value):
    print(json.dumps(value, allow_nan=False), file=protocol, flush=True)


def fingerprint(value, path="", output=None):
    import numpy as np
    import torch

    output = {} if output is None else output
    if isinstance(value, torch.Tensor):
        tensor = value.detach().cpu().contiguous()
        raw = tensor.reshape(-1).view(torch.uint8).numpy().tobytes()
        output[path] = {
            "shape": list(tensor.shape),
            "dtype": str(tensor.dtype),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    elif isinstance(value, np.ndarray):
        raw = (
            np.ascontiguousarray(value).tobytes()
            if not value.dtype.hasobject
            else json.dumps(value.tolist(), sort_keys=True).encode()
        )
        output[path] = {
            "shape": list(value.shape),
            "dtype": str(value.dtype),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    elif isinstance(value, dict):
        for key in sorted(value):
            fingerprint(value[key], path + "/" + str(key), output)
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            fingerprint(item, path + "/" + str(index), output)
    else:
        output[path] = str(value)
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", required=True)
    args = parser.parse_args()
    plan = json.loads(Path("/study/protocol.json").read_text())
    session = next(row for row in plan["sessions"] if row["id"] == args.session)
    if session["deterministic"]:
        os.environ["CUBLAS_WORKSPACE_CONFIG"] = ":4096:8"

    import numpy as np
    import torch
    from runner.batch_inference import build_predict_config
    from runner.inference import InferenceRunner, opendde_kernel_inference_context

    cases_raw = Path("/study/cases.json").read_bytes()
    if hashlib.sha256(cases_raw).hexdigest() != plan["cases_sha256"]:
        raise ValueError("Prepared cases do not match the frozen protocol")
    cases = {case["id"]: case for case in json.loads(cases_raw)}
    settings = {
        "model_name": "opendde_v2",
        "cycle": 10,
        "step": session["steps"],
        "sample": plan["samples_per_job"],
        "dtype": "bf16",
        "device": "cuda",
        "use_msa": False,
        "use_template": False,
        "use_rna_msa": False,
        "use_tfg_guidance": False,
        "deterministic": session["deterministic"],
        "enable_tf32": True,
        "enable_cache": True,
        "enable_fusion": True,
        "triatt_kernel": "auto",
        "trimul_kernel": "auto",
    }
    config = build_predict_config(
        out_dir="/tmp/predictions",
        load_checkpoint_path="/assets/checkpoint/opendde_v2.pt",
        **settings,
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
        current = {}
        original_predict = runner.predict

        def predict(data):
            current["features"] = fingerprint(data)
            current["cpu_rng"] = hashlib.sha256(torch.get_rng_state().numpy().tobytes()).hexdigest()
            current["cuda_rng"] = [
                hashlib.sha256(state.cpu().numpy().tobytes()).hexdigest()
                for state in torch.cuda.get_rng_state_all()
            ]
            torch.cuda.synchronize()
            start = time.monotonic()
            result = original_predict(data)
            torch.cuda.synchronize()
            current["instrumented_model_seconds"] = time.monotonic() - start
            return result

        def array(value):
            if isinstance(value, torch.Tensor):
                value = value.detach().cpu()
                if value.dtype == torch.bfloat16:
                    value = value.float()
                return value.numpy()
            return np.asarray(value)

        def capture(**kwargs):
            prediction, atoms = kwargs["pred_dict"], kwargs["atom_array"]
            names = [
                f"{c}:{int(r)}:{a}"
                for c, r, a in zip(atoms.chain_id, atoms.res_id, atoms.atom_name, strict=True)
            ]
            if names != cases[current["case"]]["atoms"]:
                raise ValueError("Prediction atom identities differ from prepared inputs")
            arrays = {"coordinates": array(prediction["coordinate"])}
            for index, (summary, full) in enumerate(
                zip(prediction["summary_confidence"], prediction["full_data"], strict=True)
            ):
                for group, values in [("summary", summary), ("full", full)]:
                    for key, value in values.items():
                        arrays[f"{group}/{index}/{key}"] = array(value)
            if any(value.dtype.hasobject for value in arrays.values()):
                raise ValueError("Output contains an unsupported object array")
            path = Path("/output") / (current["run_id"] + ".npz")
            temporary = path.with_suffix(".partial")
            with temporary.open("wb") as stream:
                np.savez_compressed(stream, **arrays)
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(path)
            current["artifact"] = path.name
            current["artifact_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            current["arrays"] = {
                key: {"shape": list(value.shape), "dtype": str(value.dtype)}
                for key, value in arrays.items()
            }

        runner.predict = predict
        runner.dumper.dump = capture
        emit(
            {
                "type": "ready",
                "settings": settings,
                "torch": torch.__version__,
                "cuda": torch.version.cuda,
                "device": torch.cuda.get_device_name(),
                "warmup_structures": plan["samples_per_job"],
            }
        )
        for line in sys.stdin:
            request = json.loads(line)
            if request.get("type") == "stop":
                return
            current = dict(request)
            try:
                case = cases[current["case"]]
                torch.cuda.reset_peak_memory_stats()
                job = copy.deepcopy(case["model_input"])
                job["modelSeeds"] = [current["seed"]]
                runner.run_jobs([job])
                torch.cuda.synchronize()
                if "artifact" not in current:
                    raise RuntimeError("Model returned without a captured prediction")
                current["peak_gpu_bytes"] = torch.cuda.max_memory_allocated()
                emit({"type": "result", "result": current})
            except Exception as error:
                emit(
                    {
                        "type": "error",
                        "run_id": request["run_id"],
                        "error": f"{type(error).__name__}: {error}",
                    }
                )
                raise


if __name__ == "__main__":
    main()
