import json
import shutil

from opendde_competition.artifacts import ArtifactStore
from opendde_competition.engine import ingest_inbox
from opendde_competition.store import Store


def test_bad_event_cannot_block_good_upload(tmp_path, archive_factory):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "a.event.json").write_text('{"schema":1,"archive":"../../host-secret"}')
    source, sha = archive_factory()
    shutil.copyfile(source, inbox / "good.tar.gz")
    (inbox / "b.event.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "archive": "good.tar.gz",
                "event_id": "event",
                "owner": "owner",
                "sha256": sha,
            }
        )
    )
    store = Store(tmp_path / "state")
    artifacts = ArtifactStore(tmp_path / "artifacts")
    report = ingest_inbox(inbox, store, artifacts)
    assert len(report["accepted"]) == len(report["rejected"]) == 1
    (inbox / "good.tar.gz").unlink()
    assert ingest_inbox(inbox, store, artifacts)["accepted"] == []
    assert len(store.jobs()) == 1


def test_retry_preserves_previous_attempt(tmp_path):
    store = Store(tmp_path)
    store.enqueue("event", "owner", "a" * 64)
    job = store.claim()
    store.recover()
    next_id = store.retry(job["id"])
    assert next_id != job["id"]
    assert [row["state"] for row in store.jobs()] == ["interrupted", "queued"]
    assert store.claim()["id"] == next_id
