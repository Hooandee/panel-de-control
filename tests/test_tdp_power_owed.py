import asyncio
import itertools
import json
import time
from pathlib import Path

import pytest

from tdp import firmware_attr, steamdeck_hwmon
from tdp.asus_nb_wmi import AsusNbWmiBackend
from device_profiles import DEVICE_TABLE
from device_quirks import legion_go_2_83n0_firmware_attr_quirks
from tdp.factory import select_backend
from tdp.firmware_attr import FirmwareAttrBackend
from tdp.intel_rapl import IntelRaplBackend
from tdp.ryzenadj import RyzenadjBackend
from tdp.types import RailReading, TdpLimits, TdpResult
from test_steam_tdp_sync import GoS
from test_tdp_factory import _mk_dmi, _mk_legion_firmware, _p, _set_fw_current
from test_tdp_firmware_attr import _mk_attr
from test_tdp_handover_faults import FOUND, _meanwhile, chip  # noqa: F401
from test_tdp_intel_rapl import _FALLBACK, _LEGACY, _MMIO, _mk_rapl, _read_uw
from test_tdp_leaves_machine_alone import LenovoModes, _flat, _settle, lenovo, wmi  # noqa: F401
from test_tdp_msi_claw_intel import _MSR, _claw_profile, _make_claw_dmi, _make_firmware, _make_rapl, _select
from test_tdp_power_sources import ATTRIBUTES, TOPS, ally, claw_a8, deck  # noqa: F401
from test_tdp_rog_ally_ownership import ALLY, REPORT, ally as ally_rc71l  # noqa: F401
from test_tdp_seed import make_plugin  # noqa: F401

run = asyncio.run


@pytest.fixture
def advance(monkeypatch):
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)

    def tick(plugin, times=40):
        nonlocal now
        for _ in range(times):
            now += plugin._tdp_guard_delay()
            plugin._tdp_guard_tick(now)

    return tick


def test_a_restart_before_steam_lifts_its_limit_still_undoes_its_maximum(make_plugin, advance):  # noqa: F811
    plugin, hw = make_plugin(FOUND, on_ac=True, backend_cls=GoS)
    assert run(plugin.set_tdp_watts(12, "global"))["ok"]
    assert run(plugin.get_steam_tdp_sync())["active"]
    run(plugin.set_tdp_control_enabled(False))
    assert hw.rails == FOUND
    plugin, hw = make_plugin(hw.rails, on_ac=True, backend_cls=GoS)
    assert run(plugin.get_steam_tdp_sync())["release"]
    run(plugin.prepare_steam_tdp_release(40, 12))
    hw.rails.update(_flat(40))
    run(plugin.restore_tdp_after_steam_sync(False, 40))
    advance(plugin)
    assert hw.rails == FOUND


def test_steams_maximum_after_a_game_is_undone_even_if_the_interface_stops(make_plugin, advance):  # noqa: F811
    plugin, hw = make_plugin(FOUND, on_ac=True, backend_cls=GoS)
    plugin._seed_tdp_from_hardware()
    plugin._current_appid = "42"
    assert run(plugin.set_tdp_watts(12, "game", "42"))["ok"]
    assert run(plugin.get_steam_tdp_sync())["active"]
    plugin._current_appid = None
    _settle(plugin)
    assert hw.rails == FOUND
    assert run(plugin.get_steam_tdp_sync())["release"]
    run(plugin.prepare_steam_tdp_release(40, 12))
    hw.rails.update(_flat(40))
    advance(plugin)
    assert hw.rails == FOUND


def test_each_limit_the_table_tells_goes_back_to_its_own_watts(chip, monkeypatch, advance):  # noqa: F811
    plugin = chip.plugin
    before = dict(chip.watts)
    with monkeypatch.context() as patch:
        patch.setattr(chip, "LABELS", {"STAPM LIMIT": "stapm", "PPT LIMIT FAST": "fast"})
        run(plugin.set_tdp_watts(10, "global"))
        advance(plugin, 10)
    advance(plugin)
    assert chip.watts["stapm"] == 10
    run(plugin.set_tdp_control_enabled(False))
    advance(plugin)
    assert chip.watts == {**before, "slow": before["stapm"]}


def test_a_cut_right_after_changing_the_firmware_mode_still_gives_it_back(lenovo, make_plugin, monkeypatch, advance):  # noqa: F811
    plugin, hw = lenovo("balanced")
    write = hw.set_profile

    def stop(mode):
        assert write(mode)
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(hw, "set_profile", stop)
        with pytest.raises(KeyboardInterrupt):
            run(plugin.set_tdp_firmware_mode("performance"))
    assert hw.read_profile() == "performance"
    restarted, _ = make_plugin(_flat(15))
    restarted._tdp_backend, restarted._device = hw, plugin._device
    restarted._seed_tdp_from_hardware()
    _settle(restarted)
    advance(restarted, 3)
    run(restarted.set_tdp_control_enabled(False))
    advance(restarted)
    assert hw.read_profile() == "balanced"


def test_a_full_disk_while_letting_go_does_not_undo_a_later_choice_on_the_deck(deck, monkeypatch, advance, make_plugin):  # noqa: F811
    plugin, hw = deck

    def full(*args):
        patch.setattr(plugin._store, "save", full)
        raise OSError(28, "ENOSPC")

    with monkeypatch.context() as patch:
        patch.setattr("tdp_profiles.atomic_json_save", full)
        run(plugin.set_tdp_control_enabled(False))
    assert hw() == [15, 15]
    assert plugin._store.load({"tdp_control_enabled": True})["tdp_control_enabled"] is False
    hw(8)
    again, _ = make_plugin(_flat(8), on_ac=True)
    again._tdp_backend, again._device = plugin._tdp_backend, plugin._device
    again._gpu_clock = plugin._gpu_clock
    again._power_ownership.observe(None, "inactive")
    again._seed_tdp_from_hardware()
    assert again._settings.get("steamdeck_ppt_previous") is not None
    again._restore_steamdeck_startup_ppt()
    assert again._game_power_write_allowed()
    again._restore_power_handoff()
    advance(again)
    assert hw() == [8, 8]


def test_a_power_chosen_while_steam_lifts_its_limit_is_the_one_given_back_next_time(make_plugin, advance):  # noqa: F811
    plugin, hw = make_plugin(FOUND, backend_cls=GoS)
    run(plugin.set_tdp_watts(10, "global"))
    run(plugin.set_tdp_control_enabled(False))
    assert hw.rails == FOUND
    run(plugin.prepare_steam_tdp_release(40, 10))
    hw.rails.update(_flat(40))
    hw.rails.update(_flat(13))
    run(plugin.restore_tdp_after_steam_sync(False, 40))
    assert hw.rails == _flat(13)
    advance(plugin, 1)
    run(plugin.set_tdp_control_enabled(True))
    advance(plugin)
    assert hw.rails == _flat(10)
    run(plugin.set_tdp_control_enabled(False))
    advance(plugin)
    assert hw.rails == _flat(13)


def test_a_maximum_chosen_while_panel_was_stopped_stays(make_plugin, monkeypatch):  # noqa: F811
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    plugin, hw = make_plugin(FOUND, on_ac=True, backend_cls=GoS)
    run(plugin.set_tdp_watts(12, "global"))
    run(plugin.set_tdp_control_enabled(False))
    run(plugin.prepare_steam_tdp_release(40, 12))
    hw.rails.update(_flat(40))
    assert run(plugin.restore_tdp_after_steam_sync(False, 40))["ok"]
    assert hw.rails == FOUND
    now += 600
    hw.rails.update(_flat(40))
    now += 600
    plugin, hw = make_plugin(hw.rails, on_ac=True, backend_cls=GoS)
    plugin._restore_power_handoff()
    for _ in range(40):
        now += 2
        plugin._tdp_guard_tick(now)
    assert hw.rails == _flat(40)


def test_a_power_chosen_while_panel_was_unloaded_is_the_one_given_back(make_plugin, advance):  # noqa: F811
    plugin, hw = make_plugin(FOUND, on_ac=True, backend_cls=GoS)
    run(plugin.set_tdp_watts(12, "global"))
    plugin._begin_tdp_shutdown()
    plugin._restore_power_handoff()
    assert hw.rails == FOUND
    hw.rails.update(_flat(16))
    again, hw = make_plugin(hw.rails, on_ac=True, backend_cls=GoS)
    again._seed_tdp_from_hardware()
    _settle(again)
    assert hw.rails == _flat(12)
    run(again.set_tdp_control_enabled(False))
    advance(again)
    assert hw.rails == _flat(16)


def test_unplugging_while_the_return_is_checked_keeps_each_sources_power(ally, monkeypatch):  # noqa: F811
    plugin = ally.plugin
    ally.charger(False)
    own = (14, 17, 20)
    ally.write(own)
    ally.tick()
    assert run(plugin.set_tdp_watts(10, "global"))["ok"]
    ally.charger(True)
    assert ally.rails() == (10, 10, 10)
    assert plugin._own_power("charger") == TOPS[True]
    observe = ally.backend.observe

    def unplug():
        result = observe()
        if (plugin._tdp_profiles.loan("charger") or {}).get("giving") and ally.rails() == (10, 10, 10):
            ally.charger(False, ticks=0)
        return result

    with monkeypatch.context() as patch:
        patch.setattr(ally.backend, "observe", unplug)
        run(plugin.set_tdp_control_enabled(False))
    ally.tick(40)
    battery = ally.rails()
    ally.charger(True, ticks=40)
    assert (battery, ally.rails()) == (own, TOPS[True])


def test_an_order_for_the_charger_writes_nothing_on_battery(ally, monkeypatch):  # noqa: F811
    plugin = ally.plugin
    ally.charger(False, ticks=0)
    own = (14, 17, 20)
    ally.write(own)
    ally.charger(True)
    apply = ally.backend.apply_targets
    records = []
    persist = ally.backend._safety_lock.persist_payload

    def saved(payload):
        ok = persist(payload)
        if ok:
            records.append(payload)
        return ok

    def unplug(*args):
        ally.charger(False, ticks=0)
        return apply(*args)

    with monkeypatch.context() as patch:
        patch.setattr(ally.backend, "apply_targets", unplug)
        patch.setattr(ally.backend._safety_lock, "persist_payload", saved)
        run(plugin.set_tdp_watts(10, "global"))
    assert not records
    assert ally.rails() == own
    ally.tick(10)
    run(plugin.set_tdp_control_enabled(False))
    ally.tick(40)
    assert ally.rails() == own


def test_a_gpd_gets_all_its_limits_back(chip, tmp_path, advance):  # noqa: F811
    root = str(tmp_path)
    _mk_dmi(root, "GPD", "G1617-02")
    plugin = chip.plugin
    plugin._device = _p("gpd_win_mini_2025")
    plugin._tdp_backend = select_backend(plugin._device, root=root, ryzenadj_resolve=lambda: "ryzenadj")
    assert plugin._tdp_backend._power_only_retry
    plugin._tdp_backend._runner = chip.run
    chip.watts.update(stapm=22, slow=26, fast=30)
    before = dict(chip.watts)
    plugin._seed_tdp_from_hardware()
    run(plugin.set_tdp_watts(28, "global"))
    advance(plugin, 40)
    assert chip.watts["stapm"] == 28
    run(plugin.set_tdp_control_enabled(False))
    advance(plugin)
    assert chip.watts == before


