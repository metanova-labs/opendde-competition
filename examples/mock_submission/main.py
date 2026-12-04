"""Synthetic protocol fixture; not an OpenDDE model or fidelity benchmark."""

import json
import sys
import time
from pathlib import Path

settings = json.loads(Path("/submission/settings.json").read_text())
time.sleep(settings.get("setup_seconds", 0))
print(json.dumps({"schema": 1, "type": "ready"}), flush=True)
challenge = json.loads(sys.stdin.readline())
time.sleep(settings.get("prediction_seconds", 0))
predictions = {}
for job in challenge["jobs"]:
    samples = []
    for index in range(challenge["samples"]):
        delta = index * 0.1 + settings.get("pose_error", 0)
        samples.append(
            {
                "atoms": job["atoms"],
                "coordinates": [
                    [0, 0, 0],
                    [2, 0, 0],
                    [0, 2, 0],
                    [0, 0, 2],
                    [3 + delta, 3, 3],
                    [4 + delta, 3, 3],
                    [3 + delta, 4, 3],
                ],
                "metrics": {"confidence": 0.8},
            }
        )
    predictions[job["id"]] = samples
print(
    json.dumps(
        {
            "type": "result",
            "output": {"schema": 1, "nonce": challenge["nonce"], "predictions": predictions},
        },
        allow_nan=False,
    ),
    flush=True,
)
