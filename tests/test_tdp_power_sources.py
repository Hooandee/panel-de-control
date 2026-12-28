"""asus-armoury keeps one power for the charger and another for the battery: each gets back its own."""
import asyncio
import json
import os
import types

import pytest

import tdp_profiles
from device_profiles import DEVICE_TABLE
from tdp import steamdeck_hwmon
from tdp.firmware_attr import FirmwareAttrBackend
from tdp.msi_claw_a8 import MsiClawA8FirmwareBackend
from tdp.steamdeck_hwmon import SteamDeckHwmonBackend
from tdp.types import TdpLimits, TdpResult
from test_tdp_firmware_attr import _mk_attr
from test_tdp_leaves_machine_alone import _flat, _settle
from test_tdp_msi_claw_intel import _MMIO, _MSR, _claw_profile, _make_claw_dmi, _make_firmware, _make_rapl, _select
from test_tdp_seed import make_plugin  # noqa: F401

ATTRIBUTES = ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt")
TOPS = {True: (30, 43, 53), False: (25, 30, 35)}


@pytest.fixture
def ally(make_plugin, tmp_path, monkeypatch):  # noqa: F811
    root = str(tmp_path / "root")
    for attribute, top in zip(ATTRIBUTES, TOPS[True]):
        _mk_attr(root, "asus-armoury", attribute, top, 7, top)
    plugin, _backend = make_plugin({"pl1": 30, "pl2": 30, "pl3": 30}, on_ac=True)
    backend = plugin._tdp_backend = FirmwareAttrBackend(
        "asus-armoury", TdpLimits(7, 17, 25, 30), root=root, safety_lock_path=str(tmp_path / "lock"),
    )
    kept, clock, battery = dict(TOPS), {"now": 1000.0, "charger": True}, {"present": True, "percent": 80}
    plugin._battery = types.SimpleNamespace(read=lambda: dict(battery))

    def rails():
        return tuple(backend._read_int(backend._attr(attribute)) for attribute in ATTRIBUTES)

    def write(watts):
        for attribute, value in zip(ATTRIBUTES, watts):
            with open(backend._attr(attribute), "w") as node:
                node.write(str(value))

    def tick(times=3):
        for _ in range(times):
            clock["now"] += 2.0
            monkeypatch.setattr("time.monotonic", lambda now=clock["now"]: now)
            plugin._tdp_guard_tick(clock["now"])

    def charger(connected, ticks=3):
        kept[clock["charger"]] = rails()
        clock["charger"] = connected
        monkeypatch.setattr("main.read_on_ac", lambda root="/": connected)
        for attribute, top in zip(ATTRIBUTES, TOPS[connected]):
            with open(os.path.join(os.path.dirname(backend._attr(attribute)), "max_value"), "w") as node:
                node.write(str(top))
        write(kept[connected])
        tick(ticks)

    def play(watts):
        plugin._current_appid = "1" if watts else None
        if watts:
            plugin._tdp_profiles.set_pl1("game", watts, appid="1")
        asyncio.run(plugin._apply_tdp_now("lifecycle"))
        tick()

    plugin._seed_tdp_from_hardware()
    play(None)
    return types.SimpleNamespace(
        plugin=plugin, backend=backend, battery=battery, rails=rails, write=write, charger=charger, play=play, tick=tick,
    )


@pytest.mark.parametrize("starts, ends", [(True, False), (False, True)])
@pytest.mark.parametrize("how", ["game", "off"])
def test_a_game_played_on_both_leaves_nothing_behind(ally, starts, ends, how):
    ally.charger(starts)
    ally.play(10)
    ally.charger(ends)
    assert ally.rails() == (10, 10, 10)
    if how == "off":
        asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    ally.play(None)
    ally.charger(starts)
    ally.charger(True)
    assert ally.rails() == TOPS[True]
    ally.charger(False)
    assert ally.rails()[0] == 25
    assert not ally.plugin._tdp_profiles.power_borrowed


@pytest.mark.parametrize("starts", [True, False])
@pytest.mark.parametrize("writes", [1, 2, 3])
def test_the_charger_can_move_after_any_write_of_the_return(ally, monkeypatch, starts, writes):
    ally.charger(starts)
    asyncio.run(ally.plugin.set_tdp_watts(10, "global"))
    ally.tick()
    write, done = ally.backend._write, []

    def cut(path, watts):
        written = write(path, watts)
        done.append(watts)
        if len(done) == writes:
            ally.charger(not starts, ticks=0)
        return written

    with monkeypatch.context() as patch:
        patch.setattr(ally.backend, "_write", cut)
        asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    ally.tick(35)
    assert ally.rails() == TOPS[not starts]
    ally.charger(starts, ticks=35)
    assert ally.rails() == TOPS[starts]


def _used_on_both(ally, ends):
    """Panel's 10 W stay in both power sources."""
    ally.charger(not ends)
    asyncio.run(ally.plugin.set_tdp_watts(10, "global"))
    ally.tick()
    ally.charger(ends)
    assert ally.rails() == (10, 10, 10)


