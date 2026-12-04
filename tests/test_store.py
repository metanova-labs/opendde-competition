import pytest

from opendde_competition.store import Busy, Store


def test_queue_deduplication_restart_and_conflicts(tmp_path):
    store = Store(tmp_path)
    first = store.enqueue("event", "owner", "a" * 64)
    assert store.enqueue("event", "owner", "a" * 64) == first
    assert store.enqueue("event-copy", "owner", "a" * 64) == first
    with pytest.raises(ValueError, match="different content"):
        store.enqueue("event", "owner", "b" * 64)
    store.close()
    store = Store(tmp_path)
    assert len(store.jobs()) == 1
    job = store.claim()
    assert job["generation"] == 0
    with pytest.raises(Busy):
        store.claim()
    store.finish(job, {"outcome": "promoted"}, True)
    assert store.champion() == {"artifact": "a" * 64, "generation": 1}
    with pytest.raises(ValueError):
        store.finish(job, {}, True)


def test_worker_lock_and_recovery(tmp_path):
    first, second = Store(tmp_path), Store(tmp_path)
    first.enqueue("e", "o", "a" * 64)
    with first.worker_lock(), pytest.raises(Busy), second.worker_lock():
        pass
    first.claim()
    second.recover()
    assert first.jobs()[0]["state"] == "interrupted"
    assert first.champion()["generation"] == 0


def test_stale_promotion_rejected(tmp_path):
    store = Store(tmp_path)
    store.enqueue("e", "o", "a" * 64)
    job = store.claim()
    store.db.execute("UPDATE champion SET generation=1")
    with pytest.raises(Busy):
        store.finish(job, {"promoted": True}, True)
    assert store.champion()["artifact"] is None
