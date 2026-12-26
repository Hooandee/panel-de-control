import asyncio
import json
import logging
import os
import time

import journal
from journal import Journal, JournalHandler, collect, queue_logger_handlers, read_records, trace_calls

DAY = 86_400


def _lines(directory):
    return list(read_records(directory))


def _run(j, *writes):
    j.start()
    for args, kwargs in writes:
        j.write(*args, **kwargs)
    j.stop()


def test_writes_one_json_line_per_record_in_a_daily_file(tmp_path):
    now = 1_790_000_000.0
    j = Journal(str(tmp_path), clock=lambda: now)
    _run(j, (("INFO", "log", "hello"), {"at": now - 5}), (("WARNING", "log", "careful"), {}))
    records = _lines(str(tmp_path))
    assert [(r["l"], r["m"]) for r in records] == [("I", "hello"), ("W", "careful")]
    assert all(os.path.basename(p).startswith("pdc-") for p in j.files())


def test_full_queue_drops_instead_of_blocking(tmp_path):
    j = Journal(str(tmp_path), queue_size=2)
    started = time.monotonic()
    for index in range(50):
        j.write("INFO", "log", f"line {index}")
    assert time.monotonic() - started < 0.5
    assert j.dropped == 48


def test_old_days_and_excess_size_are_deleted(tmp_path):
    now = 1_790_000_000.0
    for days_ago in (10, 3, 2):
        stamp = time.strftime("%Y%m%d", time.localtime(now - days_ago * DAY))
        (tmp_path / f"pdc-{stamp}.jsonl").write_text("x" * 600 + "\n")
    j = Journal(str(tmp_path), retention_days=7, max_total_bytes=1000, clock=lambda: now)
    _run(j, (("INFO", "log", "today"), {"at": now}))
    names = sorted(os.path.basename(p) for p in j.files())
    today = time.strftime("%Y%m%d", time.localtime(now))
    two_days = time.strftime("%Y%m%d", time.localtime(now - 2 * DAY))
    assert names == [f"pdc-{two_days}.jsonl", f"pdc-{today}.jsonl"]


def test_a_failed_call_never_folds_into_a_successful_one(tmp_path):
    j = Journal(str(tmp_path), coalesce_s=1.5, clock=lambda: 200.0)
    _run(
        j,
        (("INFO", "rpc", "set_value"), {"at": 100.0, "a": "[3]"}),
        (("WARNING", "rpc", "set_value"), {"at": 100.0, "a": "[-1]", "r": {"ok": False}}),
        (("INFO", "rpc", "set_value"), {"at": 100.0, "a": "[4]"}),
    )
    assert [(r["a"], r.get("r")) for r in _lines(str(tmp_path))] == [("[3]", None), ("[-1]", {"ok": False}), ("[4]", None)]


def test_no_window_means_no_folding_even_within_one_millisecond(tmp_path):
    j = Journal(str(tmp_path), coalesce_s=0, clock=lambda: 200.0)
    _run(j, *[(("INFO", "rpc", "set_value"), {"at": 100.0, "a": f"[{i}]"}) for i in range(3)])
    assert [r["a"] for r in _lines(str(tmp_path))] == ["[0]", "[1]", "[2]"]


def test_a_full_day_file_continues_in_the_next_segment(tmp_path):
    now = 1_790_000_000.0
    j = Journal(str(tmp_path), max_file_bytes=120, clock=lambda: now)
    _run(j, *[(("INFO", "log", f"line {i}"), {"at": now}) for i in range(6)])
    assert [r["m"] for r in _lines(str(tmp_path))] == [f"line {i}" for i in range(6)]
    assert len(j.files()) > 1


def test_repeated_calls_of_one_action_collapse_into_the_last(tmp_path):
    j = Journal(str(tmp_path), coalesce_s=1.5, clock=lambda: 200.0)
    _run(
        j,
        (("INFO", "rpc", "set_tdp_watts"), {"at": 100.0, "a": "[10]"}),
        (("INFO", "rpc", "set_tdp_watts"), {"at": 100.5, "a": "[12]"}),
        (("INFO", "rpc", "set_tdp_watts"), {"at": 101.0, "a": "[15]"}),
        (("INFO", "rpc", "set_hud_config"), {"at": 101.2, "a": "[{}]"}),
        (("INFO", "rpc", "set_tdp_watts"), {"at": 110.0, "a": "[9]"}),
    )
    calls = [(r["m"], r["a"], r.get("n", 1)) for r in _lines(str(tmp_path))]
    assert calls == [("set_tdp_watts", "[15]", 3), ("set_hud_config", "[{}]", 1), ("set_tdp_watts", "[9]", 1)]


