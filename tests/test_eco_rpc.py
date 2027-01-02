"""RPC-level tests for download mode (eco): override + restore + manual clear."""
import asyncio
import importlib
import sys
import threading
import types


class _FakeToggle:
    def __init__(self, supported=True, on=True):
        self.supported = supported
        self._on = on

    def enabled(self):
        return self._on if self.supported else False

    def set(self, enabled):
        if not self.supported:
            return False
        self._on = bool(enabled)
        return True


def _make_plugin(tmp_path, monkeypatch, boost=None):
    fake_decky = types.ModuleType("decky")
    fake_decky.DECKY_PLUGIN_SETTINGS_DIR = str(tmp_path)
    fake_decky.DECKY_USER = "deck"
    fake_decky.logger = types.SimpleNamespace(
        info=lambda *a, **k: None, warning=lambda *a, **k: None, error=lambda *a, **k: None
    )
    monkeypatch.setitem(sys.modules, "decky", fake_decky)

    import tdp.factory as factory
    from tdp.types import TdpLimits, TdpResult

    class _FakeBackend:
        tells_power, withholds_reading, partial_read = True, False, False
        told_rails = {}
        can_hold = staticmethod(lambda rails: True)
        supported = True
        supports_levels = True
        name = "fake"

        def factory_power(self):
            return None

        def machine_power_known(self):
            return True

        def read_profile(self):
            return None

        def get_limits(self):
            return TdpLimits(min_w=5, default_w=15, max_w=20, max_ac_w=20)

        def level_limits(self):
            return {}

        def set_tdp(self, w, ac):
            return TdpResult(w, w, True, "")

        def set_levels(self, pl1, pl2, pl3, ac):
            return TdpResult(pl1, pl1, True, "")

        def read_applied(self):
            return 15

    monkeypatch.setattr(factory, "select_backend", lambda device, **kw: _FakeBackend())
    import lifecycle
    monkeypatch.setattr(lifecycle, "read_on_ac", lambda root="/": False)
    main = importlib.reload(importlib.import_module("main"))
    monkeypatch.setattr(main, "read_on_ac", lambda root="/": False, raising=False)

    if boost is not None:
        original_init = main.Plugin._init

        def patched_init(self):
            original_init(self)
            self._boost = boost

        monkeypatch.setattr(main.Plugin, "_init", patched_init)

    return main.Plugin()


def test_get_eco_state_shape(tmp_path, monkeypatch):
    p = _make_plugin(tmp_path, monkeypatch, boost=_FakeToggle())
    st = asyncio.run(p.get_eco_state())
    assert st["enabled"] is False
    assert st["tdp_min_w"] == 5
    assert st["affects_boost"] is True


def test_download_mode_does_not_promise_power_it_cannot_change(tmp_path, monkeypatch):
    p = _make_plugin(tmp_path, monkeypatch)
    assert asyncio.run(p.get_eco_state())["affects_tdp"] is True
    p._tdp_backend.supported = False
    assert asyncio.run(p.get_eco_state())["affects_tdp"] is False


def test_eco_on_forces_min_tdp_and_boost_off(tmp_path, monkeypatch):
    boost = _FakeToggle(on=True)
    p = _make_plugin(tmp_path, monkeypatch, boost=boost)
    st = asyncio.run(p.set_eco(True, 55))
    assert st["enabled"] is True
    assert st["wake_brightness"] == 55  # snapshot of the passed brightness
    # effective TDP forced to the device minimum, overriding any profile
    levels, _active, _ac = p._effective_levels(None)
    assert levels["pl1"] == 5 and levels["pl2"] == 5 and levels["pl3"] == 5
    assert boost.enabled() is False  # boost forced off


def test_eco_rpc_waits_until_cpu_override_is_applied(tmp_path, monkeypatch):
    boost = _FakeToggle(on=True)
    p = _make_plugin(tmp_path, monkeypatch, boost=boost)
    started = threading.Event()
    release = threading.Event()

    def block_apply_queue():
        started.set()
        release.wait(timeout=2)

    p._submit_offloaded(p._ensure_apply_executor(), block_apply_queue)
    assert started.wait(timeout=1)

    async def exercise():
        task = asyncio.create_task(p.set_eco(True, 55))
        try:
            await asyncio.sleep(0)
            assert not task.done()
        finally:
            release.set()
        await task

    asyncio.run(exercise())
    assert boost.enabled() is False


