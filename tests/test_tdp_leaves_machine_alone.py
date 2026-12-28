"""Panel must not change the power, or fight over it, without the user having asked."""
import asyncio
import dataclasses
import os
import types

import pytest

from tdp_profiles import ProfileStore
from tdp.asus_nb_wmi import AsusNbWmiBackend
from tdp.firmware_attr import FirmwareAttrBackend
from tdp.reconcile import ReconcileMemory
from tdp.types import RailReading, TdpLimits, TdpObservation, TdpResult
from test_tdp_firmware_attr import _mk_attr, _mk_profile
from test_tdp_seed import ReadableBackend, make_plugin  # noqa: F401


class Asus(ReadableBackend):
    name = "firmware-attr:asus-armoury"

    def get_limits(self):
        return TdpLimits(min_w=7, default_w=17, max_w=35, max_ac_w=35)

    def level_limits(self):
        return {rail: {"min": 7, "max": 35} for rail in ("pl1", "pl2", "pl3")}

    def set_levels(self, pl1, pl2, pl3, ac):
        self.rails.update(pl1=pl1, pl2=pl2, pl3=pl3)
        return super().set_levels(pl1, pl2, pl3, ac)


def _thirty():
    return {"pl1": 30, "pl2": 30, "pl3": 30}


def _tick(plugin, monkeypatch, now):
    monkeypatch.setattr("time.monotonic", lambda: now)
    plugin._tdp_guard_tick(now)


@pytest.mark.parametrize("backend_cls,on_ac", [
    (Asus, False), (Asus, True), (ReadableBackend, False), (ReadableBackend, True),
])
def test_installing_panel_writes_no_power_until_one_is_chosen(make_plugin, backend_cls, on_ac):
    plugin, backend = make_plugin(_thirty(), backend_cls=backend_cls, on_ac=on_ac)
    plugin._seed_tdp_from_hardware()
    for reason in ("lifecycle", "settle-retry", "control-enabled", "take-control"):
        assert asyncio.run(plugin._apply_tdp_now(reason)).ok
    assert backend.writes == []
    asyncio.run(plugin.set_tdp_watts(20, "global"))
    assert backend.writes[-1] == (20, 20, 20)


def test_a_change_made_outside_panel_stays_until_a_power_is_chosen(make_plugin, monkeypatch):
    plugin, backend = make_plugin({"pl1": 20, "pl2": 20, "pl3": 20})
    plugin._seed_tdp_from_hardware()
    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    backend.rails.update(pl1=10, pl2=10, pl3=10)
    for now in (1000.0, 1001.0, 1004.0):
        _tick(plugin, monkeypatch, now)
    assert backend.writes == []
    assert plugin._tdp_profiles.effective(None)["pl1"] == 10


def test_a_new_arm_install_waits_too(make_plugin):
    class Levels(ReadableBackend):
        name = "arm-level"
        unit = "level"

        def get_limits(self):
            return TdpLimits(min_w=1, default_w=5, max_w=10, max_ac_w=10)

        def level_limits(self):
            return {}

    plugin, backend = make_plugin({"pl1": 10}, backend_cls=Levels)
    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    assert backend.writes == []


def _settle(plugin):
    asyncio.run(plugin._apply_tdp_now("lifecycle"))


def test_download_mode_gives_the_machine_its_power_back(make_plugin):
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    _settle(plugin)
    plugin._settings["eco_enabled"] = True
    _settle(plugin)
    assert backend.rails["pl1"] == 7
    plugin._settings["eco_enabled"] = False
    _settle(plugin)
    assert backend.rails["pl1"] == 30
    backend.writes.clear()
    _settle(plugin)
    assert backend.writes == []


def test_the_machine_power_survives_a_restart_in_download_mode(make_plugin):
    plugin, _ = make_plugin(_thirty(), backend_cls=Asus)
    _settle(plugin)
    plugin._settings["eco_enabled"] = True
    plugin._save()
    _settle(plugin)
    plugin, backend = make_plugin({"pl1": 7, "pl2": 7, "pl3": 7}, backend_cls=Asus)
    plugin._seed_tdp_from_hardware()
    plugin._settings["eco_enabled"] = False
    _settle(plugin)
    assert backend.rails["pl1"] == 30


def test_the_low_battery_hold_keeps_and_returns_the_machine_power(make_plugin, monkeypatch):
    class Primary(Asus):
        low_battery_hold_strategy = "primary"

    plugin, backend = make_plugin(_thirty(), backend_cls=Primary)
    plugin._low_battery_hold_backend = None
    _settle(plugin)
    battery = {"present": True, "percent": 15, "status": "Discharging"}
    plugin._battery = types.SimpleNamespace(read=lambda: dict(battery))
    plugin._settings["low_battery_tdp_hold"] = True
    _settle(plugin)
    assert backend.rails["pl1"] == 30
    battery["percent"] = 60
    _settle(plugin)
    assert backend.rails["pl1"] == 30
    assert plugin._tdp_reason != "rejected"


def test_leaving_a_firmware_mode_gives_the_machine_its_power_back(make_plugin):
    import dataclasses

    class Modes(Asus):
        def profile_choices(self):
            return ["low-power", "balanced", "performance"]

        def set_profile(self, mode):
            self.rails.update(pl1=8, pl2=8, pl3=8)
            return True

    plugin, backend = make_plugin(_thirty(), backend_cls=Modes)
    plugin._device = dataclasses.replace(plugin._device, firmware_modes=True)
    _settle(plugin)
    asyncio.run(plugin.set_tdp_firmware_mode("low-power"))
    assert backend.rails["pl1"] == 8
    asyncio.run(plugin.set_tdp_firmware_mode("custom"))
    assert backend.rails["pl1"] == 30


def test_power_chosen_for_a_game_ends_with_the_game(make_plugin):
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    _settle(plugin)
    plugin._tdp_profiles.set_pl1("game", 12, appid="10")
    plugin._current_appid = "10"
    _settle(plugin)
    assert backend.rails["pl1"] == 12
    plugin._current_appid = None
    _settle(plugin)
    assert backend.rails["pl1"] == 30
    assert plugin._tdp_profiles.seed_pending is True


def test_choosing_power_for_one_game_keeps_the_machine_power_elsewhere(make_plugin):
    plugin, _ = make_plugin(_thirty(), backend_cls=Asus)
    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    plugin._tdp_profiles.set_pl1("game", 12, appid="10")
    assert plugin._tdp_profiles.effective("10")["pl1"] == 12
    assert plugin._tdp_profiles.effective(None)["pl1"] == 30


