from __future__ import annotations

import asyncio
import errno
import json
import math
import os
import re
import stat
import time
import uuid
from functools import cache
from pathlib import Path
from threading import Lock


INTERVAL = 900
MAX_BYTES = 128000
MAX_PENDING = 5_000_000
RETENTION = 7 * 86400
COMMON = frozenset((
    "distinct_id", "support_ref", "app_version", "environment", "product", "platform",
    "device_profile", "schema_version", "$session_id", "$process_person_profile",
    "$geoip_disable", "$ip", "active_themes", "active_theme_versions", "installed_themes",
    "os_name", "os_version", "os_build",
))
_LOCK = Lock()
_MAX_SEQUENCE = 2**53 - 1
_READY = re.compile(r"[0-9]{20,21}-[0-9]+-(?:normal|urgent)-[0-9a-f-]{36}\.(?:jsonl|rejected)")


class BatchRejected(OSError):
    pass


def _encode(data):
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


@cache
def analytics_contract():
    contract = Path(__file__).resolve().parents[1] / "shared/contracts/analytics/v1.json"
    return json.loads(contract.read_text(encoding="utf-8"))


def _urgent(event):
    return (event["event"].endswith("_failed") or event["event"] == "product_issue"
            or event["properties"].get("signal") == "panel_update_staged"
            or event["properties"].get("outcome") in analytics_contract()["urgent_feature_outcomes"])


