import argparse
import datetime as dt
import hashlib
import json
import os
import selectors
import subprocess
import time
from pathlib import Path

IMAGE = (
    "aurekaresearch/opendde@sha256:3d283d2cbbef944fe4c428a3ab43f980a5cad03b5cdffcd359c39bdbbfeaafcc"
)


def receive(process, timeout):
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        if not selector.select(timeout):
            raise TimeoutError("Research container exceeded the per-message watchdog")
        line = process.stdout.readline(16 * 1024**2)
    if not line:
        raise RuntimeError("Research container exited without its expected receipt")
    return json.loads(line)


def save(path, value):
    temporary = path.with_suffix(".partial")
    with temporary.open("w") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def run_session(root, session, cases, deadline):
    output = root / "runs" / session["id"]
    output.mkdir(parents=True, exist_ok=True)
    if (output / "complete.json").exists():
        return
    attempt_number = len(list(output.glob("attempt-*"))) + 1
    attempt = output / f"attempt-{attempt_number}"
    attempt.mkdir()
    os.chown(attempt, 65532, 65532)
    name = "contest-study-" + session["id"]
    command = [
        "docker",
        "run",
        "--rm",
        "-i",
        "--name",
        name,
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--user",
        "65532:65532",
        "--pids-limit",
        "1024",
        "--memory",
        "100g",
        "--cpus",
        "8",
        "--gpus",
        "all",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,exec,size=12g",
        "-e",
        "HOME=/tmp",
        "-e",
        "USER=contest",
        "-e",
        "LOGNAME=contest",
        "-e",
        "TORCHINDUCTOR_CACHE_DIR=/tmp/torchinductor",
        "-e",
        "OMP_NUM_THREADS=4",
        "-v",
        f"{root / 'prepared'}:/study:ro",
        "-v",
        f"{root / 'study_inference.py'}:/study_inference.py:ro",
        "-v",
        "/workspace/contest-assets:/assets:ro",
        "-v",
        f"{attempt}:/output",
        "--entrypoint",
        "/opt/python/current/bin/python",
        IMAGE,
        "/study_inference.py",
        "--session",
        session["id"],
    ]
    info = {
        "session": session,
        "attempt": attempt_number,
        "image": IMAGE,
        "started_utc": dt.datetime.now(dt.UTC).isoformat(),
        "status": "running",
        "jobs_completed": 0,
        "script_sha256": {
            filename: hashlib.sha256((root / filename).read_bytes()).hexdigest()
            for filename in ("run_study.py", "study_inference.py")
        },
        "protocol_sha256": hashlib.sha256(
            (root / "prepared/protocol.json").read_bytes()
        ).hexdigest(),
    }
    save(attempt / "session.json", info)
    with (attempt / "container.log").open("wb") as log:
        start = time.monotonic()
        process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, bufsize=1
        )
        try:
            ready = receive(process, 600)
            if ready.get("type") != "ready":
                raise RuntimeError("Unexpected preparation response")
            info |= {"setup_seconds": time.monotonic() - start, "runtime": ready}
            save(attempt / "session.json", info)
            for index in range(len(session["seeds"])):
                order = sorted(
                    cases,
                    key=lambda case: hashlib.sha256(
                        (session["id"] + str(index) + case["id"]).encode()
                    ).hexdigest(),
                )
                for case in order:
                    case_seed = session.get("case_seeds", {}).get(case["id"], session["seeds"])[
                        index
                    ]
                    if dt.datetime.now(dt.UTC) >= deadline:
                        raise TimeoutError(
                            "Planned preservation deadline reached before rental expiry"
                        )
                    run_id = f"{index}-{case['id']}"
                    request = {
                        "type": "predict",
                        "run_id": run_id,
                        "case": case["id"],
                        "seed": case_seed,
                        "round": index,
                    }
                    save(
                        attempt / f"{run_id}.started.json",
                        request | {"started_utc": dt.datetime.now(dt.UTC).isoformat()},
                    )
                    start = time.monotonic()
                    process.stdin.write(json.dumps(request) + "\n")
                    process.stdin.flush()
                    response = receive(process, 1200)
                    elapsed = time.monotonic() - start
                    if response.get("type") != "result":
                        save(attempt / f"{run_id}.error.json", response)
                        raise RuntimeError(
                            "Model job failed; inspect the preserved failure receipt"
                        )
                    result = response["result"]
                    if result["run_id"] != run_id:
                        raise RuntimeError("Model response does not identify the requested job")
                    result["external_research_seconds"] = elapsed
                    result["completed_utc"] = dt.datetime.now(dt.UTC).isoformat()
                    save(attempt / f"{run_id}.result.json", result)
                    info["jobs_completed"] += 1
                    save(attempt / "session.json", info)
                    print(
                        json.dumps(
                            {
                                "session": session["id"],
                                "completed": info["jobs_completed"],
                                "case": case["id"],
                                "seed": case_seed,
                                "seconds": round(elapsed, 3),
                            }
                        ),
                        flush=True,
                    )
            process.stdin.write('{"type":"stop"}\n')
            process.stdin.flush()
            if process.wait(timeout=60) != 0:
                raise RuntimeError("Research process did not exit successfully")
            info["status"] = "complete"
            save(output / "complete.json", info)
        except Exception as error:
            info |= {"status": "interrupted", "error": f"{type(error).__name__}: {error}"}
            raise
        finally:
            subprocess.run(
                ["docker", "rm", "-f", name], capture_output=True, timeout=60, check=False
            )
            if process.poll() is None:
                process.kill()
                process.wait(timeout=30)
            process.stdin.close()
            process.stdout.close()
            info["finished_utc"] = dt.datetime.now(dt.UTC).isoformat()
            save(attempt / "session.json", info)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--deadline", required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    plan = json.loads((root / "prepared/protocol.json").read_text())
    cases_raw = (root / "prepared/cases.json").read_bytes()
    if hashlib.sha256(cases_raw).hexdigest() != plan["cases_sha256"]:
        raise ValueError("Study cases differ from the frozen protocol")
    case_ids = {case["id"] for case in json.loads(cases_raw)}
    for session in plan["sessions"]:
        case_seeds = session.get("case_seeds")
        if case_seeds is not None and (
            set(case_seeds) != case_ids
            or any(
                len(values) != len(session["seeds"])
                or any(type(seed) is not int or not 0 <= seed < 2**31 for seed in values)
                for values in case_seeds.values()
            )
        ):
            raise ValueError("Every case requires its complete frozen seed list")
    deadline = dt.datetime.fromisoformat(args.deadline)
    if deadline.tzinfo is None:
        raise ValueError("An explicit timezone is required for the preservation deadline")
    for session in plan["sessions"]:
        if dt.datetime.now(dt.UTC) >= deadline:
            raise TimeoutError("Preservation deadline reached")
        run_session(root, session, json.loads(cases_raw), deadline)


if __name__ == "__main__":
    main()
