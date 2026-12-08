"""Collect a frozen holdout through the competition's actual stock package and runner."""

import gzip
import hashlib
import json
import math
import subprocess
import tempfile
import threading
import time
from dataclasses import asdict
from datetime import datetime
from itertools import islice
from pathlib import Path

from analyze_study import read_json

from opendde_competition.artifacts import ArtifactStore
from opendde_competition.challenge import Case, Challenge
from opendde_competition.codec import atomic_json, digest, dumps
from opendde_competition.engine import Policy, speed_decision
from opendde_competition.fidelity import validate_output
from opendde_competition.runner import DockerConfig, DockerRunner, Limits, Run

LIMITS = Limits(
    cpus=6, memory_bytes=32 * 1024**3, tmp_bytes=8 * 1024**3, stdout_bytes=192 * 1024**2
)


def jobs(plan, cases):
    groups = {}
    for case in sorted(cases, key=lambda c: digest([plan["gate_sha256"], c.id])):
        groups.setdefault(case.stratum, []).append(case)
    sizes = plan.get("batch_sizes")
    if sizes is not None and (
        not sizes
        or any(type(size) is not int or size < len(groups) for size in sizes)
        or sum(sizes) != len(cases)
    ):
        raise ValueError("Frozen batch sizes must cover every case and workload stratum")
    count = len(sizes) if sizes else math.ceil(len(cases) / plan["batch_size"])
    if (not sizes and len(groups) > plan["batch_size"]) or any(
        len(group) < count for group in groups.values()
    ):
        raise ValueError("Validation batches must cover every workload stratum")
    batches = [[group[i] for group in groups.values()] for i in range(count)]
    remaining = [case for group in groups.values() for case in group[count:]]
    if sizes:
        extra = iter(remaining)
        for batch, size in zip(batches, sizes, strict=True):
            batch.extend(islice(extra, size - len(batch)))
    else:
        for i, case in enumerate(remaining):
            batches[i % count].append(case)

    def assignments():
        schedule = plan.get("schedule", "interleaved-v1")
        if schedule == "interleaved-v1":
            groups = [(range(count), plan["sessions"])]
        elif schedule == "calibration-then-paired-v1":
            sessions = {s["id"]: s for s in plan["sessions"]}
            phases = (
                ("stock-calibration",),
                ("stock-reference", "stock-candidate"),
                ("stock-diagnostic",),
            )
            if set(sessions) != {name for phase in phases for name in phase}:
                raise ValueError("Phased validation requires every stock session")
            groups = [
                ([i], [sessions[name] for name in phase]) for i in range(count) for phase in phases
            ]
        else:
            raise ValueError("Unknown frozen execution schedule")
        for indices, sessions in groups:
            for repeat in range(max(len(s["seeds"]) for s in sessions)):
                for batch_index in indices:
                    current = [s for s in sessions if repeat < len(s["seeds"])]
                    if (repeat + batch_index) % 2:
                        current.reverse()
                    for session in current:
                        yield batch_index, repeat, session

    for batch_index, repeat, session in assignments():
        offset = sum(sizes[:batch_index]) if sizes else batch_index * plan["batch_size"]
        batch = tuple(batches[batch_index])
        identity = f"{session['id']}-{repeat:02d}-{offset:03d}"
        seeds = tuple(session["case_seeds"][c.id][repeat] for c in batch)
        yield (
            identity,
            session["id"],
            repeat,
            Challenge(
                batch, plan["samples_per_job"], seeds, digest([digest(plan), identity]), schema=2
            ),
        )


