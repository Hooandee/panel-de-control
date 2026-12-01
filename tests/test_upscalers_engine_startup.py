import asyncio
from types import SimpleNamespace

from test_tdp_guard_rpc import plugin  # noqa: F401


def service(v5, v4, states):
    calls = []

    def refresh(engine, apply):
        calls.append((engine, apply))
        item = states[engine].pop(0)
        state, _, code = item.partition(":")
        return {"state": state, **({"code": code} if code else {})}

    return calls, SimpleNamespace(
        mako=SimpleNamespace(status=lambda: {"installed": v4, "v5": {"installed": v5}}),
        refresh_engine=refresh,
        engine_game_running=lambda: False,
    )


def run(plugin, monkeypatch, fake):
    import main

    sleeps = []

    async def sleep(seconds):
        sleeps.append(seconds)

    plugin._upscaler_service = fake
    monkeypatch.setattr(main.asyncio, "sleep", sleep)
    asyncio.run(plugin._engine_update_loop())
    return sleeps


def test_startup_refreshes_only_installed_lines(plugin, monkeypatch):
    calls, fake = service(True, False, {"mako5": ["updated"], "mako": ["updated"]})
    run(plugin, monkeypatch, fake)
    assert calls == [("mako5", True)]


def test_deferred_retries_and_updated_stops(plugin, monkeypatch):
    calls, fake = service(True, True, {"mako5": ["deferred", "deferred", "updated"], "mako": ["current"]})
    sleeps = run(plugin, monkeypatch, fake)
    assert calls == [("mako5", True), ("mako", True), ("mako5", True), ("mako5", True)]
    assert sleeps == [60, 600, 600]


def test_running_game_defers_without_refreshing(plugin, monkeypatch):
    calls, fake = service(True, False, {"mako5": ["updated"]})
    running = [True, False]
    fake.engine_game_running = lambda: running.pop(0)
    sleeps = run(plugin, monkeypatch, fake)
    assert calls == [("mako5", True)]
    assert sleeps == [60, 600]


def test_failed_retries_with_same_cadence(plugin, monkeypatch):
    calls, fake = service(True, False, {"mako5": ["failed:engine_network", "updated"]})
    sleeps = run(plugin, monkeypatch, fake)
    assert calls == [("mako5", True), ("mako5", True)]
    assert sleeps == [60, 600]


def test_unexpected_failure_code_stops_retrying(plugin, monkeypatch):
    calls, fake = service(True, False, {"mako5": ["failed:engine_check_failed", "updated"]})
    sleeps = run(plugin, monkeypatch, fake)
    assert calls == [("mako5", True)]
    assert sleeps == [60]


def test_failed_with_non_network_code_stops_retrying(plugin, monkeypatch):
    calls, fake = service(True, False, {"mako5": ["failed:engine_checksum", "updated"]})
    sleeps = run(plugin, monkeypatch, fake)
    assert calls == [("mako5", True)]
    assert sleeps == [60]
