"""RPC-level tests for the Sonido (audio EQ) controls. Same Plugin bootstrap as the
other RPC tests: fake decky + fake TDP backend so _init never touches hardware, plus a
fake PipeWireEq so no real audio stack is needed and we can assert what got applied."""
import asyncio
import importlib
import sys
import types


class _FakePipeWireEq:
    def __init__(
        self,
        supported=True,
        route="speaker",
        apply_ok=True,
        raise_apply=False,
    ):
        self._supported = supported
        self._route = route
        self._apply_ok = apply_ok
        self._raise_apply = raise_apply
        self.applied = []
        self.torn_down = 0
        self.synced = 0

    def is_supported(self):
        return self._supported

    def current_route(self):
        return self._route

    def set_gains(self, gains, bass=0, loudness=False, balance=0):
        if self._raise_apply:
            raise RuntimeError("apply failed")
        self.applied.append((list(gains), bass, loudness, balance))
        return self._apply_ok

    def apply_diagnostics(self):
        if self._raise_apply:
            return None
        return {
            "ok": self._apply_ok,
            "reason": None if self._apply_ok else "default_sink_not_confirmed",
        }

    def is_active(self):
        return self._apply_ok

    def sync_state(self):
        self.synced += 1
        return True

    def start_test(self, path):
        self._playing = True

    def stop_test(self):
        self._playing = False

    def is_test_playing(self):
        return getattr(self, "_playing", False)

    def teardown(self):
        self.torn_down += 1
        return True


def _make_plugin(tmp_path, monkeypatch, audio=None):
    fake_decky = types.ModuleType("decky")
    fake_decky.DECKY_PLUGIN_SETTINGS_DIR = str(tmp_path)
    fake_decky.DECKY_USER = "deck"
    logs = {"info": [], "warning": [], "error": []}
    fake_decky.logger = types.SimpleNamespace(
        info=lambda *a, **k: logs["info"].append(a),
        warning=lambda *a, **k: logs["warning"].append(a),
        error=lambda *a, **k: logs["error"].append(a),
    )
    monkeypatch.setitem(sys.modules, "decky", fake_decky)

    import tdp.factory as factory
    from tdp.types import TdpLimits, TdpResult

    class _FakeBackend:
        supported = True
        supports_levels = False
        name = "fake"

        def get_limits(self):
            return TdpLimits(min_w=5, default_w=15, max_w=20, max_ac_w=60)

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
    monkeypatch.setattr(lifecycle, "read_on_ac", lambda root="/": True)

    main = importlib.reload(importlib.import_module("main"))
    monkeypatch.setattr(main, "read_on_ac", lambda root="/": True, raising=False)

    fake_audio = audio if audio is not None else _FakePipeWireEq()
    monkeypatch.setattr(main, "PipeWireEq", lambda *a, **k: fake_audio)
    plugin = main.Plugin()
    plugin._test_logs = logs
    return plugin, fake_audio


def test_default_disabled_but_supported(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.get_audio_state())
    assert st["supported"] is True
    assert st["enabled"] is False
    assert st["gains"] == [0.0] * 10
    assert st["route"] == "speaker"


def test_enable_applies(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.set_audio_enabled(True))
    assert st["enabled"] is True
    assert fake.applied  # set_gains was called


def test_failed_audio_apply_is_logged_with_structured_reason(tmp_path, monkeypatch):
    p, fake = _make_plugin(
        tmp_path,
        monkeypatch,
        audio=_FakePipeWireEq(apply_ok=False),
    )

    state = asyncio.run(p.set_audio_enabled(True))

    warning = next(
        args
        for args in p._test_logs["warning"]
        if args and args[0] == "audio EQ apply rejected: %s"
    )
    assert warning[1] == (
        '{"ok":false,"reason":"default_sink_not_confirmed"}'
    )
    assert state["enabled"] is True
    assert state["active"] is False
    assert state["last_apply"] == {
        "ok": False,
        "reason": "default_sink_not_confirmed",
    }


def test_audio_apply_exception_is_preserved_in_state(tmp_path, monkeypatch):
    p, fake = _make_plugin(
        tmp_path,
        monkeypatch,
        audio=_FakePipeWireEq(apply_ok=False, raise_apply=True),
    )

    state = asyncio.run(p.set_audio_enabled(True))

    assert state["active"] is False
    assert state["last_apply"] == {
        "ok": False,
        "reason": "exception",
        "error": "RuntimeError",
    }


