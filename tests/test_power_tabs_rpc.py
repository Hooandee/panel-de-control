"""The tabs from the call the panel makes to the watts the machine ends up with."""
import asyncio
import sys
from types import SimpleNamespace

import pytest

from power_scenarios import viewing
from test_tdp_power_sources import ally, make_plugin  # noqa: F401


def run(call):
    return asyncio.run(call)


@pytest.fixture
def tabs(ally, monkeypatch):  # noqa: F811
    ally.plugin._know_battery()
    ally.connected = True

    def plug(connected):
        ally.connected = connected
        ally.charger(connected, ticks=0)
        monkeypatch.setattr("power_tabs.read_on_ac", lambda root="/": connected)
        ally.plugin._refresh_scenario(connected)
        run(ally.plugin._apply_tdp_now("lifecycle"))
        ally.plugin._scenario_was_applied()

    def edit(tab, method, *args):
        return run(ally.plugin.edit_power_tab(tab, method, list(args)))

    def level(percent):
        ally.battery.update(percent=percent)
        run(ally.plugin._follow_scenario())

    ally.plug, ally.edit, ally.level = plug, edit, level
    plug(True)
    return ally


def test_each_power_source_brings_its_own_watts(tabs):
    tabs.edit("battery", "set_tdp_watts", 12, "global")
    tabs.edit("charger", "set_tdp_watts", 28, "global")
    assert tabs.rails()[0] == 28
    tabs.plug(False)
    assert tabs.rails()[0] == 12
    tabs.plug(True)
    assert tabs.rails()[0] == 28


def test_a_tab_that_is_not_in_use_never_touches_the_machine(tabs):
    tabs.edit("charger", "set_tdp_watts", 28, "global")
    before, written = tabs.rails(), []
    write = tabs.backend._write
    tabs.backend._write = lambda path, watts: written.append(watts) or write(path, watts)
    tabs.edit("battery", "set_tdp_watts", 9, "global")
    tabs.edit("low_battery", "set_tdp_watts", 8, "global")
    assert tabs.rails() == before and written == []


def test_low_battery_starts_at_its_level_and_ends_above_it(tabs):
    tabs.edit("battery", "set_tdp_watts", 18, "global")
    tabs.edit("low_battery", "set_tdp_watts", 10, "global")
    run(tabs.plugin.set_power_event(True, 50, "global"))
    tabs.plug(False)
    assert tabs.rails()[0] == 18
    tabs.level(50)
    assert tabs.rails()[0] == 10
    tabs.level(51)
    assert tabs.rails()[0] == 10
    tabs.level(54)
    assert tabs.rails()[0] == 18


def test_low_battery_without_its_own_watts_changes_nothing(tabs):
    tabs.edit("battery", "set_tdp_watts", 18, "global")
    run(tabs.plugin.set_power_event(True, 50, "global"))
    tabs.plug(False)
    tabs.level(20)
    assert run(tabs.plugin.get_power_tabs())["ruling"] == "low_battery"
    assert tabs.rails()[0] == 18


def test_lowering_the_battery_watts_lowers_a_low_battery_in_use(tabs):
    tabs.edit("battery", "set_tdp_watts", 18, "global")
    tabs.edit("low_battery", "set_tdp_watts", 15, "global")
    run(tabs.plugin.set_power_event(True, 50, "global"))
    tabs.plug(False)
    tabs.level(30)
    tabs.edit("battery", "set_tdp_watts", 9, "global")
    assert tabs.rails()[0] == 9


def test_maximum_on_the_charger_stops_when_a_power_is_picked(tabs):
    tabs.edit("charger", "set_tdp_watts", 15, "global")
    state = run(tabs.plugin.set_charger_maximum(True, "global"))
    assert tabs.rails()[0] == state["charger_maximum"]
    tabs.edit("charger", "set_tdp_watts", 17, "global")
    assert tabs.rails()[0] == 17
    assert run(tabs.plugin.get_power_tabs())["tabs"]["charger"]["everyone"]["tdp"]["maximum"] is False


def test_maximum_never_reaches_the_battery(tabs):
    tabs.edit("battery", "set_tdp_watts", 14, "global")
    run(tabs.plugin.set_charger_maximum(True, "global"))
    tabs.plug(False)
    assert tabs.rails()[0] == 14