def test_identical_lines_in_a_row_become_one_with_a_count(tmp_path):
    j = Journal(str(tmp_path), clock=lambda: 200.0)
    _run(
        j,
        (("ERROR", "log", "Task was destroyed"), {"at": 100.0}),
        (("ERROR", "log", "Task was destroyed"), {"at": 100.1}),
        (("ERROR", "log", "Task was destroyed"), {"at": 100.2}),
        (("INFO", "log", "other"), {"at": 101.0}),
        (("ERROR", "log", "Task was destroyed"), {"at": 300.0}),
    )
    records = sorted((r["t"], r["m"], r.get("n", 1)) for r in _lines(str(tmp_path)))
    assert records == [
        (100.0, "Task was destroyed", 1),
        (100.1, "Task was destroyed", 2),
        (101.0, "other", 1),
        (300.0, "Task was destroyed", 1),
    ]


def test_a_loop_of_alternating_lines_is_folded_with_counts(tmp_path):
    j = Journal(str(tmp_path), clock=lambda: 1000.0)
    cycle = ["external_write", "confirm_again", "apply"]
    writes = []
    for step in range(30):
        writes.append((("WARNING", "log", cycle[step % 3]), {"at": 900.0 + step}))
    _run(j, *writes)
    records = _lines(str(tmp_path))
    assert len(records) == 6
    assert sum(r.get("n", 1) for r in records) == 30


def test_a_long_loop_reports_its_count_every_minute(tmp_path):
    now = [0.0]
    j = Journal(str(tmp_path), clock=lambda: now[0])
    j.start()
    for step in range(300):
        now[0] = 1000.0 + step
        j.write("WARNING", "log", ("external_write", "apply")[step % 2], at=now[0])
    j.stop()
    records = _lines(str(tmp_path))
    assert sum(r.get("n", 1) for r in records) == 300
    assert 8 <= len(records) <= 14


def test_session_and_state_snapshots_are_never_folded(tmp_path):
    j = Journal(str(tmp_path), clock=lambda: 200.0)
    _run(j, *[(("INFO", "session", "start"), {"at": 100.0 + i}) for i in range(3)])
    assert len(_lines(str(tmp_path))) == 3


def test_collect_sends_the_last_day_whole_and_only_key_records_before(tmp_path):
    now = 1_790_000_000.0
    j = Journal(str(tmp_path), clock=lambda: now)
    _run(
        j,
        (("INFO", "log", "Audio transition {}"), {"at": now - 3 * DAY}),
        (("INFO", "log", 'TDP transition {"requested":{"pl1":7}}'), {"at": now - 3 * DAY + 1}),
        (("WARNING", "log", "fan write failed"), {"at": now - 2 * DAY}),
        (("INFO", "rpc", "set_tdp_watts"), {"at": now - 2 * DAY + 5, "a": "[7]"}),
        (("INFO", "log", "Audio transition {}"), {"at": now - 60}),
    )
    bundle = collect(str(tmp_path), now=now)
    assert [r["m"] for r in bundle["older"]] == [
        'TDP transition {"requested":{"pl1":7}}', "fan write failed", "set_tdp_watts",
    ]
    assert [r["m"] for r in bundle["recent"]] == ["Audio transition {}"]


def test_summary_condenses_each_session():
    from journal import summarize

    records = [
        {"t": 10, "s": "session", "m": "start", "version": "0.59.0"},
        {"t": 11, "s": "context", "m": "snapshot", "rivals": [{"name": "PowerTools"}]},
        {"t": 12, "s": "state", "m": "start", "game": 1850570, "tdp_w": 40, "cpu_c": 99},
        {"t": 13, "s": "state", "m": "tdp", "game": 1850570, "tdp_w": 7, "cpu_c": 100},
        {"t": 14, "s": "tdp", "m": "external_write", "n": 2},
        {"t": 15, "s": "rpc", "m": "set_tdp_watts", "n": 3},
        {"t": 15.5, "s": "rpc", "m": "load_theme_extension", "auto": True},
        {"t": 15.6, "s": "rpc", "m": "ignored"},
        {"t": 16, "l": "W", "s": "log", "m": "fan write failed"},
        {"t": 17, "l": "W", "s": "log", "m": "fan write failed", "n": 4, "last": 30},
        {"t": 40, "s": "session", "m": "stop"},
        {"t": 50, "s": "session", "m": "start", "version": "0.59.0"},
    ]
    first, second = summarize(records)
    assert first["games"] == [1850570] and first["tdp_w"] == [7, 40] and first["max_temp_c"] == 100
    assert first["rivals"] == ["PowerTools"] and first["external_writes"] == 2 and first["actions"] == 3
    assert first["problems"] == [{"level": "W", "message": "fan write failed", "count": 5}]
    assert first["stopped"] is True and first["state_changes"] == {"start": 1, "tdp": 1}
    assert first["ignored"] == 1 and first["last_line"] == 40
    assert second["start"] == 50 and "stopped" not in second
    assert second["rivals"] == ["PowerTools"]