def _sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _replace(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.unlink(missing_ok=True)
    try:
        with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
        _sync_directory(path.parent)
    finally:
        temporary.unlink(missing_ok=True)


def _read(path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("invalid analytics entry")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 2 * MAX_BYTES:
            raise ValueError("unsafe analytics file")
        return stream.read()


def _discard(path):
    try:
        if stat.S_ISDIR(path.lstat().st_mode):
            path.rmdir()
        else:
            path.unlink()
    except OSError as exc:
        if exc.errno not in (errno.ENOENT, errno.ENOTEMPTY):
            raise


def _timeline(record):
    return record["batch"]["properties"]["timeline"]


def _context(props):
    return {k: v for k, v in props.items() if k in COMMON}


def _new_batch(event, now):
    fields = {**_context(event["properties"]), "batch_version": 1, "timeline": []}
    batch = {"event": "telemetry_batch", "uuid": str(uuid.uuid4()),
             "timestamp": event["timestamp"], "properties": fields}
    return {"created": now, "urgent": False, "batch": batch}


def _append_action(record, event, seq, content_bytes):
    batch = record["batch"]
    fields = batch["properties"]
    props = event["properties"]
    if _context(fields) != _context(props):
        return None
    detail = {k: v for k, v in props.items() if k not in COMMON and k != "$set"}
    action = {"seq": seq, "timestamp": event["timestamp"], "event": event["event"], "properties": detail}
    timeline = fields["timeline"]
    header = {**fields, "timeline": [], "event_count": len(timeline) + 1}
    if "$set" in props:
        header["$set"] = props["$set"]
    size = content_bytes + int(bool(timeline)) + len(_encode(action))
    if len(_encode({**batch, "properties": header})) + size > MAX_BYTES:
        return None
    timeline.append(action)
    batch["properties"] = {**header, "timeline": timeline}
    record["urgent"] = _urgent(event)
    return size


def _filename(record):
    batch = record["batch"]
    last = _timeline(record)[-1]["seq"]
    priority = "urgent" if record["urgent"] else "normal"
    return f'{last:020d}-{int(record["created"])}-{priority}-{batch["uuid"]}.jsonl'


def _load(path, validate):
    try:
        lines = _read(path).splitlines()
        header = json.loads(lines[0])
        batch = header["batch"]
        props = batch["properties"]
        actions = [json.loads(line) for line in lines[1:]]
        if (not actions or props["event_count"] != len(actions) or props["batch_version"] != 1
                or batch["event"] != "telemetry_batch" or type(header["urgent"]) is not bool
                or not math.isfinite(header["created"]) or header["created"] < 0
                or str(uuid.UUID(str(batch["uuid"]))) != batch["uuid"]
                or any(type(a["seq"]) is not int or not 0 < a["seq"] <= _MAX_SEQUENCE
                       or not isinstance(a["properties"], dict) for a in actions)):
            raise ValueError("invalid telemetry batch")
        props["timeline"] = actions
        if path.name != "active.jsonl" and path.with_suffix(".jsonl").name != _filename(header):
            raise ValueError("invalid batch filename")
        if any(a["seq"] >= b["seq"] for a, b in zip(actions, actions[1:])):
            raise ValueError("unordered telemetry batch")
        if len(_encode(batch)) > MAX_BYTES or (validate is not None and not validate(batch)):
            raise ValueError("invalid telemetry payload")
        return header
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, RecursionError):
        _discard(path)
        return None


class AnalyticsQueue:
    def __init__(self, directory: Path):
        self.path = directory / "analytics-queue"
        self.active = self.path / "active.jsonl"
        self.counter = self.path / "sequence"
        self.validate = None
        self.closed = False

    def _check(self):
        if self.closed or os.path.lexists(self.path.parent / "analytics-disabled"):
            raise RuntimeError("analytics disabled")
        self.path.mkdir(mode=0o700, exist_ok=True)
        if not stat.S_ISDIR(self.path.lstat().st_mode):
            raise OSError("unsafe analytics directory")
        for name in ("active.tmp", "sequence.tmp"):
            _discard(self.path / name)

    def clear(self):
        with _LOCK:
            if self.path.is_symlink() or not self.path.exists():
                return
            failure = None
            for path in self.path.iterdir():
                if path.name in ("sequence", "sequence.tmp", "active.tmp", "active.jsonl") or _READY.fullmatch(path.name):
                    try:
                        _discard(path)
                    except OSError as exc:
                        failure = exc
            if failure:
                raise failure
            _sync_directory(self.path)
            if not any(self.path.iterdir()):
                self.path.rmdir()
                _sync_directory(self.path.parent)

    def _pending(self):
        return sorted(p for p in self.path.iterdir()
                      if _READY.fullmatch(p.name) and not stat.S_ISDIR(p.lstat().st_mode))

    def _last_sequence(self, required):
        try:
            raw = _read(self.counter)
            if re.fullmatch(rb"[0-9]{1,16}", raw) and int(raw) <= _MAX_SEQUENCE - required:
                return int(raw)
        except (FileNotFoundError, ValueError):
            pass
        _discard(self.counter)
        for path in reversed(self._pending()):
            record = _load(path, self.validate)
            if record and _timeline(record)[-1]["seq"] <= _MAX_SEQUENCE - required:
                return _timeline(record)[-1]["seq"]
        return 0

    def _seal(self, record):
        last = _timeline(record)[-1]["seq"]
        _replace(self.counter, str(last).encode())
        self.active.replace(self.path / _filename(record))
        _sync_directory(self.path)

    def _current(self, now):
        try:
            record = _load(self.active, self.validate)
        except FileNotFoundError:
            return None
        if record is None:
            return None
        if record["urgent"] or not 0 <= now - record["created"] < INTERVAL:
            self._seal(record)
            return None
        return record

    def _store(self, record):
        batch = record["batch"]
        fields = batch["properties"]
        header = {k: v for k, v in fields.items() if k != "timeline"}
        lines = [_encode({**record, "batch": {**batch, "properties": header}})]
        lines.extend(_encode(item) for item in fields["timeline"])
        _replace(self.active, b"\n".join(lines) + b"\n")

    def _prune(self, now):
        total = self.active.stat().st_size if self.active.exists() else 0
        retained = []
        for path in self._pending():
            if int(path.name.split("-")[1]) <= now - RETENTION:
                path.unlink()
                continue
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 2 * MAX_BYTES:
                _discard(path)
                continue
            size = info.st_size
            total += size
            retained.append((path.suffix != ".rejected" and "-urgent-" in path.name, path, size))
        if total <= MAX_PENDING:
            return
        valid = []
        for item in retained:
            _, path, size = item
            if _load(path, self.validate) is None:
                total -= size
            else:
                valid.append(item)
        for _, path, size in sorted(valid):
            if total <= MAX_PENDING:
                break
            path.unlink()
            total -= size

    def append(self, events: list, now: float):
        with _LOCK:
            self._check()
            record = self._current(now)
            if record and _timeline(record)[-1]["seq"] > _MAX_SEQUENCE - len(events):
                self._seal(record)
                record = None
            seq = _timeline(record)[-1]["seq"] if record else self._last_sequence(len(events))
            size = len(_encode(_timeline(record))) - 2 if record else 0
            for index, event in enumerate(events, seq + 1):
                updated = _append_action(record, event, index, size) if record else None
                if updated is None:
                    if record:
                        if index > seq + 1:
                            self._store(record)
                        self._seal(record)
                    record = _new_batch(event, now)
                    updated = _append_action(record, event, index, 0)
                    if updated is None:
                        raise ValueError("oversized analytics action")
                size = updated
                if record["urgent"]:
                    self._store(record)
                    self._seal(record)
                    record = None
            if record:
                self._store(record)
            self._prune(now)

    def next_delivery(self, now: float):
        with _LOCK:
            self._check()
            current = self._current(now)
            self._prune(now)
            for path in self._pending():
                if path.suffix == ".rejected":
                    continue
                record = _load(path, self.validate)
                if record:
                    return record["batch"], 0
            return None, current["created"] + INTERVAL - now if current else None

    def peek(self, now: float):
        return self.next_delivery(now)[0]

    def ack(self, uid: str, rejected=False):
        with _LOCK:
            self._check()
            for path in self._pending():
                if path.name.endswith(f"-{uid}.jsonl"):
                    if rejected:
                        path.replace(path.with_suffix(".rejected"))
                    else:
                        path.unlink()
                    _sync_directory(self.path)
                    break


class BatchSender:
    def __init__(self, directory, send, delivered):
        self.queue = AnalyticsQueue(directory)
        self.send = send
        self.delivered = delivered
        self.timer = None
        self.task = None
        self.retry_after = 0
        self.backoff = 60
        self.pending = False

    async def enqueue(self, events):
        try:
            await asyncio.to_thread(self.queue.append, events, time.time())
        finally:
            self.wake()

    def wake(self):
        if self.queue.closed:
            return
        if self.task:
            self.pending = True
            return
        if self.timer:
            self.timer.cancel()
            self.timer = None
        self.task = asyncio.create_task(self._flush())

    async def _drain(self):
        while not self.queue.closed:
            delay = self.retry_after - time.time()
            if delay > 0:
                return delay
            event, delay = await asyncio.to_thread(self.queue.next_delivery, time.time())
            if not event:
                return delay
            try:
                await self.send([event])
            except BatchRejected:
                await asyncio.to_thread(self.queue.ack, event["uuid"], rejected=True)
            else:
                await asyncio.to_thread(self.queue.ack, event["uuid"])
                self.delivered(event["properties"])
            self.retry_after = 0
            self.backoff = 60

    async def _flush(self):
        self.pending = False
        try:
            delay = await self._drain()
        except Exception:
            delay = self.backoff
            self.retry_after = time.time() + delay
            self.backoff = min(INTERVAL, delay * 2)
        finally:
            self.task = None
        if self.pending:
            self.wake()
        elif delay is not None and not self.queue.closed:
            self.timer = asyncio.get_running_loop().call_later(delay, self.wake)

    def close(self):
        self.queue.closed = True
        if self.timer:
            self.timer.cancel()
        if self.task:
            self.task.cancel()