@pytest.mark.parametrize("ends", [True, False])
@pytest.mark.parametrize("moment", ["written", "checked"])
@pytest.mark.parametrize("and_back", [True, False])
def test_the_charger_can_move_once_the_return_is_written(ally, monkeypatch, ends, moment, and_back):
    own = {**TOPS, False: (14, 17, 20)}
    ally.charger(False)
    ally.write(own[False])
    ally.tick()
    _used_on_both(ally, ends)
    give_back, observe, state = ally.backend.give_back_targets, ally.backend.observe, {"left": None}

    def move(result):
        state["left"] = None
        ally.charger(not ends, ticks=0)
        return result

    def written(*args):
        result = give_back(*args)
        state["left"] = moment
        return move(result) if moment == "written" else result

    with monkeypatch.context() as patch:
        patch.setattr(ally.backend, "give_back_targets", written)
        patch.setattr(ally.backend, "observe", lambda: move(observe()) if state["left"] == "checked" else observe())
        asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    if and_back:
        ally.charger(ends)
        ally.charger(not ends, ticks=0)
    ally.tick(35)
    assert ally.rails() == own[not ends]
    ally.charger(ends, ticks=35)
    assert ally.rails() == own[ends]


def _without_pl3(ally, patch):
    observe = ally.backend.observe

    def partial():
        seen = observe()
        seen.surfaces[ally.backend.name].pop("pl3")
        return seen

    patch.setattr(ally.backend, "observe", partial)


def test_steams_answer_on_the_source_the_charger_moved_to_is_not_its_own_power(ally, monkeypatch):
    asyncio.run(ally.plugin.set_tdp_watts(10, "global"))
    ally.tick()
    write = ally.backend._write

    def cut(path, watts):
        written = write(path, watts)
        if not cut.done:
            cut.done = True
            ally.charger(False, ticks=0)
        return written

    cut.done = False
    with monkeypatch.context() as patch:
        patch.setattr(ally.backend, "_write", cut)
        asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    asyncio.run(ally.plugin.prepare_steam_tdp_release(30, 10))
    ally.write((25, 25, 25))
    asyncio.run(ally.plugin.restore_tdp_after_steam_sync(False, 30))
    ally.tick(35)
    assert ally.rails() == TOPS[False]


def test_an_answer_from_steam_nobody_saw_is_undone_only_where_it_landed(ally, monkeypatch):
    ally.charger(False)
    asyncio.run(ally.plugin.set_tdp_watts(10, "global"))
    ally.tick()
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    asyncio.run(ally.plugin.prepare_steam_tdp_release(30, 10))
    ally.write((25, 25, 25))
    with monkeypatch.context() as patch:
        _without_pl3(ally, patch)
        asyncio.run(ally.plugin.restore_tdp_after_steam_sync(False, 30))
        ally.charger(True, ticks=0)
        asyncio.run(ally.plugin.restore_tdp_after_steam_sync(False, 30))
    ally.tick(5)
    assert ally.rails() == TOPS[True]
    ally.charger(False, ticks=5)
    assert ally.rails() == TOPS[False]


def test_an_answer_nobody_saw_is_forgotten_once_panel_writes_again(ally, monkeypatch):
    ally.charger(False)
    asyncio.run(ally.plugin.set_tdp_watts(10, "global"))
    ally.tick()
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    asyncio.run(ally.plugin.prepare_steam_tdp_release(30, 10))
    with monkeypatch.context() as patch:
        _without_pl3(ally, patch)
        asyncio.run(ally.plugin.restore_tdp_after_steam_sync(False, 30))
    asyncio.run(ally.plugin.set_tdp_control_enabled(True))
    ally.tick()
    ally.charger(True)
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    ally.charger(False, ticks=35)
    assert ally.rails() == TOPS[False]


def test_a_limit_missing_from_a_reading_is_not_someones_choice(ally, monkeypatch):
    _used_on_both(ally, False)
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    with monkeypatch.context() as patch:
        _without_pl3(ally, patch)
        ally.tick(5)
    ally.charger(True, ticks=5)
    assert ally.rails() == TOPS[True]


def test_the_power_of_a_source_not_read_yet_is_not_lost(ally, monkeypatch):
    asyncio.run(ally.plugin.set_tdp_watts(10, "global"))
    ally.tick()
    with monkeypatch.context() as patch:
        _without_pl3(ally, patch)
        ally.charger(False, ticks=5)
    ally.tick()
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    ally.tick()
    assert ally.rails() == TOPS[False]


def test_a_source_whose_own_power_is_the_one_chosen_in_panel_keeps_it(ally):
    ally.charger(False)
    ally.write((12, 12, 12))
    ally.tick()
    ally.charger(True)
    asyncio.run(ally.plugin.set_tdp_watts(12, "global"))
    ally.charger(False)
    asyncio.run(ally.plugin.set_tdp_watts(9, "global"))
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    ally.tick(5)
    assert ally.rails() == (12, 12, 12)


def test_a_first_write_that_lands_on_the_other_source_is_undone_there(ally, monkeypatch):
    ally.charger(False)
    ally.write((14, 17, 20))
    ally.tick()
    ally.charger(True)
    write, moved = ally.backend._write, []

    def cut(path, watts):
        if not moved:
            moved.append(ally.charger(False, ticks=0))
        return write(path, watts)

    monkeypatch.setattr(ally.backend, "_write", cut)
    asyncio.run(ally.plugin.set_tdp_watts(10, "global"))
    ally.tick(5)
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    ally.tick(5)
    assert ally.rails() == (14, 17, 20)


