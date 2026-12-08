import subprocess
import sys
import threading
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from opendde_competition.artifacts import Artifact
from opendde_competition.runner import DockerConfig, Limits, RunFailure, docker_command, exchange

FIXTURE = Path(__file__).parent / "fixtures" / "protocol.py"


def run(mode, limits=None):
    process = subprocess.Popen(
        [sys.executable, str(FIXTURE), mode],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        return exchange(process, {"hidden": "sent-after-readiness"}, limits or Limits())
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
        for stream in (process.stdin, process.stdout, process.stderr):
            if not stream.closed:
                stream.close()


def test_timing_boundary():
    setup, prediction = run("setup"), run("prediction")
    assert setup.setup_seconds >= 0.15
    assert setup.prediction_seconds < 0.12
    assert prediction.prediction_seconds >= 0.15
    assert setup.output == {"hidden": "sent-after-readiness"}


@pytest.mark.parametrize("mode", ["slow-output", "delayed-exit"])
def test_timing_includes_materialized_output_and_process_exit(mode):
    measured = run(mode)
    assert measured.prediction_seconds >= 0.15
    assert measured.output == {"hidden": "sent-after-readiness"}


@pytest.mark.parametrize(
    "mode,limits",
    [
        ("setup-hang", replace(Limits(), setup_seconds=0.1)),
        ("prediction-hang", replace(Limits(), prediction_seconds=0.1)),
        ("oversize", Limits()),
        ("ready-exit", Limits()),
        ("stderr", replace(Limits(), stderr_bytes=100)),
    ],
)
def test_protocol_limits(mode, limits):
    with pytest.raises(RunFailure):
        run(mode, limits)


def test_sandbox_policy(tmp_path):
    artifact = Artifact("a" * 64, tmp_path, ("/usr/local/bin/python", "main.py"))
    config = DockerConfig("sha256:" + "b" * 64)
    command = docker_command(config, artifact, "test")
    for argument in (
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--user=10001:10001",
        "--security-opt=no-new-privileges:true",
        "--ipc=private",
        "--pull=never",
    ):
        assert argument in command
    assert not any("docker.sock" in arg for arg in command)
    assert all("readonly" in command[i + 1] for i, arg in enumerate(command) if arg == "--mount")
    with pytest.raises(ValueError, match="immutable"):
        DockerConfig("image:latest")


def test_gpu_readiness_waits_for_cooldown_and_rejects_hot_or_unknown_state(tmp_path, monkeypatch):
    from opendde_competition import runner as module

    runner = module.DockerRunner(DockerConfig("sha256:" + "b" * 64, gpu_uuid="GPU-a1"), tmp_path)
    values = iter((80, 64))
    sleeps = []
    configuration = ["fixed GPU configuration"]

    def command(*args):
        if "--query-gpu=temperature.gpu" in args:
            value = str(next(values))
        elif "--query-compute-apps=pid" in args:
            value = ""
        else:
            value = configuration[0]
        return SimpleNamespace(stdout=value)

    monkeypatch.setattr(runner, "_command", command)
    monkeypatch.setattr(module.time, "sleep", sleeps.append)
    assert runner._gpu_idle()["temperature_c"] == 64
    assert sleeps == [1]
    accepted_profile = runner.profile
    values = iter((80,))
    clock = iter((0, 121))
    monkeypatch.setattr(module.time, "monotonic", lambda: next(clock))
    with pytest.raises(module.Quarantined, match="did not cool"):
        runner._gpu_idle()
    values = iter(("N/A",))
    monkeypatch.setattr(module.time, "monotonic", lambda: 0)
    with pytest.raises(module.Quarantined, match="could not be verified"):
        runner._gpu_idle()
    configuration[0] = "changed driver or power configuration"
    assert runner.profile != accepted_profile
    with pytest.raises(module.Quarantined, match="configuration changed"):
        runner._gpu_idle()


def test_lost_lease_cancels_protocol_without_waiting_for_watchdog():
    event = threading.Event()
    process = subprocess.Popen(
        [sys.executable, str(FIXTURE), "prediction-hang"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    timer = threading.Timer(0.05, event.set)
    timer.start()
    try:
        with pytest.raises(RunFailure, match="cancelled"):
            exchange(process, {"hidden": "value"}, Limits(prediction_seconds=100), event)
    finally:
        timer.cancel()
        process.kill()
        process.wait()
        for stream in (process.stdin, process.stdout, process.stderr):
            if not stream.closed:
                stream.close()
