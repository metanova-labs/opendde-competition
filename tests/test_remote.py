import sys
from pathlib import Path

import pytest

from opendde_competition.artifacts import Artifact
from opendde_competition.remote import DisposableRemoteRunner
from opendde_competition.runner import DockerConfig, Limits, Quarantined


class FakeLease:
    def __init__(self, fail=False):
        self.destroyed = False
        self.fail = fail

    def prepare(self, archive):
        assert archive.exists()
        return DockerConfig("sha256:" + "a" * 64)

    def command(self, shell_command):
        assert "--network=none" in shell_command
        return [
            sys.executable,
            str(Path(__file__).parent / "fixtures" / "protocol.py"),
            "prediction",
        ]

    def destroy_and_verify(self):
        if self.fail:
            raise RuntimeError("provider unavailable")
        self.destroyed = True


def test_remote_clock_and_destruction(tmp_path):
    (tmp_path / "main.py").write_text("fixture")
    lease = FakeLease()
    runner = DisposableRemoteRunner(lambda: lease, Limits())
    measured = runner.run(Artifact("b" * 64, tmp_path, ("/python",)), {"challenge": 1})
    assert measured.prediction_seconds >= 0.15
    assert measured.provenance["worker_reuse"] is False
    assert lease.destroyed


def test_unconfirmed_remote_cleanup_stops_queue(tmp_path):
    (tmp_path / "main.py").write_text("fixture")
    runner = DisposableRemoteRunner(lambda: FakeLease(fail=True), Limits())
    with pytest.raises(Quarantined, match="destruction"):
        runner.run(Artifact("b" * 64, tmp_path, ("/python",)), {})
    with pytest.raises(Quarantined):
        runner.recover()