def _fight(plugin, backend, monkeypatch, rewrites, start=1000.0):
    now = start
    for _ in range(rewrites):
        backend.rails.update(pl1=20, pl2=20, pl3=20)
        _tick(plugin, monkeypatch, now)
        _tick(plugin, monkeypatch, now + 0.9)
        now += 15.3  # the pace SimpleDeckyTDP rewrote at in #1964
    return now


def _rivals(plugin, *names):
    plugin._tdp_rival_plugins = list(names)
    plugin._read_tdp_rival_plugins = lambda: list(names)


def _choose(plugin, backend, watts):
    asyncio.run(plugin.set_tdp_watts(watts, "global"))
    plugin._tdp_reconcile_memory = ReconcileMemory()
    backend.writes.clear()


@pytest.mark.report(1964)
def test_stops_rewriting_when_another_tdp_plugin_keeps_changing_it(make_plugin, monkeypatch):
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    _choose(plugin, backend, 17)
    _rivals(plugin, "SimpleDeckyTDP")
    now = _fight(plugin, backend, monkeypatch, 8)
    assert len(backend.writes) == 2
    assert backend.rails["pl1"] == 20
    assert plugin._tdp_reason == "yielded_to_plugin"

    _rivals(plugin)
    _tick(plugin, monkeypatch, now)
    _tick(plugin, monkeypatch, now + 0.9)
    assert backend.rails["pl1"] == 17


def test_a_power_chosen_in_panel_is_applied_even_after_yielding(make_plugin, monkeypatch):
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    _choose(plugin, backend, 17)
    _rivals(plugin, "SimpleDeckyTDP")
    _fight(plugin, backend, monkeypatch, 4)
    asyncio.run(plugin.set_tdp_watts(25, "global"))
    assert backend.rails["pl1"] == 25


def test_switching_power_off_and_on_takes_control_back_after_yielding(make_plugin, monkeypatch):
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    _choose(plugin, backend, 17)
    _rivals(plugin, "SimpleDeckyTDP")
    _fight(plugin, backend, monkeypatch, 4)
    assert plugin._tdp_yielded is True

    async def off_and_on():
        for disabled in (True, False):
            await plugin.set_ui_module("power", disabled)
            await plugin._drain_offloaded()

    asyncio.run(off_and_on())
    assert plugin._tdp_yielded is False and backend.rails["pl1"] == 17


def test_keeps_correcting_the_firmware_when_no_plugin_competes(make_plugin, monkeypatch):
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    _choose(plugin, backend, 17)
    _fight(plugin, backend, monkeypatch, 6)
    assert len(backend.writes) == 6


@pytest.mark.parametrize("eco", [False, True])
def test_auto_and_download_mode_take_over_after_yielding(make_plugin, monkeypatch, eco):
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    _choose(plugin, backend, 17)
    _rivals(plugin, "SimpleDeckyTDP")
    _fight(plugin, backend, monkeypatch, 4)
    assert plugin._tdp_yielded is True
    plugin._auto_tdp_supported = lambda: True

    async def choose():
        if eco:
            await plugin.set_eco(True, 50)
            await plugin._drain_offloaded()
        else:
            await plugin.set_auto_tdp(True, "global")

    asyncio.run(choose())
    assert plugin._tdp_yielded is False
    if eco:
        assert backend.rails["pl1"] == 7


def test_without_readback_panel_rarely_writes_while_another_plugin_is_active(make_plugin, monkeypatch):
    class Blind(Asus):
        readback = False
        heartbeat_s = 15.0

        def observe(self):
            return TdpObservation(readable=False)

    plugin, backend = make_plugin(_thirty(), backend_cls=Blind)
    monkeypatch.setattr("time.monotonic", lambda: 900.0)
    _choose(plugin, backend, 17)
    _rivals(plugin, "SimpleDeckyTDP")
    now = _fight(plugin, backend, monkeypatch, 8)
    assert backend.writes == []
    # The firmware may still have dropped it: refreshed now and then, never at a fighting pace.
    for seconds in range(0, 3600, 2):
        _tick(plugin, monkeypatch, now + seconds)
    assert 11 <= len(backend.writes) <= 13
    backend.writes.clear()
    _rivals(plugin)
    _tick(plugin, monkeypatch, now + 3650)
    assert backend.writes == [(17, 17, 17)]


def test_yields_to_handheld_daemon_too_and_leaves_its_power_when_unloaded(make_plugin, monkeypatch, tmp_path):
    from tdp.asus_nb_wmi import AsusNbWmiBackend
    nodes = tmp_path / "root/sys/devices/platform/asus-nb-wmi"
    nodes.mkdir(parents=True)

    def machine(watts):
        for node in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_fppt"):
            (nodes / node).write_text(str(watts))

    machine(30)
    plugin, _ = make_plugin(_thirty(), backend_cls=Asus)
    plugin._tdp_backend = backend = AsusNbWmiBackend(
        TdpLimits(7, 17, 35, 35), root=str(tmp_path / "root"), ownership_lock_path=str(tmp_path / "owned"))
    asyncio.run(plugin.set_tdp_watts(17, "global"))
    plugin._settings["steamdeck_ppt_previous"] = {"slow": 15, "fast": 15}
    plugin._tdp_reconcile_memory = ReconcileMemory()
    plugin._controller_backend = types.SimpleNamespace(manager="hhd")
    plugin._hhd_tdp_client = types.SimpleNamespace(current_tdp_enable=lambda: True)
    for start in range(1000, 1090, 15):
        machine(12)
        _tick(plugin, monkeypatch, start)
        _tick(plugin, monkeypatch, start + 0.9)
    assert plugin._tdp_reason == "yielded_to_plugin"
    assert plugin._settings["steamdeck_ppt_previous"] is None
    plugin._restore_power_handoff()
    assert backend.read_applied() == 12


@pytest.mark.parametrize("yielded", [False, True])
@pytest.mark.report(1142)
def test_cpu_is_left_alone_once_tdp_is_not_panels_and_nothing_is_configured(make_plugin, yielded):
    plugin, _ = make_plugin(_thirty(), backend_cls=Asus)
    applied = []

    def run(intent, *args, **kwargs):
        applied.append(intent)
        return types.SimpleNamespace(ok=True)

    plugin._run_cpu_apply = run
    plugin._record_cpu_result = lambda *args: None
    plugin._offload = lambda work, done=None: (work(), done and done())
    plugin._apply_cpu()
    assert len(applied) == 1
    plugin._tdp_yielded = yielded
    plugin._settings["tdp_control_enabled"] = yielded
    plugin._apply_cpu()
    assert len(applied) == 1

    plugin._settings["eco_enabled"] = True
    plugin._apply_cpu()
    plugin._settings["eco_enabled"] = False
    plugin._apply_cpu()
    assert len(applied) == 3, "leaving download mode still restores the CPU"
    plugin._apply_cpu()
    assert len(applied) == 3


