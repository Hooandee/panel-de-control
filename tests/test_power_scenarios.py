import json

import pytest

from fan_curves import FanCurveStore
from fps_profiles import FpsProfileStore, PowerEventStore
from power_scenarios import BATTERY, CHARGER, LOW_BATTERY, RulingScenario, ScenarioTracker, clean_event, editing, viewing
from tdp_profiles import ProfileStore

AT_50 = {"enabled": True, "threshold": 50}
OLD = {"global": {"pl1": 18, "mode": "estable"},
       "games": {"7": {"pl1": 9, "mode": "estable"}, "8": {"pl1": 11, "mode": "estable", "follow_global": True}}}


def rules(tracker, *percents, key="all", event=AT_50, on_charger=False):
    return [tracker.update(key, event, percent, on_charger) for percent in percents]


def power(tmp_path, stored=None, ruling=None, turbo=None):
    path = tmp_path / "tdp.json"
    if stored is not None:
        path.write_text(json.dumps(stored))
    store = ProfileStore(str(path), 15, ruling=ruling)
    store.turbo_watts = lambda: turbo
    return store


def watts(store, appid=None):
    seen = []
    for scenario in (BATTERY, CHARGER, LOW_BATTERY):
        with viewing(scenario):
            seen.append(store.effective(appid)["pl1"])
    return tuple(seen)


def put(store, scenario, value, appid=None):
    with viewing(scenario):
        store.set_pl1("global" if appid is None else "game", value, appid=appid)


def test_low_battery_holds_until_the_battery_recovers():
    assert rules(ScenarioTracker(), 51, 50, 52, 53, 52) == [BATTERY, LOW_BATTERY, LOW_BATTERY, BATTERY, BATTERY]


def test_the_charger_ends_low_battery_for_good():
    tracker = ScenarioTracker()
    assert rules(tracker, 50) == [LOW_BATTERY]
    assert rules(tracker, 50, on_charger=True) == [CHARGER]
    assert rules(tracker, 52) == [BATTERY]


def test_an_unreadable_battery_changes_nothing():
    assert rules(ScenarioTracker(), None, 50, None) == [BATTERY, LOW_BATTERY, LOW_BATTERY]


def test_a_threshold_reached_in_one_game_is_not_reached_in_another():
    tracker = ScenarioTracker()
    assert rules(tracker, 22, key="hades", event={"enabled": True, "threshold": 25}) == [LOW_BATTERY]
    assert rules(tracker, 22, event={"enabled": True, "threshold": 20}) == [BATTERY]


def test_switching_the_event_off_ends_it():
    tracker = ScenarioTracker()
    assert rules(tracker, 40) == [LOW_BATTERY]
    assert rules(tracker, 40, event={"enabled": False, "threshold": 50}) == [BATTERY]


def test_a_machine_without_a_battery_only_has_one_scenario():
    ruling = RulingScenario()
    assert ruling.update("all", AT_50, None, True, has_battery=False) is False
    assert ruling.current == BATTERY


@pytest.mark.parametrize("raw", [None, [], {}, {"enabled": True}, {"threshold": "50"}, {"threshold": True}])
def test_an_unusable_event_is_off(raw):
    assert clean_event(raw)["enabled"] is False


def test_the_threshold_stays_in_range():
    assert clean_event({"enabled": True, "threshold": 0}) == {"enabled": True, "threshold": 5}
    assert clean_event({"threshold": 100}) == {"enabled": False, "threshold": 90}


def test_an_old_file_starts_the_same_on_battery_and_on_the_charger(tmp_path):
    store = power(tmp_path, OLD)
    assert watts(store) == (18, 18, 18)
    assert watts(store, "7") == (9, 9, 9)
    assert watts(store, "8") == (18, 18, 18)


def test_each_scenario_goes_its_own_way_and_survives_a_restart(tmp_path):
    store = power(tmp_path, OLD)
    put(store, CHARGER, 25)
    put(store, LOW_BATTERY, 8)
    put(store, BATTERY, 14)
    assert watts(store) == watts(power(tmp_path)) == (14, 25, 8)
    assert watts(store, "7") == (9, 9, 8)


def test_an_older_version_still_reads_what_the_battery_has(tmp_path):
    put(power(tmp_path, OLD), BATTERY, 14)
    stored = json.loads((tmp_path / "tdp.json").read_text())
    assert stored["global"]["pl1"] == 14 and stored["games"]["7"]["pl1"] == 9


def test_the_first_power_anyone_chooses_counts_on_both(tmp_path):
    store = power(tmp_path)
    put(store, CHARGER, 20)
    assert watts(store) == (20, 20, 20)
    put(store, CHARGER, 25)
    assert watts(store) == (20, 25, 20)


def test_editing_a_scenario_that_does_not_rule_leaves_the_ruling_one(tmp_path):
    ruling = RulingScenario()
    store = power(tmp_path, OLD, ruling)
    put(store, CHARGER, 25)
    assert store.effective(None)["pl1"] == 18
    ruling.update("all", AT_50, 80, True)
    assert store.effective(None)["pl1"] == 25


