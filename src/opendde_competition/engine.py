import secrets
import statistics
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

from .artifacts import ArtifactStore
from .challenge import draw
from .codec import atomic_json, digest, finite, loads
from .fidelity import Thresholds, compare, validate_output
from .runner import Quarantined, Run, Runner
from .store import Store


@dataclass(frozen=True)
class Policy:
    repeats: int = 3
    relative_margin: float = 0.05
    absolute_margin_seconds: float = 0.01
    maximum_timing_cv: float = 0.1
    approval: dict | None = None

    def __post_init__(self):
        if type(self.repeats) is not int or not 2 <= self.repeats <= 20:
            raise ValueError("Use 2–20 paired repetitions")
        for value in (self.relative_margin, self.absolute_margin_seconds, self.maximum_timing_cv):
            finite(value, minimum=0)
        if self.relative_margin >= 1 or not 0 < self.maximum_timing_cv <= 1:
            raise ValueError("Invalid timing policy")


def speed_decision(challenger: list[Run], incumbent: list[Run], policy: Policy):
    c = [finite(run.prediction_seconds, minimum=1e-9) for run in challenger]
    i = [finite(run.prediction_seconds, minimum=1e-9) for run in incumbent]
    if len(c) != policy.repeats or len(i) != policy.repeats:
        raise ValueError("Incomplete timing repetitions")
    cv = max(statistics.stdev(c) / statistics.mean(c), statistics.stdev(i) / statistics.mean(i))
    cm, im = statistics.median(c), statistics.median(i)
    required = max(policy.absolute_margin_seconds, im * policy.relative_margin)
    stable = cv <= policy.maximum_timing_cv
    faster = stable and im - cm > required and all(a < b for a, b in zip(c, i, strict=True))
    return {
        "faster": faster,
        "stable": stable,
        "maximum_cv": cv,
        "challenger_median_seconds": cm,
        "incumbent_median_seconds": im,
        "speedup": im / cm,
        "required_improvement_seconds": required,
    }