def test_apply_exception_is_not_hidden_by_stale_backend_diagnostics(tmp_path, monkeypatch):
    class StaleDiagnostics(_FakePipeWireEq):
        def apply_diagnostics(self):
            return {"ok": True}

    p, _fake = _make_plugin(
        tmp_path,
        monkeypatch,
        audio=StaleDiagnostics(raise_apply=True),
    )

    state = asyncio.run(p.set_audio_enabled(True))

    assert state["last_apply"] == {
        "ok": False,
        "reason": "exception",
        "error": "RuntimeError",
    }


def test_audio_watcher_retries_inactive_eq_on_unchanged_route(tmp_path, monkeypatch):
    async def scenario():
        p, fake = _make_plugin(
            tmp_path,
            monkeypatch,
            audio=_FakePipeWireEq(apply_ok=False),
        )
        await p.get_audio_state()
        p._settings["audio_eq_enabled"] = True
        p._audio_route_last = "speaker"
        reapplies = []
        p._reapply_audio = lambda: reapplies.append(True)
        sleeps = 0

        async def one_iteration(_delay):
            nonlocal sleeps
            sleeps += 1
            if sleeps > 1:
                raise asyncio.CancelledError

        monkeypatch.setattr(asyncio, "sleep", one_iteration)
        await p._audio_loop()
        return reapplies

    assert asyncio.run(scenario()) == [True]


def test_audio_watcher_syncs_active_ownership_state(tmp_path, monkeypatch):
    async def scenario():
        p, fake = _make_plugin(tmp_path, monkeypatch)
        await p.get_audio_state()
        p._settings["audio_eq_enabled"] = True
        p._audio_route_last = "speaker"
        sleeps = 0

        async def one_iteration(_delay):
            nonlocal sleeps
            sleeps += 1
            if sleeps > 1:
                raise asyncio.CancelledError

        monkeypatch.setattr(asyncio, "sleep", one_iteration)
        await p._audio_loop()
        return fake.synced

    assert asyncio.run(scenario()) == 1


def test_a_settled_output_is_only_probed_again_after_a_change_or_a_minute(tmp_path, monkeypatch):
    async def scenario():
        p, fake = _make_plugin(tmp_path, monkeypatch)
        await p.get_audio_state()
        p._settings["audio_eq_enabled"] = True
        p._audio_route_last = "speaker"
        now = [1000.0]
        monkeypatch.setattr("main._monotonic", lambda: now[0])
        changes = iter([True, False, False, True, False, False])
        fake.changed = lambda: next(changes)
        probed = []

        async def step(_delay):
            probed.append(fake.synced)
            now[0] += 61 if len(probed) == 6 else 4
            if len(probed) == 7:
                raise asyncio.CancelledError

        monkeypatch.setattr(asyncio, "sleep", step)
        await p._audio_loop()
        return probed

    # start, change, quiet, quiet, change, quiet, a minute later
    assert asyncio.run(scenario()) == [0, 1, 1, 1, 2, 2, 3]


def test_audio_watcher_cleans_runtime_when_required_tools_disappear(tmp_path, monkeypatch):
    async def scenario():
        p, fake = _make_plugin(
            tmp_path,
            monkeypatch,
            audio=_FakePipeWireEq(supported=False),
        )
        await p.get_audio_state()
        p._settings["audio_eq_enabled"] = True
        sleeps = 0

        async def one_iteration(_delay):
            nonlocal sleeps
            sleeps += 1
            if sleeps > 1:
                raise asyncio.CancelledError

        monkeypatch.setattr(asyncio, "sleep", one_iteration)
        await p._audio_loop()
        return fake.torn_down

    assert asyncio.run(scenario()) == 1


def test_audio_watcher_does_not_repeat_confirmed_cleanup_when_disabled(
    tmp_path, monkeypatch
):
    async def scenario():
        p, fake = _make_plugin(tmp_path, monkeypatch)
        await p.get_audio_state()
        p._settings["audio_eq_enabled"] = False
        sleeps = 0

        async def three_iterations(_delay):
            nonlocal sleeps
            sleeps += 1
            if sleeps > 3:
                raise asyncio.CancelledError

        monkeypatch.setattr(asyncio, "sleep", three_iterations)
        await p._audio_loop()
        return fake.torn_down

    assert asyncio.run(scenario()) == 1


