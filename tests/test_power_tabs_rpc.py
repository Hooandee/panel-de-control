"""The tabs from the call the panel makes to the watts the machine ends up with."""
import asyncio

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