def test_summary_keeps_why_a_ui_action_failed():
    """PDC-UE8M: 23 failed launch option writes were summarized as a bare "launch" with no reason."""
    from journal import summarize

    detail = '{"appid":3612695561,"owner":"mako","reason":"write_unconfirmed","preservedEnv":0}'
    records = [{"t": 10, "s": "session", "m": "start"},
               *({"t": 11 + i, "l": "W", "s": "ui", "m": "launch", "area": "upscalers", "detail": detail, "ok": False} for i in range(3)),
               {"t": 20, "l": "W", "s": "ui", "m": "set_options", "area": "launch", "detail": "not json", "ok": False}]
    (session,) = summarize(records)
    assert session["problems"] == [
        {"level": "W", "message": "upscalers.launch owner=mako reason=write_unconfirmed", "count": 3},
        {"level": "W", "message": "launch.set_options", "count": 1},
    ]


def test_collect_keeps_the_newest_records_within_budget(tmp_path):
    now = 1_790_000_000.0
    j = Journal(str(tmp_path), clock=lambda: now)
    _run(j, *[(("INFO", "log", f"line {i:03d}"), {"at": now - 100 + i}) for i in range(100)])
    bundle = collect(str(tmp_path), now=now, recent_bytes=200)
    assert bundle["recent"][-1]["m"] == "line 099"
    assert bundle["recent_omitted"] == 100 - len(bundle["recent"])


def test_handler_copies_log_records_with_tracebacks(tmp_path):
    j = Journal(str(tmp_path))
    j.start()
    handler = JournalHandler(j)
    handler.emit(logging.makeLogRecord({"name": "root", "levelname": "INFO", "msg": "loaded %s", "args": ("v1",)}))
    try:
        raise ValueError("boom")
    except ValueError:
        import sys
        handler.emit(logging.makeLogRecord({"name": "root", "levelname": "ERROR", "msg": "failed", "exc_info": sys.exc_info()}))
    j.stop()
    records = _lines(str(tmp_path))
    assert (records[0]["s"], records[0]["m"]) == ("log", "loaded v1")
    assert records[1]["l"] == "E" and "ValueError: boom" in records[1]["m"]


def test_queued_handlers_keep_writing_and_are_restored(tmp_path):
    logger = logging.getLogger("pdc-test-queue")
    logger.propagate = False
    logger.setLevel(logging.INFO)
    target = logging.FileHandler(str(tmp_path / "decky.log"))
    logger.addHandler(target)
    restore = queue_logger_handlers(logger)
    assert target not in logger.handlers
    logger.info("through the queue")
    restore()
    assert logger.handlers == [target]
    target.close()
    logger.removeHandler(target)
    assert "through the queue" in (tmp_path / "decky.log").read_text()


def test_traced_calls_record_arguments_and_failures(tmp_path):
    class Plugin:
        async def set_tdp_watts(self, watts):
            return {"ok": False, "detail": "stale-generation", "requested_w": watts, "applied_w": 15}

        async def set_value(self, value):
            return {"ok": value > 0, "error": "negative"}

        async def submit_report(self, text):
            return {"ok": True}

        async def get_value(self):
            return 1

        async def explode(self):
            raise RuntimeError("no")

        async def apply_all(self):
            return await self.set_value(5)

    trace_calls(Plugin, hidden_arguments=frozenset({"submit_report"}))
    j = Journal(str(tmp_path), coalesce_s=0)
    j.start()
    journal.active = j
    plugin = Plugin()
    try:
        asyncio.run(plugin.set_value(3))
        asyncio.run(plugin.set_value(-1))
        asyncio.run(plugin.set_tdp_watts(15))
        asyncio.run(plugin.submit_report("private words"))
        asyncio.run(plugin.get_value())
        asyncio.run(plugin.apply_all())
        try:
            asyncio.run(plugin.explode())
        except RuntimeError:
            pass
    finally:
        journal.active = None
        j.stop()
    records = _lines(str(tmp_path))
    assert [(r["m"], r.get("a"), r.get("r")) for r in records] == [
        ("set_value", "[3]", None),
        ("set_value", "[-1]", {"ok": False, "error": '"negative"'}),
        ("set_tdp_watts", "[15]", {
            "ok": False, "error": '"stale-generation"', "requested_w": 15, "applied_w": 15,
        }),
        ("submit_report", None, None),
        ("apply_all", "[]", None),
        ("explode", "[]", records[-1]["r"]),
    ]
    assert "private words" not in json.dumps(records)