def test_eco_off_restores(tmp_path, monkeypatch):
    boost = _FakeToggle(on=True)
    p = _make_plugin(tmp_path, monkeypatch, boost=boost)
    p._init()
    asyncio.run(p.set_eco(True, 55))
    assert p._effective_levels(None)[0]["pl1"] == 5  # forced to min while on
    st = asyncio.run(p.set_eco(False, 0))
    assert st["enabled"] is False
    assert p._effective_levels(None)[0]["pl1"] == 15  # what the machine had, not stuck at min
    assert boost.enabled() is True  # boost restored to saved setting


def test_manual_tdp_change_clears_eco(tmp_path, monkeypatch):
    p = _make_plugin(tmp_path, monkeypatch, boost=_FakeToggle())
    asyncio.run(p.set_eco(True, 40))
    assert p._settings["eco_enabled"] is True
    asyncio.run(p.set_tdp_watts(18, "global", None))
    assert p._settings["eco_enabled"] is False  # manual control exits eco


def test_zero_brightness_snapshot_is_ignored(tmp_path, monkeypatch):
    # FE may pass 0 while brightness is still loading; storing it would restore the
    # screen to black on exit. The snapshot must keep the previous (default) value.
    p = _make_plugin(tmp_path, monkeypatch, boost=_FakeToggle())
    st = asyncio.run(p.set_eco(True, 0))
    assert st["wake_brightness"] == 40  # default kept, not 0


def test_manual_boost_change_clears_eco(tmp_path, monkeypatch):
    boost = _FakeToggle(on=True)
    p = _make_plugin(tmp_path, monkeypatch, boost=boost)
    asyncio.run(p.set_eco(True, 40))
    asyncio.run(p.set_cpu_boost(True))
    assert p._settings["eco_enabled"] is False
    assert boost.enabled() is True


def test_manual_cpu_change_exits_eco_and_schedules_normal_tdp(
    tmp_path, monkeypatch
):
    boost = _FakeToggle(on=False)
    p = _make_plugin(tmp_path, monkeypatch, boost=boost)

    asyncio.run(p.set_eco(True, 40))
    tdp_reapplies = []
    monkeypatch.setattr(
        p,
        "_schedule_tdp_apply",
        lambda reason, on_ac=None: tdp_reapplies.append((reason, on_ac)),
    )

    asyncio.run(p.set_cpu_boost(True))

    assert p._settings["eco_enabled"] is False
    assert boost.enabled() is True
    assert tdp_reapplies


class _FakeScreen:
    """`fails` wakes fail before one succeeds; `confirm_sleep=False` leaves a sleep unproven."""

    def __init__(self, confirm_sleep=True, fails=0, gate=None):
        self.supported, self.asleep, self.detail, self.version = True, False, "ok", None
        self.confirm_sleep, self.fails, self.gate, self.calls = confirm_sleep, fails, gate, []

    def probe(self):
        return True

    def set(self, asleep):
        self.calls.append(asleep)
        if asleep and self.gate:
            self.gate.wait(2)
        if not asleep and self.fails:
            self.fails -= 1
            return False
        self.asleep = asleep
        return self.confirm_sleep or not asleep


class _FakeInput:
    def __init__(self):
        self.sources, self.opened, self.closed = [], 0, 0
        self.heard_gamepad = False

    def hears_gamepad(self):
        assert threading.current_thread() is not threading.main_thread()
        return self.heard_gamepad

    def open(self):
        self.opened += 1
        return 1

    def close(self):
        self.closed += 1

    def wait(self, timeout):
        import time
        time.sleep(timeout)
        return self.sources.pop(0) if self.sources else None


def _setup(tmp_path, monkeypatch, screen=None):
    p = _make_plugin(tmp_path, monkeypatch, boost=_FakeToggle())
    p._init()
    p._screen_sleep, p._input_wake = screen or _FakeScreen(), _FakeInput()
    main = sys.modules["main"]
    for name, value in (("_ECO_INPUT_POLL_S", 0.01), ("_SCREEN_WAKE_RETRY_S", 0.01)):
        monkeypatch.setattr(main, name, value)
    emitted = []

    async def emit(event, *args):
        emitted.append(event)

    monkeypatch.setattr(main, "_emit_to_frontend", emit)
    return p, p._screen_sleep, emitted


async def _until(predicate, timeout=2.0):
    end = asyncio.get_running_loop().time() + timeout
    while not predicate():
        assert asyncio.get_running_loop().time() < end
        await asyncio.sleep(0.01)


async def _leave(p):
    await p.set_eco(False, 50)
    await asyncio.wait_for(p._eco_watch_task, 2)