@pytest.mark.parametrize("yielded", [False, True])
def test_leaving_the_power_alone_still_lifts_the_low_battery_cap(make_plugin, monkeypatch, yielded):
    from test_tdp_guard_rpc import FakeLowBatteryHoldBackend

    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    _settle(plugin)
    if yielded:
        plugin._tdp_profiles.set_pl1("global", 17)
        plugin._tdp_yielded = True
        _rivals(plugin, "SimpleDeckyTDP")
    plugin._settings["low_battery_tdp_hold"] = True
    plugin._low_battery_hold_backend = sidecar = FakeLowBatteryHoldBackend()
    sidecar.active = True
    monkeypatch.setattr(
        plugin._battery, "read",
        lambda: {"present": True, "percent": 40, "status": "Discharging"},
    )
    for now in (1000.0, 1001.0, 1004.0):
        _tick(plugin, monkeypatch, now)
    assert sidecar.active is False
    # The chip keeps the lifted cap until something is written over it.
    assert backend.writes == [(17, 17, 17) if yielded else (30, 30, 30)]
    assert plugin._tdp_reason == ("yielded_to_plugin" if yielded else "awaiting_first_choice")


def test_the_asus_driver_placeholder_is_never_taken_for_the_machine_power(make_plugin, tmp_path):
    from device_profiles import DEVICE_TABLE
    from tdp.factory import select_backend

    device = next(profile for profile in DEVICE_TABLE if profile.key == "rog_xbox_ally_x")
    folder = tmp_path / "root/sys/devices/platform/asus-nb-wmi"
    folder.mkdir(parents=True)
    nodes = [folder / name for name in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_fppt")]
    for node in nodes:
        node.write_text("5")
    plugin, _backend = make_plugin(_thirty())
    plugin._device = device
    plugin._tdp_backend = backend = select_backend(
        device, root=str(tmp_path / "root"), ryzenadj_resolve=lambda: None, os_id="bazzite",
    )
    assert backend.name == "asus-nb-wmi"

    plugin._seed_tdp_from_hardware()
    default = plugin._tdp_profiles.effective(None)["pl1"]
    assert default > 5
    plugin._current_appid = "1"
    plugin._tdp_profiles.set_pl1("game", 20, appid="1")
    assert asyncio.run(plugin._apply_tdp_now("lifecycle")).ok
    plugin._current_appid = None
    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    assert int(nodes[0].read_text()) == device.tdp_default
    assert plugin._restore_power_handoff()
    assert int(nodes[0].read_text()) == device.tdp_default


def _flat(watts):
    return {"pl1": watts, "pl2": watts, "pl3": watts}


def _play_with_own_power(plugin):
    plugin._current_appid = "1"
    plugin._tdp_profiles.set_pl1("game", 8, appid="1")


@pytest.mark.parametrize("before", [
    _play_with_own_power, lambda plugin: plugin._settings.update(eco_enabled=True),
])
def test_power_first_chosen_after_a_game_or_eco_still_gives_back_the_machines(make_plugin, before):
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    plugin._seed_tdp_from_hardware()
    before(plugin)
    _settle(plugin)
    assert backend.rails["pl1"] < 10
    asyncio.run(plugin.set_tdp_watts(15, "global"))
    plugin._current_appid = None
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == _flat(30)


def test_the_power_found_outlives_the_plugin(make_plugin):
    plugin, _ = make_plugin(_thirty(), backend_cls=Asus)
    asyncio.run(plugin.set_tdp_watts(15, "global"))
    plugin, backend = make_plugin(_flat(8), backend_cls=Asus)
    _settle(plugin)
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == _flat(30)


@pytest.mark.parametrize("battery,rails", [(80, _flat(8)), (15, _flat(10))])
def test_a_doubtful_reading_is_replaced_after_a_reboot(make_plugin, monkeypatch, tmp_path, battery, rails):
    boot = ["one"]

    def start(rails, battery=80):
        plugin, backend = make_plugin(rails, backend_cls=Asus, battery=battery)
        monkeypatch.setitem(type(plugin)._borrow_machine_power.__globals__, "_current_boot_id", lambda: boot[0])
        return plugin, backend

    if battery == 80:  # updated from a version that kept no record of the power it found
        plugin, _ = start(rails)
        path = tmp_path / "tdp_profiles.json"
        path.write_text('{"global": {"pl1": 15, "mode": "estable", "off2": 0, "off3": 0}, "games": {}}')
        plugin, _ = start(rails)
        assert not plugin._tdp_profiles.seed_pending
        _settle(plugin)
    else:
        plugin, _ = start(rails, battery)
        asyncio.run(plugin.set_tdp_watts(15, "global"))
    boot[0] = "two"
    plugin, _ = start(_flat(15))  # SteamOS applies at boot the limit Panel left in its slider
    _settle(plugin)
    assert plugin._tdp_profiles.loan("charger")["own"] is None
    boot[0] = "three"
    plugin, _ = start(_thirty())
    _settle(plugin)
    boot[0] = "four"
    plugin, backend = start(_flat(8))
    _settle(plugin)
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == _flat(30)


def test_a_refused_give_back_is_reported_and_tried_again(make_plugin):
    from tdp.types import TdpResult

    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    asyncio.run(plugin.set_tdp_watts(15, "global"))
    accept, backend.set_levels = backend.set_levels, lambda pl1, *_: TdpResult(pl1, None, False, "busy")
    plugin._settings["tdp_control_enabled"] = False
    assert plugin._restore_power_handoff() is False
    backend.set_levels = accept
    assert plugin._restore_power_handoff() is True
    assert backend.rails == _flat(30)


def test_a_give_back_refused_as_the_control_goes_off_is_tried_again_by_itself(make_plugin, monkeypatch):
    monkeypatch.setattr("time.monotonic", lambda: 900.0)
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    asyncio.run(plugin.set_tdp_watts(15, "global"))
    _refuse(plugin, backend, plugin.set_tdp_control_enabled(False))
    assert backend.rails == _flat(15)
    accept, tried = backend.set_levels, []
    backend.set_levels = lambda pl1, *_: tried.append(pl1) or TdpResult(pl1, None, False, "refused")
    for now in (902.0, 928.0, 1000.0, 1002.0, 1004.0):
        _tick(plugin, monkeypatch, now)
        assert bool(tried) is (now >= 1000.0)
    assert tried == [30], "not at every tick"
    backend.set_levels = accept
    _tick(plugin, monkeypatch, 1040.0)
    assert backend.rails == _thirty()
    backend.rails.update(_flat(9))  # chosen elsewhere
    _tick(plugin, monkeypatch, 1080.0)
    assert backend.rails == _flat(9)


def test_a_refused_give_back_still_hands_the_power_to_handheld_daemon(make_plugin):
    from tdp.types import TdpResult

    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    asyncio.run(plugin.set_tdp_watts(15, "global"))
    asked = []
    plugin._settings.update(hhd_tdp_prev=True, tdp_control_enabled=False)
    plugin._hhd_tdp_client = types.SimpleNamespace(set_tdp_enable=lambda on: asked.append(on) or on)
    accept, backend.set_levels = backend.set_levels, lambda pl1, *_: TdpResult(pl1, None, False, "busy")
    assert plugin._restore_power_handoff() is True
    assert asked == [True]
    backend.set_levels = accept
    backend.rails.update(_flat(25))
    assert plugin._restore_power_handoff() is True
    assert backend.rails == _flat(25), "what Handheld Daemon chose is not overwritten later"


def test_one_missed_answer_from_handheld_daemon_is_not_a_daemon_that_let_go(make_plugin, monkeypatch):
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    _choose(plugin, backend, 17)
    answer = [True]
    plugin._controller_backend = types.SimpleNamespace(manager="hhd")
    plugin._hhd_tdp_client = types.SimpleNamespace(current_tdp_enable=lambda: answer[0])
    now = _fight(plugin, backend, monkeypatch, 6)
    assert plugin._tdp_yielded
    backend.writes.clear()
    answer[0] = None
    for _ in range(2):
        now += 16
        _tick(plugin, monkeypatch, now)
    assert plugin._tdp_yielded and backend.writes == []
    now += 16
    _tick(plugin, monkeypatch, now)
    assert not plugin._tdp_yielded, "a daemon that never answers again is gone"


def test_unloading_leaves_the_cpu_limits_of_another_tool(make_plugin):
    plugin, _ = make_plugin(_thirty(), backend_cls=Asus)
    applied = []
    plugin._run_cpu_apply = lambda *args, **kwargs: applied.append(args) or types.SimpleNamespace(ok=True)
    plugin._record_cpu_result = lambda *args: None
    plugin._settings["tdp_control_enabled"] = False
    assert plugin._release_cpu_controls_sync("unload") and applied == []
    # Killed while its own limits were on: they are lifted, whoever has the power now.
    plugin._cpu_managed = True

    def full_disk():
        raise OSError(28, "No space left on device")

    plugin._save = full_disk
    assert plugin._release_cpu_controls_sync("unload") and len(applied) == 1


def test_a_low_battery_reading_taken_by_download_mode_is_not_kept_for_good(make_plugin, monkeypatch):
    boot = ["one"]

    def start(rails, battery):
        plugin, backend = make_plugin(rails, backend_cls=Asus, battery=battery)
        monkeypatch.setitem(type(plugin)._borrow_machine_power.__globals__, "_current_boot_id", lambda: boot[0])
        return plugin, backend

    plugin, _ = start(_flat(9), 15)
    plugin._settings["eco_enabled"] = True
    plugin._save()
    _settle(plugin)
    boot[0] = "two"
    plugin, backend = start(_thirty(), 80)
    _settle(plugin)
    assert backend.rails["pl1"] == 7
    plugin._settings["eco_enabled"] = False
    _settle(plugin)
    assert backend.rails == _flat(30)


def test_a_machine_without_battery_gets_its_power_back_too(make_plugin):
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus, battery=None)
    plugin._battery.read = lambda: {"present": False, "percent": None}
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == _flat(30)