def test_audio_watcher_replaces_a_failed_teardown_with_its_recovery(tmp_path, monkeypatch):
    class RecoveringTeardown(_FakePipeWireEq):
        def __init__(self):
            super().__init__()
            self._diagnostics = {"ok": False, "reason": "teardown_restart_failed"}

        def teardown(self):
            self.torn_down += 1
            self._diagnostics = {"ok": True, "operation": "teardown"}
            return True

        def apply_diagnostics(self):
            return self._diagnostics

    async def scenario():
        p, _fake = _make_plugin(tmp_path, monkeypatch, audio=RecoveringTeardown())
        await p.get_audio_state()
        p._settings["audio_eq_enabled"] = False
        p._audio_last_apply = {"ok": False, "reason": "teardown_restart_failed"}
        sleeps = 0

        async def one_iteration(_delay):
            nonlocal sleeps
            sleeps += 1
            if sleeps > 1:
                raise asyncio.CancelledError

        monkeypatch.setattr(asyncio, "sleep", one_iteration)
        await p._audio_loop()
        return await p.get_audio_state()

    state = asyncio.run(scenario())
    assert state["last_apply"] == {"ok": True, "operation": "teardown"}


def test_disable_tears_down(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_audio_enabled(True))
    st = asyncio.run(p.set_audio_enabled(False))
    assert st["enabled"] is False
    assert fake.torn_down >= 1


def test_disable_reports_a_teardown_failure_instead_of_the_previous_apply(tmp_path, monkeypatch):
    class TeardownFailure(_FakePipeWireEq):
        def __init__(self):
            super().__init__()
            self._teardown_diagnostics = None

        def teardown(self):
            self.torn_down += 1
            self._teardown_diagnostics = {
                "ok": False,
                "reason": "teardown_restart_failed",
            }
            return False

        def apply_diagnostics(self):
            return self._teardown_diagnostics or super().apply_diagnostics()

    p, _fake = _make_plugin(tmp_path, monkeypatch, audio=TeardownFailure())
    asyncio.run(p.set_audio_enabled(True))

    state = asyncio.run(p.set_audio_enabled(False))

    assert state["enabled"] is False
    assert state["last_apply"] == {
        "ok": False,
        "reason": "teardown_restart_failed",
    }


def test_apply_preset_persists(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.apply_audio_preset("bass", "global"))
    assert st["preset"] == "bass"
    assert any(g != 0.0 for g in st["gains"])


def test_set_band_marks_custom(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.set_audio_band(0, 6.0, "global"))
    assert st["gains"][0] == 6.0
    assert st["preset"] == "custom"


def test_set_bands_replaces_all(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.set_audio_bands([2] * 10, "global"))
    assert st["gains"] == [2.0] * 10
    assert st["preset"] == "custom"


def test_stale_route_commit_does_not_overwrite_the_new_output_profile(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)

    st = asyncio.run(
        p.set_audio_bands([8] * 10, "global", expected_route="headphone")
    )

    assert st["route"] == "speaker"
    assert st["gains"] == [0.0] * 10
    assert p._audio_eq.effective(None, "headphone")["gains"] == [0.0] * 10


def test_set_curve_sets_gains_and_bass_together(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.set_audio_curve([3] * 10, 60, "global"))
    assert st["gains"] == [3.0] * 10 and st["bass"] == 60
    # applying an EQ preset must not wipe the bass amount
    st = asyncio.run(p.apply_audio_preset("voices", "global"))
    assert st["bass"] == 60 and st["preset"] == "voices"


def test_save_apply_delete_profile(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_audio_bands([4] * 10, "global"))
    st = asyncio.run(p.save_audio_profile("Peli"))
    assert any(pr["name"] == "Peli" for pr in st["profiles"])
    # change the curve, then re-apply the saved profile → back to [4]*10
    asyncio.run(p.set_audio_bands([0] * 10, "global"))
    st = asyncio.run(p.apply_audio_profile("Peli", "global"))
    assert st["gains"] == [4.0] * 10
    st = asyncio.run(p.delete_audio_profile("Peli"))
    assert st["profiles"] == []


