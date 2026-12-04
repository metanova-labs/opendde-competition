import copy
from dataclasses import replace

import pytest

from opendde_competition.artifacts import ArtifactStore
from opendde_competition.engine import Evaluator, Policy
from opendde_competition.runner import Quarantined, Run, RunFailure
from opendde_competition.store import Store


class FixtureRunner:
    def __init__(self, template, reference, challenger, failure=None, slowdown=False):
        self.template = template
        self.reference, self.challenger = reference, challenger
        self.failure, self.slowdown = failure, slowdown
        self.calls = []

    def recover(self):
        pass

    def run(self, artifact, payload):
        self.calls.append((artifact.sha256, copy.deepcopy(payload)))
        if self.failure == "reference" and artifact.sha256 == self.reference:
            raise RunFailure("reference failure")
        if self.failure == "quarantine":
            raise Quarantined("dirty GPU")
        result = copy.deepcopy(self.template)
        result["nonce"] = payload["nonce"]
        if self.failure == "fidelity" and artifact.sha256 == self.challenger:
            result["predictions"]["case-a"][0]["coordinates"][4][0] += 20
        elapsed = 2 if artifact.sha256 == self.reference or self.slowdown else 1
        return Run(result, elapsed, 5, "")


def make(tmp_path, archive_factory, case, output, failure=None, calibrated=False, slowdown=False):
    artifacts = ArtifactStore(tmp_path / "artifacts")
    a, ah = archive_factory()
    b, bh = archive_factory(
        {
            "submission.json": '{"schema":1,"entrypoint":["/usr/local/bin/python","fast.py"]}',
            "fast.py": "print('fast')",
        }
    )
    artifacts.ingest(a, ah)
    artifacts.ingest(b, bh)
    store = Store(tmp_path / "state")
    store.enqueue("event", "owner", bh)
    runner = FixtureRunner(output, ah, bh, failure, slowdown)
    evaluator = Evaluator(store, artifacts, runner, ah, [case], samples=3)
    if calibrated:
        evaluator.policy = replace(
            evaluator.policy,
            approval={
                "schema": 1,
                "approved": True,
                "reviewer": "test-fixture",
                "contract_digest": evaluator.contract_digest,
                "validation_report_sha256": "a" * 64,
            },
        )
    return evaluator, runner


@pytest.mark.parametrize("calibrated,outcome", [(False, "provisional_win"), (True, "promoted")])
def test_end_to_end_promotion(tmp_path, archive_factory, case, output, calibrated, outcome):
    evaluator, runner = make(tmp_path, archive_factory, case, output, calibrated=calibrated)
    result = evaluator.serve_once()
    assert result["outcome"] == outcome
    assert result["promoted"] == calibrated
    assert evaluator.store.champion()["generation"] == int(calibrated)
    assert len(runner.calls) == 9
    assert all(call[1] == runner.calls[0][1] for call in runner.calls)
    assert evaluator.serve_once() is None


@pytest.mark.parametrize(
    "failure,outcome",
    [("fidelity", "challenger_fidelity_failed"), ("reference", "reference_failed")],
)
def test_failed_runs_never_promote(tmp_path, archive_factory, case, output, failure, outcome):
    evaluator, _ = make(tmp_path, archive_factory, case, output, failure=failure, calibrated=True)
    assert evaluator.serve_once()["outcome"] == outcome
    assert evaluator.store.champion()["generation"] == 0


def test_tie_and_quarantine(tmp_path, archive_factory, case, output):
    evaluator, _ = make(tmp_path, archive_factory, case, output, slowdown=True, calibrated=True)
    assert evaluator.serve_once()["outcome"] == "not_faster"
    evaluator, _ = make(
        tmp_path / "q", archive_factory, case, output, failure="quarantine", calibrated=True
    )
    with pytest.raises(Quarantined):
        evaluator.serve_once()
    assert evaluator.store.jobs()[0]["result"]["promoted"] is False


def test_changed_contract_invalidates_approval(tmp_path, archive_factory, case, output):
    evaluator, _ = make(tmp_path, archive_factory, case, output, calibrated=True)
    evaluator.policy = replace(
        evaluator.policy,
        approval={
            "schema": 1,
            "approved": True,
            "reviewer": "test",
            "contract_digest": "wrong",
            "validation_report_sha256": "a" * 64,
        },
    )
    assert evaluator.serve_once()["outcome"] == "provisional_win"


def test_policy_validation():
    for kwargs in (
        {"repeats": 1},
        {"relative_margin": 1},
        {"absolute_margin_seconds": float("nan")},
    ):
        with pytest.raises(ValueError):
            Policy(**kwargs)