def test_screen_state_and_refusal_outside_download_mode(tmp_path, monkeypatch):
    p, screen, _ = _setup(tmp_path, monkeypatch)
    st = asyncio.run(p.get_eco_state())
    assert st["screen_off"] is True and st["screen_asleep"] is False
    assert asyncio.run(p.set_eco_screen(True)) == {"ok": False, "asleep": False}
    assert screen.calls == []


def test_sleep_wake_and_leaving_download_mode(tmp_path, monkeypatch):
    p, screen, _ = _setup(tmp_path, monkeypatch)

    async def run():
        await p.set_eco(True, 50)
        assert await p.set_eco_screen(True) == {"ok": True, "asleep": True}
        assert await p.set_eco_screen(False) == {"ok": True, "asleep": False}
        await p.set_eco_screen(True)
        await _leave(p)

    asyncio.run(run())
    assert screen.calls == [True, False, True, False] and not screen.asleep


def test_unconfirmed_sleep_is_undone(tmp_path, monkeypatch):
    p, screen, _ = _setup(tmp_path, monkeypatch, _FakeScreen(confirm_sleep=False))

    async def run():
        await p.set_eco(True, 50)
        r = await p.set_eco_screen(True)
        await _leave(p)
        return r

    assert asyncio.run(run()) == {"ok": False, "asleep": False}
    assert screen.calls == [True, False]


def test_raw_input_lights_the_panel_and_tells_the_frontend(tmp_path, monkeypatch):
    p, screen, emitted = _setup(tmp_path, monkeypatch)

    async def run():
        await p.set_eco(True, 50)
        await p.set_eco_screen(True)
        p._input_wake.sources.append("FTS3528")
        await _until(lambda: emitted)
        await _leave(p)

    asyncio.run(run())
    assert screen.calls == [True, False] and emitted == ["pdc_eco_input"]
    assert p._input_wake.closed >= 1


def test_silence_is_only_reported_once_the_gamepad_was_heard(tmp_path, monkeypatch):
    p, _screen, emitted = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(sys.modules["main"], "_ECO_RESCAN_S", 0.01)

    async def run():
        assert (await p.get_eco_state())["input_idle_s"] is None
        assert (await p.set_eco(True, 50))["input_idle_s"] == 0
        p._eco_input_at -= 40
        assert (await p.get_eco_state())["input_idle_s"] is None
        p._input_wake.heard_gamepad = True
        await _until(lambda: p._eco_input_idle() is not None)
        assert (await p.get_eco_state())["input_idle_s"] >= 40
        p._input_wake.sources.append("pad")
        await _until(lambda: emitted)
        assert (await p.get_eco_state())["input_idle_s"] < 40
        await _leave(p)

    asyncio.run(run())


def test_leaving_download_mode_logs_what_counted_as_input(tmp_path, monkeypatch):
    p, _screen, emitted = _setup(tmp_path, monkeypatch)
    written = []
    diary = types.SimpleNamespace(write=lambda level, source, event, **data: written.append((source, event, data)))
    monkeypatch.setattr(sys.modules["main"].journal, "active", diary)

    async def run():
        await p.set_eco(True, 50)
        p._input_wake.sources.append("Valve controller")
        await _until(lambda: emitted)
        await _leave(p)

    asyncio.run(run())
    assert ("eco", "input_sources", {"reported": [{"source": "Valve controller", "count": 1}]}) in written


def test_expired_lease_wakes_the_panel(tmp_path, monkeypatch):
    p, screen, emitted = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(sys.modules["main"], "_SCREEN_LEASE_S", 0.05)

    async def run():
        await p.set_eco(True, 50)
        await p.set_eco_screen(True)
        await _until(lambda: not screen.asleep)
        await _leave(p)

    asyncio.run(run())
    assert screen.calls == [True, False] and emitted == []


def test_failed_wake_after_leaving_download_mode_is_retried(tmp_path, monkeypatch):
    p, screen, _ = _setup(tmp_path, monkeypatch, _FakeScreen(fails=2))

    async def run():
        await p.set_eco(True, 50)
        await p.set_eco_screen(True)
        await _leave(p)

    asyncio.run(run())
    assert screen.calls == [True, False, False, False] and not screen.asleep