def test_a_power_chosen_while_the_other_source_is_owed_outlives_another_session(ally):
    asyncio.run(ally.plugin.set_tdp_watts(10, "global"))
    ally.charger(False)
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    ally.write((13, 13, 13))
    asyncio.run(ally.plugin.set_tdp_control_enabled(True))
    ally.tick()
    assert ally.rails() == (10, 10, 10)
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    ally.tick(5)
    assert ally.rails() == (13, 13, 13)


def test_a_charger_whose_limits_rise_late_still_gets_its_whole_power(ally):
    asyncio.run(ally.plugin.set_tdp_watts(10, "global"))
    ceiling = os.path.join(os.path.dirname(ally.backend._attr(ATTRIBUTES[0])), "max_value")
    for watts in (25, 30):
        with open(ceiling, "w") as node:
            node.write(str(watts))
        if watts == 25:
            asyncio.run(ally.plugin.set_tdp_control_enabled(False))
        ally.tick(5)
    assert ally.rails() == TOPS[True]


def test_a_charger_moved_during_a_blind_write_does_not_lose_the_new_sources_power(ally, monkeypatch):
    asyncio.run(ally.plugin.set_tdp_watts(10, "global"))
    ally.charger(False, ticks=0)
    ally.write((14, 17, 20))
    ally.charger(True, ticks=0)
    give, moved = ally.backend.set_levels, []

    def cut(*args):
        if not moved:
            moved.append(ally.charger(False, ticks=0))
            return TdpResult(args[0], None, False, "power source changed")
        return give(*args)

    monkeypatch.setattr(ally.backend, "set_levels", cut)
    with monkeypatch.context() as patch:
        _without_pl3(ally, patch)
        asyncio.run(ally.plugin.set_tdp_watts(9, "global"))
        ally.tick()
    ally.tick()
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    ally.tick(5)
    assert ally.rails() == (14, 17, 20)


def test_steams_answer_after_a_game_is_undone_at_once_with_the_other_source_still_owed(ally):
    ally.play(10)
    ally.charger(False)
    ally.play(None)
    asyncio.run(ally.plugin.prepare_steam_tdp_release(30, 10))
    ally.write((25, 25, 25))
    asyncio.run(ally.plugin.restore_tdp_after_steam_sync(False, 30))
    assert ally.rails() == TOPS[False]
    ally.write((12, 12, 12))
    ally.tick(5)
    assert ally.rails() == (12, 12, 12)


def test_a_source_panel_never_got_to_write_keeps_its_power(ally, monkeypatch):
    give, moved = ally.backend.set_levels, []

    def cut(*args):
        if not moved:
            moved.append(ally.charger(False, ticks=0))
            return TdpResult(args[0], None, False, "power source changed")
        return give(*args)

    monkeypatch.setattr(ally.backend, "set_levels", cut)
    asyncio.run(ally.plugin.set_tdp_watts(10, "global"))
    ally.tick()
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    ally.tick(5)
    ally.write((20, 20, 20))
    ally.tick(5)
    ally.charger(True)
    assert ally.rails() == TOPS[True]


def test_a_power_chosen_in_between_stays_on_its_own_source(ally):
    ally.play(10)
    ally.charger(False)
    ally.play(None)
    ally.write((12, 12, 12))
    ally.tick()
    assert ally.rails() == (12, 12, 12) and ally.plugin._tdp_profiles.effective(None)["pl1"] == 12
    ally.charger(True)
    assert ally.rails() == TOPS[True]
    ally.charger(False)
    assert ally.rails() == (12, 12, 12)


def test_a_power_the_firmware_trims_is_not_defended(ally):
    ally.charger(False)
    ally.play(8)
    ally.play(None)
    asyncio.run(ally.plugin.restore_tdp_after_steam_sync(False))
    ally.tick(6)
    ally.write((12, 12, 12))
    ally.tick(6)
    assert ally.rails() == (12, 12, 12)


def test_steams_limit_for_a_game_stays_with_the_control_off(ally):
    ally.play(10)
    ally.charger(False)
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    ally.write((8, 8, 8))
    ally.plugin._restore_power_handoff()
    ally.tick()
    assert ally.rails() == (8, 8, 8)


def test_a_cap_for_low_battery_is_nobodys_choice(ally):
    ally.play(10)
    ally.charger(False)
    ally.play(None)
    ally.battery["percent"] = 12
    ally.write((8, 8, 8))
    ally.tick()
    ally.charger(True)
    assert ally.rails() == TOPS[True]


def test_a_refused_hand_back_is_tried_again(ally, monkeypatch):
    ally.play(10)
    ally.charger(False)
    ally.play(None)
    give_back, calls = ally.backend.give_back_targets, []

    def refuse_once(targets, ac):
        calls.append(targets)
        return TdpResult(30, 10, False, "EIO") if len(calls) == 1 else give_back(targets, ac)

    monkeypatch.setattr(ally.backend, "give_back_targets", refuse_once)
    ally.charger(True)
    assert len(calls) == 1 and ally.rails() == (10, 10, 10)
    ally.tick(16)
    assert ally.rails() == TOPS[True]


def test_the_source_can_change_while_panel_is_stopped(ally):
    ally.charger(False)
    asyncio.run(ally.plugin.set_tdp_watts(10, "global"))
    ally.tick()
    ally.plugin._power_left = None
    ally.charger(True, ticks=0)
    asyncio.run(ally.plugin._apply_tdp_now("lifecycle"))
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    ally.tick()
    assert ally.rails() == TOPS[True]
    ally.charger(False)
    assert ally.rails() == TOPS[False]