def test_a_game_can_take_everyones_again_in_one_tab_only(tabs):
    tabs.edit("battery", "set_tdp_watts", 12, "global")
    tabs.edit("charger", "set_tdp_watts", 28, "global")
    tabs.plugin._current_appid = "7"
    tabs.edit("battery", "set_tdp_watts", 9, "game", "7")
    tabs.edit("charger", "set_tdp_watts", 22, "game", "7")
    assert tabs.rails()[0] == 22
    run(tabs.plugin.follow_power_tab("charger", "tdp", "game", "7", False))
    assert tabs.rails()[0] == 28
    tabs.plug(False)
    assert tabs.rails()[0] == 9


def test_editing_everyones_while_a_game_has_its_own_does_not_change_the_game(tabs):
    tabs.plugin._current_appid = "7"
    tabs.edit("charger", "set_tdp_watts", 22, "game", "7")
    tabs.edit("charger", "set_tdp_watts", 13, "global")
    assert tabs.rails()[0] == 22
    assert run(tabs.plugin.get_power_tab_state("charger", "tdp", "global"))["global_watts"] == 13


def test_a_tab_shows_its_own_state_whatever_powers_the_machine(tabs):
    tabs.edit("battery", "set_tdp_watts", 11, "global")
    tabs.edit("charger", "set_tdp_watts", 27, "global")
    assert run(tabs.plugin.get_power_tab_state("battery", "tdp"))["watts"] == 11
    assert run(tabs.plugin.get_power_tab_state("charger", "tdp"))["watts"] == 27


def test_the_frame_limit_of_low_battery_never_goes_above_the_batterys(tabs):
    run(tabs.plugin.set_fps_limit("battery", 40, "global"))
    state = run(tabs.plugin.set_fps_limit("low_battery", 60, "global"))
    assert state["tabs"]["low_battery"]["everyone"]["fps"]["limit"] == 40
    assert state["tabs"]["charger"]["everyone"]["fps"]["limit"] is None
    assert run(tabs.plugin.return_fps_to_steam())["fps"]["chosen"] is False


def test_an_edit_in_another_tab_answers_with_that_tabs_state(tabs):
    assert tabs.edit("battery", "set_tdp_watts", 11, "global")["watts"] == 11


def test_an_unknown_edit_is_refused(tabs):
    with pytest.raises(ValueError):
        tabs.edit("battery", "reboot")
    with pytest.raises(ValueError):
        tabs.edit("night", "set_tdp_watts", 10, "global")


def test_what_was_chosen_survives_a_restart(tabs):
    tabs.edit("battery", "set_tdp_watts", 12, "global")
    tabs.edit("low_battery", "set_tdp_watts", 8, "global")
    fresh = type(tabs.plugin._tdp_profiles)(
        tabs.plugin._tdp_profiles._path, 15, ruling=tabs.plugin._ruling_scenario)
    with viewing("battery"):
        assert fresh.effective(None)["pl1"] == 12
    with viewing("low_battery"):
        assert fresh.effective(None)["pl1"] == 8


def test_the_first_power_ever_picked_stays_in_its_tab(tabs):
    tabs.plug(False)
    before = tabs.rails()
    tabs.edit("charger", "set_tdp_watts", 23, "global")
    assert tabs.rails() == before
    tabs.plug(True)
    assert tabs.rails()[0] == 23


def test_the_first_power_of_a_game_stays_in_its_tab(tabs):
    tabs.plug(False)
    tabs.play(None)
    tabs.plugin._current_appid = "1"
    before = tabs.rails()
    tabs.edit("charger", "set_tdp_watts", 23, "game", "1", "1")
    tabs.edit("charger", "set_smt", False, "game", "1", "1")
    assert tabs.rails() == before
    with viewing("battery"):
        assert not tabs.plugin._tdp_profiles.has_game("1")


def test_an_edit_overtaken_by_the_charger_stays_in_its_tab(tabs):
    plugin = tabs.plugin
    tabs.plug(False)

    async def overtaken():
        async with plugin._cpu_mutation_lock:
            edit = asyncio.create_task(plugin.edit_power_tab("battery", "set_smt", [False, "global"]))
            await asyncio.sleep(0)
            plugin._refresh_scenario(True)
        await edit
    run(overtaken())
    smt = {}
    for tab in ("battery", "charger"):
        with viewing(tab):
            smt[tab] = plugin._cpu_profiles.effective(None)["smt"]
    assert smt == {"battery": False, "charger": True}