@pytest.mark.parametrize("release", ["switch", "unload"])
def test_the_limits_of_the_low_battery_hold_do_not_stay_in_the_chip(make_plugin, release):
    from test_tdp_guard_rpc import FakeLowBatteryHoldBackend

    chip = {}

    class Hold(FakeLowBatteryHoldBackend):
        unverified_hold_restore = {"pl1": 15, "pl2": 15, "pl3": 20}

        def release_hold(self):
            chip.update(self.unverified_hold_restore)
            return super().release_hold()

    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    write = backend.set_levels
    backend.set_levels = lambda pl1, pl2, pl3, ac: chip.update(pl1=pl1, pl2=pl2, pl3=pl3) or write(pl1, pl2, pl3, ac)
    plugin._low_battery_hold_backend = Hold()
    _settle(plugin)
    plugin._battery = types.SimpleNamespace(read=lambda: {"present": True, "percent": 15, "status": "Discharging"})
    plugin._settings["low_battery_tdp_hold"] = True
    _settle(plugin)
    if release == "switch":
        asyncio.run(plugin.set_tdp_control_enabled(False))
    else:
        assert plugin._restore_power_handoff() is True
    assert chip == _flat(30), "the firmware rails already read 30"


def test_a_failed_take_leaves_the_power_to_handheld_daemon_for_good(make_plugin):
    from tdp.types import TdpResult

    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    hhd = {"on": True}
    plugin._controller_backend = types.SimpleNamespace(manager="hhd")
    plugin._hhd_tdp_client = types.SimpleNamespace(
        current_tdp_enable=lambda: hhd["on"], set_tdp_enable=lambda on: hhd.update(on=on) or on,
    )
    plugin._tdp_profiles.set_pl1("global", 20)
    accept, backend.set_levels = backend.set_levels, lambda pl1, *_: TdpResult(pl1, None, False, "rejected")
    assert asyncio.run(plugin.take_tdp_control())["ok"] is False
    backend.set_levels = accept
    backend.rails.update(_flat(12))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == _flat(12)


def test_a_disabled_cpu_module_leaves_the_cpu_to_other_tools(make_plugin):
    plugin, _ = make_plugin(_thirty(), backend_cls=Asus)
    plugin._settings.update(tdp_control_enabled=False, disabled_modules=["system"])
    plugin._cpu_profiles.set_smt("global", False)
    applied = []
    plugin._run_cpu_apply = lambda *args, **_: applied.append(args)
    plugin._apply_cpu()
    assert applied == []


@pytest.mark.parametrize("chosen_since, ends_at", [(None, 30), (9, 9)])
def test_a_refused_give_back_is_retried_only_while_nobody_chose_another_power(make_plugin, chosen_since, ends_at):
    from tdp.types import TdpResult

    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    accept, backend.set_levels = backend.set_levels, lambda pl1, *_: TdpResult(pl1, None, False, "refused")
    asyncio.run(plugin.set_tdp_control_enabled(False))
    backend.set_levels = accept
    if chosen_since:
        backend.rails.update(_flat(chosen_since))
    for game in ("42", "43"):
        asyncio.run(plugin.set_current_game(game, "Game", "unknown"))
        assert backend.rails == _flat(ends_at)


