import fcntl
import hashlib
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import httpx

from .api import ApiError, ApiUnavailable
from .challenge import Case, Challenge
from .codec import atomic_json, digest, dumps, loads
from .engine import Policy, speed_decision
from .equivalence import EquivalencePolicy, compare_calls
from .fidelity import Thresholds, compare, validate_output
from .runner import InfrastructureUnavailable, Quarantined, RunFailure


@dataclass(frozen=True)
class SavedRun:
    path: Path
    sha256: str
    prediction_seconds: float
    setup_seconds: float

    @property
    def output(self):
        raw = self.path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != self.sha256:
            raise ValueError("Saved prediction changed before scoring")
        return loads(raw)

    def samples(self, case, challenge):
        output = self.output
        output["predictions"] = {case.id: output["predictions"][case.id]}
        single = replace(
            challenge, cases=(case,), seeds=(challenge.seeds[challenge.cases.index(case)],)
        )
        return validate_output(output, single)[case.id]


def execution_order(repeats, calibration_calls, reverse):
    for repeat in range(calibration_calls):
        yield "reference", repeat
    for repeat in range(repeats):
        pair = [("incumbent", repeat), ("challenger", repeat)]
        if (repeat + reverse) % 2:
            pair.reverse()
        reference = ("reference", calibration_calls + repeat)
        yield from [reference, *pair] if repeat % 2 == 0 else [*pair, reference]
    if calibration_calls:
        for repeat in range(calibration_calls + repeats, calibration_calls + repeats + 2):
            yield "reference", repeat


class LeaseGuard:
    def __init__(self, api, job, stopping=None):
        self.api, self.job = api, job
        self.stopping = threading.Event()
        self.lost = threading.Event()
        self.deadline = 0
        self.interval = 5
        self.thread = None
        self.external_stop = stopping

    def renew(self):
        start = time.monotonic()
        result = self.api.request(
            "POST",
            f"/v1/attempts/{self.job['attempt']}/heartbeat",
            {"token": self.job["token"]},
            retry=False,
            timeout=5,
        )
        duration = float(result["lease_seconds"])
        if not 5 <= duration <= 3600:
            raise ValueError("Unsupported worker lease duration")
        self.deadline = start + duration - 2
        self.interval = min(20, duration / 3)

    def is_set(self):
        return (
            self.lost.is_set()
            or time.monotonic() >= self.deadline
            or (self.external_stop is not None and self.external_stop.is_set())
        )

    def require(self):
        if self.is_set():
            raise RunFailure("Coordinator lease was lost")

    def __enter__(self):
        self.renew()

        def heartbeat():
            while not self.stopping.wait(self.interval):
                try:
                    self.renew()
                except (ApiError, ApiUnavailable, httpx.TransportError, ValueError):
                    self.lost.set()
                    return

        self.thread = threading.Thread(target=heartbeat, daemon=True, name="competition-lease")
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stopping.set()
        self.thread.join(timeout=6)


class CommandPublisher:
    def __init__(self, command, timeout=180):
        if not command or not Path(command[0]).is_absolute():
            raise ValueError("The trusted publication command needs an absolute executable")
        self.command, self.timeout = command, timeout

    def __call__(self, prepared):
        with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
            subprocess.run(
                self.command,
                input=dumps(prepared),
                stdout=output,
                stderr=errors,
                check=True,
                timeout=self.timeout,
            )
            output.seek(0)
            raw = output.read(65537)
            if len(raw) > 65536:
                raise ValueError("Publication receipt exceeds limit")
            receipt = loads(raw)
        if set(receipt) != {"anchor", "extrinsic"}:
            raise ValueError(
                "Publication command must return its inclusion block and extrinsic index"
            )
        return receipt