def test_low_battery_stays_under_an_automatic_battery(tabs):
    power = tabs.plugin._tdp_profiles
    with viewing("battery"):
        power.set_pl1("global", 15)
        power.set_auto_config("global", 60, 9, min_tdp=7, max_tdp=10)
        power.set_auto_tdp("global", True)
    with viewing("low_battery"):
        power.set_pl1("global", 20)
        power.set_auto_tdp("global", False)
        assert power.effective(None)["pl1"] == 10
        power.set_auto_config("global", 40, 19, min_tdp=18, max_tdp=20)
        power.set_auto_tdp("global", True)
        config = power.auto_config(None)
    assert (config["min_tdp"], config["initial_tdp"], config["max_tdp"]) == (10, 10, 10)


def test_picking_watts_over_the_maximum_does_not_bring_auto_back(tabs):
    tabs.edit("charger", "set_auto_tdp", True, "global")
    run(tabs.plugin.set_charger_maximum(True, "global"))
    tabs.edit("charger", "set_tdp_watts", 18, "global")
    assert not tabs.plugin._tdp_profiles.auto_tdp(None)
    assert tabs.rails()[0] == 18


def test_a_usb_charger_the_firmware_denies_still_counts(tabs, monkeypatch):
    tabs.edit("battery", "set_tdp_watts", 12, "global")
    tabs.edit("charger", "set_tdp_watts", 22, "global")
    tabs.plug(False)
    source = {"online": True}
    monkeypatch.setattr("power_tabs.read_usb_pd_power", lambda root="/": source["online"])
    tabs.battery.update(percent=100, status="Not charging")
    run(tabs.plugin._follow_scenario())
    assert (tabs.plugin._ruling_scenario.current, tabs.rails()[0]) == ("charger", 22)
    # A full battery that is not used says it discharges all the same.
    tabs.battery.update(status="Discharging", power_now_w=0.032)
    for _ in range(2):
        run(tabs.plugin._follow_scenario())
        tabs.tick(20)
    assert tabs.plugin._ruling_scenario.current == "charger"
    # Too weak for what is asked: it stops counting, and does not come and go.
    tabs.battery.update(power_now_w=6.0)
    for _ in range(5):
        run(tabs.plugin._follow_scenario())
    assert tabs.plugin._ruling_scenario.current == "charger"
    tabs.tick(16)
    run(tabs.plugin._follow_scenario())
    tabs.battery.update(status="Not charging")
    run(tabs.plugin._follow_scenario())
    assert (tabs.plugin._ruling_scenario.current, tabs.rails()[0]) == ("battery", 12)
    source["online"] = False
    run(tabs.plugin._follow_scenario())
    source["online"] = True
    run(tabs.plugin._follow_scenario())
    assert tabs.plugin._ruling_scenario.current == "charger"


def test_applying_power_never_waits_for_the_battery(tabs):
    run(tabs.plugin.set_power_event(True, 50, "global"))
    tabs.plug(False)
    tabs.plugin._battery.read = lambda: pytest.fail("read where the hardware is written")
    tabs.plugin._capture_tdp_command("lifecycle")


def test_steams_slider_moved_right_before_unplugging_is_the_chargers(tabs):
    tabs.edit("battery", "set_tdp_watts", 12, "global")
    tabs.edit("charger", "set_tdp_watts", 22, "global")
    tabs.tick(1)
    tabs.plug(False)
    tabs.tick(1)
    result = run(tabs.plugin.adopt_steam_tdp(18, None, False, 3.0))
    assert result["ok"], result
    with viewing("battery"):
        assert tabs.plugin._tdp_profiles.effective(None)["pl1"] == 12
    with viewing("charger"):
        assert tabs.plugin._tdp_profiles.effective(None)["pl1"] == 18


def kept(tabs):
    seen = []
    for tab in ("battery", "charger"):
        with viewing(tab):
            seen.append(tabs.plugin._tdp_profiles.effective(None)["pl1"])
    return tuple(seen)


def test_steams_own_limit_survives_a_restart(tabs):
    kept_limit = {"fps_limit": {"before": {"fps_limit": 60}, "written": {"fps_limit": 30}}}
    assert run(tabs.plugin.keep_steam_fps_before(kept_limit))
    assert tabs.plugin._store.load(sys.modules["main"].DEFAULTS)["steam_fps_before"] == kept_limit


def test_leaving_download_mode_while_plugging_in_keeps_the_edit_in_its_tab(tabs):
    tabs.edit("battery", "set_tdp_watts", 12, "global")
    tabs.edit("charger", "set_tdp_watts", 25, "global")
    tabs.plug(False)
    tabs.plugin._settings["eco_enabled"] = True
    reapply = tabs.plugin._reapply_all

    def plugged_in(*args, **kwargs):
        tabs.plugin._refresh_scenario(True)
        return reapply(True)
    tabs.plugin._reapply_all = plugged_in
    tabs.edit("battery", "set_tdp_watts", 18, "global")
    assert kept(tabs) == (18, 25)


