import copy
from dataclasses import replace

import pytest

from opendde_competition.artifacts import ArtifactStore
from opendde_competition.codec import loads
from opendde_competition.engine import Evaluator, Policy, speed_decision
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


def test_unstable_reference_freezes_promotion(tmp_path, archive_factory, case, output):
    evaluator, runner = make(tmp_path, archive_factory, case, output, calibrated=True)
    original = runner.run
    reference_calls = 0

    def changing(artifact, payload):
        nonlocal reference_calls
        run = original(artifact, payload)
        if artifact.sha256 == runner.reference:
            reference_calls += 1
            for sample in run.output["predictions"]["case-a"]:
                sample["metrics"]["confidence"] = reference_calls / 10
        return run

    runner.run = changing
    assert evaluator.serve_once()["outcome"] == "reference_unstable_or_invalid"
    assert evaluator.store.champion()["generation"] == 0


@pytest.mark.parametrize(
    "failure,outcome", [(True, "incumbent_failed"), (False, "incumbent_ineligible")]
)
def test_incumbent_failure_freezes_promotion(
    tmp_path, archive_factory, case, output, failure, outcome
):
    evaluator, runner = make(tmp_path, archive_factory, case, output, calibrated=True)
    archive, incumbent = archive_factory(
        {"submission.json": '{"schema":1,"entrypoint":["/bin/true"]}'}
    )
    evaluator.artifacts.ingest(archive, incumbent)
    evaluator.store.db.execute("UPDATE champion SET artifact=?,generation=1", (incumbent,))
    original = runner.run

    def invalid(artifact, payload):
        run = original(artifact, payload)
        if artifact.sha256 == incumbent:
            if failure:
                raise RunFailure("incumbent failed")
            run.output["predictions"]["case-a"][0]["metrics"]["confidence"] = 10
        return run

    runner.run = invalid
    assert evaluator.serve_once()["outcome"] == outcome
    assert evaluator.store.champion() == {"artifact": incumbent, "generation": 1}


def test_commit_failure_does_not_publish_promotion(
    tmp_path, archive_factory, case, output, monkeypatch
):
    evaluator, _ = make(tmp_path, archive_factory, case, output, calibrated=True)

    def fail_commit(*_args):
        raise OSError("database unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(evaluator.store, "finish", fail_commit)
        with pytest.raises(OSError):
            evaluator.serve_once()
    job = evaluator.store.jobs()[0]
    directory = evaluator.store.root / "evaluations" / job["id"]
    assert not (directory / "result.json").exists()
    assert evaluator.store.champion()["generation"] == 0
    evaluator.store.recover()
    assert loads((directory / "result.json").read_bytes())["outcome"] == "interrupted"


@pytest.mark.parametrize(
    "challenger,incumbent,faster,stable",
    [
        ([1, 1, 1], [2, 2, 2], True, True),
        ([1, 2.5, 1], [2, 2, 2], False, False),
        ([1.95, 1.95, 1.95], [2, 2, 2], False, True),
        ([2, 2, 2], [2, 2, 2], False, True),
    ],
)
def test_timing_noise_margins_and_ties(challenger, incumbent, faster, stable):
    result = speed_decision(
        [Run({}, x, 0, "") for x in challenger], [Run({}, x, 0, "") for x in incumbent], Policy()
    )
    assert result["faster"] is faster
    assert result["stable"] is stable