def test_wake_arriving_while_a_sleep_is_in_flight_wins(tmp_path, monkeypatch):
    import threading
    gate = threading.Event()
    p, screen, _ = _setup(tmp_path, monkeypatch, _FakeScreen(gate=gate))

    async def run():
        await p.set_eco(True, 50)
        sleeping = asyncio.create_task(p.set_eco_screen(True))
        await _until(lambda: screen.calls)
        waking = asyncio.create_task(p.set_eco_screen(False))
        await asyncio.sleep(0.05)
        gate.set()
        await sleeping
        woke = await waking
        await _leave(p)
        return woke

    assert asyncio.run(run()) == {"ok": True, "asleep": False}
    assert screen.calls == [True, False]


def test_eco_transition_records_before_and_after_readbacks(tmp_path, monkeypatch):
    p = _make_plugin(tmp_path, monkeypatch, boost=_FakeToggle())
    p._init()
    main = sys.modules['main']
    records = []
    monkeypatch.setattr(main.journal, 'active', types.SimpleNamespace(write=lambda *a, **k: records.append((a, k))))
    values = iter([{'boost': 1}, {'boost': 0}])
    async def readback():
        return next(values)
    monkeypatch.setattr(p, '_eco_performance_readback', readback)
    asyncio.run(p.set_eco(True, 50))
    record = next(k for a, k in records if a[:3] == ('INFO', 'eco', 'transition_readback'))
    assert record['before_enabled'] is False and record['enabled'] is True
    assert record['before'] == {'boost': 1} and record['after'] == {'boost': 0}


def test_eco_diagnostic_failure_does_not_prevent_toggle(tmp_path, monkeypatch):
    p = _make_plugin(tmp_path, monkeypatch, boost=_FakeToggle())
    main = sys.modules['main']
    records = []
    monkeypatch.setattr(main.journal, 'active', types.SimpleNamespace(write=lambda *a, **k: records.append((a, k))))
    def unavailable():
        raise OSError('unavailable')
    monkeypatch.setattr(main.pulse, 'performance_sample', unavailable)
    result = asyncio.run(p.set_eco(True, 50))
    assert result['enabled'] is True
    record = next(k for a, k in records if a[:3] == ('INFO', 'eco', 'transition_readback'))
    assert record['before'] == {'error': 'OSError'} and record['after'] == {'error': 'OSError'}


def test_slow_diagnostic_cannot_override_a_newer_eco_request(tmp_path, monkeypatch):
    p = _make_plugin(tmp_path, monkeypatch, boost=_FakeToggle())
    p._init()
    main = sys.modules['main']
    monkeypatch.setattr(main.journal, 'active', types.SimpleNamespace(write=lambda *a, **k: None))
    async def scenario():
        pending = asyncio.get_running_loop().create_future()
        entered = asyncio.Event()
        calls = 0
        async def readback():
            nonlocal calls
            calls += 1
            if calls == 1:
                entered.set()
                return await pending
            return {'boost': 1}
        monkeypatch.setattr(p, '_eco_performance_readback', readback)
        old_request = asyncio.create_task(p.set_eco(True, 50))
        await entered.wait()
        assert (await p.set_eco(False, 50))['enabled'] is False
        pending.set_result({'boost': 1})
        assert (await old_request)['enabled'] is False
        assert p._settings['eco_enabled'] is False
    asyncio.run(scenario())


def test_manual_controls_cancel_pending_eco_activation(tmp_path, monkeypatch):
    p = _make_plugin(tmp_path, monkeypatch, boost=_FakeToggle())
    p._init()
    main = sys.modules['main']
    monkeypatch.setattr(main.journal, 'active', types.SimpleNamespace(write=lambda *a, **k: None))
    async def scenario(clear):
        pending = asyncio.get_running_loop().create_future()
        entered = asyncio.Event()
        async def readback():
            entered.set()
            return await pending
        monkeypatch.setattr(p, '_eco_performance_readback', readback)
        activation = asyncio.create_task(p.set_eco(True, 50))
        await entered.wait()
        clear()
        pending.set_result({'boost': 1})
        assert (await activation)['enabled'] is False
    for clear in (p._clear_eco, p._exit_eco_for_cpu):
        asyncio.run(scenario(clear))


def test_eco_readback_timeout_is_reported_without_waiting_for_hardware(tmp_path, monkeypatch):
    p = _make_plugin(tmp_path, monkeypatch, boost=_FakeToggle())
    main = sys.modules['main']
    async def stuck(*args, **kwargs):
        await asyncio.Event().wait()
    monkeypatch.setattr(main.asyncio, 'to_thread', stuck)
    async def scenario():
        result = await asyncio.wait_for(p._eco_performance_readback(), timeout=1.5)
        assert result == {'error': 'TimeoutError'}
    asyncio.run(scenario())