def measurements(check, thresholds):
    rows = []
    for case, details in check["cases"].items():
        rows.append(
            {
                "case_id": case,
                "endpoint": "diversity_error",
                "value": details["diversity_error"],
                "limit": thresholds.diversity_error,
                "passed": details["diversity_error"] <= thresholds.diversity_error,
                "unit": "angstrom",
            }
        )
        for sample, errors in enumerate(details["geometry_errors"]):
            rows.append(
                {
                    "case_id": case,
                    "endpoint": "chemical_errors",
                    "sample": sample,
                    "value": len(errors),
                    "limit": 0,
                    "passed": not errors,
                    "unit": "count",
                }
            )
        for match in details["matches"]:
            common = {
                "case_id": case,
                "sample": match["candidate"],
                "reference_sample": match["reference"],
            }
            for endpoint in (
                "complex_rmsd",
                "protein_rmsd",
                "ligand_rmsd",
                "interface_rmse",
                "contact_disagreement",
            ):
                limit = getattr(thresholds, endpoint)
                rows.append(
                    common
                    | {
                        "endpoint": endpoint,
                        "value": match[endpoint],
                        "limit": limit,
                        "passed": match[endpoint] <= limit,
                        "unit": "fraction" if endpoint == "contact_disagreement" else "angstrom",
                    }
                )
            for endpoint, value in match["metric_absolute"].items():
                limit = thresholds.metric_absolute[endpoint]
                rows.append(
                    common
                    | {
                        "endpoint": "model:" + endpoint,
                        "value": value,
                        "limit": limit,
                        "passed": value <= limit,
                    }
                )
            for endpoint in ("pocket_rmsd", "pocket_aligned_ligand_rmsd"):
                if match[endpoint] is not None:
                    rows.append(
                        common
                        | {"endpoint": endpoint, "value": match[endpoint], "unit": "angstrom"}
                    )
            for group, prefix in (
                ("metric_rmse", "model_rmse:"),
                ("metric_mean_absolute", "model_mae:"),
            ):
                rows.extend(
                    common | {"endpoint": prefix + endpoint, "value": value}
                    for endpoint, value in match[group].items()
                )
    return rows