def test_steams_watts_keep_the_range_of_the_tab_they_were_picked_in(tabs):
    tabs.edit("battery", "set_tdp_watts", 12, "global")
    tabs.edit("charger", "set_tdp_watts", 22, "global")
    tabs.tick(1)
    tabs.plug(False)
    tabs.tick(1)
    assert run(tabs.plugin.adopt_steam_tdp(28, None, False, 3.0))["ok"]
    assert kept(tabs) == (12, 28)


def test_steams_watts_of_a_closed_game_stay_in_their_tab(tabs):
    tabs.edit("battery", "set_tdp_watts", 12, "global")
    tabs.edit("charger", "set_tdp_watts", 22, "global")
    tabs.tick(1)
    tabs.plug(False)
    tabs.tick(1)
    result = run(tabs.plugin.adopt_steam_tdp(18, "7", False, 3.0, True))
    assert result["ok"], result
    assert kept(tabs) == (12, 18)


def test_a_cpu_window_overtaken_by_the_charger_is_kept_in_its_tab(tabs, monkeypatch):
    plugin = tabs.plugin
    tabs.plug(False)

    async def overtaken(intent, trigger="rpc"):
        result = SimpleNamespace(ok=True, error_code=None, generation=plugin._next_cpu_generation())
        plugin._refresh_scenario(True)
        plugin._next_cpu_generation()
        return result
    monkeypatch.setattr(plugin, "_apply_cpu_awaited", overtaken)
    applied = []
    monkeypatch.setattr(plugin, "_apply_cpu", lambda *args: applied.append(True))
    run(plugin.set_cpu_frequency(400000, 2000000))
    frequencies = []
    for tab in ("battery", "charger"):
        with viewing(tab):
            frequencies.append(plugin._cpu_profiles.effective(None)["frequency"]["manual"])
    assert (frequencies, applied) == ([True, False], [True])


def test_a_cpu_window_picked_again_is_not_undone_by_an_earlier_one(tabs, monkeypatch):
    plugin = tabs.plugin
    tabs.plug(False)
    plugin._cpu_profiles.set_frequency("global", 400000, 1600000)

    async def overtaken(intent, trigger="rpc"):
        result = SimpleNamespace(ok=True, error_code=None, generation=plugin._next_cpu_generation())
        plugin._refresh_scenario(True)
        plugin._next_cpu_generation()
        await plugin.edit_power_tab("battery", "set_cpu_frequency", [400000, 1600000, "global"])
        return result
    monkeypatch.setattr(plugin, "_apply_cpu_awaited", overtaken)
    monkeypatch.setattr(plugin, "_apply_cpu", lambda *args: None)
    run(plugin.set_cpu_frequency(400000, 2200000))
    with viewing("battery"):
        assert plugin._cpu_profiles.effective(None)["frequency"]["max_khz"] == 1600000


def test_a_choice_for_the_battery_does_not_discard_an_earlier_one_for_the_charger(tabs):
    tabs.edit("battery", "set_tdp_watts", 12, "global")
    tabs.edit("charger", "set_tdp_watts", 22, "global")
    tabs.tick(2)
    tabs.plug(False)
    tabs.tick(1)
    tabs.edit("battery", "set_tdp_watts", 13, "global")
    tabs.tick(1)
    assert run(tabs.plugin.adopt_steam_tdp(28, None, False, 5.0))["ok"]
    assert kept(tabs) == (13, 28)


def test_watts_picked_for_a_game_outlive_a_late_edit_from_the_other_source(tabs):
    plugin, store = tabs.plugin, tabs.plugin._tdp_profiles
    tabs.edit("battery", "set_tdp_watts", 12, "global")
    tabs.edit("charger", "set_tdp_watts", 22, "global")
    plugin._set_current_appid("7")
    store.enter_steams_game_profile("7")
    tabs.tick(2)
    tabs.plug(False)
    tabs.tick(1)
    run(plugin.set_tdp_watts(9, "game", "7"))
    tabs.tick(1)
    run(plugin.adopt_steam_tdp(28, "7", False, 5.0))
    with viewing("battery"):
        assert store.effective("7")["pl1"] == 9
    with viewing("charger"):
        assert store.effective("7")["pl1"] == 28