def test_loudness_toggle_and_preserved(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.set_audio_loudness(True, "global"))
    assert st["loudness"] is True
    st = asyncio.run(p.apply_audio_preset("voices", "global"))  # preset keeps loudness
    assert st["loudness"] is True and st["preset"] == "voices"


def test_balance_defaults_centred(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.get_audio_state())
    assert st["balance"] == 0


def test_balance_set_clamped_and_preserved(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.set_audio_balance(-40, "global"))
    assert st["balance"] == -40
    st = asyncio.run(p.set_audio_balance(999, "global"))
    assert st["balance"] == 100
    st = asyncio.run(p.apply_audio_preset("voices", "global"))
    assert st["balance"] == 100 and st["preset"] == "voices"


def test_balance_reaches_apply(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_audio_enabled(True))
    asyncio.run(p.set_audio_balance(-30, "global"))
    assert fake.applied[-1][3] == -30


def test_toggle_test_tone(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.set_audio_test(True))
    assert st["test_playing"] is True
    assert st["test_sample"] == "full"
    assert st["test_samples"] == ["bass", "voice", "treble", "full"]
    st = asyncio.run(p.set_audio_test(False))
    assert st["test_playing"] is False
    assert st["test_sample"] is None


def test_test_sample_selection(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.set_audio_test(True, "bass"))
    assert st["test_playing"] is True and st["test_sample"] == "bass"
    # switching focus keeps playing, updates the active sample
    st = asyncio.run(p.set_audio_test(True, "treble"))
    assert st["test_sample"] == "treble"


def test_reset_flattens(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_audio_band(3, 9.0, "global"))
    st = asyncio.run(p.reset_audio("global"))
    assert st["gains"] == [0.0] * 10


def test_game_scope_independent_of_global(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_audio_band(0, 2.0, "global"))
    asyncio.run(p.set_audio_band(0, 8.0, "game", appid="42"))
    # game keeps its own; toggling follow-global reverts to the global value
    st_game = asyncio.run(p.get_audio_state())
    assert st_game["gains"][0] == 8.0
    st_follow = asyncio.run(p.set_audio_follow_global(True, "42"))
    assert st_follow["gains"][0] == 2.0


def test_unsupported_hides_controls(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch, audio=_FakePipeWireEq(supported=False))
    st = asyncio.run(p.get_audio_state())
    assert st["supported"] is False


def test_guard_on_by_default_and_exposes_limits(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.get_audio_state())
    assert st["guard"] is True
    assert len(st["safe_limits"]["bands"]) == 10
    assert st["safe_limits"]["bass"] > 0


def test_guard_clamps_applied_boost_but_keeps_stored_curve(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_audio_enabled(True))
    st = asyncio.run(p.set_audio_bands([12] * 10, "global"))
    ceilings = st["safe_limits"]["bands"]
    assert st["gains"] == [12.0] * 10                       # stored/reported curve is raw
    assert fake.applied[-1][0] == [float(c) for c in ceilings]  # applied is clamped


def test_guard_clamps_applied_bass(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_audio_enabled(True))
    st = asyncio.run(p.set_audio_curve([0] * 10, 100, "global"))
    assert st["bass"] == 100                          # stored raw
    assert fake.applied[-1][1] == st["safe_limits"]["bass"]  # applied clamped


def test_guard_off_applies_raw_boost(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_audio_enabled(True))
    st = asyncio.run(p.set_speaker_guard(False))
    assert st["guard"] is False
    st = asyncio.run(p.set_audio_bands([12] * 10, "global"))
    assert fake.applied[-1][0] == [12.0] * 10


def test_guard_does_not_clamp_headphone_route(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch, audio=_FakePipeWireEq(route="headphone"))
    asyncio.run(p.set_audio_enabled(True))
    st = asyncio.run(p.set_audio_bands([12] * 10, "global"))
    assert st["route"] == "headphone"
    assert fake.applied[-1][0] == [12.0] * 10  # guard is speaker-only


