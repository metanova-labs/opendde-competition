"""Authenticated GPU evaluation worker for opendde-eval-v1 (1-stage or 2-stage)."""

import contextlib
import fcntl
import hashlib
import os
import re
import secrets
import shutil
import tempfile
import threading
import time
import uuid
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

import httpx

from .api import ApiError, ApiUnavailable
from .challenge import Case, Challenge
from .codec import atomic_json, digest, loads
from .evaluator import (
    CORE_METRICS,
    EvalPolicy,
    assess,
    assess_batch,
    calibrate,
    round_decision,
    speed_decision,
    validate_output,
)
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


def _subset(challenge: Challenge, ids: list[str], repeat: int | None = None) -> Challenge:
    cases, seeds = [], []
    for case, seed in zip(challenge.cases, challenge.seeds, strict=True):
        if case.id in ids:
            cases.append(case)
            seeds.append(
                seed
                if repeat is None
                else int.from_bytes(
                    hashlib.sha256(
                        f"opendde-single-default-v1:{challenge.nonce}:{seed}:{repeat}".encode()
                    ).digest()[:4],
                    "big",
                )
                % 2**31
            )
    return replace(challenge, cases=tuple(cases), seeds=tuple(seeds))


class LeaseGuard:
    def __init__(self, api, job, stopping=None):
        self.api, self.job = api, job
        self.stopping = threading.Event()
        self.lost = threading.Event()
        self.deadline = 0.0
        self.interval = 5.0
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


def _safe_label(value: str, fallback: str = "unknown") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._@-]+", "_", (value or "").strip()).strip("_")
    return cleaned[:96] if cleaned else fallback