def test_a_weak_usb_charger_is_noticed_without_a_mains_supply(tabs, monkeypatch):
    monkeypatch.setattr("power_tabs.read_mains_state", lambda root="/": None)
    tabs.battery.update(percent=90, status="Discharging")
    run(tabs.plugin._follow_scenario())
    assert tabs.plugin._ruling_scenario.current == "charger"
    tabs.tick(20)
    run(tabs.plugin._follow_scenario())
    assert tabs.plugin._ruling_scenario.current == "battery"


def test_a_charger_plugged_in_while_starting_is_applied(tabs, monkeypatch):
    tabs.edit("battery", "set_tdp_watts", 12, "global")
    tabs.edit("charger", "set_tdp_watts", 25, "global")
    tabs.plug(False)
    monkeypatch.setattr("power_tabs.read_on_ac", lambda root="/": True)
    applied = []
    monkeypatch.setattr(tabs.plugin, "_reapply_all", lambda on_ac: applied.append(on_ac))
    tabs.plugin._lifecycle._last_ac = False
    run(tabs.plugin._follow_scenario())
    assert applied == []
    tabs.plugin._lifecycle._last_ac = True
    run(tabs.plugin._follow_scenario())
    assert applied == [True]


def test_the_overview_tells_what_each_tab_of_a_game_has_of_its_own(tabs):
    tabs.edit("battery", "set_tdp_watts", 12, "global")
    run(tabs.plugin.set_fps_limit("battery", 30, "game", "7"))
    tabs.plugin._set_current_appid("8")
    tabs.edit("charger", "set_tdp_watts", 13, "game", "8")
    rows = {row["appid"]: row["power"] for row in run(tabs.plugin.list_game_profiles())}
    told = {appid: [(each["tab"], sorted(each.keys() & {"tdp", "fps"})) for each in power["tabs"]] for appid, power in rows.items()}
    assert told == {"7": [("battery", ["fps"])], "8": [("charger", ["tdp"])]}


def test_a_weak_usb_charger_counts_again_with_power_to_spare(tabs, monkeypatch):
    monkeypatch.setattr("power_tabs.read_mains_state", lambda root="/": None)
    tabs.edit("battery", "set_tdp_watts", 12, "global")
    tabs.edit("charger", "set_tdp_watts", 22, "global")
    tabs.battery.update(percent=60, status="Discharging", power_now_w=8.0)

    def after(seconds):
        run(tabs.plugin._follow_scenario())
        tabs.tick(seconds)
        run(tabs.plugin._follow_scenario())
        return tabs.plugin._ruling_scenario.current
    assert after(40) == "battery"
    tabs.battery.update(status="Charging", power_now_w=5.0)
    assert after(600) == "battery"
    tabs.battery.update(power_now_w=20.0)
    assert after(70) == "charger"


def test_the_processor_is_not_kept_while_system_is_off(tabs, monkeypatch):
    monkeypatch.setattr(tabs.plugin, "_module_enabled", lambda name: name != "system")
    assert run(tabs.plugin.edit_power_tab("battery", "set_gpu_clock", [500, 900, "global", None])) == {"ok": False}
    with viewing("battery"):
        assert tabs.plugin._gpu_profiles.clock(None)["manual"] is False


def test_a_weak_usb_charger_gets_one_second_chance_until_it_is_unplugged(tabs, monkeypatch):
    monkeypatch.setattr("power_tabs.read_mains_state", lambda root="/": None)
    changes, last = 0, "charger"
    for _ in range(80):
        ruling = tabs.plugin._ruling_scenario.current
        changes, last = changes + (ruling != last), ruling
        drains = ruling == "charger"
        tabs.battery.update(percent=60, status="Discharging" if drains else "Charging", power_now_w=4.0 if drains else 40.0)
        run(tabs.plugin._follow_scenario())
        tabs.tick(10)
    assert (changes, last) == (3, "battery")


def test_the_overview_tells_a_low_battery_limit_equal_to_everyones(tabs):
    for tab, fps, scope, appid in (("battery", 30, "global", None), ("battery", 60, "game", "7"), ("low_battery", 30, "game", "7")):
        run(tabs.plugin.set_fps_limit(tab, fps, scope, appid))
    run(tabs.plugin.set_power_event(True, 50, "global"))
    row = next(each for each in run(tabs.plugin.list_game_profiles()) if each["appid"] == "7")
    assert {each["tab"]: each["fps"]["limit"] for each in row["power"]["tabs"] if "fps" in each}["low_battery"] == 30

