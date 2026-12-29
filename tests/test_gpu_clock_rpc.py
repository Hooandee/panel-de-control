"""RPC-level tests for the GPU-clock controls (get_gpu_clock, set_gpu_clock,
set_gpu_clock_auto). Same bootstrap as test_cpu_rpc, with an injected fake GPU
clock backend so no real amdgpu/i915 node is needed."""
import asyncio
import importlib
import json
import sys
import threading
import types

import pytest
from concurrent.futures import ThreadPoolExecutor


class _FakeGpuClock:
    def __init__(self, supported=True):
        self.supported = supported
        self._cur = (300, 2000)
        self._auto = True

    def get_range(self):
        return (200, 2700) if self.supported else None

    def get(self):
        return self._cur if self.supported else None

    def set(self, lo, hi):
        self._cur = (int(lo), int(hi))
        self._auto = False
        return True

    def set_auto(self):
        self._auto = True
        self._cur = (200, 2700)
        return True

    def is_automatic(self):
        return self._auto

    def capture_state(self):
        return {"auto": self._auto, "window": self._cur}

    def restore_state(self, state):
        if state["auto"]:
            return self.set_auto()
        return self.set(*state["window"])

    backend = "fake"

    def diagnostics(self):
        return {
            "backend": self.backend,
            "supported": self.supported,
            "range": {"min_mhz": 200, "max_mhz": 2700} if self.supported else None,
            "applied": (
                {"min_mhz": self._cur[0], "max_mhz": self._cur[1]}
                if self.supported else None
            ),
            "last_operation": None,
        }


class _RejectingGpuClock(_FakeGpuClock):
    def set(self, lo, hi):
        return False


class _BlockingFirstGpuClock(_FakeGpuClock):
    def __init__(self):
        super().__init__()
        self.first_started = threading.Event()
        self.release_first = threading.Event()
        self._calls = 0
        self._calls_lock = threading.Lock()

    def set(self, lo, hi):
        with self._calls_lock:
            self._calls += 1
            call = self._calls
        if call == 1:
            self.first_started.set()
            assert self.release_first.wait(timeout=2)
        return super().set(lo, hi)


class _TransientAutoFailureGpuClock(_FakeGpuClock):
    def __init__(self, failures):
        super().__init__()
        self.failures = failures
        self.auto_calls = 0

    def set_auto(self):
        self.auto_calls += 1
        if self.auto_calls <= self.failures:
            return False
        return super().set_auto()


def _make_plugin(tmp_path, monkeypatch, gpu=None):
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
        supported = True
        supports_levels = False
        name = "fake"
        tells_power = withholds_reading = partial_read = False
        told_rails = {}

        def factory_power(self):
            return None

        def machine_power_known(self):
            return True

        def read_profile(self):
            return None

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

    fake_gpu = gpu if gpu is not None else _FakeGpuClock()
    original_init = main.Plugin._init

    def patched_init(self):
        original_init(self)
        self._gpu_clock = fake_gpu

    monkeypatch.setattr(main.Plugin, "_init", patched_init)
    return main.Plugin(), fake_gpu


async def _restore_undone(p, now):
    await p._restore_undone_choices(now)
    # The write runs on the apply executor and reports back on this loop.
    await asyncio.wrap_future(p._ensure_apply_executor().submit(lambda: None))
    await asyncio.sleep(0)


def test_get_gpu_clock_shape(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.get_gpu_clock())
    assert st["supported"] is True
    assert st["range_min"] == 200 and st["range_max"] == 2700
    assert st["manual"] is False
    assert st["follows_global"] is True
    assert st["has_game_profile"] is False


def test_global_gpu_manual_edit_preserves_current_own_game_hardware(tmp_path, monkeypatch):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)
    plugin._init()
    plugin._set_current_appid("42")
    plugin._gpu_profiles.set_clock("game", True, 500, 900, "42")
    gpu.set(500, 900)
    result = asyncio.run(plugin.set_gpu_clock(300, 700, "global", None, "42"))
    assert gpu.get() == (500, 900)
    assert plugin._gpu_profiles.clock("42") == {"manual": True, "min": 500, "max": 900}
    assert plugin._gpu_profiles.clock(None) == {"manual": True, "min": 300, "max": 700}
    assert result["global_min"] == 300