def read_plan(root):
    plan = read_json(root / "prepared/protocol.json")
    raw = (root / "prepared/cases.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != plan["cases_sha256"]:
        raise ValueError("Validation cases changed")
    return plan, [Case.from_dict(r) for r in json.loads(raw)]


def collect(args):
    root = args.root.resolve()
    plan, cases = read_plan(root)
    from validate_equivalence import numerical_environment, sources

    if sources() != plan["analysis_sources"] or numerical_environment() != plan.get(
        "numerical_environment"
    ):
        raise ValueError("Validation code or numerical environment changed after preparation")
    if plan["collection"] != "fresh-stock-containers-v1" or plan["limits"] != asdict(LIMITS):
        raise ValueError("Validation execution contract changed")
    deadline = datetime.fromisoformat(args.deadline)
    if deadline.tzinfo is None or deadline.timestamp() <= time.time():
        raise ValueError("Use a future collection deadline with a timezone")
    image = subprocess.check_output(
        ["docker", "image", "inspect", plan["image"], "--format", "{{.Id}}"], text=True
    ).strip()
    gpu = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True
    ).strip()
    if not gpu or "\n" in gpu:
        raise ValueError("Validation requires one exclusively assigned GPU")
    runner = DockerRunner(
        DockerConfig(image, LIMITS, gpu_uuid=gpu, assets=((args.assets, "/assets/opendde"),)),
        root / "runtime",
    )
    runner.recover()
    store = ArtifactStore(root / "packages")
    store.ingest(root / "reference.tar.gz", plan["reference_archive_sha256"])
    environment = {"protocol_sha256": digest(plan), "runtime": runner.profile}
    path = root / "environment.json"
    if path.exists() and read_json(path) != environment:
        raise ValueError("Validation environment changed during recovery")
    atomic_json(path, environment)
    outputs = root / "calls"
    outputs.mkdir(exist_ok=True)
    cancelled = threading.Event()
    timer = threading.Timer(deadline.timestamp() - time.time(), cancelled.set)
    timer.daemon = True
    timer.start()
    completed = 0
    try:
        for identity, session, repeat, challenge in jobs(plan, cases):
            receipt = outputs / (identity + ".json")
            started = outputs / (identity + ".started.json")
            if receipt.exists():
                row = read_json(receipt)
                if (
                    row["challenge_sha256"] != challenge.sha256
                    or hashlib.sha256(receipt.with_suffix(".json.gz").read_bytes()).hexdigest()
                    != row["output_sha256"]
                ):
                    raise ValueError("Completed validation job differs from its frozen plan")
                completed += 1
                continue
            if started.exists():
                raise ValueError(
                    "Interrupted validation job needs explicit adjudication; do not rerun selectively"
                )
            atomic_json(started, {"challenge": challenge.evidence(), "started_at": time.time()})
            try:
                with tempfile.TemporaryDirectory(dir=root, prefix="materialized-") as temporary:
                    artifact = store.materialize(
                        plan["reference_archive_sha256"], Path(temporary) / "source"
                    )
                    run = runner.run(artifact, challenge.payload(), cancelled=cancelled)
                validate_output(run.output, challenge)
                raw = gzip.compress(dumps(run.output), mtime=0)
                path = outputs / (identity + ".json.gz")
                temporary = path.with_suffix(".partial")
                temporary.write_bytes(raw)
                temporary.replace(path)
                atomic_json(
                    receipt,
                    {
                        "session": session,
                        "round": repeat,
                        "cases": [c.id for c in challenge.cases],
                        "challenge_sha256": challenge.sha256,
                        "output_sha256": hashlib.sha256(raw).hexdigest(),
                        "setup_seconds": run.setup_seconds,
                        "prediction_seconds": run.prediction_seconds,
                        "provenance": run.provenance,
                        "cleanup": runner.last_cleanup,
                        "stderr": run.stderr,
                    },
                )
            except BaseException as error:
                atomic_json(
                    outputs / (identity + ".failure.json"),
                    {
                        "error_type": type(error).__name__,
                        "reason": str(error),
                        "cleanup": runner.last_cleanup,
                    },
                )
                raise
            completed += 1
            atomic_json(root / "progress.json", {"executions": completed, "last": identity})
            print(json.dumps({"executions": completed, "last": identity}), flush=True)
        atomic_json(root / "complete.json", environment | {"executions": completed})
    finally:
        timer.cancel()


def inventory(root, plan, cases):
    if not (root / "complete.json").exists():
        raise ValueError("Validation is incomplete")
    complete = read_json(root / "complete.json")
    expected = list(jobs(plan, cases))
    if complete["protocol_sha256"] != digest(plan) or complete["executions"] != len(expected):
        raise ValueError("Validation completion differs from the frozen plan")
    observed = {
        p.name for p in (root / "calls").glob("*.json") if not p.name.endswith(".started.json")
    }
    if observed != {identity + ".json" for identity, *_ in expected}:
        raise ValueError("Unexpected or interrupted validation executions require adjudication")
    indexed = {}
    for identity, session, repeat, challenge in expected:
        path = root / "calls" / (identity + ".json")
        row = read_json(path)
        if (
            row["session"] != session
            or row["round"] != repeat
            or row["challenge_sha256"] != challenge.sha256
            or row["cases"] != [c.id for c in challenge.cases]
            or not row["cleanup"]["absence_verified"]
            or not row["cleanup"]["gpu_idle_verified"]
        ):
            raise ValueError("Validation receipt differs from the frozen job or lacks cleanup")
        for case in challenge.cases:
            indexed[session, case.id, repeat] = row, path.with_suffix(".json.gz"), challenge
    return indexed


def case_calls(indexed, plan, case):
    calls, inputs = {}, []
    for session in plan["sessions"]:
        values = []
        for repeat, seed in enumerate(session["case_seeds"][case.id]):
            row, path, challenge = indexed[session["id"], case.id, repeat]
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != row["output_sha256"]:
                raise ValueError("Validation output differs from its receipt")
            values.append(validate_output(json.loads(gzip.decompress(raw)), challenge)[case.id])
            inputs.append(
                {"session": session["id"], "seed": seed, "output_sha256": row["output_sha256"]}
            )
        calls[session["id"]] = values
    return calls, inputs


def timing_controls(indexed, cases, timing):
    policy = Policy(
        timing["repeats"],
        timing["relative_margin"],
        timing["absolute_margin"],
        timing["maximum_cv"],
    )
    results, seen = [], set()
    for case in cases:
        _, _, batch = indexed["stock-reference", case.id, 0]
        identities = tuple(c.id for c in batch.cases)
        if identities in seen:
            continue
        seen.add(identities)
        roles = {}
        for session in ("stock-reference", "stock-candidate"):
            roles[session] = []
            for repeat in range(policy.repeats):
                row, _, current = indexed[session, case.id, repeat]
                if tuple(c.id for c in current.cases) != identities:
                    raise ValueError("Timing controls require the same workload across repeats")
                roles[session].append(Run({}, row["prediction_seconds"], row["setup_seconds"], ""))
        results.append(
            {"cases": identities}
            | speed_decision(roles["stock-candidate"], roles["stock-reference"], policy)
        )
    return {
        "scope": "Unchanged stock packages in fresh containers; paired inference intervals, not setup time",
        "controls": results,
        "unchanged_qualifications": sum(r["faster"] for r in results),
        "stable_fraction": sum(r["stable"] for r in results) / len(results),
    }
