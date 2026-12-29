import asyncio
import json
from datetime import datetime, timezone
from uuid import UUID

import pytest

import analytics_queue

from analytics_queue import AnalyticsQueue, BatchSender, RETENTION


NOW = 1_700_000_000.0
CONTEXT = {
    "$session_id": str(UUID(int=100)),
    "distinct_id": "test-user",
    "environment": "test",
    "device_profile": "test-device",
    "schema_version": 1,
    "app_version": "1.0.0",
}


def event(index, name="section_viewed", **details):
    timestamp = datetime.fromtimestamp(NOW + index, timezone.utc)
    return {
        "event": name,
        "uuid": str(UUID(int=index)),
        "timestamp": timestamp.isoformat().replace("+00:00", "Z"),
        "properties": {**CONTEXT, "section": f"section-{index}", **details},
    }


def timeline(batch):
    return batch["properties"]["timeline"]


def sections(batch):
    return [item["properties"]["section"] for item in timeline(batch)]


def test_window_starts_at_first_append_and_survives_restart(tmp_path):
    queue = AnalyticsQueue(tmp_path)
    assert queue.peek(NOW) is None
    # Deliberately append out of timestamp order.
    entries = [event(3), event(1, "setting_changed", enabled=False), event(2)]
    queue.append(entries[:2], NOW)
    queue = AnalyticsQueue(tmp_path)
    queue.append(entries[2:], NOW + 899)
    assert queue.peek(NOW + 899) is None

    batch = queue.peek(NOW + 900)
    assert batch["event"] and batch["timestamp"]
    UUID(batch["uuid"])
    for key, value in CONTEXT.items():
        assert batch["properties"][key] == value

    items = timeline(batch)
    assert len(items) == len(entries)
    for item, source in zip(items, entries):
        assert item["event"] == source["event"]
        assert item["timestamp"] == source["timestamp"]
        assert item["properties"] == {
            k: v for k, v in source["properties"].items() if k not in CONTEXT
        }
    assert items[0]["seq"] < items[1]["seq"] < items[2]["seq"]


def test_failure_flushes_pending_and_retry_is_immutable(tmp_path):
    queue = AnalyticsQueue(tmp_path)
    queue.append([event(1)], NOW)
    queue.append([event(2, "operation_failed")], NOW + 1)
    first = queue.peek(NOW + 1)
    assert sections(first) == ["section-1", "section-2"]
    assert timeline(first)[-1]["event"] == "operation_failed"
    snapshot = json.loads(json.dumps(first))

    queue.append([event(3)], NOW + 2)
    assert queue.peek(NOW + 3) == snapshot
    queue = AnalyticsQueue(tmp_path)
    assert queue.peek(NOW + 903) == snapshot
    queue.ack(snapshot["uuid"])

    queue = AnalyticsQueue(tmp_path)
    second = queue.peek(NOW + 903)
    assert second["uuid"] != snapshot["uuid"]
    assert sections(second) == ["section-3"]
    queue.ack(second["uuid"])
    assert AnalyticsQueue(tmp_path).peek(NOW + 1800) is None


def test_sessions_are_separate_and_fifo(tmp_path):
    queue = AnalyticsQueue(tmp_path)
    other = str(UUID(int=101))
    queue.append([event(1), event(2, **{"$session_id": other})], NOW)
    for index, session in enumerate((CONTEXT["$session_id"], other), start=1):
        batch = queue.peek(NOW + 901)
        assert batch["properties"]["$session_id"] == session
        assert sections(batch) == [f"section-{index}"]
        queue.ack(batch["uuid"])
    assert queue.peek(NOW + 901) is None


def test_size_limit_counts_compact_utf8_bytes_and_preserves_overflow(tmp_path):
    queue = AnalyticsQueue(tmp_path)
    # Two fit in UTF-8 but not ASCII-escaped JSON. Three fit only by character count.
    value = "é" * 22_000
    queue.append([event(i, value=value) for i in range(1, 4)], NOW)
    first = queue.peek(NOW)
    assert sections(first) == ["section-1", "section-2"]
    queue.ack(first["uuid"])
    second = queue.peek(NOW + 901)
    assert sections(second) == ["section-3"]
    for batch in (first, second):
        payload = json.dumps(batch, ensure_ascii=False, separators=(",", ":"))
        assert len(payload.encode("utf-8")) <= 128_000
        for item in timeline(batch):
            assert item["properties"]["value"] == value
    queue.ack(second["uuid"])
    assert queue.peek(NOW + 901) is None