def test_global_gpu_auto_edit_preserves_current_own_game_hardware(tmp_path, monkeypatch):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)
    plugin._init()
    plugin._set_current_appid("42")
    plugin._gpu_profiles.set_clock("global", True, 300, 700)
    plugin._gpu_profiles.set_clock("game", True, 500, 900, "42")
    gpu.set(500, 900)
    asyncio.run(plugin.set_gpu_clock_auto("global", None, "42"))
    assert gpu.get() == (500, 900)
    assert gpu._auto is False
    assert plugin._gpu_profiles.clock(None)["manual"] is False
    assert plugin._gpu_profiles.clock("42")["manual"] is True


def test_global_gpu_edit_still_applies_when_current_game_follows_global(tmp_path, monkeypatch):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)
    plugin._init()
    plugin._set_current_appid("42")
    asyncio.run(plugin.set_gpu_clock(300, 700, "global", None, "42"))
    assert gpu.get() == (300, 700)
    asyncio.run(plugin.set_gpu_clock_auto("global", None, "42"))
    assert gpu._auto is True


def test_legacy_power_gpu_profiles_migrate_without_losing_game_windows(
    tmp_path, monkeypatch
):
    from tdp_profiles import ProfileStore

    legacy = ProfileStore(str(tmp_path / "tdp_profiles.json"), 15)
    legacy.set_gpu_clock("global", True, 800, 2_000)
    legacy.set_gpu_clock("game", True, 1_200, 2_400, appid="42")
    legacy.set_follow_global("42", True)
    legacy.set_pl1("game", 12, appid="43")

    plugin, _ = _make_plugin(tmp_path, monkeypatch)
    plugin._init()

    assert plugin._gpu_profiles.clock(None) == {
        "manual": True,
        "min": 800,
        "max": 2_000,
    }
    assert plugin._gpu_profiles.game_profile("42") == {
        "manual": True,
        "min": 1_200,
        "max": 2_400,
    }
    assert plugin._gpu_profiles.is_following_global("42") is True
    assert plugin._gpu_profiles.clock("43") == {
        "manual": False,
        "min": None,
        "max": None,
    }
    assert plugin._gpu_profiles.is_following_global("43") is False
    assert "gpu" not in plugin._tdp_profiles._data["global"]
    assert "gpu" not in plugin._tdp_profiles._data["games"]["42"]


def test_gpu_migration_reentry_does_not_overwrite_an_already_copied_game(
    tmp_path, monkeypatch
):
    from gpu.profiles import GpuProfileStore
    from tdp_profiles import ProfileStore

    legacy = ProfileStore(str(tmp_path / "tdp_profiles.json"), 15)
    legacy.set_pl1("game", 12, appid="42")
    legacy.drop_legacy_gpu_clocks()
    migrated = GpuProfileStore(str(tmp_path / "gpu_profiles.json"))
    migrated.set_clock("global", True, 800, 2_000)
    migrated.set_clock("game", True, 1_200, 2_400, appid="42")

    plugin, _ = _make_plugin(tmp_path, monkeypatch)
    plugin._init()

    assert plugin._gpu_profiles.clock("42") == {
        "manual": True,
        "min": 1_200,
        "max": 2_400,
    }


def test_migrated_gpu_is_owned_by_system_even_when_power_was_disabled(
    tmp_path, monkeypatch
):
    import json

    from tdp_profiles import ProfileStore

    legacy = ProfileStore(str(tmp_path / "tdp_profiles.json"), 15)
    legacy.set_gpu_clock("global", True, 800, 2_000)
    (tmp_path / "state.json").write_text(json.dumps({
        "_potencia_scope_migrated": True,
        "tdp_control_enabled": False,
    }))

    plugin, gpu = _make_plugin(tmp_path, monkeypatch)
    plugin._init()
    plugin._apply_gpu_clock()

    assert plugin._module_enabled("power") is False
    assert plugin._module_enabled("system") is True
    assert plugin._gpu_profiles.clock(None)["manual"] is True
    assert gpu.get() == (800, 2_000)


def test_set_gpu_clock_pins_and_persists(tmp_path, monkeypatch):
    p, gpu = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.set_gpu_clock(1200, 2400))
    assert gpu.get() == (1200, 2400)
    assert st["manual"] is True and st["min"] == 1200 and st["max"] == 2400
    # persisted → startup re-applies
    p2, gpu2 = _make_plugin(tmp_path, monkeypatch)
    p2._init()
    p2._apply_gpu_clock()
    assert gpu2.get() == (1200, 2400)


