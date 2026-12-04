import sys
import threading
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_ec2_instances import make_manager

from opendde_competition.artifacts import Artifact
from opendde_competition.codec import loads
from opendde_competition.ec2_runner import EC2Runner
from opendde_competition.runner import (
    DockerConfig,
    InfrastructureUnavailable,
    Quarantined,
    RunFailure,
)


@pytest.fixture
def runner(tmp_path):
    manager = make_manager(tmp_path)
    name = manager.config.campaign
    clients = {
        "events": SimpleNamespace(
            describe_rule=lambda **_: {"State": "ENABLED", "ScheduleExpression": "rate(1 minute)"},
            list_targets_by_rule=lambda **_: {"Targets": [{"Arn": "watchdog-arn"}]},
        ),
        "lambda": SimpleNamespace(
            get_function_configuration=lambda **_: {
                "State": "Active",
                "CodeSha256": "code-hash",
                "Environment": {"Variables": {"CAMPAIGN": name, "CAMPAIGN_DEADLINE": "9999999999"}},
            }
        ),
    }
    value = EC2Runner(
        manager,
        image="sha256:" + "a" * 64,
        manifest_sha256="b" * 64,
        gpu_model="test GPU",
        driver_version="test driver",
        watchdog={"name": name, "arn": "watchdog-arn", "code_sha256": "code-hash"},
        clients=clients,
    )

    def prepare(execution, artifact, cancelled):
        manager.launch(execution)
        return DockerConfig("sha256:" + "a" * 64), {"gpu": ["test GPU", "test-uuid", "test driver"]}

    value._prepare = prepare
    manager.ssh = lambda execution: [
        sys.executable,
        str(Path(__file__).parent / "fixtures/protocol.py"),
        "prediction",
    ]
    (tmp_path / "main.py").write_text("fixture")
    value.artifact = Artifact("c" * 64, tmp_path, ("/python",))
    return value


def test_full_disposable_runner_times_externally_and_destroys_before_return(runner):
    execution = str(uuid.uuid4())
    runner.prepare_execution(execution)
    result = runner.run(runner.artifact, {"challenge": 1}, execution_id=execution)
    assert result.prediction_seconds >= 0.15
    assert result.provenance["isolation"] == "disposable-instance"
    assert not result.provenance["worker_reuse"]
    assert runner.last_cleanup["absence_verified"]
    assert loads(runner.instances.path(execution).read_bytes())["phase"] == "destroyed"
    assert len(runner.instances.client.instances) == 1


def test_lost_coordinator_lease_stops_before_entrypoint_and_destroys(runner):
    event = threading.Event()
    event.set()
    with pytest.raises(RunFailure, match="cancelled"):
        runner.run(runner.artifact, {}, cancelled=event)
    assert runner.last_cleanup["absence_verified"]
    assert runner.instances.client.terminated


def test_unconfirmed_disposable_cleanup_quarantines_later_execution(runner):
    runner.instances.client.stuck = True
    with pytest.raises(Quarantined, match="destruction"):
        runner.run(runner.artifact, {})
    assert runner.marker.exists()
    with pytest.raises(Quarantined):
        runner.prepare_execution(str(uuid.uuid4()))
    assert len(runner.instances.client.instances) == 1


def test_disabled_independent_watchdog_prevents_reserving_or_launching(runner):
    runner.clients["events"].describe_rule = lambda **_: {"State": "DISABLED"}
    with pytest.raises(Quarantined, match="watchdog"):
        runner.prepare_execution(str(uuid.uuid4()))
    assert not list(runner.instances.state.glob("*.json"))
    assert not runner.instances.client.requests


def test_recovery_cleans_a_reserved_execution_without_launching_it(runner):
    execution = str(uuid.uuid4())
    runner.prepare_execution(execution)
    runner.recover()
    assert runner.last_cleanup["absence_verified"]
    assert not runner.instances.client.requests


def test_failed_ssh_preparation_is_infrastructure_with_confirmed_destruction(runner):
    def unavailable(execution, artifact, cancelled):
        runner.instances.launch(execution)
        raise TimeoutError("No SSH connection")

    runner._prepare = unavailable
    with pytest.raises(InfrastructureUnavailable, match="preparation"):
        runner.run(runner.artifact, {})
    assert runner.last_cleanup["absence_verified"]
    assert runner.instances.client.terminated