def test_clear_removes_in_flight_and_pending_across_restart(tmp_path):
    queue = AnalyticsQueue(tmp_path)
    queue.append([event(1, "operation_failed")], NOW)
    assert queue.peek(NOW) is not None
    queue.append([event(2)], NOW + 1)
    queue.clear()
    assert queue.peek(NOW + 901) is None
    assert AnalyticsQueue(tmp_path).peek(NOW + 901) is None


def test_snapshot_boundaries_and_retention(tmp_path):
    queue = AnalyticsQueue(tmp_path)
    queue.append([event(1, active_themes=["a"]), event(2, active_themes=["b"])], NOW)
    first = queue.peek(NOW)
    assert first["properties"]["active_themes"] == ["a"]
    assert sections(first) == ["section-1"]
    queue.ack(first["uuid"])
    assert queue.peek(NOW + 900)["properties"]["active_themes"] == ["b"]
    assert queue.peek(NOW + RETENTION) is None


def test_disabled_and_closed_queues_do_not_repopulate(tmp_path):
    queue = AnalyticsQueue(tmp_path)
    marker = tmp_path / "analytics-disabled"
    marker.touch()
    with pytest.raises(RuntimeError):
        queue.append([event(1)], NOW)
    marker.unlink()
    queue.closed = True
    with pytest.raises(RuntimeError):
        queue.append([event(2)], NOW)
    assert not queue.path.exists()


def test_ingestion_continues_during_network_wait(tmp_path):
    async def exercise():
        entered = asyncio.Event()
        release = asyncio.Event()
        sent = []

        async def send(batch):
            sent.append(sections(batch[0]))
            entered.set()
            await release.wait()

        sender = BatchSender(tmp_path, send, lambda props: None)
        await sender.enqueue([event(1, "operation_failed")])
        await asyncio.wait_for(entered.wait(), 1)
        await sender.enqueue([event(2), event(3, "operation_failed")])
        release.set()
        await asyncio.wait_for(sender.task, 1)
        assert sent == [["section-1"], ["section-2", "section-3"]]
        sender.close()

    asyncio.run(exercise())


def test_jsonl_keeps_one_line_per_action_and_no_partial_rewrite(tmp_path, monkeypatch):
    queue = AnalyticsQueue(tmp_path)
    queue.append([event(1), event(2)], NOW)
    header, first, second = map(json.loads, queue.active.read_bytes().splitlines())
    assert header["batch"]["properties"]["device_profile"] == CONTEXT["device_profile"]
    assert [first["seq"], second["seq"]] == [1, 2]
    with monkeypatch.context() as patch:
        def interrupted(fd):
            raise OSError("interrupted write")

        patch.setattr(analytics_queue.os, "fsync", interrupted)
        with pytest.raises(OSError):
            queue.append([event(3)], NOW + 1)
    assert sections(AnalyticsQueue(tmp_path).peek(NOW + 900)) == ["section-1", "section-2"]


def test_restart_after_rotation_before_ack_preserves_sequence(tmp_path):
    queue = AnalyticsQueue(tmp_path)
    queue.append([event(1, "operation_failed")], NOW)
    assert not queue.active.exists()
    first = queue.peek(NOW)
    queue = AnalyticsQueue(tmp_path)
    assert queue.peek(NOW) == first
    queue.ack(first["uuid"])
    assert not list(queue.path.glob("*.jsonl"))
    queue = AnalyticsQueue(tmp_path)
    queue.append([event(2)], NOW + 1)
    assert timeline(queue.peek(NOW + 901))[0]["seq"] == 2
    queue.clear()
    assert not queue.path.exists()


def test_damaged_batch_does_not_block_recovery(tmp_path):
    queue = AnalyticsQueue(tmp_path)
    queue.append([event(1, "operation_failed"), event(2, "operation_failed")], NOW)
    first, second = sorted(queue.path.glob("*.jsonl"))
    first.write_bytes(b'{"batch":')
    (queue.path / "active.tmp").write_bytes(b"partial")
    restored = AnalyticsQueue(tmp_path)
    assert sections(restored.peek(NOW + 1)) == ["section-2"]
    assert not first.exists()
    assert second.exists()
    assert not (queue.path / "active.tmp").exists()


@pytest.mark.parametrize("size", [5_000_001, 2048])
def test_invalid_pending_never_evicts_valid_batch(tmp_path, monkeypatch, size):
    queue = AnalyticsQueue(tmp_path)
    queue.append([event(1)], NOW)
    valid = queue.peek(NOW + 900)
    path = queue.path / f"{2:020d}-{int(NOW)}-normal-{UUID(int=2)}.jsonl"
    path.write_bytes(b"x" * size)
    monkeypatch.setattr(analytics_queue, "MAX_PENDING", min(size, 5_000_000))
    assert queue.peek(NOW + 900) == valid
    assert not path.exists()