@pytest.mark.report(607)
def test_gpu_clock_released_by_the_system_is_fixed_again(tmp_path, monkeypatch):
    p, gpu = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_gpu_clock(1200, 2400))
    restored = 0
    for tick in range(0, 1800, 2):
        gpu.set_auto()
        asyncio.run(_restore_undone(p, 100.0 + tick))
        restored += gpu.get() == (1200, 2400)
        if tick == 0:
            assert restored == 1
    assert 5 <= restored <= 15


def test_gpu_clock_fixed_by_someone_else_is_respected(tmp_path, monkeypatch):
    p, gpu = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_gpu_clock(1200, 2400))
    gpu.set(1600, 1600)
    asyncio.run(_restore_undone(p, 100.0))
    assert gpu.get() == (1600, 1600)


def test_manual_gpu_ownership_marker_survives_restart_until_handoff(
    tmp_path, monkeypatch
):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)

    asyncio.run(plugin.set_gpu_clock(1_200, 2_400))
    assert plugin._settings["gpu_handoff_pending"] is True

    restarted, _ = _make_plugin(tmp_path, monkeypatch, gpu)
    restarted._init()
    assert restarted._gpu_owned is True

    assert asyncio.run(restarted._release_gpu_clock("restart-test")) is True
    assert restarted._settings["gpu_handoff_pending"] is False
    assert gpu._auto is True


def test_manual_gpu_never_writes_without_durable_handoff_marker(
    tmp_path, monkeypatch
):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)
    plugin._init()

    def fail_save(settings):
        raise OSError("disk full")

    monkeypatch.setattr(plugin._store, "save", fail_save)

    state = asyncio.run(plugin.set_gpu_clock(1_200, 2_400))

    assert gpu._auto is True
    assert state["status"] == "rejected"
    assert state["reason"] == "handoff_marker_persist_failed"


def test_restart_releases_pending_gpu_when_system_module_is_disabled(
    tmp_path, monkeypatch
):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(plugin.set_gpu_clock(1_200, 2_400))
    plugin._settings["disabled_modules"] = ["system"]
    plugin._save()

    restarted, _ = _make_plugin(tmp_path, monkeypatch, gpu)

    async def scenario():
        restarted._init()
        restarted._apply_gpu_clock()
        await restarted._drain_offloaded()

    asyncio.run(scenario())

    assert gpu._auto is True
    assert restarted._settings["gpu_handoff_pending"] is False


def test_rejected_gpu_clock_does_not_persist(tmp_path, monkeypatch):
    p, gpu = _make_plugin(tmp_path, monkeypatch, _RejectingGpuClock())
    st = asyncio.run(p.set_gpu_clock(1200, 2400))
    assert st["manual"] is False
    assert st["status"] == "rejected"
    assert p._settings["gpu_handoff_pending"] is False
    assert st["requested_min"] == 1200
    assert st["applied_min"] == 300

    p2, _ = _make_plugin(tmp_path, monkeypatch)
    assert asyncio.run(p2.get_gpu_clock())["manual"] is False


def test_set_gpu_clock_auto_releases(tmp_path, monkeypatch):
    p, gpu = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_gpu_clock(1200, 2400))
    st = asyncio.run(p.set_gpu_clock_auto())
    assert st["manual"] is False and gpu._auto is True


def test_gpu_scope_is_independent_and_follow_global_reapplies_global_window(
    tmp_path, monkeypatch
):
    p, gpu = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_gpu_clock(800, 2_000, "global", None))
    p._current_appid = "42"

    own = asyncio.run(p.set_gpu_follow_global(False, "42"))
    assert own["follows_global"] is False
    assert own["has_game_profile"] is True

    asyncio.run(p.set_gpu_clock(1_200, 2_400, "game", "42"))
    assert gpu.get() == (1_200, 2_400)

    followed = asyncio.run(p.set_gpu_follow_global(True, "42"))
    assert followed["follows_global"] is True
    assert gpu.get() == (800, 2_000)
    assert p._tdp_profiles.is_following_global("42") is True


def test_gpu_clock_not_reapplied_when_auto(tmp_path, monkeypatch):
    # Not manual → _apply_gpu_clock leaves the GPU alone (don't fight other tools).
    p, gpu = _make_plugin(tmp_path, monkeypatch)
    p._init()  # load settings so the module gate in _apply_gpu_clock can read them
    gpu._cur = (300, 2000)
    p._apply_gpu_clock()
    assert gpu.get() == (300, 2000) and gpu._auto is True


