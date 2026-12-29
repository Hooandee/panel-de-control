import pytest

from power_scenarios import (
    BATTERY, CHARGER, LOW_BATTERY, ScenarioTracker, clean_event, resolve,
)

AT_50 = {"enabled": True, "threshold": 50}
EVERY_GAME = {
    BATTERY: {"power": {"watts": 15, "auto": False}, "fps": 60, "fan": "balanced"},
    CHARGER: {"power": {"watts": 25, "auto": False}, "fps": 0, "fan": "turbo"},
    LOW_BATTERY: {"power": {"watts": 10, "auto": False}, "fps": 30},
}


def rules(tracker, *percents, key="all", event=AT_50, on_charger=False):
    return [tracker.update(key, event, percent, on_charger) for percent in percents]


def test_low_battery_holds_until_the_battery_recovers():
    assert rules(ScenarioTracker(), 51, 50, 52, 53, 52) == [BATTERY, LOW_BATTERY, LOW_BATTERY, BATTERY, BATTERY]


def test_the_charger_ends_low_battery_for_good():
    tracker = ScenarioTracker()
    assert rules(tracker, 50) == [LOW_BATTERY]
    assert rules(tracker, 50, on_charger=True) == [CHARGER]
    assert rules(tracker, 52) == [BATTERY]


def test_an_unreadable_battery_changes_nothing():
    tracker = ScenarioTracker()
    assert rules(tracker, None, 50, None) == [BATTERY, LOW_BATTERY, LOW_BATTERY]


def test_a_threshold_reached_in_one_game_is_not_reached_in_another():
    tracker = ScenarioTracker()
    assert rules(tracker, 22, key="hades", event={"enabled": True, "threshold": 25}) == [LOW_BATTERY]
    assert rules(tracker, 22, event={"enabled": True, "threshold": 20}) == [BATTERY]


def test_switching_the_event_off_ends_it():
    tracker = ScenarioTracker()
    assert rules(tracker, 40) == [LOW_BATTERY]
    assert rules(tracker, 40, event={"enabled": False, "threshold": 50}) == [BATTERY]


@pytest.mark.parametrize("raw", [None, [], {}, {"enabled": True}, {"threshold": "50"}, {"threshold": True}])
def test_an_unusable_event_is_no_event(raw):
    assert clean_event(raw) is None


def test_the_threshold_stays_in_range():
    assert clean_event({"enabled": True, "threshold": 0}) == {"enabled": True, "threshold": 5}
    assert clean_event({"threshold": 100}) == {"enabled": False, "threshold": 90}


def test_the_games_own_value_wins_only_where_it_has_one():
    game = {BATTERY: {"power": {"watts": 12, "auto": False}}}
    assert resolve("power", BATTERY, EVERY_GAME, game) == {
        "value": {"watts": 12, "auto": False}, "own": True, "inherited": False}
    assert resolve("fps", BATTERY, EVERY_GAME, game) == {"value": 60, "own": False, "inherited": False}
    assert resolve("power", CHARGER, EVERY_GAME, game)["value"]["watts"] == 25


def test_low_battery_follows_the_battery_scenario_and_its_origin():
    game = {BATTERY: {"fan": "silent"}}
    assert resolve("fan", LOW_BATTERY, EVERY_GAME, game) == {"value": "silent", "own": True, "inherited": True}


@pytest.mark.parametrize("game", [
    {BATTERY: {"power": {"watts": 8, "auto": False}, "fps": 20}},
    {BATTERY: {"power": {"watts": 8, "auto": False}, "fps": 20},
     LOW_BATTERY: {"power": {"watts": 20, "auto": True}, "fps": 0}},
])
def test_low_battery_never_gives_more_than_battery(game):
    power = resolve("power", LOW_BATTERY, EVERY_GAME, game)["value"]
    assert (power["watts"], power["ceiling"]) == (8, 8)
    assert resolve("fps", LOW_BATTERY, EVERY_GAME, game)["value"] == 20


def test_an_unlimited_battery_does_not_lift_the_low_battery_limit():
    game = {BATTERY: {"fps": 0}}
    assert resolve("fps", LOW_BATTERY, EVERY_GAME, game)["value"] == 30


def test_low_battery_watts_do_not_keep_auto_tdp():
    game = {BATTERY: {"power": {"watts": 15, "auto": True}}}
    assert resolve("power", LOW_BATTERY, EVERY_GAME, game)["value"] == {"watts": 10, "auto": False}


def test_reading_does_not_change_what_is_stored():
    game = {LOW_BATTERY: {"power": {"watts": 20, "auto": False}}}
    resolve("power", LOW_BATTERY, EVERY_GAME, game)
    assert game == {LOW_BATTERY: {"power": {"watts": 20, "auto": False}}}


def test_an_unknown_scenario_is_refused():
    with pytest.raises(ValueError):
        resolve("power", "docked", EVERY_GAME)