def test_the_control_can_go_off_right_after_unplugging(ally):
    ally.charger(False)
    ally.write((15, 20, 25))
    ally.charger(True)
    asyncio.run(ally.plugin.set_tdp_watts(10, "global"))
    ally.tick()
    ally.charger(False, ticks=0)
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    assert ally.rails() == (15, 20, 25)


def test_a_limit_the_firmware_keeps_refusing_is_not_hammered(ally, monkeypatch):
    ally.play(10)
    write, writes = ally.backend._write, []

    def refuse_the_peak(path, value):
        if "ppt_" in path:
            writes.append(value)
        return False if path == ally.backend._attr(ATTRIBUTES[2]) and int(value) > 45 else write(path, value)

    monkeypatch.setattr(ally.backend, "_write", refuse_the_peak)
    ally.play(None)
    writes.clear()
    ally.tick(90)
    assert len(writes) < 60


@pytest.fixture
def claw_a8(make_plugin, tmp_path):  # noqa: F811
    """Boots with every limit at zero, a power its firmware does not take back."""
    board = tmp_path / "root/sys/class/dmi/id/board_name"
    board.parent.mkdir(parents=True)
    board.write_text("MS-1T8K\n")
    for attribute, top in zip(ATTRIBUTES, (35, 37, 55)):
        _mk_attr(str(tmp_path / "root"), "msi-wmi-platform", attribute, 0, 8, top)
    plugin, _backend = make_plugin({"pl1": 20, "pl2": 20, "pl3": 20}, on_ac=True)
    plugin._tdp_backend = MsiClawA8FirmwareBackend(
        TdpLimits(8, 17, 30, 35), root=str(tmp_path / "root"),
        safety_lock_path=str(tmp_path / "lock"), ownership_lock_path=str(tmp_path / "owner"),
    )
    plugin._seed_tdp_from_hardware()
    return plugin


def test_a_machine_that_boots_without_limits_keeps_its_control(claw_a8):
    for appid, watts in (("1", 10), (None, None), ("2", 12)):
        claw_a8._current_appid = appid
        if watts:
            claw_a8._tdp_profiles.set_pl1("game", watts, appid=appid)
        assert asyncio.run(claw_a8._apply_tdp_now("lifecycle")).ok
        claw_a8._tdp_guard_tick(1000.0)
        assert claw_a8._tdp_backend.supported
    assert claw_a8._tdp_backend.read_applied() == 12


def test_and_does_not_defend_a_power_nobody_chose_after_a_game(claw_a8, monkeypatch):
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    claw_a8._current_appid = "1"
    asyncio.run(claw_a8.set_tdp_watts(10, "game", "1"))
    claw_a8._current_appid = None
    asyncio.run(claw_a8._apply_tdp_now("lifecycle"))
    for step in range(12):
        now += 2
        claw_a8._tdp_guard_tick(now)
        if step == 5:
            for attribute in ATTRIBUTES:
                with open(claw_a8._tdp_backend._attr(attribute), "w") as node:
                    node.write("22")
    assert claw_a8._tdp_backend.read_applied() == 22


def test_and_follows_steams_limit_after_a_game(claw_a8, monkeypatch):
    clock = iter(range(1000, 1400, 2))

    def tick(times=3):
        for now in [float(next(clock)) for _ in range(times)]:
            monkeypatch.setattr("time.monotonic", lambda now=now: now)
            claw_a8._tdp_guard_tick(now)

    claw_a8._tdp_profiles.set_pl1("game", 9, appid="1")
    for appid in (None, "1", None):
        claw_a8._current_appid = appid
        asyncio.run(claw_a8._apply_tdp_now("lifecycle"))
        tick()
    asyncio.run(claw_a8.prepare_steam_tdp_release())
    for attribute in ATTRIBUTES:
        with open(claw_a8._tdp_backend._attr(attribute), "w") as node:
            node.write("22")
    asyncio.run(claw_a8.restore_tdp_after_steam_sync(True))
    tick(20)
    assert claw_a8._tdp_backend.read_applied() == 22


