import contextlib
import fcntl
import sqlite3
import time
import uuid
from pathlib import Path

from .codec import atomic_json, dumps, loads


class Busy(Exception):
    pass


class Store:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.db = sqlite3.connect(self.root / "state.sqlite3", isolation_level=None, timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=FULL;
            PRAGMA foreign_keys=ON;
            CREATE TABLE IF NOT EXISTS submissions (
                id TEXT PRIMARY KEY, owner TEXT NOT NULL, artifact TEXT NOT NULL,
                received REAL NOT NULL, UNIQUE(owner, artifact)
            );
            CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY, submission TEXT NOT NULL REFERENCES submissions(id)
            );
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, submission TEXT NOT NULL REFERENCES submissions(id),
                state TEXT NOT NULL, created REAL NOT NULL, incumbent TEXT,
                generation INTEGER, result TEXT
            );
            CREATE TABLE IF NOT EXISTS champion (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1), artifact TEXT,
                generation INTEGER NOT NULL
            );
            INSERT OR IGNORE INTO champion VALUES (1, NULL, 0);
        """)
        schema = self.db.execute("SELECT sql FROM sqlite_master WHERE name='jobs'").fetchone()[0]
        if "submission TEXT NOT NULL UNIQUE" in schema:
            with self.transaction():
                self.db.execute("ALTER TABLE jobs RENAME TO jobs_v0")
                self.db.execute("""CREATE TABLE jobs (
                    id TEXT PRIMARY KEY, submission TEXT NOT NULL REFERENCES submissions(id),
                    state TEXT NOT NULL, created REAL NOT NULL, incumbent TEXT,
                    generation INTEGER, result TEXT)""")
                self.db.execute("INSERT INTO jobs SELECT * FROM jobs_v0")
                self.db.execute("DROP TABLE jobs_v0")
        self.db.execute("PRAGMA user_version=1")

    @contextlib.contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    @contextlib.contextmanager
    def worker_lock(self):
        with (self.root / "worker.lock").open("a") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise Busy("Another worker owns the evaluation queue") from error
            try:
                yield
            finally:
                fcntl.flock(stream, fcntl.LOCK_UN)

    def enqueue(self, event: str, owner: str, artifact: str) -> str:
        if any(not isinstance(v, str) or not 1 <= len(v) <= 256 for v in (event, owner)):
            raise ValueError("Invalid event identity")
        with self.transaction():
            prior = self.db.execute(
                """SELECT submissions.* FROM events
                JOIN submissions ON events.submission=submissions.id WHERE events.id=?""",
                (event,),
            ).fetchone()
            if prior:
                if prior["owner"] != owner or prior["artifact"] != artifact:
                    raise ValueError("Event identity reused with different content")
                return prior["id"]
            existing = self.db.execute(
                "SELECT id FROM submissions WHERE owner=? AND artifact=?", (owner, artifact)
            ).fetchone()
            submission = existing["id"] if existing else uuid.uuid4().hex
            if not existing:
                now = time.time()
                self.db.execute(
                    "INSERT INTO submissions VALUES (?,?,?,?)", (submission, owner, artifact, now)
                )
                self.db.execute(
                    "INSERT INTO jobs VALUES (?,?, 'queued',?,NULL,NULL,NULL)",
                    (uuid.uuid4().hex, submission, now),
                )
            self.db.execute("INSERT INTO events VALUES (?,?)", (event, submission))
            return submission

    def claim(self):
        with self.transaction():
            if self.db.execute("SELECT 1 FROM jobs WHERE state='running'").fetchone():
                raise Busy("Unfinished evaluation requires recovery before another claim")
            row = self.db.execute("""SELECT jobs.*, submissions.artifact FROM jobs
                JOIN submissions ON jobs.submission=submissions.id
                WHERE state='queued' ORDER BY created, jobs.id LIMIT 1""").fetchone()
            if not row:
                return None
            champion = self.champion()
            self.db.execute(
                "UPDATE jobs SET state='running',incumbent=?,generation=? WHERE id=?",
                (champion["artifact"], champion["generation"], row["id"]),
            )
            return dict(row) | {
                "incumbent": champion["artifact"],
                "generation": champion["generation"],
            }

    def champion(self):
        return dict(
            self.db.execute("SELECT artifact,generation FROM champion WHERE singleton=1").fetchone()
        )

    def event(self, event_id):
        row = self.db.execute(
            """SELECT submissions.* FROM events JOIN submissions
               ON events.submission=submissions.id WHERE events.id=?""",
            (event_id,),
        ).fetchone()
        return dict(row) if row else None

    def finish(self, job: dict, result: dict, promote: bool):
        with self.transaction():
            row = self.db.execute("SELECT state FROM jobs WHERE id=?", (job["id"],)).fetchone()
            if not row or row["state"] != "running":
                raise ValueError("Only a running evaluation can finish")
            if self.champion()["generation"] != job["generation"]:
                raise Busy("Incumbent changed; evaluate again before promotion")
            if promote:
                self.db.execute(
                    "UPDATE champion SET artifact=?,generation=generation+1 WHERE singleton=1",
                    (job["artifact"],),
                )
            self.db.execute(
                "UPDATE jobs SET state='finished',result=? WHERE id=?",
                (dumps(result).decode(), job["id"]),
            )

    def recover(self):
        with self.transaction():
            self.db.execute(
                "UPDATE jobs SET state='interrupted',result=? WHERE state='running'",
                (dumps({"outcome": "interrupted", "promoted": False}).decode(),),
            )
        for row in self.db.execute("SELECT id,result FROM jobs WHERE result IS NOT NULL"):
            path = self.root / "evaluations" / row["id"] / "result.json"
            result = loads(row["result"])
            if not path.exists() or loads(path.read_bytes()) != result:
                atomic_json(path, result)

    def retry(self, job_id: str):
        with self.transaction():
            job = self.db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not job or job["state"] not in {"interrupted", "finished"}:
                raise ValueError("Only a terminal job can be explicitly retried")
            if self.db.execute(
                "SELECT 1 FROM jobs WHERE submission=? AND state IN ('queued','running')",
                (job["submission"],),
            ).fetchone():
                raise Busy("This submission already has an active evaluation")
            new_id = uuid.uuid4().hex
            self.db.execute(
                "INSERT INTO jobs VALUES (?,?,'queued',?,NULL,NULL,NULL)",
                (new_id, job["submission"], time.time()),
            )
            return new_id

    def jobs(self):
        return [
            dict(row) | {"result": loads(row["result"]) if row["result"] else None}
            for row in self.db.execute("SELECT * FROM jobs ORDER BY created,id")
        ]

    def close(self):
        self.db.close()