class ApiEvaluator:
    def __init__(
        self, api, runner, artifacts, spool, resource, publisher=None, *, development=False
    ):
        if not development and runner.profile.get("isolation") not in {
            "disposable-instance",
            "local-container",
        }:
            raise ValueError(
                "Production evaluations require a supported isolated execution boundary"
            )
        self.api, self.runner, self.artifacts = api, runner, artifacts
        self.spool, self.resource, self.publisher = Path(spool), resource, publisher
        self.spool.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.current = self.spool / "current.private.json"
        self.stopping = threading.Event()

    def call(self, job, suffix, value=None, method="POST"):
        return self.api.request(
            method,
            f"/v1/attempts/{job['attempt']}/{suffix}",
            {"token": job["token"]} | (value or {}),
        )

    def serve_once(self):
        with (self.spool / "worker.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if self.current.exists():
                return self.recover()
            self.prune_workspace()
            claim = {"request_id": str(uuid.uuid4()), "token": secrets.token_urlsafe(32)}
            atomic_json(self.current, {"claim": claim})
            job = self.api.request("POST", "/v1/claims", claim)["job"]
            if job is None:
                self.current.unlink()
                return None
            atomic_json(self.current, {"claim": claim, "job": job})
            directory = self.spool / str(uuid.UUID(job["attempt"]))
            directory.mkdir(mode=0o700, exist_ok=True)
            return self.evaluate(job, directory)

    def prune_workspace(self):
        for path in self.spool.iterdir():
            if not path.is_dir() or path.is_symlink():
                continue
            if path.name.startswith("execution-stage-"):
                shutil.rmtree(path)
                continue
            try:
                uuid.UUID(path.name)
            except ValueError:
                continue
            marker = path / "acknowledged.json"
            if not marker.exists() or loads(marker.read_bytes()).get("attempt") != path.name:
                raise RunFailure("Unacknowledged local attempt requires recovery")
            shutil.rmtree(path)
        self.artifacts.clear()

    def acknowledge(self, job, directory, receipt):
        atomic_json(
            directory / "acknowledged.json", {"attempt": job["attempt"], "receipt": receipt}
        )
        self.current.unlink()
        return receipt

    def recover(self):
        saved = loads(self.current.read_bytes())
        job = saved.get("job")
        if job is None:
            job = self.api.request("POST", "/v1/claims", saved["claim"])["job"]
            if job is None:
                self.current.unlink()
                return None
            atomic_json(self.current, saved | {"job": job})
        directory = self.spool / str(uuid.UUID(job["attempt"]))
        directory.mkdir(mode=0o700, exist_ok=True)
        decision_path = directory / "decision.json"
        if decision_path.exists():
            try:
                result = self.call(job, "decision", loads(decision_path.read_bytes()))
                return self.acknowledge(job, directory, result)
            except ApiError as error:
                if error.status != 409:
                    raise
        context = self.api.request(
            "GET", f"/v1/attempts/{job['attempt']}", headers={"X-Lease-Token": job["token"]}
        )
        for execution in context["executions"]:
            local = directory / f"{execution['repeat']}-{execution['role']}"
            local.mkdir(mode=0o700, exist_ok=True)
            if execution["cleaned_at"] is None:
                receipt = self.runner.reconcile(execution["id"])
                self.save_cleanup(job, execution["id"], local, receipt)
            if (
                not any(r["execution"] == execution["id"] for r in context["runs"])
                and (local / "run.json").exists()
            ):
                self.save_run(job, execution, local, interrupted=True)
        if context["state"] == "finished":
            return self.acknowledge(job, directory, context["decision"])
        interruption = directory / "interruption.json"
        if not interruption.exists():
            atomic_json(
                interruption,
                {
                    "request_id": str(uuid.uuid4()),
                    "reason": "coordinator_restart; original challenge retained",
                    "retry": True,
                },
            )
        result = self.call(job, "interrupt", loads(interruption.read_bytes()))
        return self.acknowledge(job, directory, result)

    def draw(self, job, directory, guard):
        prepared = self.call(job, "draw/prepare")
        atomic_json(directory / "commitment.json", prepared)
        if prepared["commitment"].get("schema_version", 1) == 1 and prepared["anchor"] is None:
            if self.publisher is None:
                raise ValueError("Legacy anchored draw requires a publisher")
            path = directory / "publication.json"
            if not path.exists():
                atomic_json(path, self.publisher(prepared))
            self.call(job, "draw/anchor", loads(path.read_bytes()))
        while True:
            guard.require()
            try:
                drawn = self.call(job, "draw/reveal")
                break
            except ApiError as error:
                if error.code != "beacon_pending":
                    raise
                time.sleep(1)
        atomic_json(directory / "draw.json", drawn)
        selected = drawn["selection"]
        cases = []
        for row in selected["jobs"]:
            path = directory / "cases" / (row["artifact"] + ".json")
            self.api.download(row["artifact"], path, job)
            data = loads(path.read_bytes())
            if (
                digest(data) != row["definition_digest"]
                or digest(data["model_input"]) != row["input_digest"]
                or data["id"] != row["id"]
            ):
                raise ValueError("Case artifact differs from the committed draw")
            cases.append(Case.from_dict(data))
            if "experimental" in row:
                self.api.download(
                    row["experimental"],
                    directory / "experimental" / (row["experimental"] + ".json"),
                    job,
                    maximum_bytes=8 * 1024**2,
                )
        challenge = Challenge(
            tuple(cases),
            selected["samples"],
            tuple(j["seed"] for j in selected["jobs"]),
            selected["nonce"],
            schema=job["contract"]["specification"].get("output_schema", 1),
        )
        manifest = {
            "challenge": {
                "schema": challenge.schema,
                "nonce": challenge.nonce,
                "samples": challenge.samples,
                "jobs": [
                    {"id": c.id, "seed": seed, "input_digest": digest(c.model_input)}
                    for c, seed in zip(cases, challenge.seeds, strict=True)
                ],
            },
            "case_refs": [
                {
                    "id": j["id"],
                    "artifact": j["artifact"],
                    "definition_digest": j["definition_digest"],
                }
                | ({"experimental": j["experimental"]} if "experimental" in j else {})
                for j in selected["jobs"]
            ],
        }
        self.call(job, "challenge", {"manifest": manifest, "proof": drawn["proof"]}, method="PUT")
        return challenge, selected

    def save_cleanup(self, job, execution, directory, receipt):
        identity = str(uuid.uuid4())
        evidence = directory / "cleanup" / (identity + ".evidence.json")
        atomic_json(evidence, receipt)
        sha = self.api.upload(evidence, "report", job)
        path = directory / "cleanup" / (identity + ".request.json")
        atomic_json(
            path,
            {
                "id": identity,
                "evidence": sha,
                "cleaned": receipt.get("absence_verified") is True,
                "method": receipt.get("method", "sandbox_destroyed"),
                "reason": "coordinator verified resource cleanup",
            },
        )
        return self.api.request(
            "POST",
            f"/v1/executions/{execution}/cleanup",
            {"token": job["token"]} | loads(path.read_bytes()),
        )

    def save_run(self, job, execution, directory, interrupted=False):
        raw = loads((directory / "run.json").read_bytes())
        record = {
            "execution": execution["id"],
            "role": execution["role"],
            "repeat": execution["repeat"],
            "status": "interrupted" if interrupted else raw["status"],
            "reason": raw.get("reason"),
        }
        if "run" in raw:
            run = raw["run"]
            output_path, log_path = directory / "output.json", directory / "stderr.json"
            atomic_json(output_path, run["output"])
            atomic_json(log_path, {"stderr": run["stderr"]})
            record |= {
                "output": self.api.upload(output_path, "prediction", job),
                "log": self.api.upload(log_path, "log", job),
                "setup_seconds": run["setup_seconds"],
                "prediction_seconds": run["prediction_seconds"],
                "provenance": run["provenance"],
            }
        elif "failure" in raw:
            path = directory / "failure.json"
            atomic_json(path, raw["failure"])
            record |= {
                "log": self.api.upload(path, "log", job),
                "provenance": execution.get("provenance", {}),
            }
        return self.call(job, "runs", record) | {"output_sha256": record.get("output")}

    def execute(self, job, role, repeat, artifact_sha, challenge, directory, guard):
        local = directory / f"{repeat}-{role}"
        local.mkdir(mode=0o700, exist_ok=False)
        execution = {
            "id": str(uuid.uuid4()),
            "role": role,
            "repeat": repeat,
            "resource": self.resource,
            "provenance": {
                "executor": self.runner.profile,
                "package": artifact_sha,
                "challenge": challenge.sha256,
                "cases": [case.id for case in challenge.cases],
            },
        }
        atomic_json(local / "execution.json", execution)
        if prepare := getattr(self.runner, "prepare_execution", None):
            prepare(execution["id"])
        self.call(job, "executions", execution)
        failure = None
        self.runner.last_cleanup = None
        raw = {"status": "failed"}
        try:
            guard.require()
            with tempfile.TemporaryDirectory(
                dir=self.spool, prefix="execution-stage-"
            ) as temporary:
                artifact = self.artifacts.materialize(artifact_sha, Path(temporary) / "source")
                run = self.runner.run(
                    artifact, challenge.payload(), execution_id=execution["id"], cancelled=guard
                )
            raw["run"] = asdict(run)
            atomic_json(local / "run.json", raw)
            validate_output(run.output, challenge)
            raw["status"] = "succeeded"
            atomic_json(local / "run.json", raw)
        except Exception as error:
            failure = error
            raw["reason"] = f"{type(error).__name__}: {error}"[:1024]
            raw["failure"] = {
                "error_type": type(error).__name__,
                "message": str(error)[:4096],
                "stderr": getattr(error, "stderr", "")[: 2 * 1024**2],
            }
            atomic_json(local / "run.json", raw)
        finally:
            cleanup = self.runner.last_cleanup or {
                "absence_verified": False,
                "method": "sandbox_destroyed",
            }
            self.save_cleanup(job, execution["id"], local, cleanup)
        saved = self.save_run(
            job,
            execution,
            local,
            interrupted=guard.is_set() or isinstance(failure, InfrastructureUnavailable),
        )
        if not cleanup.get("absence_verified"):
            raise Quarantined("Execution cleanup remains unconfirmed")
        if failure:
            raise failure
        path = local / "output.json"
        retained = SavedRun(
            path,
            saved["output_sha256"],
            run.prediction_seconds,
            run.setup_seconds,
        )
        return retained, saved["id"], local

    def evaluate(self, job, directory):
        specification = job["contract"]["specification"]
        if digest(specification) != job["contract"]["digest"]:
            raise ValueError("Competition contract checksum mismatch")
        if specification.get("executor_profile") != self.runner.profile:
            raise ValueError("Worker runtime differs from the frozen competition contract")
        scoring = specification.get("evaluator", {})
        statistical = scoring.get("name") == "ensemble-equivalence-v1"
        single = scoring.get("name") in {
            "single-structure-v1",
            "single-structure-v2",
            "single-structure-v3",
            "single-structure-v4",
        }
        if scoring.get("name") not in {
            "fixed-thresholds-v1",
            "ensemble-equivalence-v1",
            "single-structure-v1",
            "single-structure-v2",
            "single-structure-v3",
            "single-structure-v4",
        }:
            raise ValueError("Unsupported evaluator contract")
        thresholds = Thresholds(**scoring["thresholds"]) if not single else None
        equivalence = EquivalencePolicy(**scoring["policy"]) if statistical else None
        timing = specification["timing"]
        policy = (
            None
            if single
            else Policy(
                timing["repeats"],
                timing["relative_margin"],
                timing["absolute_margin"],
                timing["maximum_cv"],
            )
        )
        roles = {
            "reference": job["contract"]["reference"],
            "incumbent": job["incumbent"],
            "challenger": job["artifact"],
        }
        with LeaseGuard(self.api, job, self.stopping) as guard:
            for sha in set(roles.values()):
                packed = directory / (sha + ".tar.gz")
                self.api.download(sha, packed, job)
                try:
                    self.artifacts.ingest(packed, sha)
                except ValueError:
                    return self.finish(
                        job,
                        directory,
                        {
                            "outcome": "package_preparation_failed",
                            "promoted": False,
                            "competitive": False,
                            "package": sha,
                        },
                    )
            challenge, selected = self.draw(job, directory, guard)
            if single:
                from .single_worker import evaluate

                result = evaluate(self, job, directory, challenge, selected, roles, guard)
                guard.require()
                return self.finish(job, directory, result)
            runs = {role: [] for role in roles}
            order = []
            role = "reference"
            result = {"competitive": job["contract"]["approved"], "promoted": False, "order": order}
            try:
                schedule = execution_order(
                    policy.repeats,
                    equivalence.calibration_calls if statistical else 0,
                    selected["initial_timing_reverse"],
                )
                for role, repeat in schedule:
                    guard.require()
                    order.append({"role": role, "repeat": repeat})
                    runs[role].append(
                        self.execute(
                            job,
                            role,
                            repeat,
                            roles[role],
                            self.replicate(challenge, role, repeat, policy.repeats, equivalence)
                            if statistical
                            else challenge,
                            directory,
                            guard,
                        )
                    )
                if statistical:
                    assessments = self.assess_ensembles(
                        job, runs, challenge, equivalence, thresholds, guard
                    )
                    passes = {
                        role: value["status"] == "pass" for role, value in assessments.items()
                    }
                    result["ensemble_assessments"] = {
                        role: value["status"] for role, value in assessments.items()
                    }
                else:
                    reference = runs["reference"][0][0].output
                    passes = {}
                    for role, values in runs.items():
                        passes[role] = True
                        for run, run_id, local in values:
                            guard.require()
                            check = compare(run.output, reference, challenge, thresholds)
                            atomic_json(local / "assessment.json", check)
                            report = self.api.upload(local / "assessment.json", "report", job)
                            self.api.request(
                                "POST",
                                f"/v1/runs/{run_id}/assessment",
                                {
                                    "token": job["token"],
                                    "report": report,
                                    "measurements": measurements(check, thresholds),
                                },
                            )
                            passes[role] &= check["passed"]
                speed = speed_decision(
                    [r[0] for r in runs["challenger"]], [r[0] for r in runs["incumbent"]], policy
                )
                result |= {"fidelity_passed": passes, "speed": speed}
                if not passes["reference"]:
                    outcome = "reference_unstable_or_invalid"
                elif not passes["incumbent"]:
                    outcome = (
                        "incumbent_fidelity_inconclusive"
                        if statistical and assessments["incumbent"]["status"] == "inconclusive"
                        else "incumbent_ineligible"
                    )
                elif not passes["challenger"]:
                    outcome = (
                        "challenger_fidelity_inconclusive"
                        if statistical and assessments["challenger"]["status"] == "inconclusive"
                        else "challenger_fidelity_failed"
                    )
                elif not speed["stable"]:
                    outcome = "timing_inconclusive"
                elif not speed["faster"]:
                    outcome = "not_faster"
                elif not result["competitive"]:
                    outcome = "provisional_win"
                else:
                    outcome = "promoted"
                result.update(outcome=outcome, promoted=outcome == "promoted")
            except (ApiError, ApiUnavailable, InfrastructureUnavailable, httpx.TransportError):
                raise
            except Exception as error:
                result.update(
                    outcome="worker_quarantined"
                    if isinstance(error, Quarantined)
                    else f"{role}_failed",
                    error_type=type(error).__name__,
                )
            guard.require()
            return self.finish(job, directory, result)

    @staticmethod
    def replicate(challenge, role, repeat, repeats, policy):
        if role == "reference" and repeat < policy.calibration_calls:
            phase, index = "calibration", repeat
        elif role == "reference" and repeat >= policy.calibration_calls + repeats:
            phase, index = "diagnostic", 0
        else:
            phase, index = (
                "evaluation",
                repeat - policy.calibration_calls if role == "reference" else repeat,
            )
        seeds = tuple(
            int.from_bytes(
                hashlib.sha256(
                    f"opendde-repeat-v1:{challenge.nonce}:{seed}:{phase}:{index}".encode()
                ).digest()[:4],
                "big",
            )
            % 2**31
            for seed in challenge.seeds
        )
        return replace(challenge, seeds=seeds)

    def assess_ensembles(self, job, runs, challenge, policy, alignment, guard):
        n = policy.calibration_calls
        diagnostic = compare(
            runs["reference"][-1][0].output,
            runs["reference"][-2][0].output,
            challenge,
            alignment,
        )
        for details in diagnostic["cases"].values():
            details.pop("passed")
            for match in details["matches"]:
                match.pop("normalized_error")
        results = {
            "reference": {
                "status": "pass",
                "cases": {},
                "scope": "reference source; not an independent fidelity test",
                "same_seed_diagnostic": diagnostic["cases"],
                "diagnostic_scope": "Descriptive only; no fixed-coordinate gate is applied",
            }
        }
        results |= {role: {"cases": {}} for role in ("incumbent", "challenger")}
        for case in challenge.cases:
            stock = [run.samples(case, challenge) for run, _, _ in runs["reference"][:-2]]
            for role in ("incumbent", "challenger"):
                guard.require()
                seed = int.from_bytes(
                    hashlib.sha256(f"{challenge.nonce}:{case.id}".encode()).digest()[:8], "big"
                )
                candidate = [run.samples(case, challenge) for run, _, _ in runs[role]]
                results[role]["cases"][case.id] = compare_calls(
                    stock[:n],
                    stock[n:],
                    candidate,
                    case,
                    policy,
                    alignment,
                    seed,
                )
                del candidate
            del stock
        for role in ("incumbent", "challenger"):
            cases = results[role]["cases"]
            statuses = [value["status"] for value in cases.values()]
            results[role] = {
                "status": "fail"
                if "fail" in statuses
                else "inconclusive"
                if "inconclusive" in statuses
                else "pass",
                "cases": cases,
            }
        results["reference"]["cases"] = {
            case_id: {
                "endpoints": {
                    endpoint: {
                        "reference_scale": measured["reference_scale"],
                        "status": "pass" if measured["reference_supported"] else "inconclusive",
                    }
                    for endpoint, measured in report["endpoints"].items()
                }
            }
            for case_id, report in results["incumbent"]["cases"].items()
        }
        if not all(r["reference_supported"] for r in results["incumbent"]["cases"].values()):
            results["reference"]["status"] = "inconclusive"
            results["reference"]["reason"] = (
                "Reference variability exceeds the validated bandwidth range"
            )
        for role, values in runs.items():
            check = results[role]
            rows = []
            for case in challenge.cases:
                for endpoint in policy.margins:
                    measured = check["cases"][case.id]["endpoints"][endpoint]
                    reference_only = role == "reference"
                    rows.append(
                        {
                            "case_id": case.id,
                            "endpoint": "equivalence:" + endpoint,
                            "value": measured["reference_scale"]
                            if reference_only
                            else measured["upper"],
                            "limit": policy.scale_bounds[endpoint][1]
                            if reference_only
                            else policy.margins[endpoint],
                            "passed": measured["status"] == "pass",
                            "unit": "native_rms" if reference_only else "kernel_distance",
                        }
                    )
            for _, run_id, local in values:
                guard.require()
                atomic_json(local / "assessment.json", check)
                report = self.api.upload(local / "assessment.json", "report", job)
                self.api.request(
                    "POST",
                    f"/v1/runs/{run_id}/assessment",
                    {
                        "token": job["token"],
                        "report": report,
                        "measurements": rows,
                    },
                )
        return results

    def finish(self, job, directory, result):
        decision = {
            "outcome": result["outcome"],
            "promote": result["promoted"],
            "result": result,
            "speedup": result.get("speed", {}).get("speedup"),
        }
        atomic_json(directory / "decision.json", decision)
        receipt = self.call(job, "decision", decision)
        return self.acknowledge(job, directory, receipt)