def test_low_battery_never_gives_more_than_battery(tmp_path):
    store = power(tmp_path, OLD)
    put(store, LOW_BATTERY, 16)
    assert watts(store) == (18, 18, 16)
    assert watts(store, "7") == (9, 9, 9)


def test_low_battery_watts_do_not_keep_the_battery_auto_tdp(tmp_path):
    store = power(tmp_path, OLD)
    store.set_auto_tdp("game", True, appid="7")
    put(store, LOW_BATTERY, 6, "7")
    with viewing(LOW_BATTERY):
        assert store.auto_tdp("7") is False
        assert store.effective("7")["pl1"] == 6


def test_auto_tdp_on_low_battery_stays_under_the_battery_watts(tmp_path):
    store = power(tmp_path, OLD)
    with viewing(LOW_BATTERY):
        store.set_auto_tdp("global", True)
        assert store.auto_config(None)["max_tdp"] == 18


def test_low_battery_can_go_back_to_the_battery_values(tmp_path):
    store = power(tmp_path, OLD)
    put(store, LOW_BATTERY, 6)
    with viewing(LOW_BATTERY):
        assert store.origin("7") == {"game": False, "inherited": False}
        store.inherit("global")
        assert store.origin("7") == {"game": True, "inherited": True}
    assert watts(store) == (18, 18, 18)


def test_a_paused_game_profile_comes_back_only_when_asked(tmp_path):
    store = power(tmp_path, OLD)
    store.set_boost_mode("game", "auto", appid="8")
    assert store.effective("8")["pl1"] == 18
    store = power(tmp_path, OLD)
    assert store.paused("8")
    store.set_follow_global("8", False)
    assert store.effective("8")["pl1"] == 11


def test_the_charger_maximum_pauses_auto_and_the_slider_ends_it(tmp_path):
    store = power(tmp_path, OLD, turbo=30)
    with viewing(CHARGER):
        store.set_auto_tdp("global", True)
        store.set_turbo("global", True)
        assert (store.effective(None)["pl3"], store.auto_tdp(None)) == (30, False)
        store.set_turbo("global", False)
        assert store.auto_tdp(None) is True
        store.set_turbo("global", True)
        store.set_pl1("global", 20)
        assert (store.turbo(None), store.effective(None)["pl1"]) == (False, 20)


def test_the_maximum_never_reaches_the_battery(tmp_path):
    store = power(tmp_path, turbo=30)
    with viewing(CHARGER):
        store.set_turbo("global", True)
    assert watts(store) == (15, 30, 15)


def test_a_game_profile_made_in_steam_covers_every_source(tmp_path):
    store = power(tmp_path, OLD)
    store.enter_steams_game_profile("9")
    put(store, BATTERY, 12, "9")
    with viewing(LOW_BATTERY):
        assert store.steams_game_profile("9")["pl1"] == 12
    with viewing(CHARGER):
        assert store.steams_game_profile("9")["pl1"] == 18
    assert store.leave_steams_game_profile("9") is True
    assert watts(store, "9") == (18, 18, 18)


def test_forgetting_a_game_forgets_it_everywhere(tmp_path):
    store = power(tmp_path, OLD)
    put(store, CHARGER, 22, "7")
    assert store.differs_from_global("7")
    store.forget_game("7")
    assert watts(store, "7") == (18, 18, 18)
    assert not store.differs_from_global("7")


def test_a_game_that_only_differs_on_the_charger_is_listed(tmp_path):
    store = power(tmp_path, {"global": {"pl1": 18, "mode": "estable"}})
    put(store, CHARGER, 22, "5")
    assert store.list_games() == ["5"]
    assert store.shown_profile("5")["pl1"] == 22


def test_every_scenario_is_kept_inside_the_machine_range(tmp_path):
    store = power(tmp_path, {**OLD, "scenarios": {"charger": {"global": {"pl1": 150, "mode": "estable"}, "games": {}}}})
    assert store.sanitize(5, 30) is True
    assert watts(store) == (18, 30, 18)


@pytest.mark.parametrize("broken", [[], "x", {"charger": 3, "low_battery": []}, {"charger": {"games": 1}}])
def test_a_broken_scenario_never_loses_the_battery_values(tmp_path, broken):
    assert watts(power(tmp_path, {**OLD, "scenarios": broken}))[0] == 18


def test_the_fan_follows_the_scenario(tmp_path):
    store = FanCurveStore(str(tmp_path / "fan.json"))
    with viewing(CHARGER):
        store.set_preset("global", "performance", [[40, 45]] * 8)
    assert store.effective(None)["preset"] == "auto"
    with viewing(CHARGER):
        assert store.effective(None)["preset"] == "performance"


