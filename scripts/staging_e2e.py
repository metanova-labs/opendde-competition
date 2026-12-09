"""Isolated three-repository acceptance; real signatures, HTTP, storage, chain and sandboxes.

Only the generated hotkey's ownership lookup is a fixture. Never run against live databases.
"""

import argparse
import base64
import hashlib
import heapq
import json
import os
import secrets
import socket
import ssl
import subprocess
import sys
import threading
import time
import uuid
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

import httpx
import psycopg
import uvicorn
from opendde_competition_api.app import create_app
from opendde_competition_api.beacon import SubstrateBeacon
from opendde_competition_api.database import Database
from opendde_competition_api.models import repetition_count
from opendde_competition_api.storage import ObjectStore
from psycopg import sql
from substrateinterface import Keypair

from opendde_competition.api import ApiClient
from opendde_competition.challenge import Case, Challenge
from opendde_competition.cli import pack
from opendde_competition.codec import atomic_json, digest, dumps
from opendde_competition.engine import Policy
from opendde_competition.equivalence import EquivalencePolicy
from opendde_competition.fidelity import Thresholds
from opendde_competition.pool import iter_definitions, register_pool
from opendde_competition.runner import DockerConfig, DockerRunner, Limits
from opendde_competition.single import SinglePolicy


def verify_completed_runs(history, specification):
    for evaluation in history:
        if evaluation["state"] != "finished":
            continue
        attempt = evaluation["attempts"][-1]
        runs, executions = attempt["runs"], attempt["executions"]
        expected = {
            role: repetition_count(specification, role)
            for role in ("reference", "incumbent", "challenger")
        }
        insufficient = attempt["decision"]["outcome"] == "reference_coverage_insufficient"
        if specification["evaluator"]["name"] in {
            "single-structure-v1",
            "single-structure-v2",
            "single-structure-v3",
        }:
            count = sum(r["role"] == "reference" for r in runs)
            if count not in (3, 5):
                raise ValueError("Single-output acceptance requires complete default calibration")
            expected["reference"] = count
            if insufficient:
                expected = {"reference": 5}
        if (
            Counter(r["role"] for r in runs) != expected
            or len(executions) != sum(expected.values())
            or {r["execution"] for r in runs} != {e["id"] for e in executions}
            or not all(e["cleaned_at"] for e in executions)
            or not all(
                r["status"] == "succeeded" and r["output"] and r["assessment"] and r["measurements"]
                for r in runs
            )
            or (
                not insufficient
                and not {"speed", "fidelity_passed"} <= attempt["decision"]["result"].keys()
            )
        ):
            raise ValueError(
                "Acceptance requires every planned prediction, assessment and verified cleanup"
            )


@contextmanager
def service(app, private):
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"https://127.0.0.1:{sock.getsockname()[1]}"
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            log_level="warning",
            access_log=False,
            ssl_keyfile=str(private / "private.key"),
            ssl_certfile=str(private / "public.crt"),
        )
    )
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 20
        while not server.started:
            if not thread.is_alive() or time.monotonic() > deadline:
                raise RuntimeError("Test API did not start")
            time.sleep(0.1)
        yield url
    finally:
        server.should_exit = True
        thread.join(timeout=15)
        sock.close()
        assert not thread.is_alive()


def fixture_case():
    return Case(
        "fixture-complex",
        "small",
        {"sequence": "FIXTURE", "ligand": "fixture"},
        ("A:1:C", "A:2:C", "A:3:C", "A:4:C", "L:1:C", "L:2:O", "L:3:O"),
        ("C", "C", "C", "C", "C", "O", "O"),
        (0, 1, 2, 3),
        (4, 5, 6),
        (0, 1, 2, 3),
        (tuple(range(7)), (0, 1, 2, 3, 4, 6, 5)),
        {"confidence": ()},
        ((4, 5, 0.8, 1.8), (4, 6, 0.8, 1.8)),
    )