def test_stale_global_gpu_rpc_cannot_apply_after_game_context_changes(
    tmp_path, monkeypatch
):
    p, gpu = _make_plugin(tmp_path, monkeypatch)
    p._init()
    p._current_appid = "200"

    state = asyncio.run(p.set_gpu_clock(800, 2_000, "global", None, "100"))

    assert gpu._auto is True
    assert p._gpu_profiles.clock(None)["manual"] is False
    assert p._current_appid == "200"
    assert state["follows_global"] is True


def test_stale_game_gpu_rpc_does_not_retarget_active_game(tmp_path, monkeypatch):
    p, gpu = _make_plugin(tmp_path, monkeypatch)
    p._init()
    p._current_appid = "200"

    state = asyncio.run(p.set_gpu_clock(800, 2_000, "game", "100", "100"))

    assert gpu._auto is True
    assert p._current_appid == "200"
    assert p._gpu_profiles.has_game("100") is False
    assert state["follows_global"] is True


def test_game_change_from_owned_manual_profile_releases_gpu_to_auto(
    tmp_path, monkeypatch
):
    p, gpu = _make_plugin(tmp_path, monkeypatch)

    async def scenario():
        await p.set_gpu_clock(1_200, 2_400)
        p._gpu_profiles.set_clock("game", False, 0, 0, appid="42")
        p._current_appid = "42"
        p._apply_gpu_clock()
        await p._drain_offloaded()

    asyncio.run(scenario())

    assert gpu._auto is True
    assert gpu.get() == gpu.get_range()


def test_leaving_a_game_releases_its_window_even_with_an_older_release_waiting(tmp_path, monkeypatch):
    p, gpu = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_gpu_clock(1_200, 2_400))
    queued = []
    p._offload = lambda work, done=None: queued.append((work, done))
    clock = {"manual": False, "min": None, "max": None}
    p._gpu_profiles.clock = lambda _appid: dict(clock)
    p._apply_gpu_clock()
    clock.update(manual=True, min=1_000, max=1_500)
    p._apply_gpu_clock()
    clock.update(manual=False, min=None, max=None)
    p._apply_gpu_clock()
    for work, done in queued:
        work()
        done()
    assert gpu._auto is True


def test_game_change_to_auto_queues_release_behind_manual_reapply(
    tmp_path, monkeypatch
):
    gpu = _BlockingFirstGpuClock()
    p, _ = _make_plugin(tmp_path, monkeypatch, gpu)
    p._apply_executor = ThreadPoolExecutor(max_workers=1)
    p._init()
    p._gpu_profiles.set_clock("global", True, 800, 2_000)
    p._gpu_profiles.set_clock("game", False, 0, 0, appid="42")

    async def scenario():
        p._current_appid = None
        p._apply_gpu_clock()
        assert gpu.first_started.wait(timeout=1)

        p._current_appid = "42"
        p._apply_gpu_clock()
        gpu.release_first.set()
        await p._drain_offloaded()

    try:
        asyncio.run(scenario())
    finally:
        gpu.release_first.set()
        p._apply_executor.shutdown(wait=True)

    assert p._gpu_profiles.clock("42")["manual"] is False
    assert gpu._auto is True
    assert gpu.get() == gpu.get_range()


def test_lifecycle_gpu_reapply_cannot_be_overwritten_by_older_rpc(
    tmp_path, monkeypatch
):
    gpu = _BlockingFirstGpuClock()
    p, _ = _make_plugin(tmp_path, monkeypatch, gpu)
    p._apply_executor = ThreadPoolExecutor(max_workers=1)

    async def scenario():
        older_rpc = asyncio.create_task(p.set_gpu_clock(600, 1200))
        await asyncio.sleep(0)
        assert gpu.first_started.wait(timeout=1)

        p._gpu_profiles.set_clock("global", True, 1400, 2200)
        p._apply_gpu_clock()

        gpu.release_first.set()
        await older_rpc
        await p._drain_offloaded()

    try:
        asyncio.run(scenario())
    finally:
        gpu.release_first.set()
        p._apply_executor.shutdown(wait=True)

    assert gpu.get() == (1400, 2200)