def test_the_firmwares_named_mode_comes_back_instead_of_fixed_watts(make_plugin):
    class Modes(Asus):
        mode = "balanced"

        def read_profile(self):
            return self.mode

        def set_profile(self, name):
            self.mode = name
            return True

        def set_levels(self, *rails):
            self.mode = "custom"
            return super().set_levels(*rails)

    plugin, backend = make_plugin(_thirty(), backend_cls=Modes)
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    assert backend.mode == "custom"
    backend.writes.clear()
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert (backend.mode, backend.writes) == ("balanced", [])


def test_a_refused_give_back_is_finished_after_steams_slider_moves(make_plugin):
    from tdp.types import TdpResult

    plugin, backend = make_plugin(_flat(15), backend_cls=Asus)
    asyncio.run(plugin.set_tdp_watts(20, "global"))
    accept, backend.set_levels = backend.set_levels, lambda pl1, *_: TdpResult(pl1, None, False, "refused")
    asyncio.run(plugin.set_tdp_control_enabled(False))
    backend.set_levels = accept
    asyncio.run(plugin.prepare_steam_tdp_release(35, 20))
    backend.rails.update(_flat(35))  # SteamOS with no limit
    assert asyncio.run(plugin.restore_tdp_after_steam_sync(False)) == {"ok": True}
    assert backend.rails == _flat(15)


class LenovoModes(FirmwareAttrBackend):
    """The kernel's contract: a named mode shows its own watts and refuses others."""

    WATTS = {"low-power": (8, 8, 8), "balanced": (15, 15, 20), "performance": (30, 32, 35)}
    ATTRS = ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt")

    def boot(self, mode, custom):
        self.custom = list(custom)
        self._show(mode)

    def _show(self, mode):
        super()._write(os.path.join(self._pp_dir, "profile"), mode)
        for attr, watts in zip(self.ATTRS, self.WATTS.get(mode, self.custom)):
            super()._write(self._attr(attr), watts)

    def _write(self, path, value):
        if path.endswith("/profile"):
            self._show(value)
            return True
        if self.read_profile() != "custom":
            return False
        self.custom[[self._attr(attr) for attr in self.ATTRS].index(path)] = int(value)
        return super()._write(path, value)

    def state(self):
        return self.read_profile(), tuple(self._read_int(self._attr(attr)) for attr in self.ATTRS)


@pytest.fixture
def lenovo(make_plugin, tmp_path):
    def build(mode, custom=(15, 15, 15), hands_back=True):
        root = str(tmp_path / "root")
        for attr in LenovoModes.ATTRS:
            _mk_attr(root, "lenovo-wmi-other-0", attr, 15, 5, 40)
        _mk_profile(root)
        plugin, _ = make_plugin(_thirty())
        backend = LenovoModes(
            "lenovo-wmi-other", TdpLimits(5, 15, 30, 30), root=root, profile_name="lenovo-wmi-gamezone",
            safety_lock_path=str(tmp_path / "tx"), ownership_lock_path=str(tmp_path / "own"),
            restore_on_release=hands_back, relinquish_failed_restore=hands_back,
        )
        backend.boot(mode, custom)
        plugin._tdp_backend = backend
        plugin._device = dataclasses.replace(plugin._device, firmware_modes=True)
        return plugin, backend
    return build


@pytest.mark.parametrize("hands_back", [True, False])
def test_a_lenovo_nobody_chose_watts_for_is_back_in_its_mode_after_a_game(lenovo, hands_back):
    plugin, backend = lenovo("balanced", hands_back=hands_back)
    plugin._tdp_profiles.set_pl1("game", 12, appid="10")
    plugin._current_appid = "10"
    _settle(plugin)
    assert backend.state()[0] == "custom"
    plugin._current_appid = None
    _settle(plugin)
    assert backend.state() == ("balanced", (15, 15, 20))
    _settle(plugin)
    assert backend.state() == ("balanced", (15, 15, 20))


def test_watts_picked_in_steam_replace_the_mode_a_lenovo_had_before_the_game(lenovo):
    plugin, backend = lenovo("balanced")
    plugin._tdp_profiles.set_pl1("game", 10, appid="10")
    plugin._current_appid = "10"
    _settle(plugin)
    asyncio.run(plugin.prepare_steam_tdp_release())
    plugin._current_appid = None
    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    asyncio.run(plugin.adopt_steam_tdp(12))
    plugin._steam_release_until = 0.0
    _settle(plugin)
    assert backend.state() == ("custom", (12, 12, 12))


@pytest.mark.parametrize("unload", [True, False])
def test_letting_go_from_a_mode_chosen_in_panel_brings_the_found_watts_back(lenovo, unload):
    plugin, backend = lenovo("custom")
    asyncio.run(plugin.set_tdp_watts(9, "global"))
    asyncio.run(plugin.set_tdp_firmware_mode("performance"))
    assert backend.state()[0] == "performance"
    if unload:
        plugin._restore_power_handoff()
    else:
        asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.state() == ("custom", (15, 15, 15))


def test_letting_go_from_watts_after_a_panel_mode_brings_the_found_mode_back(lenovo):
    plugin, backend = lenovo("balanced")
    asyncio.run(plugin.set_tdp_firmware_mode("performance"))
    asyncio.run(plugin.set_tdp_watts(9, "global"))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.state()[0] == "balanced"


@pytest.mark.parametrize("unload", [True, False])
@pytest.mark.parametrize("found", ["performance", "custom"])
def test_letting_go_after_two_panel_modes_brings_the_found_power_back(lenovo, found, unload):
    plugin, backend = lenovo(found, custom=(25, 25, 25))
    before = backend.state()
    asyncio.run(plugin.set_tdp_firmware_mode("low-power"))
    asyncio.run(plugin.set_tdp_watts(14, "global"))
    asyncio.run(plugin.set_tdp_firmware_mode("balanced"))
    if unload:
        plugin._restore_power_handoff()
    else:
        asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.state() == before


def _low_battery(plugin, percent=15):
    plugin._battery = types.SimpleNamespace(read=lambda: {"present": True, "percent": percent, "status": "Discharging"})


def test_the_power_found_on_low_battery_comes_back_after_a_panel_mode(lenovo):
    plugin, backend = lenovo("custom", custom=(25, 25, 25))
    asyncio.run(plugin.set_tdp_watts(14, "global"))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    _low_battery(plugin)
    asyncio.run(plugin.set_tdp_control_enabled(True))
    asyncio.run(plugin.set_tdp_firmware_mode("low-power"))
    _low_battery(plugin, 80)
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.state() == ("custom", (25, 25, 25))