def test_reads_through_a_mixed_call_stay_out_of_the_journal(tmp_path):
    class Plugin:
        async def kiosk_steam(self, action, args=None):
            return {"ok": True}

    trace_calls(Plugin, untraced_when={"kiosk_steam": lambda args: bool(args) and args[0] == "snapshot"})
    j = Journal(str(tmp_path), coalesce_s=0)
    j.start()
    journal.active = j
    try:
        for _ in range(5):
            asyncio.run(Plugin().kiosk_steam("snapshot", []))
        asyncio.run(Plugin().kiosk_steam("screenshot", []))
    finally:
        journal.active = None
        j.stop()
    assert [(r["m"], r.get("a")) for r in _lines(str(tmp_path))] == [("kiosk_steam", '["screenshot",[]]')]


def test_watchdog_reports_a_stuck_loop_once_and_its_recovery(tmp_path):
    from journal import LoopWatchdog

    now = [100.0]
    j = Journal(str(tmp_path), clock=lambda: 1_790_000_000.0)
    j.start()
    signals = []
    dog = LoopWatchdog(j, limit_s=3.0, clock=lambda: now[0], signal=signals.append)
    now[0] = 101.0
    dog.check()
    now[0] = 104.5
    dog.check()
    now[0] = 106.0
    dog.check()
    dog._last_beat = 106.0
    dog.check()
    j.stop()
    records = [(r["s"], r["m"]) for r in _lines(str(tmp_path))]
    assert records == [("loop", "blocked"), ("loop", "recovered")]
    assert signals == ["loop_blocked", "loop_recovered"]


def test_watchdog_ignores_a_suspend_but_not_a_loop_still_stuck_after_it(tmp_path):
    from journal import LoopWatchdog

    now, suspended, signals = [100.0], [50.0], []
    j = Journal(str(tmp_path), clock=lambda: 1_790_000_000.0)
    dog = LoopWatchdog(j, limit_s=3.0, clock=lambda: now[0], signal=signals.append, suspended=lambda: suspended[0])
    now[0], suspended[0] = 103.5, 59379.8
    dog.check()
    now[0] = 104.0
    dog.check()
    assert signals == []
    now[0] = 106.6
    dog.check()
    assert signals == ["loop_blocked"]


def test_watchdog_names_the_thread_working_while_the_loop_is_stuck(tmp_path):
    import threading

    from journal import LoopWatchdog

    now = [100.0]
    j = Journal(str(tmp_path), clock=lambda: 1_790_000_000.0)
    j.start()
    dog = LoopWatchdog(j, limit_s=3.0, clock=lambda: now[0])
    stop = [False]
    started = threading.Event()

    def walk_game_folder():
        started.set()
        while not stop[0]:
            sum(range(1000))

    worker = threading.Thread(target=walk_game_folder, name="upscalers_0")
    worker.start()
    started.wait()
    try:
        now[0] = 104.0
        dog.check()
    finally:
        stop[0] = True
        worker.join()
        j.stop()
    blocked = _lines(str(tmp_path))[0]
    assert blocked["m"] == "blocked"
    assert any(line.startswith("upscalers_0: ") and "walk_game_folder" in line for line in blocked["busy"])


def test_transitions_are_stored_structured_without_fixed_values(tmp_path):
    import logging as logging_module

    j = Journal(str(tmp_path))
    j.start()
    handler = JournalHandler(j)
    payload = (
        '{"action":"apply","at":12.5,"generation":3,"failures":0,"target_reasons":{},'
        '"observation":{"surfaces":{"x":{"pl1":{"applied":7,"min":5,"max":33}}}},'
        '"requested":{"pl1":7},"rollback":{"attempted":false,"ok":null},"write":null}'
    )
    handler.emit(logging_module.makeLogRecord({"name": "root", "levelname": "INFO", "msg": "TDP transition %s", "args": (payload,)}))
    j.stop()
    record = _lines(str(tmp_path))[0]
    assert record["m"] == "TDP transition"
    assert record["e"] == {
        "action": "apply",
        "failures": 0,
        "observation": {"surfaces": {"x": {"pl1": {"applied": 7}}}},
        "requested": {"pl1": 7},
    }