def test_global_gpu_rpc_in_flight_is_revoked_by_game_change(tmp_path, monkeypatch):
    gpu = _BlockingFirstGpuClock()
    plugin, _ = _make_plugin(tmp_path, monkeypatch, gpu)
    plugin._apply_executor = ThreadPoolExecutor(max_workers=1)
    plugin._init()
    plugin._current_appid = "100"

    async def scenario():
        stale = asyncio.create_task(
            plugin.set_gpu_clock(800, 2_000, "global", None, "100")
        )
        await asyncio.sleep(0)
        assert gpu.first_started.wait(timeout=1)

        changed = asyncio.create_task(plugin.set_current_game("200"))
        await asyncio.sleep(0)
        gpu.release_first.set()
        await stale
        await changed

    try:
        asyncio.run(scenario())
    finally:
        gpu.release_first.set()
        plugin._apply_executor.shutdown(wait=True)

    assert plugin._current_appid == "200"
    assert plugin._gpu_profiles.clock(None)["manual"] is False
    assert gpu._auto is True
    assert gpu.get() == gpu.get_range()


def test_gpu_scope_change_wins_over_lifecycle_reapply(tmp_path, monkeypatch):
    gpu = _BlockingFirstGpuClock()
    p, _ = _make_plugin(tmp_path, monkeypatch, gpu)
    p._apply_executor = ThreadPoolExecutor(max_workers=1)
    p._init()
    p._gpu_profiles.set_clock("global", True, 800, 2_000)
    p._gpu_profiles.set_clock("game", True, 1_200, 2_400, appid="42")
    p._current_appid = "42"
    gpu._cur = (1_200, 2_400)
    gpu._auto = False

    async def scenario():
        follow = asyncio.create_task(p.set_gpu_follow_global(True, "42"))
        await asyncio.sleep(0)
        assert gpu.first_started.wait(timeout=1)

        p._apply_gpu_clock()
        gpu.release_first.set()
        state = await follow
        await p._drain_offloaded()
        return state

    try:
        state = asyncio.run(scenario())
    finally:
        gpu.release_first.set()
        p._apply_executor.shutdown(wait=True)

    assert state["follows_global"] is True
    assert p._gpu_profiles.is_following_global("42") is True
    assert gpu.get() == (800, 2_000)


def test_report_bundle_includes_independent_gpu_profiles(tmp_path, monkeypatch):
    plugin, _ = _make_plugin(tmp_path, monkeypatch)
    plugin._init()
    plugin._gpu_profiles.set_clock("global", True, 800, 2_000)

    stores = plugin._report_stores()

    assert stores["gpu_profiles"]["global"] == {
        "manual": True,
        "min": 800,
        "max": 2_000,
    }


def test_report_bundle_includes_desktop_fan_profiles(tmp_path, monkeypatch):
    plugin, _ = _make_plugin(tmp_path, monkeypatch)
    plugin._init()
    path = tmp_path / "desktop_fans.json"
    path.write_text('{"global":{"system":{"preset":"balanced"}}}')

    stores = plugin._report_stores()

    assert stores["desktop_fans"] == {
        "global": {"system": {"preset": "balanced"}},
    }


def test_report_bundle_omits_private_cpu_handoff_snapshot(tmp_path, monkeypatch):
    plugin, _ = _make_plugin(tmp_path, monkeypatch)
    plugin._init()
    plugin._settings["cpu_frequency_handoff"] = {
        "boot_id": "12345678-1234-1234-1234-123456789abc",
        "baseline": [{"identity": ["policy0", "/sys/devices/system/cpu/cpufreq/policy0"]}],
    }

    stores = plugin._report_stores()

    assert "cpu_frequency_handoff" not in stores["settings"]


def test_disabling_power_module_keeps_manual_gpu_clock(tmp_path, monkeypatch):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(plugin.set_gpu_clock(1_200, 2_400))

    assert gpu._auto is False
    result = asyncio.run(plugin.set_ui_module("power", True))

    assert "power" in result["disabled"]
    assert gpu._auto is False
    assert gpu.get() == (1_200, 2_400)


def test_disabling_system_module_releases_manual_gpu_clock(tmp_path, monkeypatch):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(plugin.set_gpu_clock(1_200, 2_400))

    assert gpu._auto is False
    result = asyncio.run(plugin.set_ui_module("system", True))

    assert "system" in result["disabled"]
    assert gpu._auto is True
    assert gpu.get() == gpu.get_range()