def fixture_package(path, delay, shift=0):
    path.mkdir()
    atomic_json(
        path / "submission.json",
        {"schema": 1, "entrypoint": ["/opt/python/current/bin/python", "/submission/main.py"]},
    )
    (path / "main.py").write_text(
        "import json,sys,time\n"
        "print(json.dumps({'type':'ready','schema':1}),flush=True)\n"
        "c=json.loads(sys.stdin.readline())\n"
        f"time.sleep({delay})\n"
        "predictions={}\n"
        "for job in c['jobs']:\n"
        " samples=[]\n"
        " for i in range(c['samples']):\n"
        f"  x=[[0,0,0],[2,0,0],[0,2,0],[0,0,2],[{3 + shift}+i*.1,3,3],[{4 + shift}+i*.1,3,3],[{3 + shift}+i*.1,4,3]]\n"
        "  samples.append({'atoms':job['atoms'],'coordinates':x,'metrics':{'confidence':.8}})\n"
        " predictions[job['id']]=samples\n"
        "print(json.dumps({'type':'result','output':{'schema':c['schema'],'nonce':c['nonce'],'predictions':predictions}}),flush=True)\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("/workspace/staging"))
    parser.add_argument("--model-panel", type=Path)
    parser.add_argument("--experimental", type=Path)
    parser.add_argument("--cpu-fixture", action="store_true")
    parser.add_argument("--equivalence", action="store_true")
    parser.add_argument("--recovery", action="store_true")
    parser.add_argument("--gate", type=Path)
    parser.add_argument("--candidate-gate", type=Path)
    parser.add_argument("--validation-report", type=Path)
    parser.add_argument(
        "--test-contract-approval",
        action="store_true",
        help="Exercise fixture promotion in isolated real-model tests without scientific approval",
    )
    parser.add_argument("--slow-incumbent", action="store_true")
    parser.add_argument(
        "--model-submissions",
        nargs="+",
        choices=("fast", "slow", "bad", "steps20"),
        default=["fast"],
    )
    parser.add_argument("--batch", nargs=2, type=int, metavar=("MIN", "MAX"))
    args = parser.parse_args()
    if args.gate and args.candidate_gate:
        parser.error("Use either a validated gate or an unapproved research candidate")
    if args.candidate_gate and not args.model_panel:
        parser.error("Research gates require actual model inputs")
    if args.test_contract_approval and (
        not args.candidate_gate
        or not args.model_panel
        or args.gate
        or args.validation_report
        or args.root.resolve() != Path("/workspace/staging")
    ):
        parser.error(
            "Test approval requires an isolated real-model candidate, not a validation claim"
        )
    if args.model_panel and (args.cpu_fixture or args.equivalence or args.recovery):
        parser.error("Fixture options cannot label a real-model campaign")
    if bool(args.gate) != bool(args.validation_report) or (args.gate and not args.model_panel):
        parser.error("A real-model gate requires its corresponding validation report")
    if args.slow_incumbent and (
        not (args.gate or args.test_contract_approval)
        or args.model_submissions[0] != "fast"
        or not set(args.model_submissions) <= {"fast", "slow", "bad"}
    ):
        parser.error(
            "The delayed-incumbent control needs explicit gate approval and stock upload first"
        )
    gate, validation = None, None
    single = False
    if args.gate or args.candidate_gate:
        gate = json.loads((args.gate or args.candidate_gate).read_text())
        single = gate.get("evaluator") in {
            "single-structure-v1",
            "single-structure-v2",
            "single-structure-v3",
        }
        if (gate.get("evaluator") in {"single-structure-v2", "single-structure-v3"}) != bool(
            args.experimental
        ):
            parser.error("Only the experimental evaluator requires a pinned native source")
        validation = (
            json.loads(args.validation_report.read_text()) if args.validation_report else None
        )
        (SinglePolicy if single else EquivalencePolicy)(**gate["policy"])
        t = gate["timing"]
        if single:
            if t["repeats"] != 1:
                parser.error("Single-output gates require one competitor execution")
        else:
            timing = Policy(
                t["repeats"], t["relative_margin"], t["absolute_margin"], t["maximum_cv"]
            )
            if timing.repeats < gate["policy"]["minimum_calls"]:
                parser.error("Insufficient repeated calls for the legacy gate")
        if validation and validation["gate_sha256"] != digest(gate):
            parser.error("Validation report does not bind this gate")
        if gate["coordinates"] != "stock-serialized-before-cif-rounding":
            parser.error("Gate does not match the stock structure adapter")
        if validation and validation.get("accepted") is not True:
            parser.error("Final-gate staging requires passing untouched validation")
    submission_names = args.model_submissions if args.model_panel else ["fast", "slow", "bad"]
    if len(submission_names) != len(set(submission_names)):
        parser.error("Do not duplicate a submission control")
    rows = iter_definitions(args.model_panel) if args.model_panel else [asdict(fixture_case())]
    largest, identities, metric_names = [], set(), set()
    for row in rows:
        if row["id"] in identities:
            parser.error("The release pool contains duplicate case identities")
        identities.add(row["id"])
        metric_names.update(row["metric_shapes"])
        size = len(
            dumps(
                {
                    "id": row["id"],
                    "seed": 2**31 - 1,
                    "input": row["model_input"],
                    "atoms": row["atoms"],
                    "metric_shapes": row["metric_shapes"],
                }
            )
        )
        heapq.heappush(largest, (size, row["id"], row))
        if len(largest) > 16:
            heapq.heappop(largest)
    minimum, maximum = args.batch or (len(identities), len(identities))
    if not 1 <= minimum <= maximum <= min(len(identities), 16 if single else 5):
        parser.error("Batch exceeds the declared rehearsal envelope; use --batch for larger pools")
    input_bytes = (256 if single else 8) * 1024**2
    largest = [row for _, _, row in sorted(largest, reverse=True)[:maximum]]
    envelope = Challenge(
        tuple(Case.from_dict(row) for row in largest),
        1 if single else 5,
        (2**31 - 1,) * len(largest),
        "f" * 64,
        schema=2,
    )
    if len(dumps(envelope.payload())) + 1 > input_bytes:
        parser.error("The largest possible drawn batch exceeds the frozen input bound")
    root, private = args.root.resolve(), args.root.resolve() / "private"
    code = Path(__file__).resolve().parents[2]
    assert root == Path("/workspace/staging"), "This harness requires the isolated test workspace"
    mode = "model" if args.model_panel else "fixture"
    campaign = mode + "-" + uuid.uuid4().hex[:12]
    evidence = root / "evidence" / campaign
    evidence.mkdir(mode=0o700)
    credentials = json.loads((private / "credentials.json").read_text())
    prefix = f"postgresql://contest:{credentials['POSTGRES_PASSWORD']}@127.0.0.1:55437/"
    database_name = "e2e_" + campaign.replace("-", "_")
    upload_database = database_name + "_uploads"
    with psycopg.connect(prefix + "postgres", autocommit=True) as conn:
        for name in [database_name, upload_database]:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    os.environ.update(
        {
            "SUBMISSION_DB_DSN": prefix + upload_database,
            "OPENDDE_ENABLED": "true",
            "OPENDDE_SUBMISSION_PRICE": "1",
            "OPENDDE_MINIO_BUCKET": "opendde-staging-uploads",
            "SUBMISSION_MINIO_BUCKET": "blueprint-staging-uploads",
            "MINIO_ENDPOINT": "127.0.0.1:59000",
            "MINIO_ACCESS_KEY": credentials["MINIO_ROOT_USER"],
            "MINIO_SECRET_KEY": credentials["MINIO_ROOT_PASSWORD"],
            "AWS_ACCESS_KEY_ID": credentials["MINIO_ROOT_USER"],
            "AWS_SECRET_ACCESS_KEY": credentials["MINIO_ROOT_PASSWORD"],
            "AWS_DEFAULT_REGION": "us-east-1",
            "AWS_CA_BUNDLE": str(private / "public.crt"),
            "SSL_CERT_FILE": str(private / "public.crt"),
            "POST_RATE_LIMIT_PER_MIN": "1000",
        }
    )
    os.environ.pop("AWS_SESSION_TOKEN", None)
    sys.path.insert(0, str(code / "submission-api"))
    import api as submission
    import competitions
    import storage as uploads

    key = Keypair.create_from_mnemonic(Keypair.generate_mnemonic())
    owner = "staging-" + campaign
    submission._substrate_conn = lambda: None
    submission.resolve_owner_uid_on_chain = lambda hotkey, **kwargs: (
        None,
        owner if hotkey == key.ss58_address else None,
    )
    uploads.init_db()
    with uploads._connect() as conn:
        conn.execute(
            "INSERT INTO credits(coldkey,asset,balance) VALUES (%s,%s,10)",
            (owner, competitions.config.CREDIT_ASSET),
        )
    database = Database(prefix + database_name)
    database.migrate()
    admin = database.create_key("staging admin", ["admin"])["token"]
    ingest = database.create_key("staging delivery", ["ingest"])["token"]
    evaluator_key = database.create_key("staging GPU worker", ["evaluate"])["token"]
    reviewer_key = database.create_key("staging explicit test approvals", ["review"])
    objects = ObjectStore("opendde-staging-results", "https://127.0.0.1:59000")
    beacon = SubstrateBeacon(["https://entrypoint-finney.opentensor.ai"])
    genesis = beacon.agreement("chain_getBlockHash", [0])
    image = json.loads(
        subprocess.check_output(
            [
                "docker",
                "image",
                "inspect",
                "aurekaresearch/opendde@sha256:3d283d2cbbef944fe4c428a3ab43f980a5cad03b5cdffcd359c39bdbbfeaafcc",
            ]
        )
    )[0]["Id"]
    gpu = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True
    ).strip()
    assert "\n" not in gpu
    limits = Limits(
        cpus=6,
        memory_bytes=32 * 1024**3,
        tmp_bytes=8 * 1024**3,
        setup_seconds=600,
        prediction_seconds=1800,
        stdout_bytes=(256 if single else 192) * 1024**2 if args.model_panel else 64 * 1024**2,
        input_bytes=input_bytes,
    )
    docker = DockerConfig(
        image,
        limits,
        gpu_uuid=None if args.cpu_fixture else gpu,
        assets=((Path("/workspace/contest-assets"), "/assets/opendde"),),
    )
    state = root / "private" / campaign
    state.mkdir()
    runner = DockerRunner(docker, state / "runtime")
    definitions = args.model_panel
    if definitions is None:
        definitions = evidence / "cases.json"
        atomic_json(definitions, [asdict(fixture_case())])
    with definitions.open("rb") as stream:
        definitions_sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
    atomic_json(
        evidence / "input-source.json",
        {"path": str(definitions), "sha256": definitions_sha256, "cases": len(identities)},
    )
    archives = {}
    for name in ("reference", "fast", "slow", "bad", "steps20"):
        source = state / name
        if args.model_panel:
            from package_reference import write_reference

            write_reference(
                source,
                code / "opendde-competition",
                sample=5,
                output_samples=1 if single else 5,
                warmup_samples=0 if single else 5,
                use_msa=single,
                chemical_ranking=bool(single and gate.get("reference", {}).get("chemical_ranking")),
            )
            if name != "reference":
                (source / "description.txt").write_text(name + " staging control\n")
            program = source / "main.py"
            if name == "steps20":
                settings = source / "settings.json"
                atomic_json(settings, json.loads(settings.read_text()) | {"step": 20})
            if name == "slow":
                text = program.read_text()
                if (
                    text.count("challenge = json.loads(sys.stdin.readline())") != 1
                    or text.count("        output = {") != 1
                ):
                    raise ValueError("The delayed control no longer matches the stock adapter")
                program.write_text(
                    text.replace(
                        "challenge = json.loads(sys.stdin.readline())",
                        'challenge = json.loads(sys.stdin.readline())\n        _staging_started = __import__("time").perf_counter()',
                    ).replace(
                        "        output = {",
                        '        __import__("time").sleep(max(30, (__import__("time").perf_counter() - _staging_started) * 0.5))\n        output = {',
                    )
                )
            if name == "bad":
                program.write_text(
                    program.read_text().replace(
                        "_repair_terminal_oxt_coordinates(structure)",
                        '_repair_terminal_oxt_coordinates(structure)\n                structure.coord[atoms.chain_id == "L"] += [20, 0, 0]',
                    )
                )
        else:
            fixture_package(
                source, 0.2 if name in {"fast", "bad"} else 0.8, 10 if name == "bad" else 0
            )
        archive = state / (name + ".tar.gz")
        pack(source, archive)
        archives[name] = archive
    if validation:
        if single:
            from validate_single import verify_release
        else:
            from validate_equivalence import verify_release

        verify_release(
            validation,
            gate,
            runner.profile,
            hashlib.sha256(archives["reference"].read_bytes()).hexdigest(),
            definitions_sha256,
            **(
                {"native_sha256": hashlib.sha256(args.experimental.read_bytes()).hexdigest()}
                if args.experimental
                else {}
            ),
        )
    receipts = []
    with (
        service(create_app(database, objects, beacon), private) as api_url,
        service(submission.app, private) as upload_url,
    ):
        api = ApiClient(api_url, admin, ca_file=str(private / "public.crt"))
        reviewer = ApiClient(api_url, reviewer_key["token"], ca_file=str(private / "public.crt"))
        reviews = []

        def approve_test_package(submission_id, artifact):
            receipt = reviewer.request(
                "POST",
                f"/v1/submissions/{submission_id}/review",
                {
                    "request_id": str(uuid.uuid4()),
                    "artifact": artifact,
                    "expected_status": "pending_review",
                    "status": "ready",
                    "reason": "Explicit isolated rehearsal approval of the exact organizer-generated test package; hosted review is not connected",
                },
            )
            reviews.append(receipt)
            atomic_json(evidence / "test-review-approvals.json", reviews)

        reference = api.upload(archives["reference"], "package")
        pool = register_pool(
            api,
            definitions,
            definitions_sha256,
            {"campaign": campaign, "fixture_ownership_only": True},
            campaign,
            evidence / "pool.json",
            experimental=args.experimental,
            experimental_sha256=hashlib.sha256(args.experimental.read_bytes()).hexdigest()
            if args.experimental
            else None,
        )
        thresholds = Thresholds(
            metric_absolute={k: 2.0 if k == "plddt" else 0.05 for k in sorted(metric_names)}
        )
        specification = {
            "reference": reference,
            "fixture": not bool(args.model_panel),
            "output_schema": 2,
            "executor_profile": runner.profile,
            "evaluator": {"name": "fixed-thresholds-v1", "thresholds": asdict(thresholds)},
            "timing": {
                "repeats": 3,
                "relative_margin": 0.05,
                "absolute_margin": 0.01,
                "maximum_cv": 0.1,
            },
            "required_endpoints": [
                "complex_rmsd",
                "protein_rmsd",
                "ligand_rmsd",
                "interface_rmse",
                "contact_disagreement",
                "diversity_error",
                "chemical_errors",
                *["model:" + k for k in thresholds.metric_absolute],
            ],
            "selection": {
                "mode": "public-block-v2",
                "competition": "opendde",
                "pool": pool["digest"],
                "genesis_hash": genesis,
                "rules": {
                    "minimum": minimum,
                    "maximum": maximum,
                    "samples": 5,
                    "delay_blocks": 3,
                },
            },
        }
        if args.equivalence:
            names = [
                "complex",
                "protein",
                "ligand",
                "pocket",
                "interface",
                "contacts",
                "chemistry",
                "diversity",
                "model:confidence",
            ]
            specification["evaluator"] |= {
                "name": "ensemble-equivalence-v1",
                "policy": {
                    "margins": {name: 0.15 for name in names},
                    "scale_bounds": {name: [0.1, 1] for name in names},
                    "calibration_calls": 4,
                    "minimum_calls": 4,
                    "bootstrap": 999,
                },
            }
            specification["required_endpoints"] = ["equivalence:" + name for name in names]
            specification["timing"]["repeats"] = 4
        if gate:
            specification["evaluator"] = {
                **({} if single else {"thresholds": asdict(thresholds)}),
                "name": gate["evaluator"] if single else "ensemble-equivalence-v1",
                "policy": gate["policy"],
            }
            specification["timing"] = gate["timing"]
            specification["required_endpoints"] = (
                ["chemical_errors", "protein_rmsd", "ligand_rmsd"]
                + ["model:" + name for name in gate["policy"]["metric_mae"]]
                if single
                else ["equivalence:" + name for name in gate["policy"]["margins"]]
            )
            if single:
                specification["selection"]["rules"]["samples"] = 1
                specification["selection"]["rules"]["algorithm"] = "sha256-balanced-v2"
            specification["coordinates"] = gate["coordinates"]
        report = evidence / "scope.json"
        if args.test_contract_approval:
            specification["test_contract_approval"] = True
        atomic_json(
            report,
            {
                "actual_inference": bool(args.model_panel),
                "scientific_gate_validated": validation.get("accepted") is True
                if validation
                else False,
                "fixture_promotion_only": not bool(args.model_panel) or args.test_contract_approval,
                "test_contract_approval": args.test_contract_approval,
                "ownership_lookup": "generated test identity fixture",
            },
        )
        if gate:
            atomic_json(evidence / "gate.json", gate)
        if validation:
            atomic_json(evidence / "validation.json", validation)
            report = evidence / "validation.json"
        contract = {
            "digest": digest(specification),
            "reference": reference,
            "specification": specification,
            "approved": validation.get("accepted") is True
            if validation
            else not bool(args.model_panel) or args.test_contract_approval,
            "validation_report": api.upload(report, "report"),
        }
        api.request("POST", "/v1/contracts", contract)
        api.request("POST", "/v1/contracts/activate", {"digest": contract["digest"]})
        atomic_json(evidence / "contract.json", contract)
        initial_incumbent = None
        if args.slow_incumbent:
            delayed = api.upload(archives["slow"], "package")
            sid = uuid.uuid4()
            with database.connect() as conn:
                conn.execute("INSERT INTO participants(id) VALUES (%s)", ("timing-fixture",))
                conn.execute(
                    "INSERT INTO submissions(id,owner,artifact) VALUES (%s,%s,%s)",
                    (sid, "timing-fixture", delayed),
                )
                conn.execute("UPDATE competition SET incumbent=%s", (sid,))
            initial_incumbent = {
                "submission": str(sid),
                "artifact": delayed,
                "generation": database.state()["generation"],
                "scope": "Test-only initial incumbent: stock model plus at least 30 seconds or half its input-dependent job-processing time in sleep, whichever is larger. Reference unchanged; not an optimization result.",
            }
            atomic_json(evidence / "initial-incumbent.json", initial_incumbent)
            approve_test_package(str(sid), delayed)
        worker_config = {
            "api_url": api_url,
            "ca_file": str(private / "public.crt"),
            "state": str(state / "worker"),
            "resource_id": "staging-a100",
            "docker": {
                "image": image,
                "gpu_uuid": None if args.cpu_fixture else gpu,
                "assets": [["/workspace/contest-assets", "/assets/opendde"]],
                "limits": asdict(limits),
            },
        }
        atomic_json(state / "worker.json", worker_config)
        worker_env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("AWS_", "MINIO_", "SUBMISSION_", "OPENDDE_", "LIUM_"))
        }
        worker_env["OPENDDE_API_KEY"] = evaluator_key
        delivery_env = os.environ | {"OPENDDE_API_URL": api_url, "OPENDDE_INGEST_KEY": ingest}
        # The transport uses a private CA; verify it explicitly in delivery, not by disabling TLS.
        delivery_env["OPENDDE_CA_FILE"] = str(private / "public.crt")
        processes = []
        logs = []
        commands, environments, recovery_events = [], [], []
        try:
            for name, command, env in [
                (
                    "worker",
                    [
                        sys.executable,
                        "-m",
                        "opendde_competition.worker_cli",
                        "serve",
                        "--config",
                        str(state / "worker.json"),
                        "--poll-seconds",
                        "0.2",
                    ],
                    worker_env,
                ),
                (
                    "delivery",
                    [
                        sys.executable,
                        str(code / "submission-api/delivery.py"),
                        "--poll-seconds",
                        "0.2",
                    ],
                    delivery_env,
                ),
            ]:
                log = (evidence / (name + ".log")).open("w")
                logs.append(log)
                commands.append(command)
                environments.append(env)
                processes.append(
                    subprocess.Popen(
                        command,
                        env=env | {"OPENDDE_API_URL": "https://127.0.0.1:9"}
                        if args.recovery and name == "delivery"
                        else env,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                    )
                )
            with httpx.Client(
                base_url=upload_url,
                verify=ssl.create_default_context(cafile=str(private / "public.crt")),
                trust_env=False,
                timeout=60,
            ) as sender:
                for name in submission_names:
                    raw = archives[name].read_bytes()
                    request = submission.SubmitRequest(
                        competition="opendde",
                        request_id=uuid.uuid4(),
                        hotkey=key.ss58_address,
                        code=base64.b64encode(raw).decode(),
                        code_hash="sha256:" + hashlib.sha256(raw).hexdigest(),
                        signature="",
                        submission_name=name,
                    )
                    request.signature = "0x" + key.sign(competitions.proof(request)).hex()
                    for repetition in range(2):
                        response = sender.post("/submit", json=request.model_dump(mode="json"))
                        response.raise_for_status()
                        receipts.append(response.json())
                        assert response.json()["replayed"] == bool(repetition)
            atomic_json(evidence / "upload-receipts.json", receipts)
            expected = len(submission_names)
            if args.recovery:
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    with uploads._connect() as conn:
                        pending = conn.execute(
                            "SELECT count(*) AS n,max(delivery_attempts) AS attempts FROM competition_submissions WHERE delivered_at IS NULL"
                        ).fetchone()
                    if pending["n"] == expected and pending["attempts"] > 0:
                        break
                    time.sleep(0.1)
                else:
                    raise AssertionError("The delivery outage was not exercised")
                processes[1].terminate()
                processes[1].wait(timeout=15)
                processes[1] = subprocess.Popen(
                    commands[1], env=environments[1], stdout=logs[1], stderr=subprocess.STDOUT
                )
                recovery_events.append(
                    {
                        "delivery_connection_outage": "accepted uploads remained durable; process restarted"
                    }
                )
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                pending = reviewer.request("GET", "/v1/submissions")["submissions"]
                if len(pending) == expected:
                    break
                time.sleep(0.2)
            else:
                raise AssertionError("Frozen uploads did not reach pending review")
            time.sleep(1)
            with database.connect() as conn:
                assert conn.execute("SELECT count(*) AS n FROM attempts").fetchone()["n"] == 0
            for row in pending:
                assert row["artifact"] in {
                    hashlib.sha256(archives[n].read_bytes()).hexdigest() for n in submission_names
                }
                approve_test_package(row["id"], row["artifact"])
            if args.recovery:
                deadline = time.monotonic() + 120
                while time.monotonic() < deadline:
                    with database.connect() as conn:
                        active = conn.execute(
                            "SELECT id,attempt FROM executions WHERE cleaned_at IS NULL ORDER BY started_at LIMIT 1"
                        ).fetchone()
                    if active:
                        break
                    time.sleep(0.05)
                else:
                    raise AssertionError("No active execution to interrupt")
                processes[0].kill()
                processes[0].wait(timeout=15)
                processes[0] = subprocess.Popen(
                    commands[0], env=environments[0], stdout=logs[0], stderr=subprocess.STDOUT
                )
                recovery_events.append(
                    {
                        "worker_sigkill_execution": str(active["id"]),
                        "attempt": str(active["attempt"]),
                    }
                )
                atomic_json(evidence / "recovery-events.json", recovery_events)
            deadline = time.monotonic() + (
                expected
                * sum(
                    repetition_count(specification, role)
                    for role in ("reference", "incumbent", "challenger")
                )
                * (limits.setup_seconds + limits.prediction_seconds + 60)
                if args.model_panel
                else 600
            )
            while time.monotonic() < deadline:
                if any(p.poll() is not None for p in processes):
                    raise RuntimeError("Worker or delivery process exited; inspect evidence logs")
                evaluations = api.request("GET", "/v1/evaluations")["evaluations"]
                if sum(e["state"] == "finished" for e in evaluations) == expected and all(
                    e["state"] in {"finished", "interrupted"} for e in evaluations
                ):
                    break
                time.sleep(1)
            else:
                raise TimeoutError("Staging evaluation deadline")
            history = [api.request("GET", f"/v1/evaluations/{e['id']}") for e in evaluations]
            atomic_json(evidence / "history.json", history)
            operations = api.request("GET", "/v1/operations")
            assert not operations["quarantined"] and not operations["active_attempts"]
            assert operations["cleanup_pending"]["count"] == 0
            assert {row["state"] for row in operations["queue"]} <= {"finished", "interrupted"}
            claimant = ApiClient(api_url, evaluator_key, ca_file=str(private / "public.crt"))
            try:
                assert (
                    claimant.request(
                        "POST",
                        "/v1/claims",
                        {"request_id": str(uuid.uuid4()), "token": secrets.token_urlsafe(32)},
                    )["job"]
                    is None
                )
            finally:
                claimant.close()
            atomic_json(
                evidence / "completion-check.json",
                {
                    "fresh_authenticated_claim_returned_no_job": True,
                    "active_attempts": 0,
                    "cleanup_pending": 0,
                    "queue": operations["queue"],
                    "completed_records_retained": len(history),
                },
            )
            if single:
                artifacts = set()
                for evaluation in history:
                    for attempt in evaluation["attempts"]:
                        for run in attempt["runs"]:
                            artifacts.update(
                                v
                                for v in (
                                    run["output"],
                                    run["log"],
                                    (run["assessment"] or {}).get("report"),
                                )
                                if v
                            )
                for sha in sorted(artifacts):
                    api.download(sha, evidence / "results" / (sha + ".json"))
                atomic_json(
                    evidence / "result-artifacts.json",
                    {
                        "sha256": sorted(artifacts),
                        "scope": "Predictions, assessments and run logs retrieved through the authenticated API; no packages or credentials",
                    },
                )
            balance = uploads.get_balance(owner, competitions.config.CREDIT_ASSET)
            assert balance == 10 - expected
            outcomes = [
                h["attempts"][-1]["decision"]["outcome"]
                for h in history
                if h["state"] == "finished"
            ]
            if args.recovery:
                interrupted = [h for h in history if h["state"] == "interrupted"]
                assert len(interrupted) == 1 and len(history) == expected + 1
                original = interrupted[0]
                replacement = next(h for h in history if h["retry_of"] == original["id"])
                assert (
                    original["attempts"][0]["draw"]["selection"]
                    == replacement["attempts"][0]["draw"]["selection"]
                )
                assert all(
                    e["cleaned_at"] for h in history for a in h["attempts"] for e in a["executions"]
                )
            if not args.model_panel:
                assert sorted(outcomes) == sorted(
                    ["promoted", "not_faster", "challenger_fidelity_failed"]
                ), outcomes
            verify_completed_runs(history, specification)
            atomic_json(
                evidence / "result.json",
                {
                    "campaign": campaign,
                    "outcomes": outcomes,
                    "credit_debits": expected,
                    "remaining_test_credits": str(balance),
                    "accepted_uploads": len(receipts) // 2,
                    "duplicate_requests": len(receipts) // 2,
                    "public_chain": genesis,
                    "actual_inference": bool(args.model_panel),
                    "scientific_gate_validated": validation.get("accepted") is True
                    if validation
                    else False,
                    "initial_incumbent_fixture": initial_incumbent,
                    "submission_controls": {
                        name: {
                            "fast": "unchanged stock model",
                            "slow": "stock model with input-dependent delay of at least 30 seconds or half its job-processing time, whichever is larger",
                            "bad": "stock with a 20 angstrom ligand shift",
                            "steps20": "20 instead of 200 diffusion steps; changed-compute comparison, not assumed biologically worse",
                        }[name]
                        for name in submission_names
                    }
                    if args.model_panel
                    else None,
                    "fixture_equivalence": args.equivalence,
                    "candidate_gate_only": bool(args.candidate_gate),
                    "test_contract_approval": args.test_contract_approval,
                    "recovery_events": recovery_events,
                    "review": {
                        "pending_uploads_could_not_run": True,
                        "exact_package_approvals": len(reviews),
                        "hosted_review_connected": False,
                    },
                    "database": database_name,
                    "upload_database": upload_database,
                },
            )
            if args.slow_incumbent:
                by_artifact = {h["artifact"]: h for h in history}
                expected_outcomes = {
                    "fast": {"promoted"},
                    "slow": {"not_faster"},
                    "bad": {"challenger_fidelity_failed", "challenger_fidelity_inconclusive"},
                }
                for name in submission_names:
                    sha = hashlib.sha256(archives[name].read_bytes()).hexdigest()
                    actual = by_artifact[sha]["attempts"][-1]["decision"]["outcome"]
                    assert actual in expected_outcomes[name], (name, actual)
                current = database.state()
                fast = hashlib.sha256(archives["fast"].read_bytes()).hexdigest()
                promoted = by_artifact[fast]["submission"]
                assert str(current["incumbent"]) == str(promoted)
                assert current["generation"] == initial_incumbent["generation"] + 1
            if validation:
                by_artifact = {h["artifact"]: h["attempts"][-1]["decision"] for h in history}
                for name in ("slow", "bad"):
                    if name in submission_names:
                        sha = hashlib.sha256(archives[name].read_bytes()).hexdigest()
                        assert not by_artifact[sha]["promoted"], (name, by_artifact[sha])
            print(json.dumps({"evidence": str(evidence), "outcomes": outcomes}), flush=True)
        finally:
            for process in processes:
                process.terminate()
            for process in processes:
                try:
                    process.wait(timeout=45)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            for log in logs:
                log.close()
            try:
                runner.recover()
            finally:
                try:
                    database.revoke_key(reviewer_key["id"])
                finally:
                    reviewer.close()
                    api.close()


if __name__ == "__main__":
    main()