@pytest.fixture
def deck(make_plugin, tmp_path):  # noqa: F811
    """Steam or Panel powers each game: nothing is written until Steam says which."""
    node = tmp_path / "root/sys/class/hwmon/hwmon4"
    node.mkdir(parents=True)
    caps = [node / "power1_cap", node / "power2_cap"]
    for name, text in (("name", "amdgpu"), ("power1_label", "slowPPT"), ("power2_label", "fastPPT")):
        (node / name).write_text(text)

    def chip(watts=None):
        for cap in caps if watts else ():
            cap.write_text(str(watts * 1_000_000))
        return [int(cap.read_text()) // 1_000_000 for cap in caps]

    chip(15)
    plugin, _backend = make_plugin({"pl2": 15, "pl3": 15}, on_ac=True)
    plugin._device = next(device for device in DEVICE_TABLE if device.key == "steam_deck_oled")
    plugin._tdp_backend = SteamDeckHwmonBackend(TdpLimits(3, 12, 15, 15), "steam_deck_oled", root=str(tmp_path / "root"))
    plugin._gpu_clock = types.SimpleNamespace(
        backend="amdgpu", supported=True, set_auto=lambda *args: None, diagnostics=lambda: {},
    )
    plugin._power_ownership.observe(None, "inactive")
    asyncio.run(plugin.set_tdp_watts(10, "global"))
    return plugin, chip


@pytest.mark.parametrize("chosen,left", [(None, 15), (6, 6)])
def test_a_deck_that_refuses_its_power_back_gets_it_later_unless_another_was_chosen(deck, monkeypatch, chosen, left):
    monkeypatch.setattr("time.monotonic", lambda: 900.0)
    plugin, chip = deck
    with monkeypatch.context() as refusing:
        refusing.setattr("tdp.steamdeck_hwmon.write_str", lambda *_args: False)
        asyncio.run(plugin.set_tdp_control_enabled(False))
    assert chip() == [10, 10]
    chip(chosen)
    for now in (1000.0, 1040.0):
        monkeypatch.setattr("time.monotonic", lambda now=now: now)
        plugin._tdp_guard_tick(now)
    assert chip() == [left, left]
    assert plugin._store.load({}).get("steamdeck_ppt_previous") is None


@pytest.mark.parametrize("trouble", ["half goes in", "nothing can be read"])
def test_a_deck_retry_that_fails_too_is_not_someone_choosing_a_power(deck, monkeypatch, trouble):
    monkeypatch.setattr("time.monotonic", lambda: 900.0)
    plugin, chip = deck
    write, left = steamdeck_hwmon.write_str, [True]

    def tick(now):
        monkeypatch.setattr("time.monotonic", lambda: now)
        plugin._tdp_guard_tick(now)

    with monkeypatch.context() as refusing:
        refusing.setattr(steamdeck_hwmon, "write_str", lambda *_args: False)
        asyncio.run(plugin.set_tdp_control_enabled(False))
        if trouble == "half goes in":
            refusing.setattr(steamdeck_hwmon, "write_str", lambda *args: bool(left) and left.pop() and write(*args))
        else:
            refusing.setattr(steamdeck_hwmon, "read_int", lambda *_args: None)
        tick(1000.0)
    tick(1040.0)
    tick(1080.0)
    assert chip() == [15, 15]


def test_a_deck_retry_does_not_take_its_own_copy_for_a_power_someone_chose(deck, monkeypatch):
    monkeypatch.setattr("time.monotonic", lambda: 900.0)
    plugin, chip = deck
    plugin._settings["steamdeck_ppt_previous"] = {"slow": 12, "fast": 12}  # copied at another time
    with monkeypatch.context() as refusing:
        refusing.setattr(steamdeck_hwmon, "write_str", lambda *_args: False)
        asyncio.run(plugin.set_tdp_control_enabled(False))
    assert chip() == [10, 10]
    for now in (1000.0, 1040.0):
        monkeypatch.setattr("time.monotonic", lambda now=now: now)
        plugin._tdp_guard_tick(now)
    assert chip() == [15, 15]


def test_a_charger_plugged_in_after_a_refusal_gets_its_own_power_back(ally, monkeypatch):
    asyncio.run(ally.plugin.set_tdp_watts(20, "global"))
    ally.tick()
    ally.charger(False)
    asyncio.run(ally.plugin.set_tdp_watts(12, "global"))
    ally.tick()
    with monkeypatch.context() as refusing:
        refusing.setattr(ally.backend, "_write", lambda *_args: False)
        asyncio.run(ally.plugin.set_tdp_control_enabled(False))
        ally.tick()
    ally.charger(True)
    ally.tick(40)
    assert ally.rails() == TOPS[True]
    ally.charger(False)
    ally.tick(40)
    assert ally.rails()[0] == 25


def test_a_claw_that_refuses_one_write_leaving_auto_tdp_still_gets_its_power_back(make_plugin, tmp_path, monkeypatch):  # noqa: F811
    root = str(tmp_path / "root")
    _make_claw_dmi(root)
    firmware = _make_firmware(root, 25, 25)
    _make_rapl(root, _MMIO, 22, 37)
    _make_rapl(root, _MSR, 30, 37)
    plugin, _backend = make_plugin({"pl1": 30, "pl2": 30, "pl3": 30}, on_ac=True)
    plugin._tdp_backend, plugin._device = _select(root), _claw_profile()

    def rails():
        return [int(open(os.path.join(firmware, name, "current_value")).read()) for name in ATTRIBUTES[:2]]

    asyncio.run(plugin.set_tdp_watts(12, "global"))
    asyncio.run(plugin.set_auto_tdp(True, "global"))
    asyncio.run(plugin._apply_tdp_now("auto-tick", auto_watts=18))
    part = plugin._tdp_backend._auto_firmware
    write, refusals = part._write, [False]
    monkeypatch.setattr(part, "_write", lambda *args: refusals.pop() if refusals else write(*args))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    for step in range(30):
        now = 1000.0 + 4 * step
        monkeypatch.setattr("time.monotonic", lambda now=now: now)
        monkeypatch.setattr("main._monotonic", lambda now=now: now)
        plugin._tdp_guard_tick(now)
        if not plugin._tdp_supported():
            asyncio.run(plugin._probe_tdp_backend())
    assert rails() == [25, 25]


@pytest.mark.parametrize("panels", [12, 17])
def test_a_claw_still_holding_an_older_panels_watts_after_a_reboot_gets_its_full_power_back(
    make_plugin, tmp_path, monkeypatch, panels,  # noqa: F811
):
    root = str(tmp_path / "root")
    _make_claw_dmi(root)
    firmware = _make_firmware(root, 12, 12)
    _make_rapl(root, _MMIO, 30, 37)
    _make_rapl(root, _MSR, 30, 37)
    plugin, _backend = make_plugin({"pl1": panels, "pl2": panels, "pl3": panels}, on_ac=True)
    plugin._tdp_backend, plugin._device = _select(root), _claw_profile()
    plugin._tdp_profiles._choose_power("global", watts=True)
    plugin._tdp_profiles._data["global"]["pl1"] = panels
    plugin._tdp_profiles._power_tracked, plugin._tdp_profiles._power_found = False, None

    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    monkeypatch.setattr("main._current_boot_id", lambda: "another-boot")
    asyncio.run(plugin.set_tdp_watts(18, "global"))
    asyncio.run(plugin.set_tdp_control_enabled(False))

    assert [int(open(os.path.join(firmware, name, "current_value")).read()) for name in ATTRIBUTES[:2]] == [30, 37]


@pytest.mark.parametrize("own", [True, False])
def test_a_choice_in_steam_is_kept_until_it_says_who_powers_the_game(deck, own):
    plugin, chip = deck
    plugin._set_current_appid("42")
    if own:
        plugin._power_ownership.observe("42", "inactive")
        asyncio.run(plugin.set_tdp_watts(12, "game", "42"))
    plugin._power_ownership.observe("42", "unknown")
    before = chip()
    assert asyncio.run(plugin.adopt_steam_tdp(8, "42", None))["scope"] == ("game" if own else "global")
    assert chip() == before
    plugin._power_ownership.observe("42", "inactive")
    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    assert chip() == [8, 8]
    assert plugin._tdp_profiles.effective(None)["pl1"] == (10 if own else 8)


@pytest.mark.parametrize("own", [True, False])
def test_steams_global_limit_moved_in_a_game_it_powers_is_the_power_after_it(deck, own):
    plugin, chip = deck
    plugin._set_current_appid("42")
    plugin._power_ownership.observe("42", "inactive")
    if own:
        asyncio.run(plugin.set_tdp_watts(12, "game", "42"))
    plugin._power_ownership.set_owner("42", "steam", plugin._power_ownership.state()["revision"])
    before = chip()
    assert asyncio.run(plugin.adopt_steam_tdp(8, "42", False))["scope"] == "global"
    assert "scope" not in asyncio.run(plugin.adopt_steam_tdp(6, "42", True))
    assert chip() == before
    if own:
        assert plugin._tdp_profiles.effective("42")["pl1"] == 12
    plugin._set_current_appid(None)
    plugin._power_ownership.observe(None, "inactive")
    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    assert chip() == [8, 8]


def test_a_choice_made_as_steams_profile_is_switched_off_stays_in_the_games_panel_profile(deck):
    plugin, chip = deck
    plugin._set_current_appid("42")
    plugin._power_ownership.observe("42", "inactive")
    asyncio.run(plugin.set_tdp_watts(12, "game", "42"))
    plugin._power_ownership.observe("42", "active")
    assert asyncio.run(plugin.adopt_steam_tdp(8, "42", False))["scope"] == "game"
    plugin._power_ownership.observe("42", "inactive")
    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    assert chip() == [8, 8]
    assert plugin._tdp_profiles.effective(None)["pl1"] == 10


@pytest.fixture
def given_to_steam(deck):
    plugin, _chip = deck
    plugin._set_current_appid("42")
    plugin._power_ownership.observe("42", "inactive")
    plugin._power_ownership.set_owner("42", "steam", plugin._power_ownership.state()["revision"])
    return plugin


def test_steams_global_limit_moved_in_a_game_it_powers_ends_the_global_auto_tdp(given_to_steam):
    store = given_to_steam._tdp_profiles
    store.set_pl1("game", 12, appid="42")
    store.set_auto_tdp("global", True)
    asyncio.run(given_to_steam.adopt_steam_tdp(8, "42", False))
    assert store.auto_tdp(None) is False


def test_steams_limit_moved_in_a_game_it_powers_is_not_panels_until_it_is_known_to_be_the_global_one(given_to_steam):
    assert asyncio.run(given_to_steam.adopt_steam_tdp(8, "42", None)) == {"ok": False, "detail": "inactive"}
    assert given_to_steam._tdp_profiles.effective(None)["pl1"] == 10


def test_steams_limit_moved_in_a_game_it_powers_is_not_a_choice_in_panel(given_to_steam, monkeypatch):
    monkeypatch.setattr(given_to_steam, "_tdp_mirrors_machine", lambda *_: True)
    before = given_to_steam._tdp_profiles.effective(None)["pl1"]
    assert asyncio.run(given_to_steam.adopt_steam_tdp(8, "42", False)) == {"ok": False, "detail": "inactive"}
    assert given_to_steam._tdp_profiles.effective(None)["pl1"] == before


def test_a_choice_in_steam_ends_download_mode_before_it_says_who_powers_the_game(deck):
    plugin, chip = deck
    asyncio.run(plugin.set_eco(True, 50))
    plugin._power_ownership.observe(None, "unknown")
    asyncio.run(plugin.adopt_steam_tdp(8, None, None))
    assert plugin._settings["eco_enabled"] is False
    plugin._power_ownership.observe(None, "inactive")
    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    assert chip() == [8, 8]


def test_steams_game_limit_is_not_taken_for_the_battery_power(deck, monkeypatch):
    plugin, chip = deck
    plugin._set_current_appid("42")
    plugin._power_ownership.observe("42", "active")
    chip(8)
    plugin._tdp_guard_tick(1000.0)
    monkeypatch.setattr("main.read_on_ac", lambda root="/": False)
    plugin._tdp_guard_tick(1002.0)
    plugin._set_current_appid(None)
    plugin._power_ownership.observe(None, "inactive")
    for now in (1004.0, 1006.0):
        plugin._tdp_guard_tick(now)
    assert chip() == [10, 10]
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert chip() == [15, 15]


def test_a_choice_in_steam_does_not_leave_a_games_power_in_the_other_source(ally):
    ally.play(10)
    ally.charger(False)
    asyncio.run(ally.plugin.prepare_steam_tdp_release())
    ally.plugin._current_appid = None
    asyncio.run(ally.plugin._apply_tdp_now("lifecycle"))
    ally.write((12, 12, 12))
    asyncio.run(ally.plugin.adopt_steam_tdp(12))
    ally.tick(6)
    assert ally.rails() == (12, 12, 12)
    ally.charger(True, ticks=20)
    assert ally.rails() == (12, 12, 12)


def test_a_choice_in_steam_on_low_battery_is_the_machines_power(ally):
    ally.battery.update(percent=15)
    ally.write((14, 14, 14))
    assert asyncio.run(ally.plugin.adopt_steam_tdp(14))["detail"] == "inactive"
    assert ally.plugin._tdp_profiles.effective(None)["pl1"] == 14


def test_a_choice_in_steams_game_profile_leaves_with_the_game(ally):
    ally.plugin._settings["low_battery_tdp_hold"] = True
    ally.battery.update(percent=12, status="Discharging")
    ally.charger(False)
    ally.plugin._current_appid = "43"
    before = ally.plugin._tdp_profiles.effective(None)["pl1"]
    assert asyncio.run(ally.plugin.adopt_steam_tdp(12, "43", True))["scope"] == "game"
    ally.tick()
    assert ally.rails()[0] == 12
    ally.play(None)
    assert ally.plugin._tdp_profiles.effective(None)["pl1"] == before and ally.rails()[0] != 12


def test_a_choice_in_steam_right_after_its_game_profile_goes_is_the_machines_power(ally):
    ally.plugin._settings["low_battery_tdp_hold"] = True
    ally.battery.update(percent=12, status="Discharging")
    ally.charger(False)
    ally.plugin._current_appid = "43"
    asyncio.run(ally.plugin.adopt_steam_tdp(12, "43", True))
    ally.write((14, 14, 14))
    asyncio.run(ally.plugin.adopt_steam_tdp(14, "43"))
    assert ally.plugin._tdp_mirrors_machine()
    ally.plugin._restore_power_handoff()
    assert ally.rails() == (14, 14, 14)


def test_a_value_from_steam_never_goes_back_above_the_machines_ceiling(ally):
    ally.play(10)
    asyncio.run(ally.plugin.prepare_steam_tdp_release())
    ally.plugin._current_appid = None
    asyncio.run(ally.plugin._apply_tdp_now("lifecycle"))
    asyncio.run(ally.plugin.adopt_steam_tdp(500))
    assert ally.plugin._tdp_profiles.found_power()[0] == ally.plugin._limits().max_ac_w


@pytest.mark.parametrize("holding", ["low battery", "just out of a game", None])
def test_steams_slider_counts_while_panel_still_writes(ally, holding):
    if holding == "low battery":
        ally.plugin._settings["low_battery_tdp_hold"] = True
        ally.battery.update(percent=12, status="Discharging")
        ally.charger(False)
    elif holding:
        ally.play(10)
        asyncio.run(ally.plugin.prepare_steam_tdp_release())
        ally.plugin._current_appid = None
        asyncio.run(ally.plugin._apply_tdp_now("lifecycle"))
    ally.write((12, 12, 12))
    assert asyncio.run(ally.plugin.adopt_steam_tdp(12))["ok"] is bool(holding)
    asyncio.run(ally.plugin.restore_tdp_after_steam_sync(True))
    assert ally.plugin._tdp_profiles.seed_pending
    ally.tick(6)
    assert ally.rails()[0] == 12


def test_a_power_chosen_on_battery_leaves_the_chargers_alone(ally):
    asyncio.run(ally.plugin.set_tdp_watts(10, "global"))
    ally.charger(False)
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    ally.write((13, 13, 13))
    ally.tick(10)
    ally.charger(True, ticks=40)
    assert ally.rails() == TOPS[True]


def test_a_battery_that_does_not_tell_its_charge_is_not_a_low_one(ally):
    asyncio.run(ally.plugin.set_tdp_watts(10, "global"))
    ally.battery.update(percent=None)
    ally.charger(False, ticks=0)
    ally.write((16, 20, 23))
    ally.tick(8)
    ally.battery.update(percent=80)
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    ally.tick(40)
    assert ally.rails() == (16, 20, 23)


def test_a_full_disk_after_unplugging_leaves_the_battery_power_alone(ally, monkeypatch):
    write, save, full = ally.backend._write, tdp_profiles.atomic_json_save, []

    def unplugs(path, watts):
        written = write(path, watts)
        if not full:
            full.append(True)
            ally.charger(False, ticks=0)
        return written

    def save_until_full(path, data):
        if full:
            raise OSError("No space left on device")
        save(path, data)

    monkeypatch.setattr(ally.backend, "_write", unplugs)
    monkeypatch.setattr(tdp_profiles, "atomic_json_save", save_until_full)
    asyncio.run(ally.plugin.set_tdp_watts(10, "global"))
    ally.tick(10)
    assert not asyncio.run(ally.plugin.get_steam_tdp_sync())["active"]
    assert ally.rails() == TOPS[False]


def test_steam_is_not_told_to_write_before_this_sources_power_is_noted(ally, monkeypatch):
    ally.charger(False)
    ally.charger(True)
    asyncio.run(ally.plugin.set_tdp_watts(17, "global"))
    assert asyncio.run(ally.plugin.get_steam_tdp_sync())["active"]
    ally.charger(False, ticks=0)
    read, missing = ally.backend._read_int, ally.backend._attr(ATTRIBUTES[2])
    with monkeypatch.context() as patch:
        patch.setattr(ally.backend, "_read_int", lambda path: None if path == missing else read(path))
        asyncio.run(ally.plugin.set_tdp_watts(12, "global"))
        assert not asyncio.run(ally.plugin.get_steam_tdp_sync())["active"]
    ally.tick()
    assert asyncio.run(ally.plugin.get_steam_tdp_sync())["active"]


def test_a_deck_returned_with_a_full_disk_keeps_what_is_chosen_next(deck, monkeypatch, make_plugin):  # noqa: F811
    plugin, chip = deck
    save = plugin._save

    def full():
        if plugin._settings["steamdeck_ppt_previous"] is None:
            raise OSError("No space left on device")
        save()

    with monkeypatch.context() as patch:
        patch.setattr(plugin, "_save", full)
        asyncio.run(plugin.set_tdp_control_enabled(False))
    assert chip() == [15, 15]
    chip(8)
    restarted, _ = make_plugin(_flat(15), on_ac=True)
    restarted._tdp_backend, restarted._device = plugin._tdp_backend, plugin._device
    restarted._restore_steamdeck_startup_ppt()
    _settle(restarted)
    assert chip() == [8, 8]


def test_a_damaged_copy_of_the_decks_power_is_not_written(deck, monkeypatch, tmp_path, make_plugin):  # noqa: F811
    plugin, chip = deck
    path = tmp_path / "state.json"
    settings = json.loads(path.read_text())
    settings["steamdeck_ppt_previous"]["slow"] = 11
    path.write_text(json.dumps(settings))
    restarted, _ = make_plugin(_flat(15), on_ac=True)
    restarted._tdp_backend, restarted._device = plugin._tdp_backend, plugin._device
    restarted._restore_steamdeck_startup_ppt()
    assert chip() == [15, 15]


def test_a_return_the_disk_could_not_note_keeps_what_is_chosen_next(make_plugin, tmp_path, monkeypatch):  # noqa: F811
    root = str(tmp_path / "root")
    _make_claw_dmi(root)
    firmware = _make_firmware(root, 22, 26)
    _make_rapl(root, _MMIO, 22, 37)
    _make_rapl(root, _MSR, 30, 37)
    nodes = [os.path.join(firmware, name, "current_value") for name in ATTRIBUTES[:2]]

    def boot():
        plugin, _ = make_plugin(_flat(30), on_ac=True)
        plugin._tdp_backend, plugin._device = _select(root), _claw_profile()
        plugin._recover_tdp_runtime_transaction()
        plugin._seed_tdp_from_hardware()
        return plugin

    def rails():
        return [int(open(node).read()) for node in nodes]

    plugin = boot()
    asyncio.run(plugin.set_tdp_watts(10, "global"))
    save = tdp_profiles.atomic_json_save

    def full(path, data):
        if data.get("power_found") is None:
            raise OSError("No space left on device")
        save(path, data)

    with monkeypatch.context() as patch:
        patch.setattr(tdp_profiles, "atomic_json_save", full)
        asyncio.run(plugin.set_tdp_control_enabled(False))
    assert rails() == [22, 26]
    for node in nodes:
        with open(node, "w") as chosen:
            chosen.write("13")
    plugin = boot()
    for now in range(1000, 1120, 2):
        monkeypatch.setattr("time.monotonic", lambda now=now: float(now))
        plugin._tdp_guard_tick(float(now))
    assert rails() == [13, 13]


def test_a_return_cut_halfway_on_the_other_source_is_finished_after_a_restart(ally, monkeypatch):
    asyncio.run(ally.plugin.set_tdp_watts(10, "global"))
    ally.charger(False)
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    write, done = ally.backend._write, []

    def cut(path, watts):
        if done:
            raise KeyboardInterrupt
        done.append(watts)
        return write(path, watts)

    with monkeypatch.context() as patch:
        patch.setattr(ally.backend, "_write", cut)
        with pytest.raises(KeyboardInterrupt):
            ally.charger(True)
    assert ally.rails() not in ((10, 10, 10), TOPS[True])
    ally.plugin._own_power_seen = {}
    ally.tick(40)
    assert ally.rails() == TOPS[True]