def test_problems_differing_only_in_numbers_are_one_entry():
    from journal import summarize

    records = [
        {"t": 1, "s": "session", "m": "start"},
        {"t": 2, "l": "W", "s": "log", "m": "TDP transition", "e": {"action": "blocked", "status": "unverifiable"}},
        {"t": 3, "l": "W", "s": "log", "m": "TDP transition", "e": {"action": "blocked", "status": "unverifiable"}},
        {"t": 4, "l": "W", "s": "log", "m": "fan write failed after 120 ms"},
        {"t": 5, "l": "W", "s": "log", "m": "fan write failed after 340 ms"},
    ]
    problems = summarize(records)[0]["problems"]
    assert [(p["message"], p["count"]) for p in problems] == [
        ("TDP transition blocked unverifiable", 2),
        ("fan write failed after # ms", 2),
    ]


def test_last_record_finds_the_newest_line_of_a_source(tmp_path):
    from journal import last_record

    now = 1_790_000_000.0
    j = Journal(str(tmp_path), clock=lambda: now)
    _run(
        j,
        (("INFO", "sections", "applied"), {"at": now - 10, "sections": {"a": 1}}),
        (("INFO", "log", "x"), {"at": now - 5}),
        (("INFO", "sections", "applied"), {"at": now - 2, "sections": {"a": 2}}),
    )
    assert last_record(str(tmp_path), "sections")["sections"] == {"a": 2}
    assert last_record(str(tmp_path), "context") is None


def test_long_arguments_keep_what_changed():
    from journal import _summary

    model = {
        "enabled": True,
        "layout": "horizontal",
        "position": "top-left",
        "items": [{"kind": "metric", "id": name} for name in ("fps", "gpu", "cpu", "ram", "battery", "time")],
        "colors": {f"c{i}": "ffffff" for i in range(20)},
        "background": {"alpha": 0.5, "roundCorners": True},
    }
    text = _summary([model])
    assert len(text) <= 400
    assert '"layout":"horizontal"' in text and '"time"' in text


def test_merged_sections_lays_changes_over_the_days_snapshot(tmp_path):
    from journal import merged_sections

    now = 1_790_000_000.0
    j = Journal(str(tmp_path), clock=lambda: now)
    _run(
        j,
        (("INFO", "sections", "snapshot"), {"at": now - 30, "sections": {"hud": {"layout": "vertical"}, "fans": {"preset": "auto"}}}),
        (("INFO", "sections", "changed"), {"at": now - 20, "sections": {"hud": {"layout": "horizontal"}}}),
    )
    merged = merged_sections(str(tmp_path))
    assert merged["sections"] == {"hud": {"layout": "horizontal"}, "fans": {"preset": "auto"}}
    assert merged["t"] == now - 20


def test_fields_named_like_the_record_never_break_a_write(tmp_path):
    j = Journal(str(tmp_path))
    j.start()
    j.write("WARNING", "controller", "remap_refused", source="LeftPaddle1", m="ignored", t="x")
    j.stop()
    record = _lines(str(tmp_path))[0]
    assert (record["s"], record["m"], record["source"]) == ("controller", "remap_refused", "LeftPaddle1")
    assert j.write_failures == 0


def test_a_raising_call_records_where_it_failed(tmp_path):
    class Plugin:
        async def explode(self):
            raise RuntimeError("no watts")

    trace_calls(Plugin)
    j = Journal(str(tmp_path))
    j.start()
    journal.active = j
    try:
        asyncio.run(Plugin().explode())
    except RuntimeError:
        pass
    finally:
        journal.active = None
        j.stop()
    failure = _lines(str(tmp_path))[0]["r"]
    assert failure["raised"] == "RuntimeError" and failure["message"] == "no watts"
    assert "test_journal.py" in failure["where"] and "explode" in failure["where"]


def test_auto_tdp_transitions_are_structured_too():
    from journal import compact_transition

    name, event = compact_transition('Auto-TDP transition {"setpoint":9,"fps":61.5,"target_fps":40}')
    assert name == "Auto-TDP transition" and event == {"setpoint": 9, "fps": 61.5, "target_fps": 40}


def test_a_failed_hardware_write_is_recorded_with_its_os_error(tmp_path):
    import sysfs

    j = Journal(str(tmp_path / "diary"))
    j.start()
    journal.active = j
    try:
        assert sysfs.write_str(str(tmp_path), 15) is False
    finally:
        journal.active = None
        j.stop()
    record = _lines(str(tmp_path / "diary"))[0]
    assert (record["s"], record["m"], record["error"]) == ("hw", "write_failed", "EISDIR")
    assert record["target"] == str(tmp_path) and record["value"] == "15"
    assert record["by"] == "test_journal.py:test_a_failed_hardware_write_is_recorded_with_its_os_error"