class Evaluator:
    def __init__(
        self,
        store: Store,
        artifacts: ArtifactStore,
        runner: Runner,
        reference: str,
        cases: list,
        thresholds=None,
        policy=None,
        minimum=1,
        maximum=1,
        samples=5,
        reference_contract: dict | None = None,
    ):
        self.store, self.artifacts, self.runner = store, artifacts, runner
        self.reference, self.cases = reference, cases
        self.thresholds, self.policy = thresholds or Thresholds(), policy or Policy()
        self.minimum, self.maximum, self.samples = minimum, maximum, samples
        self.reference_contract = reference_contract or {}
        self.contract_digest = digest(
            {
                "reference": reference,
                "runtime": self.reference_contract,
                "thresholds": asdict(self.thresholds),
                "pool": [asdict(c) for c in cases],
                "samples": samples,
                "batch": {"minimum": minimum, "maximum": maximum},
                "timing": asdict(self.policy) | {"approval": None},
            }
        )

    def _approved(self):
        approval = self.policy.approval
        return bool(
            approval
            and approval.get("schema") == 1
            and approval.get("approved") is True
            and approval.get("contract_digest") == self.contract_digest
            and approval.get("reviewer")
            and approval.get("validation_report_sha256")
        )

    def serve_once(self):
        with self.store.worker_lock():
            self.runner.recover()
            self.store.recover()
            job = self.store.claim()
            if job is None:
                return None
            return self.evaluate(job)

    def evaluate(self, job):
        directory = self.store.root / "evaluations" / job["id"]
        directory.mkdir(parents=True, mode=0o700, exist_ok=False)
        challenge = draw(self.cases, self.minimum, self.maximum, self.samples)
        atomic_json(directory / "challenge.private.json", challenge.evidence())
        atomic_json(
            directory / "contract.json",
            {
                "digest": self.contract_digest,
                "reference": self.reference,
                "runtime": self.reference_contract,
                "thresholds": asdict(self.thresholds),
                "policy": asdict(self.policy),
            },
        )
        runs = {"reference": [], "incumbent": [], "challenger": []}
        artifacts = {
            "reference": self.reference,
            "incumbent": job["incumbent"] or self.reference,
            "challenger": job["artifact"],
        }
        result = {
            "schema": 1,
            "job": job["id"],
            "challenge_digest": challenge.sha256,
            "artifacts": artifacts,
            "contract_digest": self.contract_digest,
            "promoted": False,
            "competitive": self._approved(),
            "outcome": "pending",
            "order": [],
        }
        role = "reference"
        try:
            initial_reverse = secrets.randbelow(2)
            for repeat in range(self.policy.repeats):
                pair = ["incumbent", "challenger"]
                if (repeat + initial_reverse) % 2:
                    pair.reverse()
                order = ["reference", *pair] if repeat % 2 == 0 else [*pair, "reference"]
                for role in order:
                    result["order"].append({"repeat": repeat, "role": role})
                    with tempfile.TemporaryDirectory(
                        prefix="materialized-", dir=self.store.root
                    ) as temp:
                        artifact = self.artifacts.materialize(
                            artifacts[role], Path(temp) / "source"
                        )
                        run = self.runner.run(artifact, challenge.payload())
                    validate_output(run.output, challenge)
                    runs[role].append(run)
                    atomic_json(directory / f"{role}-{repeat}.private.json", asdict(run))
            reference = runs["reference"][0].output
            reference_checks = [
                compare(run.output, reference, challenge, self.thresholds)
                for run in runs["reference"]
            ]
            result["reference_checks"] = reference_checks
            if not all(check["passed"] for check in reference_checks):
                result["outcome"] = "reference_unstable_or_invalid"
            else:
                fidelity = {
                    name: [
                        compare(run.output, reference, challenge, self.thresholds)
                        for run in runs[name]
                    ]
                    for name in ("incumbent", "challenger")
                }
                result["fidelity"] = fidelity
                speed = speed_decision(runs["challenger"], runs["incumbent"], self.policy)
                result["speed"] = speed
                if not all(check["passed"] for check in fidelity["incumbent"]):
                    result["outcome"] = "incumbent_ineligible"
                elif not all(check["passed"] for check in fidelity["challenger"]):
                    result["outcome"] = "challenger_fidelity_failed"
                elif not speed["stable"]:
                    result["outcome"] = "timing_inconclusive"
                elif not speed["faster"]:
                    result["outcome"] = "not_faster"
                elif not result["competitive"]:
                    result["outcome"] = "provisional_win"
                else:
                    result.update(outcome="promoted", promoted=True)
        except Quarantined:
            result.update(outcome="worker_quarantined", failed_role=role)
            self._finish(job, result, directory)
            raise
        except Exception as error:
            result.update(outcome=f"{role}_failed", error_type=type(error).__name__)
        self._finish(job, result, directory)
        return result

    def _finish(self, job, result, directory):
        atomic_json(directory / "decision.prepared.json", result)
        self.store.finish(job, result, result["promoted"])
        atomic_json(directory / "result.json", result)


def ingest_inbox(inbox: Path, store: Store, artifacts: ArtifactStore):
    accepted, rejected = [], []
    for path in sorted(inbox.glob("*.event.json")):
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 16384:
                raise ValueError("Invalid inbox event")
            event = loads(path.read_bytes())
            if (
                not isinstance(event, dict)
                or set(event) != {"schema", "event_id", "owner", "archive", "sha256"}
                or event["schema"] != 1
            ):
                raise ValueError("Invalid submission event")
            if any(
                not isinstance(event[key], str) or not 1 <= len(event[key]) <= 256
                for key in ("event_id", "owner", "archive", "sha256")
            ):
                raise ValueError("Invalid event fields")
            prior = store.event(event["event_id"])
            if prior:
                if prior["owner"] != event["owner"] or prior["artifact"] != event["sha256"]:
                    raise ValueError("Event identity reused with different content")
                continue
            name = event["archive"]
            if not isinstance(name, str) or Path(name).name != name or name in {".", ".."}:
                raise ValueError("Archive must be an inbox filename")
            archive = inbox / name
            if archive.is_symlink() or not archive.is_file():
                raise ValueError("Archive must be a regular inbox file")
            artifact = artifacts.ingest(archive, event["sha256"])
            accepted.append(store.enqueue(event["event_id"], event["owner"], artifact.sha256))
        except (ValueError, TypeError, OSError, KeyError, RecursionError) as error:
            receipt = {"event_file": path.name, "error_type": type(error).__name__}
            rejected.append(receipt)
            atomic_json(store.root / "rejections" / f"{digest(path.name)}.json", receipt)
    return {"accepted": accepted, "rejected": rejected}
