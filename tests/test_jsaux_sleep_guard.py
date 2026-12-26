import json
import threading
import time

import pytest

from accessories.jsaux_pixel import runtime, sleep_guard


def _signal(sleeping):
    return json.dumps({"type": "signal", "member": "PrepareForSleep",
                       "payload": {"type": "b", "data": [sleeping]}})


def _until(condition):
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "condition not reached"
        time.sleep(0.01)


@pytest.fixture
def machine(tmp_path):
    """Stand-ins for busctl and systemd-inhibit: real processes, driven through files."""
    feed, held = tmp_path / "feed", tmp_path / "held"
    feed.touch()
    inhibit = tmp_path / "inhibit"
    inhibit.write_text(f'#!/bin/sh\ntouch "{held}"\n"$@"\nrm "{held}"\n')
    inhibit.chmod(0o755)

    def emit(sleeping):
        with feed.open("a") as out:
            out.write(_signal(sleeping) + "\n")

    return {"monitor": ("tail", "-n", "+1", "-f", str(feed)), "inhibit": (str(inhibit),)}, emit, held


def test_the_machine_waits_for_the_panel_before_sleeping(machine):
    commands, emit, held = machine
    finish, events = threading.Event(), []

    def suspend():
        events.append("suspend")
        finish.wait(5)

    guard = sleep_guard.SleepGuard(suspend=suspend, resume=lambda: events.append("resume"),
                                   log=lambda *a, **k: None, **commands)
    guard.start()
    try:
        _until(held.exists)
        emit(True)
        _until(lambda: events == ["suspend"])
        assert held.exists()
        finish.set()
        _until(lambda: not held.exists())
        emit(False)
        _until(lambda: events == ["suspend", "resume"] and held.exists())
    finally:
        finish.set()
        guard.stop()
    assert not held.exists()


def test_a_failure_in_the_panel_never_holds_the_sleep(machine):
    commands, emit, held = machine

    def broken():
        raise RuntimeError("panel")

    guard = sleep_guard.SleepGuard(suspend=broken, resume=lambda: None, log=lambda *a, **k: None, **commands)
    guard.start()
    try:
        _until(held.exists)
        emit(True)
        _until(lambda: not held.exists())
    finally:
        guard.stop()


def test_without_logind_it_reports_once_and_stops_cleanly():
    logged = []
    guard = sleep_guard.SleepGuard(suspend=lambda: None, resume=lambda: None, retry_s=0.01,
                                   log=lambda level, message, **f: logged.append((level, message)),
                                   monitor=("pdc-no-such-tool",), inhibit=("env",))
    guard.start()
    time.sleep(0.2)
    guard.stop()
    assert logged == [("WARNING", "sleep_guard")]


def test_a_sleep_steam_never_announced_reaches_the_panel(tmp_path, monkeypatch, machine):
    commands, emit, held = machine
    monkeypatch.setattr(runtime, "SleepGuard", lambda **kw: sleep_guard.SleepGuard(**kw, **commands), raising=False)
    rt = runtime.Runtime(settings_dir=tmp_path / "s", device_key="steam_machine", log=lambda *a, **k: None,
                         find_panel=lambda: None, system_stopping=lambda: False)
    rt.start()
    try:
        _until(held.exists)
        emit(True)
        _until(lambda: rt.service.state()["suspended"])
        _until(lambda: not held.exists())
        emit(False)
        _until(lambda: not rt.service.state()["suspended"])
    finally:
        rt.stop()


@pytest.mark.parametrize("line", (b"", b"noise", b"[]", b'{"member":"PrepareForSleep"}',
                                  b'{"member":"PrepareForShutdown","payload":{"data":[true]}}'))
def test_other_output_is_not_a_sleep(line):
    assert sleep_guard.sleeping_from(line) is None