def test_disabling_system_module_preserves_external_manual_gpu_clock(
    tmp_path, monkeypatch
):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)
    plugin._init()
    gpu._cur = (1_200, 2_400)
    gpu._auto = False

    result = asyncio.run(plugin.set_ui_module("system", True))

    assert "system" in result["disabled"]
    assert plugin._gpu_owned is False
    assert plugin._settings["gpu_handoff_pending"] is False
    assert gpu._auto is False
    assert gpu.get() == (1_200, 2_400)


def test_unload_releases_manual_gpu_clock(tmp_path, monkeypatch):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(plugin.set_gpu_clock(1_200, 2_400))

    asyncio.run(plugin._unload())

    assert gpu._auto is True
    assert gpu.get() == gpu.get_range()


def test_unload_preserves_external_manual_gpu_clock(tmp_path, monkeypatch):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)
    plugin._init()
    gpu._cur = (1_200, 2_400)
    gpu._auto = False

    asyncio.run(plugin._unload())

    assert gpu._auto is False
    assert gpu.get() == (1_200, 2_400)


def test_emergency_gpu_handoff_keeps_ownership_for_a_late_manual_write(
    tmp_path, monkeypatch
):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(plugin.set_gpu_clock(1_200, 2_400))

    emergency = plugin._release_gpu_clock_sync(
        "unload-emergency", preserve_ownership=True
    )

    assert emergency is True
    assert gpu._auto is True
    assert plugin._settings["gpu_handoff_pending"] is True
    assert plugin._gpu_owned is True
    gpu.set(1_200, 2_400)

    final = plugin._release_gpu_clock_sync("unload-final")

    assert final is True
    assert gpu._auto is True
    assert plugin._settings["gpu_handoff_pending"] is False
    assert plugin._gpu_owned is False


def test_unload_final_gpu_handoff_wins_over_blocked_manual_write(
    tmp_path, monkeypatch
):
    gpu = _BlockingFirstGpuClock()
    plugin, _ = _make_plugin(tmp_path, monkeypatch, gpu)
    plugin._init()
    plugin._apply_executor = ThreadPoolExecutor(max_workers=1)
    executor = plugin._apply_executor
    plugin._restore_fans_safe = lambda: None
    plugin._restore_color_safe = lambda: None
    plugin._restore_audio_safe = lambda: None
    plugin._release_cpu_controls_sync = lambda _trigger, **_kwargs: True
    plugin._restore_power_handoff = lambda **_kwargs: True
    plugin._drain_offloaded_sync = lambda _timeout: False
    generation = plugin._next_gpu_generation()
    requested = {"mode": "manual", "min_mhz": 1_200, "max_mhz": 2_400}
    plugin._submit_offloaded(
        executor,
        lambda: plugin._run_gpu_clock(requested, generation=generation),
    )
    assert gpu.first_started.wait(timeout=1)

    asyncio.run(plugin._unload())

    assert gpu._auto is True
    assert plugin._settings["gpu_handoff_pending"] is True
    assert plugin._gpu_owned is True
    gpu.release_first.set()
    executor.shutdown(wait=True)

    assert gpu._auto is True
    assert gpu.get() == gpu.get_range()
    assert plugin._settings["gpu_handoff_pending"] is False
    assert plugin._gpu_owned is False


def test_gpu_handoff_retries_transient_auto_failure(tmp_path, monkeypatch):
    gpu = _TransientAutoFailureGpuClock(failures=2)
    plugin, _ = _make_plugin(tmp_path, monkeypatch, gpu)
    asyncio.run(plugin.set_gpu_clock(1_200, 2_400))

    released = asyncio.run(plugin._release_gpu_clock("unload"))

    assert released is True
    assert gpu.auto_calls == 3
    assert gpu._auto is True
    assert gpu.get() == gpu.get_range()


def test_gpu_shutdown_handoff_cannot_be_overwritten_by_late_rpc(
    tmp_path, monkeypatch
):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(plugin.set_gpu_clock(1_200, 2_400))
    plugin._gpu_shutdown = True

    async def yielding_offload(fn):
        await asyncio.sleep(0)
        return fn()

    plugin._offload_call = yielding_offload

    async def drive():
        released, _state = await asyncio.gather(
            plugin._release_gpu_clock("unload"),
            plugin.set_gpu_clock(1_400, 2_200),
        )
        return released

    assert asyncio.run(drive()) is True
    assert gpu._auto is True
    assert gpu.get() == gpu.get_range()