def test_the_power_found_on_low_battery_comes_back_after_choosing_watts(make_plugin):
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    _low_battery(plugin)
    asyncio.run(plugin.set_tdp_control_enabled(True))
    asyncio.run(plugin.set_tdp_watts(14, "global"))
    _low_battery(plugin, 80)
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == _thirty()


def test_custom_leaves_a_panel_mode_when_the_power_was_first_seen_on_low_battery(lenovo):
    plugin, backend = lenovo("custom", custom=(25, 25, 25))
    _low_battery(plugin)
    asyncio.run(plugin.set_tdp_firmware_mode("low-power"))
    asyncio.run(plugin.set_tdp_firmware_mode("custom"))
    assert backend.state() == ("custom", (25, 25, 25))


def _refuse(plugin, backend, let_go):
    from tdp.types import TdpResult

    accept, backend.set_levels = backend.set_levels, lambda pl1, *_: TdpResult(pl1, None, False, "refused")
    asyncio.run(let_go)
    backend.set_levels = accept


def test_a_refusal_is_forgotten_once_panel_is_in_charge_again(make_plugin):
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    plugin._reapply_all = lambda *_args, **_kwargs: None
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    _refuse(plugin, backend, plugin.set_ui_module("power", True))
    asyncio.run(plugin.set_ui_module("power", False))
    asyncio.run(plugin.set_tdp_watts(20, "global"))
    asyncio.run(plugin.set_ui_module("power", True))
    assert backend.rails == _flat(30)


def test_a_refusal_survives_a_restart(make_plugin):
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    _refuse(plugin, backend, plugin.set_tdp_control_enabled(False))
    plugin, backend = make_plugin(_flat(9), backend_cls=Asus)  # chosen elsewhere meanwhile
    asyncio.run(plugin.set_current_game("42", "Game", "unknown"))
    assert backend.rails == _flat(9)


def test_steamos_maximum_is_not_taken_for_the_machines_power(make_plugin):
    plugin, backend = make_plugin(_flat(15), backend_cls=Asus)
    asyncio.run(plugin.set_tdp_watts(20, "global"))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    asyncio.run(plugin.prepare_steam_tdp_release(33, 20))
    backend.rails.update(_flat(33))
    asyncio.run(plugin.set_tdp_control_enabled(True))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == _flat(15)