def test_a_full_disk_while_letting_go_does_not_undo_a_later_choice_on_the_claw(make_plugin, tmp_path, monkeypatch, advance):  # noqa: F811
    root = str(tmp_path / "root")
    _make_claw_dmi(root)
    fw = Path(_make_firmware(root, 22, 26))
    _make_rapl(root, _MMIO, 22, 37)
    _make_rapl(root, _MSR, 30, 37)
    nodes = [fw / name / "current_value" for name in ("ppt_pl1_spl", "ppt_pl2_sppt")]

    def boot():
        plugin, _ = make_plugin(_flat(30), on_ac=True)
        plugin._tdp_backend, plugin._device = _select(root), _claw_profile()
        plugin._recover_tdp_runtime_transaction()
        plugin._seed_tdp_from_hardware()
        return plugin

    def full(*args):
        raise OSError(28, "ENOSPC")

    plugin = boot()
    assert run(plugin.set_tdp_watts(10, "global"))["ok"]
    with monkeypatch.context() as patch:
        patch.setattr("tdp_profiles.atomic_json_save", full)
        run(plugin.set_tdp_control_enabled(False))
    assert [int(node.read_text()) for node in nodes] == [22, 26]
    for node in nodes:
        node.write_text("13")
    again = boot()
    assert not again._tdp_control_on()
    again._restore_power_handoff()
    advance(again)
    assert [int(node.read_text()) for node in nodes] == [13, 13]