def test_manual_gpu_store_failure_restores_auto_hardware_and_memory(
    tmp_path, monkeypatch
):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)
    plugin._init()

    def fail_save():
        raise OSError("disk full")

    monkeypatch.setattr(plugin._gpu_profiles, "_save", fail_save)

    state = asyncio.run(plugin.set_gpu_clock(900, 1_800))

    assert gpu._auto is True
    assert gpu.get() == gpu.get_range()
    assert plugin._gpu_profiles.clock(None)["manual"] is False
    assert state["status"] == "rejected"
    assert state["reason"] == "store_write_failed"


def test_manual_gpu_store_failure_preserves_external_manual_hardware(
    tmp_path, monkeypatch
):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)
    plugin._init()
    assert gpu.set(1_200, 2_400) is True
    assert plugin._settings["gpu_handoff_pending"] is False

    def fail_save():
        raise OSError("disk full")

    monkeypatch.setattr(plugin._gpu_profiles, "_save", fail_save)

    state = asyncio.run(plugin.set_gpu_clock(900, 1_800))

    assert gpu._auto is False
    assert gpu.get() == (1_200, 2_400)
    assert plugin._settings["gpu_handoff_pending"] is False
    assert plugin._gpu_profiles.clock(None)["manual"] is False
    assert state["status"] == "rejected"
    assert state["reason"] == "store_write_failed"


def test_auto_gpu_store_failure_restores_previous_manual_window(
    tmp_path, monkeypatch
):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(plugin.set_gpu_clock(1_200, 2_400))

    def fail_save():
        raise OSError("disk full")

    monkeypatch.setattr(plugin._gpu_profiles, "_save", fail_save)

    state = asyncio.run(plugin.set_gpu_clock_auto())

    assert gpu._auto is False
    assert gpu.get() == (1_200, 2_400)
    assert plugin._gpu_profiles.clock(None) == {
        "manual": True,
        "min": 1_200,
        "max": 2_400,
    }
    assert state["status"] == "rejected"
    assert state["reason"] == "store_write_failed"


def test_auto_store_rollback_never_restores_manual_without_durable_marker(
    tmp_path, monkeypatch
):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(plugin.set_gpu_clock(1_200, 2_400))
    real_save = plugin._save
    save_calls = 0

    def fail_profile_save():
        raise OSError("profile disk full")

    def fail_conservative_marker_save():
        nonlocal save_calls
        save_calls += 1
        if save_calls == 1:
            return real_save()
        raise OSError("settings disk full")

    monkeypatch.setattr(plugin._gpu_profiles, "_save", fail_profile_save)
    monkeypatch.setattr(plugin, "_save", fail_conservative_marker_save)

    state = asyncio.run(plugin.set_gpu_clock_auto())

    persisted = json.loads((tmp_path / "state.json").read_text())
    assert gpu._auto is True
    assert gpu.get() == gpu.get_range()
    assert plugin._settings["gpu_handoff_pending"] is False
    assert persisted["gpu_handoff_pending"] is False
    assert state["status"] == "rejected"
    assert state["reason"] == "store_write_failed_rollback_failed"


def test_arm_power_levels_own_the_gpu_clock_while_power_control_is_on(tmp_path, monkeypatch):
    p, gpu = _make_plugin(tmp_path, monkeypatch)
    p._init()
    p._tdp_backend.unit = "level"
    before = gpu.get()

    st = asyncio.run(p.set_gpu_clock(500, 900, "global", None, None))

    assert st["managed_by_power"] is True
    assert st["manual"] is False
    assert gpu.get() == before
    assert p._gpu_profiles.clock(None)["manual"] is False

    asyncio.run(p.set_tdp_control_enabled(False))
    assert p._frequency_managed_by_power() is False
    assert asyncio.run(p.get_gpu_clock())["managed_by_power"] is False