def test_counter_overflow_recovers_and_opt_out_clears_legacy_overflow(tmp_path):
    queue = AnalyticsQueue(tmp_path)
    queue.append([event(1, "operation_failed")], NOW)
    first = queue.peek(NOW)
    queue.counter.write_bytes(b"9" * 20)
    queue.append([event(2, "operation_failed")], NOW + 1)
    queue.ack(first["uuid"])
    assert timeline(queue.peek(NOW + 1))[0]["seq"] == 2
    legacy = queue.path / f"{10**20}-{int(NOW)}-urgent-{UUID(int=3)}.jsonl"
    legacy.touch()
    queue.clear()
    assert not queue.path.exists()


def test_invalid_files_and_counter_do_not_block_following_batches(tmp_path):
    queue = AnalyticsQueue(tmp_path)
    queue.append([event(1, "operation_failed"), event(2, "operation_failed")], NOW)
    first, _ = sorted(queue.path.glob("*.jsonl"))
    other = tmp_path / "outside"
    other.write_bytes(b"untouched")
    first.unlink()
    first.symlink_to(other)
    queue.active.write_bytes(b"x" * (2 * analytics_queue.MAX_BYTES + 1))
    queue.counter.write_bytes(b"invalid")
    queue.append([event(3, "operation_failed")], NOW + 1)
    second = queue.peek(NOW + 1)
    assert sections(second) == ["section-2"]
    queue.ack(second["uuid"])
    assert timeline(queue.peek(NOW + 1))[0]["seq"] == 3
    assert other.read_bytes() == b"untouched"


def test_permanent_rejection_is_isolated_until_expiry(tmp_path):
    async def exercise():
        seen = []

        async def send(batch):
            seen.extend(sections(batch[0]))
            if len(seen) == 1:
                raise analytics_queue.BatchRejected()

        sender = BatchSender(tmp_path, send, lambda props: None)
        await sender.enqueue([event(1, "operation_failed"), event(2, "operation_failed")])
        await sender.task
        assert seen == ["section-1", "section-2"]
        sender.close()
        queue = AnalyticsQueue(tmp_path)
        now = analytics_queue.time.time()
        assert queue.peek(now) is None
        assert len(list(queue.path.glob("*.rejected"))) == 1
        assert queue.peek(now + RETENTION + 1) is None
        assert not list(queue.path.glob("*.rejected"))

    asyncio.run(exercise())


def test_partial_disk_failure_still_flushes_sealed_batch(tmp_path, monkeypatch):
    import errno

    async def exercise():
        sent = []

        async def send(batch):
            sent.extend(sections(batch[0]))

        sender = BatchSender(tmp_path, send, lambda props: None)
        store = sender.queue._store

        def limited(record):
            if sections(record["batch"]) == ["section-2"]:
                raise OSError(errno.ENOSPC, "disk full")
            store(record)

        monkeypatch.setattr(sender.queue, "_store", limited)
        with pytest.raises(OSError):
            await sender.enqueue([event(1, "operation_failed"), event(2, "operation_failed")])
        await sender.task
        assert sent == ["section-1"]
        sender.close()

    asyncio.run(exercise())


def test_repeated_outages_schedule_backoff_without_new_actions(tmp_path, monkeypatch):
    from unittest.mock import AsyncMock, Mock

    async def exercise():
        clock = Mock()
        clock.time.return_value = NOW
        monkeypatch.setattr(analytics_queue, "time", clock)
        send = AsyncMock(side_effect=[OSError(), OSError(), None])
        sender = BatchSender(tmp_path, send, Mock())
        await sender.enqueue([event(1, "feature_result", outcome="rejected")])
        for delay in (60, 120):
            await sender.task
            assert sender.timer and not sender.timer.cancelled()
            assert sender.retry_after == clock.time() + delay
            clock.time.return_value += delay
            sender.wake()
        await sender.task
        assert send.await_count == 3
        assert sender.timer is None and sender.queue.peek(NOW + 180) is None
        sender.close()

    asyncio.run(exercise())


def test_jsonl_rejects_symlink_directory(tmp_path):
    queue = AnalyticsQueue(tmp_path)
    other = tmp_path / "other"
    other.mkdir()
    queue.path.symlink_to(other)
    with pytest.raises(OSError):
        queue.append([event(1)], NOW)
    queue.clear()
    assert not list(other.iterdir())