class ApiEvaluator:
    def __init__(
        self,
        api,
        runner,
        artifacts,
        spool,
        resource,
        *,
        development=False,
        featurizer=None,
        msa_fetcher=None,
        msa_cache=None,
        log_dir=None,
    ):
        if not development and runner.profile.get("isolation") != "local-container":
            raise ValueError("Production evaluations require an isolated Docker container runner")
        self.api, self.runner, self.artifacts = api, runner, artifacts
        self.spool, self.resource = Path(spool), resource
        self.spool.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.current = self.spool / "current.private.json"
        self.stopping = threading.Event()
        self.featurizer = featurizer
        self.msa_fetcher = msa_fetcher
        self.msa_cache = Path(msa_cache) if msa_cache else (self.spool / "msa-cache")
        env_log = os.environ.get("OPENDDE_LOG_DIR", "").strip()
        self.log_dir = Path(log_dir) if log_dir else (Path(env_log) if env_log else None)
        if self.log_dir is not None:
            (self.log_dir / "miners").mkdir(parents=True, exist_ok=True)

    def _log_validator(self, message: str) -> None:
        line = f"{datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')} [validator] {message}\n"
        if self.log_dir is not None:
            with (self.log_dir / "validator.log").open("a", encoding="utf-8") as stream:
                stream.write(line)

    def _miner_log_path(self, job: dict) -> Path:
        name = _safe_label(job.get("submission_name") or str(job.get("submission", "")), "unnamed")
        entry = _safe_label(job.get("entry_id") or str(job.get("submission", "")), "unknown")
        stage = job.get("stage", 1)
        return self.log_dir / "miners" / f"{name}__{entry}__stage{stage}.log"

    def _log_miner(self, job: dict, stderr: str) -> None:
        if self.log_dir is None or not stderr:
            return
        ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._miner_log_path(job).open("a", encoding="utf-8") as stream:
            for raw_line in stderr.splitlines():
                stream.write(f"{ts} {raw_line}\n")

    @contextlib.contextmanager
    def _stream_miner_log(self, job: dict):
        if self.log_dir is None:
            yield None
            return
        buf = bytearray()
        with self._miner_log_path(job).open("a", encoding="utf-8") as stream:
            def write_chunk(chunk: bytes) -> None:
                buf.extend(chunk)
                while (nl := buf.find(b"\n")) != -1:
                    line = bytes(buf[:nl]).decode("utf-8", errors="replace").rstrip("\r")
                    del buf[: nl + 1]
                    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
                    stream.write(f"{ts} {line}\n")
                stream.flush()

            try:
                yield write_chunk
            finally:
                if buf:
                    line = bytes(buf).decode("utf-8", errors="replace").rstrip("\r")
                    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
                    stream.write(f"{ts} {line}\n")
                    stream.flush()

    def call(self, job, suffix, value=None, method="POST"):
        return self.api.request(
            method,
            f"/v1/attempts/{job['attempt']}/{suffix}",
            {"token": job["token"]} | (value or {}),
        )

    def run_batch(self):
        """Open a daily batch of all ready submissions and run Round 1 + Round 2 confirmation to completion."""
        if self.current.exists():
            self.recover()
        opened = self.api.request("POST", "/v1/batches/open")["batch"]
        if opened is None:
            self._log_validator("No ready submissions queued for daily batch")
            return None
        batch_id = opened["id"]
        round_num = opened.get("round_number")
        round_tag = f"round={round_num} " if round_num is not None else ""
        active_subs = len(
            {
                e["submission"]
                for e in opened.get("evaluations", [])
                if e.get("state") != "interrupted"
            }
        )
        self._log_validator(f"Opened daily batch {round_tag}batch={batch_id} submissions={active_subs}")
        receipts = []
        while not self.stopping.is_set():
            receipt = self.serve_once()
            if receipt is None:
                break
            receipts.append(receipt)
            state = self.api.request("GET", f"/v1/batches/{batch_id}")["state"]
            if state != "open":
                break
        summary = self.api.request("GET", f"/v1/batches/{batch_id}")
        self._log_validator(f"Finished daily batch {round_tag}batch={batch_id} state={summary['state']} decisions={len(receipts)}")
        return {"batch": summary, "decisions": receipts}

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
        challenge, manifest = self._load_challenge(job, directory, selected)
        self.call(job, "challenge", {"manifest": manifest, "proof": drawn["proof"]}, method="PUT")
        return challenge, selected

    def _load_challenge(self, job, directory, selected):
        schema = job["contract"]["specification"].get("output_schema", 2)
        if selected.get("schema") == 4:
            from .hf_pool import (
                featurize_with_docker,
                fetch_openproteinset_msa,
                prepare_hf_challenge,
            )

            featurizer = self.featurizer or (
                lambda jobs, workdir: featurize_with_docker(self.runner.config, jobs, workdir)
            )
            msa_fetcher = self.msa_fetcher or fetch_openproteinset_msa
            return prepare_hf_challenge(
                selected,
                schema=schema,
                msa_cache=self.msa_cache,
                workdir=directory,
                featurizer=featurizer,
                msa_fetcher=msa_fetcher,
            )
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
        challenge = Challenge(
            tuple(cases),
            selected["samples"],
            tuple(j["seed"] for j in selected["jobs"]),
            selected["nonce"],
            schema=schema,
        )
        manifest = {
            "challenge": {
                "schema": challenge.schema,
                "nonce": challenge.nonce,
                "samples": challenge.samples,
                "jobs": [
                    {"id": c.id, "seed": seed, "input_digest": digest(c.model_input)}
                    for c, seed in zip(challenge.cases, challenge.seeds, strict=True)
                ],
            },
            "case_refs": [
                {
                    "id": j["id"],
                    "artifact": j["artifact"],
                    "definition_digest": j["definition_digest"],
                }
                for j in selected["jobs"]
            ],
        }
        return challenge, manifest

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
        sub_tag = f" submission={job.get('submission_name') or job.get('submission')}" if role == "challenger" else ""
        self._log_validator(f"Starting role={role} repeat={repeat} stage={job.get('stage', 1)}{sub_tag}")
        failure = None
        self.runner.last_cleanup = None
        raw = {"status": "failed"}
        streamed = False
        try:
            guard.require()
            with tempfile.TemporaryDirectory(
                dir=self.spool, prefix="execution-stage-"
            ) as temporary:
                artifact = self.artifacts.materialize(artifact_sha, Path(temporary) / "source")
                if role == "challenger" and self.log_dir is not None:
                    with self._stream_miner_log(job) as on_stderr:
                        streamed = on_stderr is not None
                        run = self.runner.run(
                            artifact,
                            challenge.payload(),
                            execution_id=execution["id"],
                            cancelled=guard,
                            on_stderr=on_stderr,
                        )
                else:
                    run = self.runner.run(
                        artifact, challenge.payload(), execution_id=execution["id"], cancelled=guard
                    )
            raw["run"] = asdict(run)
            atomic_json(local / "run.json", raw)
            if role == "challenger" and not streamed:
                self._log_miner(job, run.stderr)
            validate_output(run.output, challenge)
            raw["status"] = "succeeded"
            atomic_json(local / "run.json", raw)
            self._log_validator(
                f"Finished role={role} repeat={repeat}{sub_tag} status=succeeded "
                f"setup_s={run.setup_seconds:.1f} pred_s={run.prediction_seconds:.1f}"
            )
        except Exception as error:
            failure = error
            err_stderr = getattr(error, "stderr", "")[: 2 * 1024**2]
            if role == "challenger":
                self._log_miner(
                    job,
                    f"{type(error).__name__}: {error}"
                    if streamed
                    else f"{type(error).__name__}: {error}\n{err_stderr}",
                )
            self._log_validator(
                f"Finished role={role} repeat={repeat}{sub_tag} status=failed error={type(error).__name__}"
            )
            raw["reason"] = f"{type(error).__name__}: {error}"[:1024]
            raw["failure"] = {
                "error_type": type(error).__name__,
                "message": str(error)[:4096],
                "stderr": err_stderr,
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
        retained = SavedRun(
            local / "output.json",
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
        if specification.get("evaluator", {}).get("name") != "opendde-eval-v1":
            raise ValueError("Unsupported evaluator contract")
        policy = EvalPolicy(**specification["evaluator"].get("policy", {}))
        roles = {
            "reference": job["contract"]["reference"],
            "incumbent": job["incumbent"],
            "challenger": job["artifact"],
        }
        stage = job.get("stage", 1)
        batched = job.get("batch") is not None and stage == 1
        shared = job.get("shared_from") is not None
        result = {"competitive": job["contract"]["approved"], "promoted": False, "stage": stage, "order": []}

        with LeaseGuard(self.api, job, self.stopping) as guard:
            download_shas = {roles["challenger"]} if shared else set(roles.values())
            for sha in download_shas:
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

            if shared:
                context = self.api.request(
                    "GET",
                    f"/v1/attempts/{job['attempt']}",
                    headers={"X-Lease-Token": job["token"]},
                )
                selected = context["draw"]["selection"]
                challenge, _ = self._load_challenge(job, directory, selected)
            else:
                challenge, selected = self.draw(job, directory, guard)

            runs = {role: [] for role in roles}
            references = {case.id: [] for case in challenge.cases}
            calibration = {}
            role = "challenger" if shared else "reference"

            def run_batch(role_name, repeat, batch):
                guard.require()
                result["order"].append(
                    {"role": role_name, "repeat": repeat, "cases": [c.id for c in batch.cases]}
                )
                value = self.execute(job, role_name, repeat, roles[role_name], batch, directory, guard)
                runs[role_name].append(value)
                return value[0]

            def persist_assessment(run_id, report_sha, rows):
                guard.require()
                self.api.request(
                    "POST",
                    f"/v1/runs/{run_id}/assessment",
                    {"token": job["token"], "report": report_sha, "measurements": rows},
                )

            try:
                all_ids = [c.id for c in challenge.cases]
                if shared:
                    shared_refs = job["shared_reference_runs"]
                    for ref_row in shared_refs:
                        repeat = ref_row["repeat"]
                        batch = _subset(challenge, all_ids, repeat)
                        ref_path = directory / f"shared-ref-{repeat}.json"
                        self.api.download(ref_row["output"], ref_path, job)
                        samples = validate_output(loads(ref_path.read_bytes()), batch)
                        for case in batch.cases:
                            references[case.id].append(samples[case.id][0])
                    ref_seconds = [r["prediction_seconds"] for r in shared_refs]
                else:
                    for repeat in range(3):
                        batch = _subset(challenge, all_ids, repeat)
                        run = run_batch("reference", repeat, batch)
                        samples = validate_output(run.output, batch)
                        for case in batch.cases:
                            references[case.id].append(samples[case.id][0])
                    ref_seconds = [r[0].prediction_seconds for r in runs["reference"]]

                for case in challenge.cases:
                    calibration[case.id] = calibrate(references[case.id], case, policy)

                chosen = [c.id for c in challenge.cases if calibration[c.id]["status"] == "eligible"]
                if not shared:
                    ref_report = {
                        "evaluator": "opendde-eval-v1",
                        "policy": specification["evaluator"].get("policy", {}),
                        "cases": calibration,
                        "selected": chosen,
                        "drawn": len(challenge.cases),
                        "eligible": len(chosen),
                        "unimodal_prot": sum(1 for v in calibration.values() if v["unimodal_prot"]),
                        "unimodal_lig": sum(1 for v in calibration.values() if v["unimodal_lig"]),
                    }
                    atomic_json(directory / "reference-eligibility.json", ref_report)
                    ref_sha = self.api.upload(directory / "reference-eligibility.json", "report", job)
                    eligibility = [
                        {
                            "case_id": key,
                            "endpoint": "reference_eligible",
                            "value": int(value["status"] == "eligible"),
                            "passed": value["status"] == "eligible",
                        }
                        for key, value in calibration.items()
                    ]
                    for _, run_id, _ in runs["reference"]:
                        persist_assessment(run_id, ref_sha, eligibility)
                    result["reference_qualification"] = {
                        "report": ref_sha,
                        "selected": chosen,
                        "drawn": ref_report["drawn"],
                        "eligible": ref_report["eligible"],
                        "unimodal_prot": ref_report["unimodal_prot"],
                        "unimodal_lig": ref_report["unimodal_lig"],
                    }
                if not chosen:
                    return self.finish(job, directory, result | {"outcome": "reference_coverage_insufficient"})

                batch = _subset(challenge, chosen)
                if shared:
                    order = ["challenger"]
                elif job.get("batch_leader"):
                    # Run incumbent before challenger so leader's incumbent is always reusable by the batch
                    order = ["incumbent", "challenger"]
                else:
                    order = ["incumbent", "challenger"]
                    if selected["initial_timing_reverse"]:
                        order.reverse()
                batch_reports = {}
                for role in order:
                    run = run_batch(role, 0, batch)
                    samples = validate_output(run.output, batch)
                    checks, rows = {}, []
                    for case in batch.cases:
                        check = assess(
                            samples[case.id][0], references[case.id], calibration[case.id], case, policy
                        )
                        checks[case.id] = check
                        dist = check["match"]["distances"]
                        ref_idx = check["match"]["reference"]
                        rows.extend(
                            [
                                {
                                    "case_id": case.id,
                                    "endpoint": "chemical_errors",
                                    "sample": 0,
                                    "value": len(check["geometry_errors"]),
                                    "limit": 0,
                                    "passed": check["chem_valid"],
                                },
                                {
                                    "case_id": case.id,
                                    "endpoint": "protein_core_rmsd",
                                    "sample": 0,
                                    "reference_sample": ref_idx,
                                    "value": dist["protein_core_rmsd"],
                                    "limit": policy.per_complex_caps["protein_core_rmsd"],
                                    "passed": (not check["unimodal_prot"])
                                    or dist["protein_core_rmsd"] <= policy.per_complex_caps["protein_core_rmsd"],
                                    "unit": "angstrom",
                                },
                                {
                                    "case_id": case.id,
                                    "endpoint": "ligand_pocket_rmsd",
                                    "sample": 0,
                                    "reference_sample": ref_idx,
                                    "value": dist["ligand_pocket_rmsd"],
                                    "limit": policy.per_complex_caps["ligand_pocket_rmsd"],
                                    "passed": (not check["unimodal_lig"])
                                    or dist["ligand_pocket_rmsd"] <= policy.per_complex_caps["ligand_pocket_rmsd"],
                                    "unit": "angstrom",
                                },
                            ]
                        )
                        for key in CORE_METRICS:
                            rows.append(
                                {
                                    "case_id": case.id,
                                    "endpoint": "model:" + key,
                                    "sample": 0,
                                    "reference_sample": ref_idx,
                                    "value": dist[key],
                                    "limit": policy.per_complex_caps[key],
                                    "passed": dist[key] <= policy.per_complex_caps[key],
                                    "unit": "angstrom" if key in ("token_pair_pae", "token_pair_pde") else "",
                                }
                            )

                    batch_eval = assess_batch(checks, policy)
                    batch_reports[role] = batch_eval
                    rows.extend(
                        [
                            {
                                "case_id": "__batch__",
                                "endpoint": "batch_chem_valid_rate",
                                "sample": -1,
                                "reference_sample": -1,
                                "value": batch_eval["chem_valid_frac"],
                                "limit": policy.min_chem_valid_frac,
                                "passed": batch_eval["chem_floor_passed"],
                            },
                            {
                                "case_id": "__batch__",
                                "endpoint": "batch_pass_rate",
                                "sample": -1,
                                "reference_sample": -1,
                                "value": batch_eval["per_complex_pass_frac"],
                                "limit": policy.min_pass_frac,
                                "passed": batch_eval["per_complex_bar_passed"],
                            },
                        ]
                    )
                    for key, mcheck in batch_eval["median_checks"].items():
                        rows.append(
                            {
                                "case_id": "__batch__",
                                "endpoint": "batch_median:" + key,
                                "sample": -1,
                                "reference_sample": -1,
                                "value": mcheck["median"],
                                "limit": mcheck["limit"],
                                "passed": mcheck["passed"],
                            }
                        )
                    path = runs[role][0][2] / "assessment.json"
                    atomic_json(path, {"cases": checks, "batch": batch_eval})
                    persist_assessment(runs[role][0][1], self.api.upload(path, "report", job), rows)

                incumbent_seconds = (
                    job["shared_incumbent_run"]["prediction_seconds"]
                    if shared
                    else runs["incumbent"][0][0].prediction_seconds
                )
                speed = speed_decision(
                    runs["challenger"][0][0].prediction_seconds,
                    incumbent_seconds,
                    ref_seconds,
                    specification["timing"],
                )
                inc_passed = True if shared else batch_reports["incumbent"]["passed"]
                passes = {"incumbent": inc_passed, "challenger": batch_reports["challenger"]["passed"]}
                result |= {
                    "fidelity_passed": passes,
                    "batch_summary": batch_reports,
                    "speed": speed,
                    "incumbent_fidelity_warning": not inc_passed,
                }
                if not policy.decoupled_incumbent and not inc_passed:
                    result |= {"outcome": "incumbent_ineligible", "promoted": False}
                else:
                    result |= round_decision(
                        passes["challenger"],
                        speed["faster"],
                        speed["stable"],
                        stage=stage,
                        confirmation_stages=policy.confirmation_stages,
                        competitive=result["competitive"],
                        batched=batched,
                    )
            except (ApiError, ApiUnavailable, InfrastructureUnavailable, httpx.TransportError):
                raise
            except Exception as error:
                result |= {
                    "outcome": "worker_quarantined" if isinstance(error, Quarantined) else f"{role}_failed",
                    "error_type": type(error).__name__,
                }
            guard.require()
            return self.finish(job, directory, result)

    def finish(self, job, directory, result):
        decision = {
            "outcome": result["outcome"],
            "promote": result["promoted"],
            "result": result,
            "speedup": result.get("speed", {}).get("speedup"),
        }
        atomic_json(directory / "decision.json", decision)
        receipt = self.call(job, "decision", decision)
        self._log_validator(
            f"Decision submission={job.get('submission_name') or job['submission']} "
            f"entry_id={job.get('entry_id') or job['submission']} stage={job.get('stage', 1)} "
            f"outcome={result['outcome']} promoted={result['promoted']} speedup={decision['speedup']}"
        )
        return self.acknowledge(job, directory, receipt)