def test_arm_power_levels_force_the_cpu_frequency_intent_to_auto(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    p._init()
    p._cpu_profiles.set_frequency("global", 600_000, 1_800_000)
    assert p._cpu_intent()["frequency"]["manual"] is True

    p._tdp_backend.unit = "level"

    assert p._cpu_intent()["frequency"] == {"manual": False, "min_khz": None, "max_khz": None}
    assert p._cpu_intent()["boost"] is True


def test_watt_values_saved_before_arm_levels_are_never_replayed_as_levels(tmp_path, monkeypatch):
    from tdp_profiles import ProfileStore

    stale = ProfileStore(str(tmp_path / "tdp_profiles.json"), 15)
    stale.set_pl1("global", 3)
    stale.set_pl1("game", 25, appid="77")

    import tdp.factory as factory

    p, _ = _make_plugin(tmp_path, monkeypatch)
    real_select = factory.select_backend

    def level_backend(device, **kw):
        backend = real_select(device, **kw)
        backend.unit = "level"
        return backend

    monkeypatch.setattr(factory, "select_backend", level_backend)
    p._init()

    assert p._settings["tdp_unit"] == "level"
    assert p._tdp_profiles.has_game("77") is False
    assert p._tdp_profiles.effective(None)["pl1"] != 3

    p._tdp_profiles.set_pl1("global", 8)
    restarted = type(p)()
    restarted._init()
    assert restarted._tdp_profiles.effective(None)["pl1"] == 8


def test_pc_power_values_survive_restarts(tmp_path, monkeypatch):
    from tdp_profiles import ProfileStore

    saved = ProfileStore(str(tmp_path / "tdp_profiles.json"), 15)
    saved.set_pl1("global", 12)
    p, _ = _make_plugin(tmp_path, monkeypatch)
    p._init()
    assert p._tdp_profiles.effective(None)["pl1"] == 12
    assert p._settings["tdp_unit"] == "W"


def test_arm_levels_can_request_the_lowest_level(tmp_path, monkeypatch):
    from tdp.types import TdpLimits

    p, _ = _make_plugin(tmp_path, monkeypatch)
    p._init()
    p._tdp_backend.unit = "level"
    p._tdp_backend.get_limits = lambda: TdpLimits(1, 6, 10, 10)
    assert p._tdp_request_min() == 1
    assert p._clamp_tdp_request(1, 10) == 1
    assert asyncio.run(p.get_tdp_state())["request_min"] == 1
    p._tdp_profiles.set_pl1("global", 1)
    p._retry_tdp_storage_migrations()
    assert p._tdp_profiles.effective(None)["pl1"] == 1


def test_turning_power_off_lifts_level_ceilings_before_cpu_and_gpu_reapply(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    p._init()
    p._tdp_backend.unit = "level"
    order = []
    monkeypatch.setattr(p, "_restore_power_handoff", lambda: order.append("release") or True)
    monkeypatch.setattr(p, "_reapply_all", lambda: order.append("reapply"))

    asyncio.run(p.set_ui_module("power", True))

    assert order[:2] == ["release", "reapply"]
    assert order.count("release") == 1


def test_turning_power_control_off_reapplies_manual_cpu_and_gpu_on_arm(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    p._init()
    p._tdp_backend.unit = "level"
    calls = []
    monkeypatch.setattr(p, "_apply_cpu", lambda: calls.append("cpu"))
    monkeypatch.setattr(p, "_apply_gpu_clock", lambda: calls.append("gpu"))

    asyncio.run(p.set_tdp_control_enabled(False))

    assert calls == ["cpu", "gpu"]


def test_the_next_games_window_wins_over_a_release_still_waiting(tmp_path, monkeypatch):
    plugin, gpu = _make_plugin(tmp_path, monkeypatch)

    async def change_game_twice():
        await plugin.set_gpu_clock(1200, 2400)
        window = dict(plugin._gpu_profiles.clock(None))
        profile = {"manual": False, "min": None, "max": None}
        monkeypatch.setattr(plugin._gpu_profiles, "clock", lambda appid=None: profile)
        busy = threading.Event()
        plugin._ensure_apply_executor().submit(busy.wait)
        plugin._apply_gpu_clock()
        profile = window
        plugin._apply_gpu_clock()
        busy.set()
        await asyncio.wrap_future(plugin._ensure_apply_executor().submit(lambda: None))

    asyncio.run(change_game_twice())
    assert gpu.get() == (1200, 2400)


def test_a_clock_that_stays_manual_is_still_owed_after_automatic_is_refused(tmp_path, monkeypatch):
    p, gpu = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_gpu_clock(1000, 1500))
    monkeypatch.setattr(gpu, "set_auto", lambda: False)
    monkeypatch.setattr(gpu, "is_automatic", lambda: False, raising=False)
    p._settings["gpu_handoff_pending"] = False
    asyncio.run(p.set_gpu_clock_auto())
    assert p._settings["gpu_handoff_pending"] is True