def _run_failing_watcher(p, monkeypatch, iterations, *, recover_after=None):
    main = sys.modules["main"]
    clock = [1000.0]
    checks = []
    reapplies = []
    original_check = p._audio_check

    def counted_check():
        checks.append(clock[0])
        return original_check()

    def failing_reapply():
        reapplies.append(clock[0])
        if recover_after is not None and len(reapplies) > recover_after:
            p._audio_apply_failures = 0
        else:
            p._audio_apply_failures += 1

    p._audio_check = counted_check
    p._reapply_audio = failing_reapply
    monkeypatch.setattr(main, "_monotonic", lambda: clock[0])
    sleeps = 0

    async def tick(delay):
        nonlocal sleeps
        sleeps += 1
        if sleeps > iterations:
            raise asyncio.CancelledError
        clock[0] += delay

    monkeypatch.setattr(asyncio, "sleep", tick)
    asyncio.run(p._audio_loop())
    return checks, reapplies


def test_audio_watcher_backs_off_while_the_eq_keeps_failing(tmp_path, monkeypatch):
    p, _fake = _make_plugin(
        tmp_path, monkeypatch, audio=_FakePipeWireEq(apply_ok=False)
    )
    asyncio.run(p.get_audio_state())
    p._settings["audio_eq_enabled"] = True

    checks, reapplies = _run_failing_watcher(p, monkeypatch, iterations=150)

    gaps = [later - earlier for earlier, later in zip(reapplies, reapplies[1:])]
    assert len(checks) == len(reapplies) < 20
    assert gaps == sorted(gaps)
    assert max(gaps) == 60


def test_audio_watcher_returns_to_normal_cadence_after_recovery(tmp_path, monkeypatch):
    p, _fake = _make_plugin(
        tmp_path, monkeypatch, audio=_FakePipeWireEq(apply_ok=False)
    )
    asyncio.run(p.get_audio_state())
    p._settings["audio_eq_enabled"] = True

    _checks, reapplies = _run_failing_watcher(
        p, monkeypatch, iterations=40, recover_after=3
    )

    gaps = [later - earlier for earlier, later in zip(reapplies, reapplies[1:])]
    assert gaps[-1] == 4


def test_audio_transitions_reach_the_log(tmp_path, monkeypatch):
    p, fake = _make_plugin(tmp_path, monkeypatch)
    lines = []
    monkeypatch.setattr(sys.modules["decky"].logger, "info", lambda *args, **kwargs: lines.append(args[0] % args[1:]))
    asyncio.run(p.set_audio_enabled(True))
    asyncio.run(p.set_audio_test(True, "voice"))
    asyncio.run(p.set_audio_test(False))
    transitions = [line for line in lines if line.startswith("Audio transition ")]
    assert any('"action":"apply"' in line and '"route":"speaker"' in line for line in transitions)
    assert any('"action":"test_start"' in line and '"sample":"voice"' in line for line in transitions)
    assert any('"action":"test_stop"' in line for line in transitions)
    assert any('"action":"enabled"' in line for line in transitions)


def test_audio_misdirected_mono_link_keeps_existing_signal(tmp_path, monkeypatch):
    fake = _FakePipeWireEq(apply_ok=False)
    p, _ = _make_plugin(tmp_path, monkeypatch, audio=fake)
    signals = []
    monkeypatch.setattr(p, "_health_signal", signals.append)
    detail = {"ok": False, "reason": "target_link_not_confirmed", "mono_bluetooth_link": True}
    monkeypatch.setattr(fake, "apply_diagnostics", lambda: detail, raising=False)
    asyncio.run(p.set_audio_enabled(True))
    p._reapply_audio_sync()
    assert signals == ["audio_eq_link_unconfirmed", "audio_eq_link_bluetooth_mono"]


def test_audio_recovery_after_failed_applies_reaches_the_log(tmp_path, monkeypatch):
    fake = _FakePipeWireEq(apply_ok=False)
    p, _ = _make_plugin(tmp_path, monkeypatch, audio=fake)
    signals = []
    monkeypatch.setattr(p, "_health_signal", signals.append)
    monkeypatch.setattr(fake, "apply_diagnostics", lambda: {"ok": False, "reason": "target_link_not_confirmed",
                                                           "bypass_confirmed": True}, raising=False)
    lines = []
    monkeypatch.setattr(sys.modules["decky"].logger, "info", lambda *args, **kwargs: lines.append(args[0] % args[1:]))
    asyncio.run(p.set_audio_enabled(True))
    fake._apply_ok = True
    p._reapply_audio_sync()
    assert any('"action":"recovered"' in line and '"failures":1' in line for line in lines)
    assert signals == ["audio_eq_link_unconfirmed", "audio_eq_reapplied"]