def test_a_power_chosen_after_a_return_nobody_could_confirm_stays(chip, monkeypatch, advance):  # noqa: F811
    plugin = chip.plugin
    before = dict(chip.watts)
    assert run(plugin.set_tdp_watts(10, "global"))["ok"]
    real = chip.run

    def lose_readback(argv, **kwargs):
        if "--stapm-limit" in argv:
            chip.trouble = "empty"
        return real(argv, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(plugin._tdp_backend, "_runner", lose_readback)
        run(plugin.set_tdp_control_enabled(False))
    assert chip.watts == before
    assert plugin._tdp_profiles.power_borrowed
    advance(plugin, 20)
    chip.trouble = None
    chip.watts.update(stapm=13, slow=13, fast=13)
    advance(plugin)
    assert set(chip.watts.values()) == {13}


def test_a_late_answer_from_steamos_after_a_game_is_undone(make_plugin, monkeypatch):  # noqa: F811
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    plugin, hw = make_plugin(FOUND, on_ac=True, backend_cls=GoS)
    plugin._seed_tdp_from_hardware()
    plugin._current_appid = "42"
    assert run(plugin.set_tdp_watts(12, "game", "42"))["ok"]
    plugin._current_appid = None
    _settle(plugin)
    assert hw.rails == FOUND
    run(plugin.prepare_steam_tdp_release(40, 12))
    now += 1
    run(plugin.restore_tdp_after_steam_sync(False, 40))
    now += 1
    plugin._tdp_guard_tick(now)
    now += 1.5
    run(plugin.restore_tdp_after_steam_sync(False, 40))
    now += 0.5
    hw.rails.update(_flat(40))
    for _ in range(20):
        plugin._tdp_guard_tick(now)
        now += 2
    assert hw.rails == FOUND


def test_what_steam_is_about_to_do_is_remembered_with_a_full_disk(make_plugin, monkeypatch, advance):  # noqa: F811
    plugin, hw = make_plugin(FOUND, on_ac=True, backend_cls=GoS)
    run(plugin.set_tdp_watts(12, "global"))
    run(plugin.set_tdp_control_enabled(False))
    assert hw.rails == FOUND

    def full(*args):
        raise OSError(28, "ENOSPC")

    with monkeypatch.context() as patch:
        patch.setattr("tdp_profiles.atomic_json_save", full)
        assert run(plugin.prepare_steam_tdp_release(40, 12))
        hw.rails.update(_flat(40))
    again, hw = make_plugin(hw.rails, on_ac=True, backend_cls=GoS)
    again._restore_power_handoff()
    advance(again)
    assert hw.rails == FOUND


def test_a_global_edit_in_steam_counts_even_if_the_game_gets_its_own_power_meanwhile(make_plugin, monkeypatch, advance):  # noqa: F811
    plugin, hw = make_plugin(FOUND, on_ac=True, backend_cls=GoS)
    run(plugin.set_tdp_watts(17, "global"))
    plugin._set_current_appid("42")
    advance(plugin, 2)
    assert plugin._tdp_profiles.is_following_global("42")
    hw.rails.update(_flat(12))
    result = run(
        _meanwhile(
            monkeypatch,
            plugin.adopt_steam_tdp(12, "42", False, 0.6),
            lambda: plugin.set_tdp_watts(20, "game", "42"),
        )
    )
    assert hw.rails == _flat(20)
    plugin._set_current_appid(None)
    _settle(plugin)
    advance(plugin)
    assert hw.rails == _flat(12), result


def test_the_claw_a8_gets_the_models_power_when_let_go_in_a_game(claw_a8, advance):  # noqa: F811
    plugin = claw_a8
    plugin._current_appid = "1"
    assert run(plugin.set_tdp_watts(10, "game", "1"))["ok"]
    assert plugin._tdp_backend.read_applied() == 10
    run(plugin.set_tdp_control_enabled(False))
    advance(plugin)
    assert plugin._tdp_backend.read_applied() == plugin._tdp_backend.get_limits().default_w


def test_unplugging_while_panel_restarts_gives_the_battery_its_own_power(ally, make_plugin, tmp_path, advance):  # noqa: F811
    original = (14, 17, 20)
    ally.charger(False, ticks=0)
    ally.write(original)
    ally.charger(True)
    assert run(ally.plugin.set_tdp_watts(16, "global"))["ok"]
    ally.charger(False, ticks=0)
    plugin, _ = make_plugin({}, on_ac=False)
    plugin._tdp_backend = FirmwareAttrBackend(
        "asus-armoury", TdpLimits(7, 17, 25, 30), root=str(tmp_path / "root"),
        safety_lock_path=str(tmp_path / "lock"),
    )
    plugin._seed_tdp_from_hardware()
    _settle(plugin)
    advance(plugin, 4)
    assert ally.rails() == (16,) * 3
    run(plugin.set_tdp_control_enabled(False))
    advance(plugin)
    assert ally.rails() == original


def test_a_reading_cut_short_after_steam_answers_does_not_undo_a_choice(make_plugin, monkeypatch, advance):  # noqa: F811
    plugin, hw = make_plugin(FOUND, backend_cls=GoS, on_ac=True)
    plugin._seed_tdp_from_hardware()
    assert run(plugin.set_tdp_watts(10, "global"))["ok"]
    run(plugin.set_tdp_control_enabled(False))
    assert hw.rails == FOUND
    run(plugin.prepare_steam_tdp_release(40, 10))
    hw.rails.update(_flat(40))
    hw.rails.update(_flat(13))
    observe = hw.observe
    calls = []

    def read():
        observation = observe()
        calls.append(1)
        if len(calls) == 2:
            observation.surfaces[hw.name]["pl3"] = RailReading(None)
        return observation

    with monkeypatch.context() as patch:
        patch.setattr(hw, "observe", read)
        run(plugin.restore_tdp_after_steam_sync(False, 40))
    assert calls
    advance(plugin, 1)
    run(plugin.restore_tdp_after_steam_sync(False, 40))
    advance(plugin)
    assert hw.rails == _flat(13)


def test_one_failed_rapl_reading_does_not_raise_the_limit_given_back(make_plugin, tmp_path, monkeypatch, advance):  # noqa: F811
    mmio = _mk_rapl(str(tmp_path), _MMIO, pl1_uw=22_000_000)
    msr = _mk_rapl(str(tmp_path), _LEGACY, pl1_uw=30_000_000)
    plugin, _ = make_plugin(_flat(22), on_ac=True)
    hw = plugin._tdp_backend = IntelRaplBackend(
        _FALLBACK, root=str(tmp_path), sync_surfaces=True, baseline_path=str(tmp_path / "baseline"),
    )
    plugin._seed_tdp_from_hardware()
    read, calls = hw._read_int, []

    def once(path):
        if path == hw._pl1_path(mmio):
            calls.append(1)
            if len(calls) == 2:
                return None
        return read(path)

    with monkeypatch.context() as patch:
        patch.setattr(hw, "_read_int", once)
        run(plugin.set_tdp_watts(12, "global"))
    advance(plugin)
    assert hw.read_applied() == 12
    run(plugin.set_tdp_control_enabled(False))
    advance(plugin)
    assert (_read_uw(mmio, 0), _read_uw(msr, 0)) == (22_000_000, 30_000_000)


def test_the_claw_a8_goes_on_after_a_cut_in_its_first_write(claw_a8, make_plugin, monkeypatch, tmp_path, advance):  # noqa: F811
    hw = claw_a8._tdp_backend
    write = hw._write

    def cut(path, watts):
        assert write(path, watts)
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(hw, "_write", cut)
        with pytest.raises(KeyboardInterrupt):
            run(claw_a8.set_tdp_watts(10, "global"))
    assert (tmp_path / "lock").exists()
    plugin, _ = make_plugin({}, on_ac=True)
    again = plugin._tdp_backend = type(hw)(
        hw.get_limits(), root=str(tmp_path / "root"),
        safety_lock_path=str(tmp_path / "lock"),
    )
    plugin._device = next(d for d in DEVICE_TABLE if d.key == "msi_claw_a8")
    plugin._tdp_external_owner = False
    plugin._recover_tdp_runtime_transaction()
    run(plugin._probe_tdp_backend(force=True))
    assert plugin._tdp_backend is again
    run(plugin.set_tdp_watts(14, "global"))
    for _ in range(3):
        plugin._recover_tdp_runtime_transaction()
        advance(plugin, 5)
    assert again.read_applied() == 14, again.diagnostics()


def test_half_a_row_of_the_table_is_not_a_limit(chip, monkeypatch, advance, tmp_path):  # noqa: F811
    root = str(tmp_path)
    _mk_dmi(root, "GPD", "G1617-02")
    plugin = chip.plugin
    plugin._device = _p("gpd_win_mini_2025")
    plugin._tdp_backend = select_backend(plugin._device, root=root, ryzenadj_resolve=lambda: "ryzenadj")
    assert plugin._tdp_backend._power_only_retry
    plugin._tdp_backend._runner = chip.run
    chip.watts.update(stapm=20)
    plugin._seed_tdp_from_hardware()
    assert plugin._tdp_profiles.seen("charger") == (20, 22, 28)
    sent = []
    first = True

    def runner(argv, **kwargs):
        nonlocal first
        answer = chip.run(argv, **kwargs)
        if "-i" in argv and first:
            first = False
            answer.returncode = -9
            answer.stdout = answer.stdout.split("22.000")[0] + "2"
        if "--slow-limit" in argv:
            sent.append(int(argv[argv.index("--slow-limit") + 1]))
        return answer

    monkeypatch.setattr(plugin._tdp_backend, "_runner", runner)
    run(plugin.set_tdp_watts(25, "global"))
    advance(plugin, 5)
    assert chip.watts["stapm"] == 25
    run(plugin.set_tdp_control_enabled(False))
    advance(plugin)
    assert 2000 not in sent


def test_a_global_edit_in_steam_survives_a_restart_after_the_game_got_its_own_power(make_plugin, monkeypatch):  # noqa: F811
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    plugin, hw = make_plugin(FOUND, backend_cls=GoS)
    run(plugin.set_tdp_watts(17, "global"))
    plugin._set_current_appid("42")
    now += 20
    moved_at = now
    hw.rails.update(_flat(12))
    now += 0.4
    run(plugin.set_tdp_watts(20, "game", "42"))
    now += 6
    plugin, hw = make_plugin(hw.rails, backend_cls=GoS)
    plugin._set_current_appid("42")
    run(plugin.adopt_steam_tdp(12, "42", False, now - moved_at))
    assert plugin._tdp_profiles.effective("42")["pl1"] == 20
    plugin._set_current_appid(None)
    _settle(plugin)
    assert hw.rails == _flat(12)


def test_panels_own_watts_chosen_after_the_return_stay(ally):  # noqa: F811
    ally.charger(False)
    ally.write((14, 17, 20))
    ally.tick()
    ally.charger(True)
    assert run(ally.plugin.set_tdp_watts(16, "global"))["ok"]
    ally.tick()
    ally.charger(False)
    assert ally.rails() == (16,) * 3
    run(ally.plugin.set_tdp_control_enabled(False))
    ally.tick(40)
    assert ally.rails() == (14, 17, 20)
    assert not ally.plugin._tdp_profiles.owes("battery")
    ally.write((16, 16, 16))
    ally.tick(40)
    assert ally.rails() == (16, 16, 16)


def test_control_let_go_with_a_full_disk_stays_off_after_a_restart(make_plugin, monkeypatch, advance):  # noqa: F811
    plugin, hw = make_plugin(FOUND, backend_cls=GoS)
    assert run(plugin.set_tdp_watts(10, "global"))["ok"]

    def full(*args):
        raise OSError(28, "ENOSPC")

    with monkeypatch.context() as patch:
        patch.setattr(plugin._store, "save", full)
        try:
            run(plugin.set_tdp_control_enabled(False))
        except OSError:
            pass
    advance(plugin)
    assert hw.rails == FOUND
    assert not run(plugin.get_tdp_control_enabled())
    hw.rails.update(_flat(13))
    plugin._begin_tdp_shutdown()
    plugin._restore_power_handoff()
    again, hw = make_plugin(hw.rails, backend_cls=GoS)
    _settle(again)
    advance(again)
    assert hw.rails == _flat(13)


def test_the_claw_a8_is_never_asked_for_zero_watts(claw_a8, monkeypatch):  # noqa: F811
    hw = claw_a8._tdp_backend
    write, sent = hw._write, []

    def refuse(path, watts):
        sent.append(watts)
        if len(sent) == 2 or watts == 0:
            hw._last_write_error = "EINVAL"
            return False
        return write(path, watts)

    monkeypatch.setattr(hw, "_write", refuse)
    run(claw_a8.set_tdp_watts(15, "global"))
    assert 0 not in sent


def test_undoing_a_refused_write_on_battery_stays_within_its_limits(ally_rc71l):  # noqa: F811
    for rail, path in ally_rc71l["primary"].items():
        path.write_text(str(REPORT["ac_default"][rail]))
    hw = ally_rc71l["create"]()
    ally_rc71l["rejected"].add(ally_rc71l["primary"]["pl2"])
    assert not hw.set_levels(16, 16, 16, False).ok
    assert not [(node.parent.name, watts) for node, watts in ally_rc71l["writes"]
                if node in ally_rc71l["primary"].values() and watts > int((node.parent / "max_value").read_text())]


def test_a_table_that_stops_telling_a_limit_does_not_block_panel(chip, monkeypatch, advance):  # noqa: F811
    plugin = chip.plugin
    plugin._seed_tdp_from_hardware()
    assert plugin._tdp_profiles.seen("charger") == (18, 22, 28)
    monkeypatch.setattr(chip, "LABELS", {"STAPM LIMIT": "stapm", "PPT LIMIT FAST": "fast"})
    run(plugin.set_tdp_watts(10, "global"))
    advance(plugin, 20)
    assert chip.watts["stapm"] == 10


def test_unplugging_between_limits_keeps_a_battery_power_changed_since_last_seen(ally, monkeypatch):  # noqa: F811
    ally.charger(False)
    ally.write((14, 17, 20))
    ally.tick()
    assert ally.plugin._tdp_profiles.seen("battery") == (14, 17, 20)
    original = (18, 19, 23)
    ally.write(original)
    ally.charger(True)
    write, samples = ally.backend._write, []

    def unplug(path, watts):
        ok = write(path, watts)
        if not samples:
            ally.charger(False, ticks=0)
            samples.append(ally.rails())
        return ok

    with monkeypatch.context() as patch:
        patch.setattr(ally.backend, "_write", unplug)
        run(ally.plugin.set_tdp_watts(16, "global"))
    assert samples == [original]
    ally.tick(10)
    assert ally.rails() == (16,) * 3
    run(ally.plugin.set_tdp_control_enabled(False))
    ally.tick(40)
    assert ally.rails() == original


OWN = {True: (20, 22, 25), False: (14, 17, 20)}


@pytest.fixture
def ally_own(ally):  # noqa: F811
    """Each power source with a power of its own, below its limits."""
    ally.write(OWN[True])
    ally.tick()
    ally.charger(False)
    ally.write(OWN[False])
    ally.tick()
    ally.charger(True)
    return ally


@pytest.mark.parametrize("look", range(1, 6))
def test_the_charger_can_move_at_any_look_of_the_return(ally_own, monkeypatch, look):
    run(ally_own.plugin.set_tdp_watts(10, "global"))
    ally_own.tick()
    observe, looks = ally_own.backend.observe, []

    def moved():
        looks.append(1)
        if len(looks) == look:
            ally_own.charger(False, ticks=0)
        return observe()

    with monkeypatch.context() as patch:
        patch.setattr(ally_own.backend, "observe", moved)
        run(ally_own.plugin.set_tdp_control_enabled(False))
    ally_own.tick(35)
    assert ally_own.rails() == OWN[False]
    ally_own.charger(True, ticks=35)
    assert ally_own.rails() == OWN[True]


@pytest.mark.parametrize("during", ["return", "idle"])
def test_a_power_read_as_the_charger_moves_is_not_the_other_sources(ally_own, monkeypatch, during):
    """On low battery the last power seen is all Panel has to go by."""
    plugin, backend = ally_own.plugin, ally_own.backend
    if during == "return":
        run(plugin.set_tdp_watts(10, "global"))
        ally_own.tick()
        name, call = "_note_power_back", plugin._note_power_back
        target = plugin
    else:
        run(plugin.set_tdp_control_enabled(False))
        name, call = "observe", backend.observe
        target = backend

    def moved(*args):
        ally_own.charger(False, ticks=0)
        return call(*args)

    with monkeypatch.context() as patch:
        patch.setattr(target, name, moved)
        if during == "return":
            run(plugin.set_tdp_control_enabled(False))
        else:
            plugin._finish_power_back()
    ally_own.battery["percent"] = 5
    ally_own.charger(True, ticks=0)
    run(plugin.set_tdp_control_enabled(True))
    run(plugin.set_tdp_watts(12, "global"))
    run(plugin.set_tdp_control_enabled(False))
    ally_own.tick(35)
    assert ally_own.rails() == OWN[True]


def test_a_write_cut_by_the_charger_does_not_forget_what_the_other_source_had(ally_own, monkeypatch):
    plugin, backend = ally_own.plugin, ally_own.backend
    run(plugin.set_tdp_watts(10, "global"))
    ally_own.charger(False)
    ally_own.charger(True)
    plugin._tdp_profiles._seen.clear()
    run_levels, moved = backend.set_levels, []

    def cut(*args):
        if not moved:
            moved.append(ally_own.charger(False, ticks=0))
        return run_levels(*args)

    monkeypatch.setattr(backend, "set_levels", cut)
    run(plugin.set_tdp_watts(12, "global"))
    ally_own.tick()
    run(plugin.set_tdp_control_enabled(False))
    ally_own.tick(5)
    assert ally_own.rails() == OWN[False]


def test_a_cap_on_low_battery_does_not_settle_a_return_that_was_refused(ally_own, monkeypatch):
    plugin, backend = ally_own.plugin, ally_own.backend
    ally_own.charger(False)
    run(plugin.set_tdp_watts(10, "global"))
    ally_own.tick()
    with monkeypatch.context() as patch:
        patch.setattr(backend, "give_back_targets", lambda *_: TdpResult(None, None, False, "refused"))
        run(plugin.set_tdp_control_enabled(False))
    assert ally_own.rails() == (10, 10, 10)
    ally_own.battery["percent"] = 5
    ally_own.write((8, 8, 8))
    ally_own.tick(40)
    ally_own.write((10, 10, 10))
    ally_own.battery["percent"] = 80
    ally_own.tick(40)
    assert ally_own.rails() == OWN[False]


def test_a_charger_whose_limits_stay_low_is_not_written_over_and_over(ally_own, monkeypatch):
    backend, writes = ally_own.backend, []
    run(ally_own.plugin.set_tdp_watts(10, "global"))
    ceilings = [Path(backend._attr(name)).with_name("max_value") for name in ATTRIBUTES]
    for ceiling in ceilings:
        ceiling.write_text("15")
    run(ally_own.plugin.set_tdp_control_enabled(False))
    write = backend._write
    monkeypatch.setattr(backend, "_write", lambda path, watts: writes.append(watts) or write(path, watts))
    ally_own.tick(40)
    assert writes == []
    for ceiling, top in zip(ceilings, TOPS[True]):
        ceiling.write_text(str(top))
    ally_own.tick()
    assert ally_own.rails() == OWN[True]


def test_a_power_chosen_after_a_refused_return_is_the_one_given_back_next(ally_own, monkeypatch):
    plugin = ally_own.plugin
    run(plugin.set_tdp_watts(10, "global"))
    ally_own.tick()
    with monkeypatch.context() as patch:
        patch.setattr(ally_own.backend, "give_back_targets", lambda *_: TdpResult(None, None, False, "refused"))
        run(plugin.set_tdp_control_enabled(False))
    ally_own.write((16, 16, 16))
    run(plugin.set_tdp_control_enabled(True))
    ally_own.tick()
    assert ally_own.rails() == (10, 10, 10)
    run(plugin.set_tdp_control_enabled(False))
    ally_own.tick()
    assert ally_own.rails() == (16, 16, 16)


def test_a_mode_chosen_after_a_refused_return_is_the_one_given_back_next(lenovo, monkeypatch):  # noqa: F811
    plugin, backend = lenovo("custom", custom=LenovoModes.WATTS["performance"])
    run(plugin.set_tdp_watts(9, "global"))
    with monkeypatch.context() as patch:
        patch.setattr(backend, "give_back_targets", lambda *_: TdpResult(None, None, False, "refused"))
        run(plugin.set_tdp_control_enabled(False))
    backend.set_profile("performance")
    run(plugin.set_tdp_control_enabled(True))
    _settle(plugin)
    assert backend.state() == ("custom", (9, 9, 9))
    run(plugin.set_tdp_control_enabled(False))
    assert backend.state()[0] == "performance"


@pytest.mark.parametrize("auto", [False, True])
def test_watts_panel_left_on_the_other_source_before_a_crash_are_not_its_own(ally_own, make_plugin, auto):  # noqa: F811
    plugin, backend = ally_own.plugin, ally_own.backend
    watts = 13 if auto else 10
    run(plugin.set_tdp_watts(10, "global"))
    if auto:
        plugin._tdp_profiles.set_auto_tdp("global", True)
    ally_own.charger(False, ticks=0)
    ally_own.write((watts,) * 3)  # the write that was under way
    again, _ = make_plugin(_flat(watts), on_ac=False)
    again._tdp_backend, again._battery = backend, plugin._battery
    if auto:
        again._tdp_profiles.set_auto_tdp("global", False)
    _settle(again)
    run(again.set_tdp_control_enabled(False))
    _settle(again)
    assert ally_own.rails() == OWN[False]


def test_what_a_source_shows_counts_only_for_that_stay(ally_own):
    plugin = ally_own.plugin
    for taken_along in (False, True):
        run(plugin.set_tdp_control_enabled(True))
        run(plugin.set_tdp_watts(10, "global"))
        ally_own.tick()
        ally_own.charger(False, ticks=0)
        if taken_along:
            ally_own.write((10, 10, 10))
        run(plugin.set_tdp_control_enabled(False))
        ally_own.tick()
        assert ally_own.rails() == OWN[False]
        ally_own.charger(True)
        assert ally_own.rails() == OWN[True]


def test_an_edit_made_in_a_games_own_profile_does_not_lose_to_a_later_global_one(make_plugin, monkeypatch):  # noqa: F811
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    plugin, _ = make_plugin(FOUND, on_ac=True, backend_cls=GoS)
    plugin._current_appid = "42"
    run(plugin.adopt_steam_tdp(10, "42", True))
    now += 5
    run(plugin.set_tdp_watts(20, "global"))
    run(plugin.adopt_steam_tdp(12, "42", True, 3))
    assert plugin._tdp_profiles.effective("42")["pl1"] == 12


def test_what_was_kept_in_memory_does_not_replace_what_the_disk_took_later(make_plugin, monkeypatch, advance):  # noqa: F811
    plugin, hw = make_plugin(FOUND, on_ac=True, backend_cls=GoS)
    run(plugin.set_tdp_watts(12, "global"))

    def full(*args):
        raise OSError(28, "ENOSPC")

    with monkeypatch.context() as patch:
        patch.setattr("tdp_profiles.atomic_json_save", full)
        run(plugin.set_tdp_control_enabled(False))
    advance(plugin)
    hw.rails.update(_flat(16))
    advance(plugin)
    run(plugin.set_tdp_control_enabled(True))
    assert hw.rails == _flat(12)
    again, hw = make_plugin(hw.rails, on_ac=True, backend_cls=GoS)
    _settle(again)
    run(again.set_tdp_control_enabled(False))
    advance(again)
    assert hw.rails == _flat(16)


def test_a_deck_starts_on_a_full_disk_with_a_copy_it_no_longer_needs(deck, monkeypatch, tmp_path):  # noqa: F811
    plugin, chip = deck
    plugin._tdp_profiles.settle()
    chip(8)
    save, room = plugin._store.save, []

    def full(settings):
        if not room:
            raise OSError(28, "ENOSPC")
        save(settings)

    monkeypatch.setattr(plugin._store, "save", full)
    plugin._restore_steamdeck_startup_ppt()
    room.append(1)
    plugin._tdp_guard_tick()
    assert json.loads((tmp_path / "state.json").read_text())["steamdeck_ppt_previous"] is None
    assert chip() == [8, 8]


def _legion(product, key):
    def build(root):
        from test_tdp_factory_matrix import _lenovo, _read_lenovo_rails

        return _lenovo(root, key, product), lambda: _read_lenovo_rails(root)
    return build


def _xbox_ally(root):
    from test_tdp_xbox_ally_x_kernel_pending import (
        _mk_amdgpu_ppt, _mk_armoury_without_limits, _mk_legacy, _mk_thermal_policy, _rc73ya, _select,
    )

    _rc73ya(root)
    _mk_armoury_without_limits(root)
    _mk_legacy(root)
    _mk_thermal_policy(root, 0)
    caps = _mk_amdgpu_ppt(root)
    return _select(root, "rog_xbox_ally"), caps


def _anatase(root):
    from tdp.amd_dptc import AmdDptcBackend
    from test_tdp_anatase_backends import LIMITS, RAILS, _fw_path, _mk_firmware, _mk_profile

    _mk_firmware(root, "amd-dptc", {"pl1": 15, "pl2": 20, "pl3": 25})
    mode = _mk_profile(root)
    return AmdDptcBackend(LIMITS, root=root), lambda: [
        Path(path).read_text().strip() for path in (mode, *(_fw_path(root, "amd-dptc", rail) for rail in RAILS))
    ]


@pytest.mark.parametrize("build", [
    _legion("83N6", "legion_go_s"), _legion("83L3", "legion_go_s"), _legion("83N1", "legion_go_2"),
    _legion("83N0", "legion_go_2"), _legion("83E1", "legion_go"), _xbox_ally, _anatase,
], ids=["83N6", "83L3", "83N1", "83N0", "83E1", "xbox_ally", "anatase"])
def test_each_driver_gets_back_the_power_it_had(make_plugin, tmp_path, advance, build):  # noqa: F811
    backend, shown = build(str(tmp_path / "root"))
    found = shown()
    plugin, _ = make_plugin({}, on_ac=False)
    plugin._tdp_backend = backend
    plugin._tdp_external_owner = False
    assert run(plugin.set_tdp_watts(10, "global"))["ok"]
    assert shown() != found
    run(plugin.set_tdp_control_enabled(False))
    advance(plugin)
    assert shown() == found


@pytest.fixture
def full_disk(monkeypatch):
    def full(*_args):
        raise OSError(28, "ENOSPC")

    with monkeypatch.context() as patch:
        patch.setattr("tdp_profiles.atomic_json_save", full)
        patch.setattr("settings_store.atomic_json_save", full)
        yield patch.undo


def _reloaded(make_plugin, hw, advance):  # noqa: F811
    plugin, hw = make_plugin(hw.rails, backend_cls=GoS)
    _settle(plugin)
    advance(plugin)
    return plugin, hw


def test_control_switched_off_with_a_full_disk_is_still_off_after_a_reload(make_plugin, advance, request):  # noqa: F811
    plugin, hw = make_plugin(FOUND, backend_cls=GoS)
    assert run(plugin.set_tdp_watts(10, "global"))["ok"]
    room = request.getfixturevalue("full_disk")
    run(plugin.set_tdp_control_enabled(False))
    assert hw.rails == FOUND
    room()
    hw.rails.update(_flat(13))
    plugin, hw = _reloaded(make_plugin, hw, advance)
    assert hw.rails == _flat(13) and not plugin._tdp_control_on()
    Path(plugin._store._spare._path).unlink(missing_ok=True)  # as a reboot does
    plugin, hw = _reloaded(make_plugin, hw, advance)
    assert hw.rails == _flat(13) and not plugin._tdp_control_on()


@pytest.mark.parametrize("reload_first", [True, False])
def test_watts_chosen_with_a_full_disk_outlive_a_reload_and_a_reboot(make_plugin, advance, request, reload_first):  # noqa: F811
    plugin, hw = make_plugin(FOUND, backend_cls=GoS)
    assert run(plugin.set_tdp_watts(10, "global"))["ok"]
    room = request.getfixturevalue("full_disk")
    with pytest.raises(OSError):
        run(plugin.set_tdp_watts(13, "global"))
    room()
    if reload_first:
        plugin, hw = _reloaded(make_plugin, hw, advance)
        assert hw.rails == _flat(13)
    advance(plugin)
    Path(plugin._tdp_profiles._spare._path).unlink(missing_ok=True)
    assert _reloaded(make_plugin, hw, advance)[1].rails == _flat(13)


def test_a_damaged_spare_copy_counts_for_nothing(make_plugin, advance, request):  # noqa: F811
    plugin, hw = make_plugin(FOUND, backend_cls=GoS)
    assert run(plugin.set_tdp_watts(10, "global"))["ok"]
    room = request.getfixturevalue("full_disk")
    with pytest.raises(OSError):
        run(plugin.set_tdp_watts(13, "global"))
    room()
    spare = Path(plugin._tdp_profiles._spare._path)
    spare.write_text(spare.read_text().replace("13", "31"))
    assert _reloaded(make_plugin, hw, advance)[1].rails == _flat(10)


def test_one_failed_read_of_the_settings_does_not_switch_control_on(make_plugin, monkeypatch, advance):  # noqa: F811
    plugin, hw = make_plugin(FOUND, backend_cls=GoS)
    run(plugin.set_tdp_watts(10, "global"))
    run(plugin.set_tdp_control_enabled(False))
    hw.rails.update(_flat(13))
    really_open, failed = open, []

    def once(path, *args, **kwargs):
        if str(path) == plugin._store._path and not failed:
            failed.append(path)
            raise OSError(5, "EIO")
        return really_open(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", once)
    again, hw = _reloaded(make_plugin, hw, advance)
    assert failed and hw.rails == _flat(13) and not again._tdp_control_on()


@pytest.mark.parametrize("moment, seen", [("before the write", False), ("with a limit on its way", True)])
def test_an_ally_unplugged_while_panel_writes_keeps_its_battery_power(ally_own, monkeypatch, moment, seen):
    if not seen:
        ally_own.plugin._tdp_profiles._seen.pop("battery")
    target, name = (ally_own.plugin, "_apply_tdp_targets") if moment == "before the write" else (ally_own.backend, "_write")
    apply, unplugged = getattr(target, name), []

    def unplug(*args, **kwargs):
        if not unplugged:
            unplugged.append(ally_own.charger(False, ticks=0))
        return apply(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(target, name, unplug)
        run(ally_own.plugin.set_tdp_watts(10, "global"))
    ally_own.tick(8)
    assert ally_own.rails() == (10,) * 3
    run(ally_own.plugin.set_tdp_control_enabled(False))
    ally_own.tick(40)
    assert ally_own.rails() == OWN[False]


def test_an_ally_on_anatase_unplugged_before_control_goes_off_keeps_its_battery_power(ally_own, tmp_path):
    plugin = ally_own.plugin
    plugin._device, plugin._os_id, plugin._tdp_external_owner = _p("rog_ally"), "anatase", False
    plugin._tdp_backend = select_backend(
        plugin._device, root=str(tmp_path / "root"), os_id="anatase", ryzenadj_resolve=lambda: None,
    )
    assert run(plugin.set_tdp_watts(10, "global"))["ok"]
    ally_own.charger(False, ticks=0)
    run(plugin.set_tdp_control_enabled(False))
    ally_own.tick(40)
    assert ally_own.rails() == OWN[False]


@pytest.mark.parametrize("failed_read", range(1, 8))
def test_one_failed_read_of_a_lenovos_mode_does_not_lose_it(lenovo, monkeypatch, advance, failed_read):  # noqa: F811
    plugin, hw = lenovo("balanced")
    read, reads = hw.read_profile, itertools.count(1)
    monkeypatch.setattr(hw, "read_profile", lambda: None if next(reads) == failed_read else read())
    run(plugin.set_tdp_firmware_mode("performance"))
    advance(plugin)
    run(plugin.set_tdp_control_enabled(False))
    advance(plugin)
    assert read() == "balanced"


def test_watts_picked_in_panel_for_a_game_win_over_an_older_global_edit_in_steam(make_plugin, monkeypatch, advance):  # noqa: F811
    plugin, hw = make_plugin(FOUND, backend_cls=GoS)
    run(plugin.set_tdp_watts(18, "global"))
    advance(plugin, 1)
    plugin._set_current_appid("42")
    run(plugin.adopt_steam_tdp(12, "42", True))
    assert hw.rails == _flat(12)
    advance(plugin, 5)
    run(plugin.set_tdp_watts(21, "game", "42"))
    run(plugin.adopt_steam_tdp(15, "42", False, 0.6))
    advance(plugin)
    assert hw.rails == _flat(21)
    plugin._set_current_appid(None)
    advance(plugin)
    assert hw.rails == _flat(15)


@pytest.mark.parametrize("wait", [4, 4.9])
def test_steams_answer_at_the_very_end_is_undone(chip, monkeypatch, wait):  # noqa: F811
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    plugin, before = chip.plugin, dict(chip.watts)
    assert run(plugin.set_tdp_watts(10, "global"))["ok"]
    assert run(plugin.get_steam_tdp_sync())["active"]
    run(plugin.set_tdp_control_enabled(False))
    run(plugin.prepare_steam_tdp_release(35, 10))
    tick, answered = now + plugin._tdp_guard_delay(), now + wait
    for asked in (now + 1, now + 3.5):
        now = asked
        run(plugin.restore_tdp_after_steam_sync(False, 35))
    now = answered
    chip.watts.update(stapm=35, slow=35, fast=35)
    now = max(now, tick)
    for _ in range(10):
        plugin._tdp_guard_tick(now)
        now += plugin._tdp_guard_delay()
    assert chip.watts == before


def test_a_limit_a_chip_never_tells_does_not_hide_a_failed_read_of_another(chip, monkeypatch, advance):  # noqa: F811
    plugin = chip.plugin
    monkeypatch.setattr(chip, "LABELS", {"STAPM LIMIT": "stapm", "PPT LIMIT FAST": "fast"})
    plugin._seed_tdp_from_hardware()
    _settle(plugin)
    advance(plugin, 5)
    listed, failed = chip.run, []

    def short(argv, **kwargs):
        result = listed(argv, **kwargs)
        if "-i" in argv and not failed:
            failed.append(argv)
            result.stdout = result.stdout.splitlines()[0] + "\n"
        return result

    with monkeypatch.context() as patch:
        patch.setattr(plugin._tdp_backend, "_runner", short)
        run(plugin.set_tdp_watts(10, "global"))
    advance(plugin)
    assert failed and chip.watts["stapm"] == 10
    run(plugin.set_tdp_control_enabled(False))
    advance(plugin)
    assert chip.watts["fast"] == 28


def test_watts_chosen_after_a_return_cut_at_its_end_stay(make_plugin, tmp_path, monkeypatch, advance):  # noqa: F811
    root = str(tmp_path / "root")
    _make_claw_dmi(root)
    firmware = Path(_make_firmware(root, 22, 26))
    _make_rapl(root, _MMIO, 22, 37)
    _make_rapl(root, _MSR, 30, 37)
    nodes = [firmware / name / "current_value" for name in ("ppt_pl1_spl", "ppt_pl2_sppt")]

    def boot():
        plugin, _ = make_plugin(_flat(30), on_ac=True)
        plugin._tdp_backend, plugin._device = _select(root), _claw_profile()
        run(plugin._recover_tdp_startup_state())
        plugin._seed_tdp_from_hardware()
        return plugin

    def cut():
        raise KeyboardInterrupt

    plugin = boot()
    assert run(plugin.set_tdp_watts(10, "global"))["ok"]
    with monkeypatch.context() as patch:
        patch.setattr(plugin._tdp_backend._manual._safety_lock, "clear", cut)
        with pytest.raises(KeyboardInterrupt):
            run(plugin.set_tdp_control_enabled(False))
    assert [int(node.read_text()) for node in nodes] == [22, 26]
    for node in nodes:
        node.write_text("13")
    plugin = boot()
    plugin._restore_power_handoff()
    advance(plugin)
    assert [int(node.read_text()) for node in nodes] == [13, 13]


def test_an_older_unfinished_write_out_of_range_never_reaches_a_claw_a8(claw_a8, tmp_path, monkeypatch):  # noqa: F811
    path = tmp_path / "lock"
    path.write_text(json.dumps({"state": "transaction_pending", "profile": None, "snapshot": {
        "msi-claw-a8-firmware/pl1": 1, "msi-claw-a8-firmware/pl2": 18, "msi-claw-a8-firmware/pl3": 18,
    }}))
    hw = claw_a8._tdp_backend = type(claw_a8._tdp_backend)(
        TdpLimits(8, 17, 30, 35), root=str(tmp_path / "root"), safety_lock_path=str(path),
    )
    write, sent = hw._write, []
    monkeypatch.setattr(hw, "_write", lambda node, watts: sent.append(watts) or write(node, watts))
    assert claw_a8._recover_tdp_runtime_transaction()
    assert sent == [] and not path.exists()


def test_an_older_baseline_below_the_range_is_raised_to_it(tmp_path):
    zone = _mk_rapl(str(tmp_path), _MMIO, pl1_uw=12_000_000)
    path = tmp_path / "baseline"
    path.write_text(json.dumps({"state": "baseline", "pl1_uw": {Path(zone).name: 2_000_000}}))
    IntelRaplBackend(_FALLBACK, root=str(tmp_path), baseline_path=str(path), sync_surfaces=True).release()
    assert _read_uw(zone, 0) >= _FALLBACK.min_w * 1_000_000


def test_a_maximum_picked_with_control_off_outlives_a_restart(make_plugin, advance):  # noqa: F811
    plugin, hw = make_plugin(FOUND, on_ac=True, backend_cls=GoS)
    assert run(plugin.set_tdp_watts(12, "global"))["ok"]
    run(plugin.set_tdp_control_enabled(False))
    advance(plugin, 3)
    hw.rails.update(_flat(40))
    advance(plugin, 3)
    plugin, hw = make_plugin(hw.rails, on_ac=True, backend_cls=GoS)
    advance(plugin)
    assert hw.rails == _flat(40)


def test_unplugging_before_steams_maximum_is_undone_still_owes_the_charger_its_power(ally):  # noqa: F811
    ally.write((18, 22, 28))
    ally.tick()
    p = ally.plugin
    assert run(p.set_tdp_watts(10, "global"))["ok"]
    assert run(p.get_steam_tdp_sync())["active"]
    run(p.set_ui_module("power", True))
    assert ally.rails() == (18, 22, 28)
    run(p.prepare_steam_tdp_release(30, 10))
    ally.write((30, 30, 30))
    ally.charger(False, ticks=0)
    run(p.restore_tdp_after_steam_sync(False, 30))
    ally.tick(12)
    ally.charger(True, ticks=40)
    assert ally.rails() == (18, 22, 28)


def test_the_claw_a8_is_never_asked_for_less_than_its_minimum(claw_a8, tmp_path, monkeypatch):  # noqa: F811
    old = claw_a8._tdp_backend
    assert old.set_tdp(12, True).ok
    path = tmp_path / "lock"
    path.write_text(
        json.dumps(
            {
                "state": "transaction_pending",
                "profile": None,
                "snapshot": {
                    f"{old.name}/pl{i}": w for i, w in enumerate((6, 18, 18), 1)
                },
                "targets": {f"{old.name}/pl{i}": 12 for i in range(1, 4)},
            }
        )
    )
    hw = claw_a8._tdp_backend = type(old)(
        old.get_limits(), root=str(tmp_path / "root"), safety_lock_path=str(path)
    )
    write, sent = hw._write, []

    def track(node, watts):
        sent.append(watts)
        return watts >= 8 and write(node, watts)

    monkeypatch.setattr(hw, "_write", track)
    run(claw_a8._recover_tdp_startup_state())
    assert all(w >= 8 for w in sent), sent


@pytest.mark.parametrize(
    "data", [b"", b"\xff", b'{"state":"baseline","pl1_uw":{"intel-rapl-mmio:0":"?"}}']
)
def test_a_damaged_rapl_copy_leaves_panels_own_record_in_charge(make_plugin, tmp_path, advance, data):  # noqa: F811
    from test_tdp_intel_rapl import _mk_rapl, _MMIO, _FALLBACK, _read_uw
    from tdp.intel_rapl import IntelRaplBackend

    zone = _mk_rapl(str(tmp_path), _MMIO, pl1_uw=21_000_000)
    lock = tmp_path / "rapl-lock"
    p, _ = make_plugin(FOUND, on_ac=True)
    p._tdp_backend = IntelRaplBackend(
        _FALLBACK, root=str(tmp_path), baseline_path=str(lock), sync_surfaces=True
    )
    assert run(p.set_tdp_watts(12, "global"))["ok"]
    assert _read_uw(zone, 0) == 12_000_000
    assert lock.exists() and p._tdp_profiles.loan("charger")["own"][0] == 21
    lock.write_bytes(data)
    run(p.set_ui_module("power", True))
    advance(p, 100)
    assert _read_uw(zone, 0) == 21_000_000


def test_a_damaged_copy_never_asks_ryzenadj_for_impossible_watts(chip, tmp_path):  # noqa: F811
    from tdp.ryzenadj import RyzenadjBackend

    path = tmp_path / "ryzenadj.lock"
    path.write_text(
        json.dumps(
            {
                "state": "circuit_open_transaction",
                "target": 12,
                "experimental": False,
                "baseline_mw": {"stapm": 18000, "fast": 928000, "slow": 22000},
            }
        )
    )
    chip.watts.update(stapm=12, slow=12, fast=12)
    hw = chip.plugin._tdp_backend = RyzenadjBackend(
        chip.plugin._tdp_backend.get_limits(),
        resolve=lambda: "ryzenadj",
        runner=chip.run,
        require_readback=True,
        safety_lock_path=str(path),
    )
    assert hw.safety_locked
    run(chip.plugin._recover_tdp_startup_state())
    assert chip.watts["fast"] <= 2 * hw.get_limits().max_ac_w


def test_a_model_field_that_could_not_be_read_does_not_forget_the_power(make_plugin, monkeypatch, advance):  # noqa: F811
    import sysfs

    read = sysfs.read_str
    failed = []

    def dmi(path, *args, **kwargs):
        if str(path).endswith("/dmi/id/sys_vendor"):
            return "LENOVO"
        if str(path).endswith("/dmi/id/board_name"):
            if not failed and lose_once:
                failed.append(path)
                return None
            return "83N6"
        return read(path, *args, **kwargs)

    lose_once = False
    monkeypatch.setattr(sysfs, "read_str", dmi)
    p, hw = make_plugin(FOUND, backend_cls=GoS)
    assert run(p.set_tdp_watts(12, "global"))["ok"]
    assert p._tdp_profiles._machine.endswith("/83N6")
    lose_once = True
    p, hw = make_plugin(hw.rails, backend_cls=GoS)
    assert failed
    _settle(p)
    advance(p)
    run(p.set_ui_module("power", True))
    advance(p)
    assert hw.rails == FOUND


def test_power_switched_off_in_settings_with_a_full_disk_stays_off(make_plugin, monkeypatch, advance):  # noqa: F811
    p, hw = make_plugin(FOUND, backend_cls=GoS)
    assert run(p.set_tdp_watts(10, "global"))["ok"]

    def full(*args):
        raise OSError(28, "ENOSPC")

    with monkeypatch.context() as patch:
        patch.setattr("settings_store.atomic_json_save", full)
        try:
            run(p.set_ui_module("power", True))
        except OSError:
            pass
    advance(p, 40)
    assert "power" in run(p.get_ui_modules())["disabled"]
    assert hw.rails == FOUND
    hw.rails.update(_flat(16))
    p, hw = make_plugin(hw.rails, backend_cls=GoS)
    _settle(p)
    advance(p)
    assert hw.rails == _flat(16) and not p._tdp_control_on()


def test_letting_go_during_steams_game_gives_the_power_back_when_it_closes(deck, advance):  # noqa: F811
    p, hw = deck
    assert run(p.get_steam_tdp_sync())["active"]
    hw(7)
    run(p.set_current_game("42", steam_profile="active"))
    assert not p._game_power_write_allowed()
    run(p.set_ui_module("power", True))
    assert hw() == [7, 7]
    hw(10)
    run(p.set_current_game(None, steam_profile="inactive"))
    assert run(p.get_steam_tdp_sync())["release"]
    run(p.prepare_steam_tdp_release(15, 10))
    hw(15)
    run(p.restore_tdp_after_steam_sync(False, 15))
    advance(p)
    assert hw() == [15, 15]


def test_how_steams_slider_was_survives_a_restart_with_a_full_disk(make_plugin, monkeypatch):  # noqa: F811
    loans = {"global": {"before": {"enabled": False, "value": 40}, "shown": {"enabled": True, "value": 10}}}
    plugin, hw = make_plugin(FOUND, backend_cls=GoS)

    def full(*_args):
        raise OSError(28, "ENOSPC")

    with monkeypatch.context() as patch:
        patch.setattr("settings_store.atomic_json_save", full)
        assert not run(plugin.keep_steam_slider_loans(loans))
    plugin, _hw = make_plugin(hw.rails, backend_cls=GoS)
    assert run(plugin.get_steam_slider_loans()) == loans


def test_a_boost_limit_ignored_once_is_written_again(chip, monkeypatch, advance):  # noqa: F811
    p = chip.plugin
    chip.watts.update(stapm=8, slow=8, fast=8)
    native = chip.run
    missed = []

    def runner(argv, **kwargs):
        was = chip.watts["fast"]
        result = native(argv, **kwargs)
        if "--fast-limit" in argv and not missed:
            missed.append(argv)
            chip.watts["fast"] = was
        return result

    monkeypatch.setattr(p._tdp_backend, "_runner", runner)
    assert run(p.set_tdp_watts(20, "global"))["ok"]
    advance(p, 100)
    assert missed and chip.watts == dict(stapm=20, slow=20, fast=20)


def test_one_limit_changed_after_a_cut_return_on_the_claw_stays(make_plugin, tmp_path, monkeypatch, advance):  # noqa: F811

    root = str(tmp_path / "root")
    _make_claw_dmi(root)
    fw = Path(_make_firmware(root, 22, 26))
    _make_rapl(root, _MMIO, 22, 37)
    _make_rapl(root, _MSR, 30, 37)
    nodes = [fw / name / "current_value" for name in ATTRIBUTES[:2]]

    def boot():
        p, _ = make_plugin(FOUND, on_ac=True)
        p._tdp_backend, p._device = _select(root), _claw_profile()
        run(p._recover_tdp_startup_state())
        p._seed_tdp_from_hardware()
        return p

    def kill():
        raise KeyboardInterrupt

    p = boot()
    assert run(p.set_tdp_watts(10, "global"))["ok"]
    monkeypatch.setattr(p._tdp_backend._manual._safety_lock, "clear", kill)
    with pytest.raises(KeyboardInterrupt):
        run(p.set_tdp_control_enabled(False))
    assert [int(node.read_text()) for node in nodes] == [22, 26]
    for node in nodes:
        node.write_text("22")
    p = boot()
    p._restore_power_handoff()
    advance(p)
    assert [int(node.read_text()) for node in nodes] == [22, 22]


def test_a_legion_in_a_named_mode_keeps_what_its_custom_mode_held(lenovo):  # noqa: F811
    plugin, hw = lenovo("balanced", custom=(18, 22, 28))
    for watts in (10, 12):
        assert run(plugin.set_tdp_watts(watts, "global"))["ok"]
    run(plugin.set_tdp_control_enabled(False))
    assert hw.state() == ("balanced", hw.WATTS["balanced"])
    assert hw.set_profile("custom")
    assert hw.state()[1] == (18, 22, 28)


def test_a_legion_cut_before_its_named_mode_returns_still_gets_it(lenovo, monkeypatch, advance):  # noqa: F811
    plugin, hw = lenovo("balanced", custom=(18, 22, 28))
    assert run(plugin.set_tdp_watts(10, "global"))["ok"]
    with monkeypatch.context() as patch:
        patch.setattr(hw, "set_profile", lambda _mode: False)
        run(plugin.set_tdp_control_enabled(False))
    assert hw.state() == ("custom", (18, 22, 28))
    advance(plugin)
    assert hw.state() == ("balanced", hw.WATTS["balanced"])


def test_a_damaged_copy_never_asks_a_capped_ryzenadj_for_impossible_watts(tmp_path):  # noqa: F811
    from test_tdp_ryzenadj import _capped_backend, ScriptedRun, _snapshot_info

    (tmp_path / "ryzenadj.lock").write_text(json.dumps({
        "state": "capped_active", "target": 15, "baseline_on_ac": True,
        "baseline_mw": {"stapm": 28000, "fast": 955000, "slow": 45000},
        "experimental": False, "previous_target": None,
    }))
    fake = ScriptedRun(write_rcs=[0], infos=[_snapshot_info(15), _snapshot_info(28, fast=55, slow=45)])
    hw = _capped_backend(tmp_path, fake)
    assert hw.safety_locked
    hw.recover_runtime_transaction()
    assert all("955000" not in argv for argv in fake.writes), fake.writes


def test_a_cut_right_after_entering_custom_keeps_what_it_held(lenovo, monkeypatch, advance):  # noqa: F811
    p, hw = lenovo("balanced", custom=(18, 22, 28))
    clear = hw._safety_lock.clear

    def stop():
        assert clear()
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(hw._safety_lock, "clear", stop)
        with pytest.raises(KeyboardInterrupt):
            run(p.set_tdp_watts(10, "global"))
    assert hw.state() == ("custom", (10, 10, 10))
    again, hw = lenovo(*hw.state())
    run(again._recover_tdp_startup_state())
    again._seed_tdp_from_hardware()
    _settle(again)
    run(again.set_ui_module("power", True))
    advance(again)
    assert hw.read_profile() == "balanced"
    assert hw.set_profile("custom")
    assert hw.state()[1] == (18, 22, 28)


def test_a_damaged_copy_never_asks_ryzenadj_for_less_than_its_minimum(chip, tmp_path):  # noqa: F811
    path = tmp_path / "ryzenadj.lock"
    path.write_text(json.dumps({
        "state": "circuit_open_transaction", "target": 12, "experimental": False,
        "baseline_mw": {"stapm": 180, "fast": 28000, "slow": 22000},
    }))
    chip.watts.update(stapm=12, slow=12, fast=12)
    sent = []

    def runner(argv, **kwargs):
        if "--stapm-limit" in argv:
            sent.append(int(argv[argv.index("--stapm-limit") + 1]))
        return chip.run(argv, **kwargs)

    hw = chip.plugin._tdp_backend = RyzenadjBackend(
        chip.plugin._tdp_backend.get_limits(), resolve=lambda: "ryzenadj",
        runner=runner, require_readback=True, safety_lock_path=str(path),
    )
    assert hw.safety_locked
    run(chip.plugin._recover_tdp_startup_state())
    assert all(mw >= hw.get_limits().min_w * 1000 for mw in sent), sent


def test_custom_mode_is_not_written_over_while_what_it_held_cannot_be_read(lenovo, monkeypatch, advance):  # noqa: F811
    before = (18, 22, 28)
    p, hw = lenovo("balanced", custom=before)
    read = hw._read_int
    failed = []

    def once(path):
        if not failed and path == hw._attr(hw.ATTRS[1]) and hw.read_profile() == "custom":
            failed.append(path)
            return None
        return read(path)

    monkeypatch.setattr(hw, "_read_int", once)
    run(p.set_tdp_watts(10, "global"))
    advance(p)
    assert failed and hw.state() == ("custom", (10, 10, 10))
    run(p.set_ui_module("power", True))
    advance(p)
    assert hw.read_profile() == "balanced"
    assert hw.set_profile("custom")
    assert hw.state()[1] == before


def test_a_limit_refused_once_still_gets_back_into_custom_mode(lenovo, monkeypatch, advance):  # noqa: F811
    before = (18, 22, 28)
    p, hw = lenovo("balanced", custom=before)
    assert run(p.set_tdp_watts(10, "global"))["ok"]
    write = hw._write
    failed = []

    def once(path, value):
        if not failed and path == hw._attr(hw.ATTRS[1]) and value == 22:
            failed.append(value)
            return False
        return write(path, value)

    monkeypatch.setattr(hw, "_write", once)
    run(p.set_ui_module("power", True))
    advance(p)
    assert failed and hw.read_profile() == "balanced"
    assert hw.set_profile("custom")
    assert hw.state()[1] == before


def fail_read_once(p, monkeypatch):
    real, failed = open, []

    def once(path, *args, **kwargs):
        if str(path) == p._tdp_profiles._path and not failed:
            failed.append(path)
            raise OSError(5, "EIO")
        return real(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", once)
    return failed


def test_steams_answer_is_undone_when_the_first_read_of_the_profiles_fails(make_plugin, monkeypatch, advance):  # noqa: F811
    p, hw = make_plugin(FOUND, on_ac=True, backend_cls=GoS)
    assert run(p.set_tdp_watts(12, "global"))["ok"]
    run(p.set_ui_module("power", True))
    assert hw.rails == FOUND
    run(p.prepare_steam_tdp_release(40, 12))
    hw.rails.update(_flat(40))
    failed = fail_read_once(p, monkeypatch)
    again, hw = make_plugin(hw.rails, on_ac=True, backend_cls=GoS)
    run(again._recover_tdp_startup_state())
    again._seed_tdp_from_hardware()
    _settle(again)
    again._restore_power_handoff()
    advance(again)
    assert failed and again._tdp_profiles.readable()
    assert hw.rails == FOUND


def test_an_older_steam_edit_loses_when_the_first_read_of_the_profiles_fails(make_plugin, monkeypatch, advance):  # noqa: F811
    p, hw = make_plugin(FOUND, on_ac=True, backend_cls=GoS)
    assert run(p.set_tdp_watts(11, "global"))["ok"]
    advance(p, 3)
    hw.rails.update(_flat(13))
    moved = time.monotonic() - 0.3
    assert run(p.set_tdp_watts(16, "global"))["ok"]
    p._begin_tdp_shutdown()
    p._restore_power_handoff()
    advance(p, 1)
    failed = fail_read_once(p, monkeypatch)
    again, hw = make_plugin(hw.rails, on_ac=True, backend_cls=GoS)
    run(again._recover_tdp_startup_state())
    again._seed_tdp_from_hardware()
    _settle(again)
    assert failed and hw.rails == _flat(16)
    run(again.adopt_steam_tdp(13, None, False, time.monotonic() - moved))
    advance(again)
    assert hw.rails == _flat(16)


def test_unplugging_while_the_chargers_power_goes_back_leaves_the_batterys_alone(ally, monkeypatch):  # noqa: F811
    p = ally.plugin
    ally.write((30, 43, 53))
    ally.tick()
    ally.charger(False)
    ally.write((14, 17, 20))
    ally.tick()
    ally.charger(True)
    run(p.set_tdp_watts(10, "global"))
    ally.charger(False)
    assert ally.rails() == (10,) * 3
    ally.charger(True)
    assert ally.rails() == (10,) * 3
    write, moved = ally.backend.set_levels, []

    def unplug(*args):
        if not moved:
            moved.append(ally.charger(False, ticks=0))
        return write(*args)

    monkeypatch.setattr(ally.backend, "set_levels", unplug)
    run(p.set_ui_module("power", True))
    ally.tick(50)
    assert moved
    assert ally.rails() == (14, 17, 20)


def restart_ally(ally, make_plugin):
    old = ally.backend
    p, _ = make_plugin(_flat(10), on_ac=False)
    p._tdp_backend = type(old)(
        "asus-armoury", old.get_limits(), root=old._root, safety_lock_path=old._safety_lock._path,
    )
    run(p._recover_tdp_startup_state())
    p._seed_tdp_from_hardware()
    _settle(p)
    return p


def test_a_cut_after_unplugging_in_the_middle_of_an_order_keeps_the_batterys_power(ally, make_plugin, monkeypatch, advance):  # noqa: F811
    p = ally.plugin
    ally.charger(False)
    ally.write((14, 17, 20))
    ally.tick()
    ally.write((18, 19, 23))
    ally.charger(True)
    write = ally.backend.set_levels

    def unplug(*args):
        ally.charger(False, ticks=0)
        write(*args)
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(ally.backend, "set_levels", unplug)
        with pytest.raises(KeyboardInterrupt):
            run(p.set_tdp_watts(10, "global"))
    assert ally.rails() == (18, 19, 23)
    again = restart_ally(ally, make_plugin)
    run(again.set_ui_module("power", True))
    advance(again)
    assert ally.rails() == (18, 19, 23)


def test_ryzenadj_repeats_a_one_watt_change_that_was_ignored(chip, monkeypatch, advance):  # noqa: F811
    p = chip.plugin
    assert run(p.set_tdp_watts(10, "global"))["ok"]
    native, missed = chip.run, []

    def runner(argv, **kwargs):
        if "--stapm-limit" in argv and not missed:
            missed.append(argv)
            return native(["ryzenadj", "-i"])
        return native(argv, **kwargs)

    monkeypatch.setattr(p._tdp_backend, "_runner", runner)
    run(p.set_tdp_watts(11, "global"))
    advance(p, 100)
    assert missed and chip.watts["stapm"] == 11


def test_rapl_repeats_a_one_watt_change_that_was_refused(make_plugin, tmp_path, monkeypatch, advance):  # noqa: F811
    mmio, msr = [_mk_rapl(str(tmp_path), d) for d in (_MMIO, _LEGACY)]
    p, _ = make_plugin(FOUND, on_ac=True)
    hw = p._tdp_backend = IntelRaplBackend(
        _FALLBACK, root=str(tmp_path), sync_surfaces=True, baseline_path=str(tmp_path / "baseline"),
    )
    assert run(p.set_tdp_watts(10, "global"))["ok"]
    write, missed = hw._write, []

    def refuse(path, value):
        if not missed and path == hw._pl1_path(mmio):
            missed.append(value)
            return False
        return write(path, value)

    monkeypatch.setattr(hw, "_write", refuse)
    run(p.set_tdp_watts(11, "global"))
    advance(p, 100)
    assert missed and _read_uw(msr, 0) == 11_000_000
    assert _read_uw(mmio, 0) == 11_000_000


def test_a_claw_gets_back_the_last_watt_automatic_mode_took(make_plugin, tmp_path, monkeypatch, advance):  # noqa: F811
    root = str(tmp_path / "root")
    _make_claw_dmi(root)
    _make_firmware(root, 22, 26)
    mmio = _make_rapl(root, _MMIO, 18, 37)
    _make_rapl(root, _MSR, 30, 37)
    p, _ = make_plugin(FOUND, on_ac=True)
    p._tdp_backend, p._device = _select(root), _claw_profile()
    run(p.set_tdp_watts(12, "global"))
    run(p.set_auto_tdp(True, "global"))
    assert _read_uw(mmio, 0) == 17_000_000
    hw = p._tdp_backend._auto_rapl
    write, missed = hw._write, []

    def ignore(path, value):
        if not missed and path == hw._pl1_path(mmio) and value == 18_000_000:
            missed.append(value)
            return True
        return write(path, value)

    monkeypatch.setattr(hw, "_write", ignore)
    run(p.set_ui_module("power", True))
    advance(p, 100)
    assert missed
    assert _read_uw(mmio, 0) == 18_000_000


def test_steams_maximum_is_recognised_on_the_other_source_after_a_restart(ally, make_plugin, monkeypatch):  # noqa: F811
    p = ally.plugin
    ally.write((18, 22, 28))
    ally.tick()
    assert run(p.set_tdp_watts(10, "global"))["ok"]
    assert run(p.get_steam_tdp_sync())["active"]
    run(p.set_ui_module("power", True))
    assert ally.rails() == (18, 22, 28)
    run(p.prepare_steam_tdp_release(30, 10))
    ally.write((30, 30, 30))
    ally.charger(False, ticks=0)
    again = restart_ally(ally, make_plugin)
    again._restore_power_handoff()
    now = time.monotonic()
    for i in range(1, 50):
        if i == 10:
            ally.charger(True, ticks=0)
        monkeypatch.setattr("time.monotonic", lambda: now + i * 2)
        again._tdp_guard_tick(now + i * 2)
    assert ally.rails() == (18, 22, 28)


def test_the_chargers_watts_are_never_sent_on_battery(ally, monkeypatch):  # noqa: F811
    p, hw = ally.plugin, ally.backend
    assert run(p.set_tdp_watts(10, "global"))["ok"]
    assert p._tdp_profiles.loan("charger")["own"] == list(TOPS[True])
    surfaces, write, moved, bad = hw._transaction_surfaces, hw._write, [], []

    def unplug(targets):
        if not moved and targets.get("pl3") == 53:
            moved.append(ally.charger(False, ticks=0))
        return surfaces(targets)

    def checked(path, value):
        if moved and path in [hw._attr(attr) for attr in ATTRIBUTES]:
            top = int(Path(path).with_name("max_value").read_text())
            if value > top:
                bad.append((Path(path).parent.name, value, top))
                return False
        return write(path, value)

    monkeypatch.setattr(hw, "_transaction_surfaces", unplug)
    monkeypatch.setattr(hw, "_write", checked)
    run(p.set_ui_module("power", True))
    ally.tick(35)
    assert moved and not bad, bad


def test_ryzenadj_repeats_its_first_order_when_ignored(chip, monkeypatch, advance):  # noqa: F811
    p = chip.plugin
    chip.watts.update(stapm=15, slow=15, fast=15)
    p._seed_tdp_from_hardware()
    missed = []

    def runner(argv, **kwargs):
        if "--stapm-limit" in argv and not missed:
            missed.append(argv)
            return chip.run(["ryzenadj", "-i"])
        return chip.run(argv, **kwargs)

    monkeypatch.setattr(p._tdp_backend, "_runner", runner)
    result = run(p.set_tdp_watts(14, "global"))
    advance(p, 100)
    assert missed and chip.watts == dict(stapm=14, slow=14, fast=14), result


def test_ryzenadj_repeats_an_order_one_limit_ignored(chip, monkeypatch, advance):  # noqa: F811
    p = chip.plugin
    assert run(p.set_tdp_watts(15, "global"))["ok"]
    missed = []

    def runner(argv, **kwargs):
        old = chip.watts["slow"]
        response = chip.run(argv, **kwargs)
        if "--slow-limit" in argv and not missed:
            missed.append(argv)
            chip.watts["slow"] = old
        return response

    monkeypatch.setattr(p._tdp_backend, "_runner", runner)
    result = run(p.set_tdp_watts(17, "global"))
    advance(p, 100)
    assert missed and chip.watts == dict(stapm=17, slow=17, fast=17), result


def test_a_legion_gets_its_mode_back_after_one_failed_read_of_the_list(lenovo, monkeypatch, advance):  # noqa: F811
    p, hw = lenovo("balanced", (12, 14, 17))
    read, missed = firmware_attr.read_str, []

    def fail_once(path, *args, **kwargs):
        if str(path).endswith("/choices") and not missed:
            missed.append(path)
            return None
        return read(path, *args, **kwargs)

    monkeypatch.setattr(firmware_attr, "read_str", fail_once)
    assert run(p.set_tdp_watts(10, "global"))["ok"]
    assert hw.state() == ("custom", (10, 10, 10))
    run(p.set_tdp_control_enabled(False))
    advance(p, 50)
    assert missed
    assert hw.state() == ("balanced", (15, 15, 20)), p._tdp_profiles.loans


def test_a_damaged_ryzenadj_copy_is_dropped_whole(chip, tmp_path):  # noqa: F811
    path = tmp_path / "ryzenadj.lock"
    path.write_text(json.dumps({
        "state": "circuit_open_transaction", "target": 12, "experimental": False,
        "baseline_mw": {"stapm": 98000, "fast": 28000, "slow": 22000},
    }))
    chip.watts.update(stapm=12, slow=12, fast=12)
    p = chip.plugin
    p._tdp_backend = RyzenadjBackend(
        p._tdp_backend.get_limits(), resolve=lambda: "ryzenadj", runner=chip.run,
        require_readback=True, safety_lock_path=str(path),
    )
    run(p._recover_tdp_startup_state())
    assert chip.watts == dict(stapm=12, slow=12, fast=12)


def test_a_deck_keeps_a_later_choice_through_half_a_reading(deck, monkeypatch, advance):  # noqa: F811
    p, hw = deck
    run(p.set_tdp_control_enabled(False))
    assert hw() == [15, 15]
    run(p.prepare_steam_tdp_release(15, 10))
    hw(15)
    assert p._tdp_backend.set_tdp(8, True).ok
    assert hw() == [8, 15]
    read, calls = steamdeck_hwmon.read_int, []

    def fail_once(path):
        if str(path).endswith("/power1_cap"):
            calls.append(path)
            if len(calls) == 3:
                return None
        return read(path)

    with monkeypatch.context() as patch:
        patch.setattr(steamdeck_hwmon, "read_int", fail_once)
        run(p.restore_tdp_after_steam_sync(False, 15))
    advance(p, 40)
    assert len(calls) >= 3
    assert hw() == [8, 15], p._tdp_profiles.loans


@pytest.mark.parametrize("legacy", [91_000_000, "invalid"])
def test_a_damaged_rapl_copy_leaves_the_return_to_panel(make_plugin, tmp_path, advance, monkeypatch, legacy):  # noqa: F811

    zone = _mk_rapl(str(tmp_path), _MMIO, pl1_uw=21_000_000)
    lock = tmp_path / "baseline"
    data = {Path(zone).name: legacy} if isinstance(legacy, int) else legacy
    lock.write_text(json.dumps({"state": "baseline", "pl1_uw": data}))
    p, _ = make_plugin(FOUND, on_ac=True)
    hw = p._tdp_backend = IntelRaplBackend(
        _FALLBACK, root=str(tmp_path), baseline_path=str(lock), sync_surfaces=True,
    )
    assert run(p.set_tdp_watts(12, "global"))["ok"]
    assert p._tdp_profiles.loan("charger")["own"][0] == 21
    write, trace = hw._write, []

    def record(path, value):
        trace.append(value)
        return write(path, value)

    monkeypatch.setattr(hw, "_write", record)
    run(p.set_tdp_control_enabled(False))
    advance(p, 100)
    assert _read_uw(zone, 0) == 21_000_000
    assert set(trace) == {21_000_000}


@pytest.mark.parametrize("model", ["intel", "a8"])
def test_a_claw_updated_with_the_control_off_gets_back_the_power_it_showed(make_plugin, tmp_path, advance, model):  # noqa: F811
    root = str(tmp_path / "root")
    if model == "intel":
        _make_claw_dmi(root)
        _make_firmware(root, 22, 26)
        for surface in (_MMIO, _MSR):
            _make_rapl(root, surface, 30, 37)
        backend, device = _select(root), _claw_profile()
    else:
        board = tmp_path / "root/sys/class/dmi/id/board_name"
        board.parent.mkdir(parents=True)
        board.write_text("MS-1T8K\n")
        for attr, top, watts in zip(ATTRIBUTES, (35, 37, 55), (22, 26, 30)):
            _mk_attr(root, "msi-wmi-platform", attr, watts, 8, top)
        device = next(d for d in DEVICE_TABLE if d.key == "msi_claw_a8")
        backend = select_backend(device, root=root, ryzenadj_resolve=lambda: None)
    (tmp_path / "tdp_profiles.json").write_text(json.dumps({"global": {"pl1": 10, "mode": "estable"}, "games": {}}))
    (tmp_path / "state.json").write_text(json.dumps({"tdp_control_enabled": False}))
    p, _ = make_plugin(FOUND, on_ac=True)
    p._tdp_backend, p._device = backend, device
    p._seed_tdp_from_hardware()
    run(p._apply_tdp_now("lifecycle"))
    p._restore_power_handoff()
    assert not p._tdp_control_on()
    assert backend.read_applied() == 22
    run(p.set_tdp_control_enabled(True))
    advance(p, 4)
    assert backend.read_applied() == 10
    run(p.set_tdp_control_enabled(False))
    advance(p)
    assert backend.read_applied() == 22, p._tdp_profiles.loans


def test_a_choice_made_after_a_cut_in_the_last_step_of_the_return_stays(lenovo, monkeypatch, tmp_path, make_plugin, advance):  # noqa: F811
    p, hw = lenovo("custom", (20, 20, 20))
    assert run(p.set_tdp_watts(10, "global"))["ok"]

    class PowerCut(BaseException):
        pass

    def stop():
        raise PowerCut

    with monkeypatch.context() as patch:
        patch.setattr(hw._safety_lock, "clear", stop)
        with pytest.raises(PowerCut):
            run(p.set_tdp_control_enabled(False))
    assert hw.state() == ("custom", (20, 20, 20))
    for attr in reversed(hw.ATTRS):
        assert hw._write(hw._attr(attr), 13)
    assert hw.state() == ("custom", (13, 13, 13))
    again, _ = make_plugin(FOUND)
    live = again._tdp_backend = type(hw)(
        "lenovo-wmi-other", hw.get_limits(), root=str(tmp_path / "root"),
        profile_name="lenovo-wmi-gamezone", safety_lock_path=str(tmp_path / "tx"),
    )
    live.custom = hw.custom.copy()
    again._device = p._device
    assert not again._tdp_control_on()
    run(again._recover_tdp_startup_state())
    after_recovery = live.state()
    again._seed_tdp_from_hardware()
    again._restore_power_handoff()
    advance(again)
    assert live.state() == ("custom", (13, 13, 13)), after_recovery


def test_the_chargers_watts_are_not_sent_on_battery_when_its_maximum_cannot_be_read(ally_rc71l, make_plugin, monkeypatch, advance):  # noqa: F811
    for rail, path in ally_rc71l["primary"].items():
        path.write_text(str(REPORT["ac_default"][rail]))
    hw = ally_rc71l["create"]()
    p, _ = make_plugin(FOUND, on_ac=False)
    p._tdp_backend, p._device = hw, ALLY
    p._os_id, p._tdp_external_owner = REPORT["os_id"], False
    p._seed_tdp_from_hardware()
    assert run(p.set_tdp_watts(16, "global"))["ok"]
    assert p._tdp_profiles.loan("battery")["own"] == [30, 43, 53]
    lost, read = [], hw._read_int
    node = ally_rc71l["primary"]["pl3"]

    def fail_once(path):
        if hw._giving_back and Path(path) == node.with_name("max_value") and not lost:
            lost.append(path)
            return None
        return read(path)

    monkeypatch.setattr(hw, "_read_int", fail_once)
    ally_rc71l["writes"].clear()
    run(p.set_tdp_control_enabled(False))
    advance(p, 40)
    assert lost
    assert [w for path, w in ally_rc71l["writes"] if path == node and w > REPORT["rail_max"]["pl3"]] == []


def test_one_limit_equal_to_panels_does_not_discard_the_batterys_power(ally, make_plugin, advance):  # noqa: F811
    ally.charger(False)
    ally.write((14, 17, 20))
    ally.tick()
    assert ally.plugin._tdp_profiles.seen("battery") == (14, 17, 20)
    ally.write((18, 19, 23))
    ally.charger(True)
    assert run(ally.plugin.set_tdp_watts(19, "global"))["ok"]
    ally.tick(5)
    assert ally.rails() == (19, 19, 19)
    ally.charger(False, ticks=0)
    assert ally.rails() == (18, 19, 23)
    p = restart_ally(ally, make_plugin)
    advance(p, 4)
    assert ally.rails() == (19, 19, 19)
    run(p.set_tdp_control_enabled(False))
    advance(p)
    assert ally.rails() == (18, 19, 23)


def test_a_choice_in_panel_outlives_an_older_answer_from_steam(make_plugin, advance):  # noqa: F811
    p, hw = make_plugin(FOUND, on_ac=True, backend_cls=GoS)
    run(p.set_tdp_watts(22, "global"))
    p._set_current_appid("42")
    advance(p, 3)
    assert run(p.adopt_steam_tdp(10, "42", True))["scope"] == "game"
    seen = run(p.get_steam_tdp_sync())["steams_profile"]
    run(p.set_tdp_watts(13, "game", "42"))
    run(p.leave_steam_game_profile("42", False, seen))
    advance(p)
    assert hw.rails == _flat(13)


@pytest.mark.parametrize("after", [0, 1, 3])
def test_a_legion_go_2_leaves_the_power_chosen_while_it_undoes_steams_maximum(make_plugin, advance, tmp_path, monkeypatch, after):  # noqa: F811
    root = str(tmp_path / "root")
    _mk_legion_firmware(root, "83N0", "custom", current=(13, 13, 13))
    p, _ = make_plugin(FOUND, on_ac=True)
    p._device = next(device for device in DEVICE_TABLE if device.key == "legion_go_2")
    hw = p._tdp_backend = FirmwareAttrBackend(
        "lenovo-wmi-other", TdpLimits(5, 15, 30, 35), root=root, profile_name="lenovo-wmi-gamezone",
        safety_lock_path=str(tmp_path / "firmware.lock"), **legion_go_2_83n0_firmware_attr_quirks(p._device, root),
    )
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    rails = LenovoModes.ATTRS

    def elsewhere(watts):
        for attr in rails:
            _set_fw_current(root, attr, watts)

    assert run(p.set_tdp_watts(20, "global"))["ok"]
    run(p.set_tdp_control_enabled(False))
    run(p.prepare_steam_tdp_release(35, 20))
    elsewhere(35)
    write, written = hw._write, []

    def slow(path, value):
        ok = write(path, value)
        if hw._giving_back:
            written.append(path)
            if len(written) == after + 1:
                elsewhere(18)
        return ok

    monkeypatch.setattr(hw, "_write", slow)
    run(p.restore_tdp_after_steam_sync(False, 35))
    advance(p, 60)
    assert len(written) > after
    assert [hw._read_int(hw._attr(attr)) for attr in rails] == [18, 18, 18]


def test_a_legion_taken_between_named_modes_keeps_its_custom_mode(lenovo, advance):  # noqa: F811
    p, hw = lenovo("balanced", (18, 22, 28))
    run(p.set_tdp_firmware_mode("performance"))
    assert hw.read_profile() == "performance"
    run(p.set_ui_module("power", True))
    advance(p)
    assert hw.read_profile() == "balanced"
    assert hw.set_profile("custom")
    assert hw.state()[1] == (18, 22, 28)


def test_an_older_damaged_copy_never_asks_for_less_than_the_minimum(ally_rc71l):  # noqa: F811
    hw = ally_rc71l["create"]()
    saved = {
        f"{surface}/{rail}": int(Path(path).read_text())
        for surface, rail, path in hw._transaction_surfaces(dict.fromkeys(("pl1", "pl2", "pl3"), 12))
    }
    saved[f"{hw.name}/pl3"] = 5
    lock = Path(hw._safety_lock._path)
    lock.parent.mkdir(parents=True, exist_ok=True)
    ally_rc71l["primary"]["pl3"].write_text("16")
    lock.write_text(
        json.dumps(
            {
                "state": "transaction_pending",
                "snapshot": saved,
                "profile": None,
                "targets": dict.fromkeys(saved, 16),
                "locked_at": 1000,
                "detail": "firmware transaction pending",
            }
        )
    )
    hw = ally_rc71l["create"]()
    hw.recover_runtime_transaction()
    assert [w for path, w in ally_rc71l["writes"] if path == ally_rc71l["primary"]["pl3"] and w < 15] == []