@pytest.fixture
def wmi(make_plugin, tmp_path, monkeypatch):
    """An ASUS whose driver restores what it found by itself: 25 W on battery, 30 W on the charger."""
    folder = tmp_path / "root/sys/devices/platform/asus-nb-wmi"
    folder.mkdir(parents=True)
    nodes = [folder / name for name in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_fppt")]

    def chip(watts=None):
        for node in nodes if watts else ():
            node.write_text(str(watts))
        return [int(node.read_text()) for node in nodes]

    def charger(on):
        monkeypatch.setattr("main.read_on_ac", lambda root="/": on)

    chip(30)
    plugin, _ = make_plugin(_thirty())
    plugin._tdp_backend = AsusNbWmiBackend(
        TdpLimits(7, 17, 25, 30), root=str(tmp_path / "root"), ownership_lock_path=str(tmp_path / "own"),
    )
    return plugin, chip, charger


@pytest.mark.parametrize("chosen,left", [(None, 30), (20, 20)])
def test_an_asus_that_refuses_its_power_back_gets_it_later_unless_another_was_chosen(wmi, monkeypatch, chosen, left):
    monkeypatch.setattr("time.monotonic", lambda: 900.0)
    plugin, chip, _charger = wmi
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    with monkeypatch.context() as refusing:
        refusing.setattr(plugin._tdp_backend, "_write", lambda *_args: False)
        asyncio.run(plugin.set_tdp_control_enabled(False))
    assert chip() == [12] * 3
    if chosen:
        chip(chosen)
    _tick(plugin, monkeypatch, 1000.0)
    _tick(plugin, monkeypatch, 1040.0)
    assert chip() == [left] * 3
    asyncio.run(plugin.set_tdp_control_enabled(True))
    assert chip() == [12] * 3


def test_an_asus_gets_boost_limits_above_panels_back_whole_after_a_refusal(wmi, monkeypatch):
    monkeypatch.setattr("time.monotonic", lambda: 900.0)
    plugin, chip, _charger = wmi
    for node, watts in zip(plugin._tdp_backend._paths.values(), (30, 43, 53)):
        with open(node, "w") as file:
            file.write(str(watts))
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    with monkeypatch.context() as refusing:
        refusing.setattr(plugin._tdp_backend, "_write", lambda *_args: False)
        asyncio.run(plugin.set_tdp_control_enabled(False))
    assert chip() == [12] * 3
    _tick(plugin, monkeypatch, 1000.0)
    assert chip() == [30, 43, 53]


def test_an_asus_that_refused_every_write_takes_the_chosen_power_later(wmi, monkeypatch):
    plugin, chip, _charger = wmi
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    chip(18)
    write, backend = plugin._tdp_backend._write, plugin._tdp_backend
    left = [1]  # the first rail goes in, then neither the rest nor the way back does
    monkeypatch.setattr(backend, "_write", lambda *args: bool(left) and left.pop() and write(*args))
    asyncio.run(plugin.set_tdp_watts(14, "global"))
    assert backend.safety_locked
    monkeypatch.setattr(backend, "_write", write)
    asyncio.run(plugin._probe_tdp_backend())
    assert max(chip()) <= 18, "the machine's own power is not for now"
    _settle(plugin)
    assert chip() == [14] * 3
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert chip() == [30] * 3


def test_an_asus_nobody_has_written_to_since_it_started_gets_its_default_back_after_a_refusal(wmi, monkeypatch):
    monkeypatch.setattr("time.monotonic", lambda: 900.0)
    plugin, chip, _charger = wmi
    chip(5)  # the driver's placeholder
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    with monkeypatch.context() as refusing:
        refusing.setattr(plugin._tdp_backend, "_write", lambda *_args: False)
        asyncio.run(plugin.set_tdp_control_enabled(False))
    assert chip() == [12] * 3
    _tick(plugin, monkeypatch, 1000.0)
    assert chip() == [17] * 3


def test_control_back_on_after_a_refusal_does_not_take_a_games_power_for_the_machines(wmi, monkeypatch):
    plugin, chip, _charger = wmi
    chip(5)  # the driver's placeholder
    plugin._tdp_profiles.set_pl1("game", 12, appid="1")
    plugin._current_appid = "1"
    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    assert chip() == [12] * 3
    with monkeypatch.context() as refusing:
        refusing.setattr(plugin._tdp_backend, "_write", lambda *_args: False)
        asyncio.run(plugin.set_tdp_control_enabled(False))
    asyncio.run(plugin.set_tdp_control_enabled(True))
    plugin._current_appid = None
    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    _tick(plugin, monkeypatch, 1000.0)
    _tick(plugin, monkeypatch, 1040.0)
    assert chip() == [17] * 3


def test_a_power_refused_back_waits_while_the_desktop_mode_sets_it(make_plugin, monkeypatch):
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    asyncio.run(plugin.set_tdp_watts(15, "global"))
    _refuse(plugin, backend, plugin.set_tdp_control_enabled(False))
    monkeypatch.setattr(plugin, "_desktop_power_active", lambda: True)
    _tick(plugin, monkeypatch, 1000.0)
    assert backend.rails == _flat(15)


@pytest.mark.parametrize("found_on_ac", [False, True])
def test_the_charger_does_not_change_what_goes_back(wmi, found_on_ac):
    plugin, chip, charger = wmi
    charger(found_on_ac)
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    charger(not found_on_ac)
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert chip() == [30, 30, 30]


def _play(plugin, watts):
    _settle(plugin)
    plugin._tdp_profiles.set_pl1("game", watts, appid="10")
    for appid in ("10", None, None):
        plugin._current_appid = appid
        _settle(plugin)


def test_a_game_on_battery_does_not_lower_the_machine_for_good(wmi):
    plugin, chip, charger = wmi
    charger(False)
    _play(plugin, 12)
    charger(True)
    _settle(plugin)
    assert chip() == [30, 30, 30]


def test_unloading_after_a_game_keeps_the_power_chosen_since(wmi):
    plugin, chip, charger = wmi
    charger(True)
    _play(plugin, 12)
    chip(8)
    _settle(plugin)
    plugin._restore_power_handoff()
    assert chip() == [8, 8, 8]


def test_a_boost_above_panels_range_goes_back_whole(make_plugin, tmp_path):
    root = str(tmp_path / "root")
    attributes = ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt")
    for attribute, watts in zip(attributes, (30, 43, 53)):
        _mk_attr(root, "asus-armoury", attribute, watts, 7, watts)
    plugin, _backend = make_plugin(_thirty(), on_ac=True)
    backend = plugin._tdp_backend = FirmwareAttrBackend(
        "asus-armoury", TdpLimits(7, 17, 25, 30), root=root, safety_lock_path=str(tmp_path / "lock"),
    )

    def rails():
        return [backend._read_int(backend._attr(attribute)) for attribute in attributes]

    _settle(plugin)
    plugin._current_appid = "1"
    plugin._tdp_profiles.set_pl1("game", 10, appid="1")
    _settle(plugin)
    assert rails()[0] == 10
    plugin._current_appid = None
    _settle(plugin)
    assert rails() == [30, 43, 53]
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert rails() == [30, 43, 53]


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("found", [(28, 32, 40), (45, 45, 45), (3, 3, 3)])
def test_ryzenadj_gives_back_each_rail(make_plugin, tmp_path, strict, found):
    from tdp.ryzenadj import RyzenadjBackend

    chip = dict(zip(("stapm", "slow", "fast"), found))

    def run(argv, **_kwargs):
        for rail in chip:
            if f"--{rail}-limit" in argv:
                chip[rail] = int(argv[argv.index(f"--{rail}-limit") + 1]) // 1000
        table = {"STAPM LIMIT": "stapm", "PPT LIMIT FAST": "fast", "PPT LIMIT SLOW": "slow"}
        info = "".join(f"| {label} | {chip[rail]}.000 | x |\n" for label, rail in table.items())
        return types.SimpleNamespace(returncode=0, stdout=info, stderr="")

    plugin, _backend = make_plugin(_flat(28))
    plugin._tdp_backend = RyzenadjBackend(
        TdpLimits(4, 15, 35, 35), resolve=lambda: "ryzenadj", runner=run,
        require_readback=strict, safety_lock_path=str(tmp_path / "lock"),
    )
    plugin._tdp_backend.probe()
    _settle(plugin)
    asyncio.run(plugin.set_tdp_watts(10, "global"))
    assert set(chip.values()) == {10}
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert tuple(chip.values()) == found


def test_the_firmware_mode_survives_a_quick_off_on_off(lenovo):
    plugin, backend = lenovo("balanced")
    asyncio.run(plugin.set_tdp_watts(9, "global"))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    asyncio.run(plugin.prepare_steam_tdp_release())
    backend.set_profile("custom")  # SteamOS, putting its limit back
    asyncio.run(plugin.set_tdp_control_enabled(True))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.read_profile() == "balanced"


@pytest.mark.parametrize("how", ["game", "off"])
@pytest.mark.parametrize("chosen", [None, 12])
def test_what_the_battery_does_not_take_goes_back_with_the_charger(make_plugin, tmp_path, monkeypatch, how, chosen):
    root = str(tmp_path / "root")
    attributes = ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt")

    def charger(connected):
        monkeypatch.setattr("main.read_on_ac", lambda root="/": connected)
        for attribute, top in zip(attributes, (30, 43, 53) if connected else (25, 30, 35)):
            with open(os.path.join(os.path.dirname(backend._attr(attribute)), "max_value"), "w") as node:
                node.write(str(top))

    def rails():
        return [backend._read_int(backend._attr(attribute)) for attribute in attributes]

    for attribute, top in zip(attributes, (30, 43, 53)):
        _mk_attr(root, "asus-armoury", attribute, 30, 7, top)
    plugin, _backend = make_plugin(_thirty(), on_ac=True)
    backend = plugin._tdp_backend = FirmwareAttrBackend(
        "asus-armoury", TdpLimits(7, 17, 25, 30), root=root, safety_lock_path=str(tmp_path / "lock"),
    )
    _settle(plugin)
    plugin._current_appid = "1"
    plugin._tdp_profiles.set_pl1("game", 10, appid="1")
    _settle(plugin)
    charger(False)
    if how == "off":
        asyncio.run(plugin.set_tdp_control_enabled(False))
    plugin._current_appid = None
    _settle(plugin)
    assert rails() == [25, 30, 30]
    if chosen:
        for attribute in attributes:
            with open(backend._attr(attribute), "w") as node:
                node.write(str(chosen))
    _tick(plugin, monkeypatch, 1000.0)
    charger(True)
    for now in (1002.0, 1004.0, 1019.0):
        _tick(plugin, monkeypatch, now)
    assert rails() == [chosen or 30] * 3
    assert not plugin._tdp_profiles.power_borrowed


def test_a_power_below_panels_range_goes_back_too(make_plugin, tmp_path):
    root = str(tmp_path / "root")
    for attribute in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"):
        _mk_attr(root, "asus-armoury", attribute, 5, 5, 30)
    plugin, _backend = make_plugin(_flat(5))
    backend = plugin._tdp_backend = FirmwareAttrBackend(
        "asus-armoury", TdpLimits(7, 17, 25, 30), root=root, safety_lock_path=str(tmp_path / "lock"),
    )
    _settle(plugin)
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.read_applied() == 5


def test_nothing_is_written_until_every_limit_can_be_read(make_plugin):
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    pl3 = backend.rails.pop("pl3")
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    assert backend.writes == []
    backend.rails["pl3"] = pl3 + 10
    _settle(plugin)
    assert backend.rails == _flat(12)
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == {"pl1": 30, "pl2": 30, "pl3": 40}


def test_a_machine_that_cannot_be_read_still_takes_the_chosen_power(make_plugin):
    class Mute(Asus):
        tells_power = False

        def observe(self):
            return TdpObservation(readable=False, surfaces={self.name: {"pl1": RailReading(None)}})

    plugin, backend = make_plugin(_thirty(), backend_cls=Mute)
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    assert backend.rails["pl1"] == 12


def test_a_power_chosen_on_one_limit_only_is_noticed_after_a_refusal(make_plugin, monkeypatch):
    monkeypatch.setattr("time.monotonic", lambda: 900.0)
    plugin, backend = make_plugin({"pl1": 20, "pl2": 25, "pl3": 30}, backend_cls=Asus)
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    asyncio.run(plugin.set_tdp_levels(3, 6, "global"))
    _refuse(plugin, backend, plugin.set_tdp_control_enabled(False))
    backend.rails["pl1"] = 15  # what Panel had on pl2
    _tick(plugin, monkeypatch, 1000.0)
    assert backend.rails == {"pl1": 15, "pl2": 15, "pl3": 21}


def test_ryzenadj_owes_the_limits_that_did_not_go_back():
    from tdp.ryzenadj import RyzenadjBackend

    backend = RyzenadjBackend(TdpLimits(5, 15, 30, 35), resolve=lambda: "ryzenadj")
    backend._apply_limits = lambda *_args, **_kwargs: 0
    backend._read_snapshot = lambda: {"stapm": 18, "slow": 10, "fast": 10}
    assert not backend.give_back_targets({"pl1": 18, "pl2": 22, "pl3": 28}, True).ok


def test_handheld_daemon_started_after_panel_is_not_fought(make_plugin, monkeypatch):
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    _choose(plugin, backend, 17)
    _rivals(plugin)
    plugin._controller_backend.manager = None
    plugin._hhd_tdp_client = types.SimpleNamespace(current_tdp_enable=lambda: True)
    _fight(plugin, backend, monkeypatch, 6)
    assert len(backend.writes) <= 2
    assert asyncio.run(plugin.get_tdp_conflict())["hhd_managing"]

    async def take():
        return {"ok": taken.append(True) is None}

    taken, plugin.take_tdp_control = [], take
    asyncio.run(plugin._take_tdp_if_hhd_manages())
    assert taken


@pytest.mark.parametrize("content,watts", [
    ('{"global":', None),
    ('[]', None),
    ('{"seed_pending": true, "power_known": true, "power_read": [9000, 9000, 9000]}', None),
    ("{}", None),
    ('{"global": null, "games": {}}', None),
    ('{"global": {"pl1": "x", "mode": "estable"}}', None),
    ('{"global": {"pl1": -5, "mode": "estable"}}', None),
    ('{"global": {"pl1": 11, "mode": "estable", "off2": "x"}}', 11),
    ('{"global": {"pl1": 11}, "games": {"42": {"pl1": null, "mode": "auto"}}}', 11),
    ('{"global": {"pl1": 11}, "power": {"loans": {"charger": {"own": [14]}}}}', 11),
    ('{"global": {"pl1": 11}, "power": {"loans": {"charger": {"own": [9000, 9000, 9000]}}}}', 11),
])
def test_a_damaged_profile_file_never_decides_the_power(make_plugin, tmp_path, content, watts):
    (tmp_path / "tdp_profiles.json").write_text(content)
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    plugin._seed_tdp_from_hardware()
    _settle(plugin)
    assert backend.rails == (_flat(watts) if watts else _thirty())
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == _thirty()


def test_a_desktop_power_above_any_handhelds_survives_a_restart(tmp_path):
    path = str(tmp_path / "tdp_profiles.json")
    store = ProfileStore(path, 65)
    store.mirror_machine_power(125, 253, 4096)
    store.see("charger", (125, 253, 4096))
    store.set_pl1("global", 65)
    assert ProfileStore(path, 65).seen("charger") == (125, 253, 4096)


def test_a_limit_left_out_of_one_reading_is_not_made_up(make_plugin):
    class Partial(Asus):
        hidden = False

        def observe(self):
            observation = super().observe()
            self.partial_read = self.hidden
            if self.hidden:
                rails = observation.surfaces[self.name]
                observation.surfaces[self.name] = {"pl1": rails["pl1"]}
            return observation

        def level_limits(self):
            return {}

    plugin, backend = make_plugin({"pl1": 15, "pl2": 25, "pl3": 30}, backend_cls=Partial)
    plugin._seed_tdp_from_hardware()
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    backend.hidden = True
    asyncio.run(plugin.set_tdp_control_enabled(True))
    asyncio.run(plugin.set_tdp_watts(10, "global"))
    backend.hidden = False
    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    assert backend.rails["pl1"] == 10
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == {"pl1": 15, "pl2": 25, "pl3": 30}


@pytest.mark.parametrize("chosen,works", ((True, True), (True, False), (False, True)))
def test_a_late_handheld_daemon_gives_way_only_if_the_user_chose_panel(make_plugin, monkeypatch, chosen, works):
    plugin, backend = make_plugin(_thirty(), backend_cls=Asus)
    _choose(plugin, backend, 17)
    _rivals(plugin)
    plugin._settings["hhd_tdp_takeover"] = chosen
    plugin._hhd_tdp_client = types.SimpleNamespace(current_tdp_enable=lambda: True)
    taken = []

    async def take():
        taken.append(True)
        return {"ok": works}

    plugin.take_tdp_control = take
    monkeypatch.setattr(plugin, "_tdp_guard_tick", lambda *_: setattr(plugin, "_tdp_yielded", True))
    plugin._hhd_tdp_managed = True
    for managing in (False, True, True, True):  # it gave way to another plugin first
        plugin._hhd_tdp_client.current_tdp_enable = lambda managing=managing: managing
        plugin._tdp_yielded = False
        asyncio.run(plugin._guard_tdp())
    assert taken == ([True] if chosen else [])