def test_no_frame_limit_is_never_a_lower_one(tmp_path):
    store = FpsProfileStore(str(tmp_path / "fps.json"))
    assert (store.chosen(), store.limit(None)) == (False, None)
    store.set_limit("global", 0)
    with viewing(LOW_BATTERY):
        assert store.limit(None) == 0
        store.set_limit("global", 30)
        assert store.limit(None) == 30
    store.set_limit("game", 20, appid="7")
    with viewing(LOW_BATTERY):
        assert store.limit("7") == 20
    assert store.chosen()


def test_a_game_can_have_its_own_trigger(tmp_path):
    store = PowerEventStore(str(tmp_path / "event.json"))
    store.set_event("global", True, 40)
    store.set_event("game", True, 25, appid="7")
    assert store.event("7") == {"enabled": True, "threshold": 25}
    assert store.event("8") == {"enabled": True, "threshold": 40}


def test_a_first_power_for_a_game_counts_on_both_until_there_is_one_for_everyone(tmp_path):
    store = power(tmp_path)
    put(store, CHARGER, 10, "7")
    assert watts(store, "7") == (10, 10, 10)
    put(store, BATTERY, 15)
    put(store, CHARGER, 25, "8")
    assert watts(store, "8") == (15, 25, 15)


def test_leaving_steams_profile_keeps_the_one_the_user_made_for_the_charger(tmp_path):
    store = power(tmp_path, OLD)
    put(store, CHARGER, 22, "9")
    store.enter_steams_game_profile("9")
    put(store, BATTERY, 12, "9")
    again = power(tmp_path)
    assert again.leave_steams_game_profile("9") is True
    assert watts(again, "9") == (18, 22, 18)


def test_choosing_for_the_charger_leaves_the_battery_to_the_machine(tmp_path):
    store = power(tmp_path)
    with editing(CHARGER), viewing(CHARGER):
        store.set_pl1("global", 25)
    for reopened in (store, power(tmp_path)):
        with viewing(BATTERY):
            assert reopened.mirrors_machine(None)
            assert reopened.mirror_machine_power(13, 13, 13)
        with viewing(CHARGER):
            assert not reopened.mirrors_machine(None)
            assert not reopened.mirror_machine_power(9, 9, 9)
        assert watts(reopened)[:2] == (13, 25)
        reopened.mirror_machine_power(12, 12, 12)
    put(store, BATTERY, 11)
    assert watts(power(tmp_path))[:2] == (11, 25)


def test_a_steam_profile_does_not_replace_what_the_other_source_has_paused(tmp_path):
    store = power(tmp_path, OLD)
    with viewing(CHARGER):
        store.enter_steams_game_profile("8")
        store.set_pl1("game", 24, appid="8")
    assert watts(store, "8")[:2] == (18, 24)
    store.set_follow_global("8", False)
    assert store.effective("8")["pl1"] == 11


def test_each_level_of_low_battery_stays_under_its_own_of_the_battery(tmp_path):
    store = power(tmp_path)
    with viewing(BATTERY):
        store.set_pl1("global", 8)
        store.set_gpu_level("global", 3)
    with viewing(LOW_BATTERY):
        store.set_pl1("global", 6)
        store.set_gpu_level("global", 7)
        assert store.gpu_level(None) == 3
        store.set_gpu_level("global", None)
        assert store.gpu_level(None) == 3
        store.set_pl1("global", 2)
        assert store.gpu_level(None) is None


def test_a_fan_edit_starts_from_what_is_on_screen_and_keeps_the_drawn_curves(tmp_path):
    drawn, silent = [[40, 90]] * 8, [[40, 20]] * 8
    store = FanCurveStore(str(tmp_path / "fan.json"))
    store.set_custom("game", drawn, appid="7")
    store.set_split("game", True, appid="7")
    store.set_follow_global("7", True)
    store.set_preset("game", "silent", silent, appid="7")
    assert not store.is_split("7")
    profile = store.effective("7")
    assert (profile["points"], profile["custom_points"]) == (silent, drawn)
    assert profile["custom_points_by_channel"] == {"cpu": drawn, "gpu": drawn}


def test_which_tab_ruled_is_known_past_the_last_change(monkeypatch):
    clock, ruling = [100.0], RulingScenario()
    monkeypatch.setattr("power_scenarios.time.monotonic", lambda: clock[0])
    for moment, charger in ((100.0, True), (110.0, False), (120.0, True)):
        clock[0] = moment
        ruling.update("all", {"enabled": False, "threshold": 50}, 80, charger)
    assert [ruling.at(moment) for moment in (90, 105, 115, 125)] == [CHARGER, CHARGER, BATTERY, CHARGER]


def test_an_edit_stays_in_its_tab_when_the_charger_arrives_halfway(tmp_path):
    ruling = RulingScenario()
    store = power(tmp_path, ruling=ruling)
    put(store, BATTERY, 12)
    put(store, CHARGER, 22)
    target = store._target

    def plugged_in(*args):
        ruling.current = CHARGER
        return target(*args)
    store._target = plugged_in
    with editing(BATTERY):
        store.set_pl1("global", 17)
    assert watts(store)[:2] == (17, 22)
