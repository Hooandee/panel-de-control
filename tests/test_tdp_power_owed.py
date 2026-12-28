import asyncio
from pathlib import Path

import pytest

from tdp.asus_nb_wmi import AsusNbWmiBackend
from tdp.factory import select_backend
from test_steam_tdp_sync import GoS
from test_tdp_factory import _mk_dmi, _p
from test_tdp_handover_faults import FOUND, _meanwhile, chip  # noqa: F401
from test_tdp_intel_rapl import _MMIO
from test_tdp_leaves_machine_alone import _flat, _settle, lenovo, wmi  # noqa: F401
from test_tdp_msi_claw_intel import _MSR, _claw_profile, _make_claw_dmi, _make_firmware, _make_rapl, _select
from test_tdp_power_sources import TOPS, ally, claw_a8, deck  # noqa: F401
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


def test_the_power_read_right_before_writing_counts_for_a_source_never_looked_at(ally, monkeypatch):  # noqa: F811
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
    assert records[0]["source"] == "battery"
    assert sorted(records[0]["snapshot"].values()) == list(own)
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


def test_a_cut_copy_of_the_drivers_limits_does_not_lose_the_machines_power(wmi, tmp_path, make_plugin, advance):  # noqa: F811
    plugin, hw, charger = wmi
    charger(True)
    assert run(plugin.set_tdp_watts(12, "global"))["ok"]
    assert hw() == [12, 12, 12]
    path = tmp_path / "own"
    path.write_bytes(path.read_bytes()[:20])
    again, _ = make_plugin(_flat(12), on_ac=True)
    again._tdp_backend = AsusNbWmiBackend(
        plugin._tdp_backend.get_limits(),
        root=str(tmp_path / "root"),
        ownership_lock_path=str(path),
    )
    assert again._tdp_profiles.loan("charger")["own"] == [30, 30, 30]
    run(again._recover_tdp_startup_state())
    run(again._probe_tdp_backend(force=True))
    run(again.set_tdp_control_enabled(False))
    for _ in range(3):
        advance(again, 20)
        run(again._probe_tdp_backend(force=True))
    assert hw() == [30, 30, 30]


def test_the_claw_a8_gets_the_models_power_when_let_go_in_a_game(claw_a8, advance):  # noqa: F811
    plugin = claw_a8
    plugin._current_appid = "1"
    assert run(plugin.set_tdp_watts(10, "game", "1"))["ok"]
    assert plugin._tdp_backend.read_applied() == 10
    run(plugin.set_tdp_control_enabled(False))
    advance(plugin)
    assert plugin._tdp_backend.read_applied() == plugin._tdp_backend.get_limits().default_w
