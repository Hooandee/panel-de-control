"""Panel and Steam's own TDP slider share one value: the last one the user picked."""
import asyncio
from dataclasses import replace

import pytest

from tdp.types import TdpLimits, TdpResult
from test_tdp_seed import ReadableBackend, make_plugin  # noqa: F401


class GoS(ReadableBackend):
    """Rails of an 83N6: SteamOS writes one flat value, Panel keeps a boost margin."""

    def get_limits(self):
        return TdpLimits(min_w=5, default_w=15, max_w=33, max_ac_w=40)

    def level_limits(self):
        return {rail: {"min": 5, "max": 40} for rail in ("pl1", "pl2", "pl3")}

    def set_levels(self, pl1, pl2, pl3, ac):
        self.rails.update(pl1=pl1, pl2=pl2, pl3=pl3)
        return super().set_levels(pl1, pl2, pl3, ac)


def run(value):
    return asyncio.run(value)


@pytest.fixture
def plugin(make_plugin):  # noqa: F811
    built, backend = make_plugin({"pl1": 17, "pl2": 17, "pl3": 20}, backend_cls=GoS)
    run(built.set_tdp_watts(17, "global"))
    built.backend_double = backend
    return built


@pytest.mark.report(1772, 1011)
def test_steams_slider_becomes_panels_value_and_survives_the_guard(plugin, monkeypatch):
    plugin.backend_double.rails.update(pl1=12, pl2=12, pl3=12)
    assert run(plugin.adopt_steam_tdp(12))["ok"]
    assert plugin._tdp_profiles.effective(None)["pl1"] == 12
    for now in (1000.0, 1002.0, 1010.0):
        monkeypatch.setattr("time.monotonic", lambda now=now: now)
        plugin._tdp_guard_tick(now)
    assert plugin.backend_double.rails["pl1"] == 12
    run(plugin.set_tdp_watts(20, "global"))
    assert run(plugin.get_steam_tdp_sync())["watts"] == 20


def test_turning_steams_limit_off_means_panels_maximum(plugin):
    assert run(plugin.adopt_steam_tdp(None))["ok"]
    assert plugin.backend_double.rails["pl1"] == 33


def test_no_limit_chosen_on_battery_is_still_no_limit_on_the_charger(plugin, monkeypatch):
    run(plugin.adopt_steam_tdp(None))
    assert plugin.backend_double.rails["pl1"] == 33
    monkeypatch.setattr("main.read_on_ac", lambda root="/": True)
    state = run(plugin.get_steam_tdp_sync())
    assert state["watts"] == state["max"] == 40


def test_the_watts_of_steams_download_mode_can_be_chosen_too(plugin, monkeypatch):
    monkeypatch.setattr(plugin, "_steam_download_mode_active", lambda: True)
    assert not run(plugin.get_steam_tdp_sync())["active"]
    run(plugin.adopt_steam_tdp(6))
    assert plugin._tdp_profiles.effective(None)["pl1"] == 6


def test_steam_ends_auto_tdp_on_an_install_that_never_chose_watts(make_plugin, monkeypatch):  # noqa: F811
    built, _backend = make_plugin({"pl1": 17, "pl2": 17, "pl3": 20}, backend_cls=GoS)
    built._seed_tdp_from_hardware()
    monkeypatch.setattr(built, "_auto_tdp_supported", lambda: True)
    built._tdp_profiles.set_auto_tdp("global", True)
    assert run(built.adopt_steam_tdp(12))["ok"]
    assert not built._tdp_profiles.auto_tdp(None)
    assert built._tdp_profiles.effective(None)["pl1"] == 12


def test_a_power_already_applied_is_not_reported_as_failed(plugin, monkeypatch):
    def broken():
        raise OSError("gone")
    monkeypatch.setattr(plugin, "_steam_tdp_sync_state", broken)
    assert run(plugin.set_tdp_watts(20, "global"))["ok"]


def test_a_value_above_the_battery_ceiling_is_clamped_and_reported_back(plugin):
    run(plugin.adopt_steam_tdp(40))
    assert run(plugin.get_steam_tdp_sync())["watts"] == 33


def test_steam_changes_the_game_profile_in_use_and_not_the_global_one(plugin):
    run(plugin.create_game_profile("42"))
    run(plugin.adopt_steam_tdp(12, "42"))
    assert plugin._tdp_profiles.effective("42")["pl1"] == 12
    assert plugin._tdp_profiles.effective(None)["pl1"] == 17


def test_steams_own_profile_for_a_game_never_moves_the_global_choice(plugin):
    plugin._set_current_appid("42")
    assert run(plugin.adopt_steam_tdp(10, "42", True))["scope"] == "game"
    assert plugin._tdp_profiles.effective("42")["pl1"] == 10
    assert plugin._tdp_profiles.effective(None)["pl1"] == 17


@pytest.mark.parametrize("switched_off", ["seen", "missed"])
def test_switching_steams_game_profile_off_goes_back_to_the_global_power(plugin, switched_off):
    plugin._set_current_appid("42")
    run(plugin.adopt_steam_tdp(10, "42", True))
    if switched_off == "seen":
        assert run(plugin.leave_steam_game_profile("42"))
        assert plugin.backend_double.rails["pl1"] == 17
    assert run(plugin.adopt_steam_tdp(20, "42"))["scope"] == "global"
    assert plugin._tdp_profiles.effective(None)["pl1"] == 20


@pytest.mark.parametrize("own, scope", [(True, "game"), (False, "global")])
def test_an_edit_steam_does_not_say_whose_it_is_goes_where_the_game_takes_its_power(plugin, own, scope):
    plugin._set_current_appid("42")
    if own:
        run(plugin.adopt_steam_tdp(10, "42", True))
    assert run(plugin.adopt_steam_tdp(8, "42", None))["scope"] == scope
    assert plugin._tdp_profiles.effective("42")["pl1"] == 8
    assert plugin._tdp_profiles.effective(None)["pl1"] == (17 if own else 8)


def test_only_the_running_game_is_told_whose_its_profile_is(plugin):
    plugin._set_current_appid("42")
    assert run(plugin.get_steam_tdp_sync())["steams_profile"] is None
    run(plugin.adopt_steam_tdp(10, "42", True))
    assert run(plugin.get_steam_tdp_sync())["steams_profile"]["pl1"] == 10
    plugin._tdp_profiles = type(plugin._tdp_profiles)(plugin._tdp_profiles._path, 15)
    assert run(plugin.get_steam_tdp_sync())["steams_profile"]["pl1"] == 10
    plugin._set_current_appid(None)
    assert run(plugin.get_steam_tdp_sync())["steams_profile"] is None
    assert not run(plugin.leave_steam_game_profile("42"))
    assert not plugin._tdp_profiles.is_following_global("42")


def test_switching_steams_game_profile_off_counts_with_the_control_off(plugin):
    plugin._set_current_appid("42")
    run(plugin.adopt_steam_tdp(10, "42", True))
    run(plugin.set_tdp_control_enabled(False))
    assert run(plugin.leave_steam_game_profile("42"))
    run(plugin.set_tdp_control_enabled(True))
    assert plugin.backend_double.rails["pl1"] == 17


@pytest.mark.parametrize("made_panels", ["reset", "reset all", "chosen since"])
def test_a_game_profile_no_longer_steams_stays_when_steam_switches_its_own_off(plugin, made_panels):
    plugin._set_current_appid("42")
    run(plugin.adopt_steam_tdp(10, "42", True))
    if made_panels == "chosen since":
        run(plugin.set_tdp_watts(12, "game", "42"))
        assert not run(plugin.leave_steam_game_profile("42", True))
    else:
        store = plugin._tdp_profiles
        store.forget_game("42") if made_panels == "reset" else store.reset()
        run(plugin.set_tdp_watts(12, "game", "42"))
    assert not run(plugin.leave_steam_game_profile("42"))
    assert plugin._tdp_profiles.effective("42")["pl1"] == 12


def test_switching_steams_game_profile_off_keeps_the_one_made_in_panel(plugin):
    run(plugin.create_game_profile("42"))
    run(plugin.adopt_steam_tdp(10, "42", True))
    assert not run(plugin.leave_steam_game_profile("42"))
    assert plugin._tdp_profiles.effective("42")["pl1"] == 10


def test_an_edit_made_in_a_game_already_closed_is_dropped(plugin):
    assert run(plugin.adopt_steam_tdp(12, "42"))["detail"] == "stale-context"
    assert plugin._tdp_profiles.effective(None)["pl1"] == 17


def test_choosing_watts_in_steam_ends_auto_tdp(plugin, monkeypatch):
    monkeypatch.setattr(plugin, "_auto_tdp_supported", lambda: True)
    plugin._tdp_profiles.set_auto_tdp("global", True)
    state = run(plugin.get_steam_tdp_sync())
    assert state["active"] and state["watts"] is None
    run(plugin.adopt_steam_tdp(12))
    assert not plugin._tdp_profiles.auto_tdp(None)
    assert run(plugin.get_steam_tdp_sync())["watts"] == 12


def test_nothing_is_shared_while_panel_is_not_in_charge(plugin, make_plugin):  # noqa: F811
    run(plugin.set_tdp_control_enabled(False))
    writes = list(plugin.backend_double.writes)
    assert run(plugin.adopt_steam_tdp(12))["detail"] == "inactive"
    run(plugin.restore_tdp_after_steam_sync())
    assert plugin.backend_double.writes == writes


def test_steam_keeps_its_value_until_one_is_chosen_in_panel(plugin, monkeypatch):
    monkeypatch.setattr(plugin._tdp_profiles, "mirrors_machine", lambda appid: True)
    assert not run(plugin.get_steam_tdp_sync())["active"]


def test_showing_the_value_in_steam_puts_panels_rails_back_without_a_conflict(plugin):
    plugin.backend_double.rails.update(pl1=17, pl2=17, pl3=17)
    before = plugin.backend_double.writes[-1]
    plugin._tdp_reconcile_memory = replace(plugin._tdp_reconcile_memory, drift_times=(1.0,))
    assert run(plugin.restore_tdp_after_steam_sync())["ok"]
    assert plugin.backend_double.writes[-1] == before
    assert plugin._tdp_reconcile_memory.drift_times == ()


def test_the_interface_hears_only_about_real_changes(plugin, monkeypatch):
    heard = []

    async def emit(event, *_args):
        heard.append(event)
    monkeypatch.setattr("main._emit_to_frontend", emit)
    run(plugin.set_tdp_watts(20, "global"))
    run(plugin.set_tdp_watts(20, "global"))
    run(plugin.set_tdp_watts(21, "global"))
    assert heard == ["pdc_tdp_choice"] * 2


def _leave_a_game_with_its_own_power(make_plugin, watts=30, **kwargs):
    plugin, backend = make_plugin({"pl1": watts, "pl2": watts, "pl3": watts}, backend_cls=GoS, **kwargs)
    plugin._seed_tdp_from_hardware()
    plugin._current_appid = "1"
    plugin._tdp_profiles.set_pl1("game", 8, appid="1")
    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    assert backend.rails["pl1"] == 8 and not asyncio.run(plugin.get_steam_tdp_sync())["release"]
    plugin._current_appid = None
    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    return plugin, backend


def _guard(plugin, monkeypatch, *times):
    for now in times:
        monkeypatch.setattr("time.monotonic", lambda now=now: now)
        plugin._tdp_guard_tick(now)


@pytest.mark.parametrize("late", [False, True])
def test_steams_limit_is_released_after_a_game_without_changing_the_machines_power(make_plugin, monkeypatch, late):
    monkeypatch.setattr("time.monotonic", lambda: 990.0)
    plugin, backend = _leave_a_game_with_its_own_power(make_plugin)
    assert asyncio.run(plugin.get_steam_tdp_sync())["release"]
    asyncio.run(plugin.prepare_steam_tdp_release())
    _guard(plugin, monkeypatch, 991.0)
    if not late:
        backend.rails.update(pl1=40, pl2=40, pl3=40)  # what SteamOS writes when its limit goes off
    assert asyncio.run(plugin.restore_tdp_after_steam_sync())["ok"] is not late
    if late:
        backend.rails.update(pl1=40, pl2=40, pl3=40)
        assert asyncio.run(plugin.restore_tdp_after_steam_sync())["ok"]
    _guard(plugin, monkeypatch, 992.0, 994.0, 996.0, 1000.0, 1010.0)
    assert backend.rails == {"pl1": 30, "pl2": 30, "pl3": 30}
    assert plugin._tdp_profiles.effective(None)["pl1"] == 30 and plugin._tdp_reason == "awaiting_first_choice"


@pytest.mark.parametrize("limited", [False, True])
def test_control_off_ends_at_the_power_panel_found_unless_steam_limits_it(plugin, limited):
    backend = plugin.backend_double
    run(plugin.set_tdp_watts(8, "global"))
    run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == {"pl1": 17, "pl2": 17, "pl3": 20}
    backend.rails.update(pl1=40, pl2=40, pl3=40)
    run(plugin.prepare_steam_tdp_release())
    assert run(plugin.restore_tdp_after_steam_sync(limited))["ok"] is not limited
    assert backend.rails["pl1"] == (40 if limited else 17)


def test_a_power_chosen_while_panel_was_off_survives_turning_it_on(make_plugin, monkeypatch):
    plugin, backend = make_plugin({"pl1": 30, "pl2": 30, "pl3": 30}, backend_cls=GoS)
    plugin._seed_tdp_from_hardware()
    plugin._current_appid = "1"
    plugin._tdp_profiles.set_pl1("game", 8, appid="1")
    run(plugin._apply_tdp_now("lifecycle"))
    run(plugin.set_tdp_control_enabled(False))
    assert backend.rails["pl1"] == 30
    plugin._current_appid = None
    backend.rails.update(pl1=12, pl2=12, pl3=12)
    _guard(plugin, monkeypatch, 1000.0, 1002.0)
    run(plugin.set_tdp_control_enabled(True))
    assert backend.rails["pl1"] == 12


@pytest.mark.parametrize("hold", [False, True])
def test_the_firmwares_low_battery_cap_does_not_replace_the_machines_power(make_plugin, monkeypatch, hold):
    class Primary(GoS):
        low_battery_hold_strategy = "primary"

    plugin, backend = make_plugin({"pl1": 30, "pl2": 30, "pl3": 30}, backend_cls=Primary)
    plugin._low_battery_hold_backend = None
    plugin._seed_tdp_from_hardware()
    plugin._settings["low_battery_tdp_hold"] = hold
    battery = {"present": True, "percent": 15, "status": "Discharging"}
    plugin._battery.read = lambda: battery
    backend.rails.update(pl1=10, pl2=10, pl3=10)
    _guard(plugin, monkeypatch, 1000.0, 1002.0)
    plugin._current_appid = "1"
    plugin._tdp_profiles.set_pl1("game", 8, appid="1")
    run(plugin._apply_tdp_now("lifecycle"))
    battery["percent"] = 80
    plugin._current_appid = None
    run(plugin._apply_tdp_now("lifecycle"))
    _guard(plugin, monkeypatch, 1100.0, 1102.0, 1104.0)
    assert backend.rails["pl1"] == plugin._tdp_profiles.effective(None)["pl1"] == 30


def test_steams_limit_is_released_with_the_control_off_and_once_steam_has_the_game(make_plugin):
    plugin, backend = make_plugin({"pl1": 20, "pl2": 20, "pl3": 20}, backend_cls=GoS)
    plugin._settings["tdp_control_enabled"] = False
    assert asyncio.run(plugin.get_steam_tdp_sync())["release"]
    plugin._settings["tdp_control_enabled"] = True
    plugin._game_power_write_allowed = lambda: False
    assert not asyncio.run(plugin.get_steam_tdp_sync())["release"], "still being decided"
    plugin._steam_owns_game_power = lambda: True
    assert asyncio.run(plugin.get_steam_tdp_sync())["release"]
    backend.writes.clear()
    asyncio.run(plugin.restore_tdp_after_steam_sync())
    assert backend.writes == []


def test_a_power_above_the_battery_ceiling_goes_back_and_leaves_steams_slider_alone(make_plugin, monkeypatch):  # noqa: F811
    built, backend = _leave_a_game_with_its_own_power(make_plugin, watts=40)
    assert set(backend.rails.values()) == {40}
    backend.writes.clear()
    backend.rails.update(pl1=12, pl2=12, pl3=12)
    _guard(built, monkeypatch, 1000.0, 1001.0, 1004.0)
    assert backend.writes == []


def test_a_machine_on_low_battery_gets_back_the_power_it_had(make_plugin):
    _, backend = _leave_a_game_with_its_own_power(make_plugin, battery=15)
    assert backend.rails == {"pl1": 30, "pl2": 30, "pl3": 30}


def test_auto_tdp_left_on_with_its_module_off_still_shows_panels_watts(make_plugin, monkeypatch):
    plugin, _ = make_plugin({"pl1": 17, "pl2": 17, "pl3": 17}, backend_cls=GoS)
    asyncio.run(plugin.set_tdp_watts(17, "global"))
    monkeypatch.setattr(plugin, "_auto_tdp_supported", lambda: True)
    plugin._tdp_profiles.set_auto_tdp("global", True)
    assert asyncio.run(plugin.get_steam_tdp_sync())["watts"] is None
    plugin._settings["disabled_modules"] = ["autoTdp"]
    assert asyncio.run(plugin.get_steam_tdp_sync())["watts"] == 17


@pytest.mark.parametrize("off", ("control", "module"))
def test_steam_puts_its_limit_back_only_after_panel_has_given_the_power_back(plugin, monkeypatch, off):
    during, give_back = [], plugin._give_power_back

    def spy(*args):
        during.append(plugin._steam_tdp_sync_state()["release"])
        return give_back(*args)
    monkeypatch.setattr(plugin, "_give_power_back", spy)
    run(plugin.set_tdp_control_enabled(False) if off == "control" else plugin.set_ui_module("power", True))
    assert during[0] is False
    assert run(plugin.get_steam_tdp_sync())["release"]


@pytest.mark.parametrize("age,kept", [(0.6, 20), (0.1, 12)])
def test_the_last_one_moved_wins_whichever_arrives_first(plugin, monkeypatch, age, kept):
    monkeypatch.setattr("time.monotonic", lambda: 1000.0)
    run(plugin.set_tdp_watts(20, "global"))
    monkeypatch.setattr("time.monotonic", lambda: 1000.45)
    assert run(plugin.adopt_steam_tdp(12, None, False, age))["ok"] is (kept == 12)
    assert plugin._tdp_profiles.effective(None)["pl1"] == plugin.backend_double.rails["pl1"] == kept


@pytest.mark.parametrize("retried", [False, True])
def test_a_power_someone_chose_after_panel_let_go_is_left_alone(plugin, retried):
    backend = plugin.backend_double
    run(plugin.set_tdp_control_enabled(False))
    run(plugin.prepare_steam_tdp_release())
    if retried:
        backend.rails.update(pl1=40, pl2=40, pl3=40)
        assert run(plugin.restore_tdp_after_steam_sync(False, 40))["ok"]
    backend.rails.update(pl1=12, pl2=12, pl3=12)
    assert not run(plugin.restore_tdp_after_steam_sync(False, 40))["ok"]
    assert backend.rails == {"pl1": 12, "pl2": 12, "pl3": 12}


@pytest.mark.parametrize("mirrored", (True, False))
def test_a_power_chosen_just_before_steams_limit_goes_back_is_put_back(make_plugin, mirrored):
    plugin, backend = make_plugin({"pl1": 17, "pl2": 17, "pl3": 20}, backend_cls=GoS)
    plugin._seed_tdp_from_hardware()
    run(plugin.set_tdp_watts(25, "game", "42"))
    if mirrored:
        plugin._set_current_appid(None)
        run(plugin._apply_tdp_now("lifecycle"))
    else:
        run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == {"pl1": 17, "pl2": 17, "pl3": 20}
    backend.rails.update(pl1=12, pl2=12, pl3=12)
    run(plugin.prepare_steam_tdp_release(40))
    backend.rails.update(pl1=9, pl2=9, pl3=9)  # Steam's own value, written on the way and interrupted
    run(plugin.prepare_steam_tdp_release(40))
    backend.rails.update(pl1=40, pl2=40, pl3=40)
    assert run(plugin.restore_tdp_after_steam_sync(False, 40))["ok"]
    assert backend.rails == {"pl1": 12, "pl2": 12, "pl3": 12}


@pytest.mark.parametrize("mirrored", (True, False))
def test_steam_writing_panels_watts_late_is_not_a_choice(make_plugin, mirrored):
    plugin, backend = make_plugin({"pl1": 17, "pl2": 17, "pl3": 20}, backend_cls=GoS)
    plugin._seed_tdp_from_hardware()
    run(plugin.set_tdp_watts(25, "game", "42"))
    if mirrored:
        plugin._set_current_appid(None)
        run(plugin._apply_tdp_now("lifecycle"))
    else:
        run(plugin.set_tdp_control_enabled(False))
    backend.rails.update(pl1=25, pl2=25, pl3=25)
    run(plugin.prepare_steam_tdp_release(40, 25))
    backend.rails.update(pl1=40, pl2=40, pl3=40)
    assert run(plugin.restore_tdp_after_steam_sync(False, 40))["ok"]
    assert backend.rails == {"pl1": 17, "pl2": 17, "pl3": 20}


def test_steams_own_maximum_is_not_taken_for_a_choice(plugin):
    backend = plugin.backend_double
    run(plugin.set_tdp_control_enabled(False))
    for _ in range(2):
        backend.rails.update(pl1=36, pl2=36, pl3=36)
        run(plugin.prepare_steam_tdp_release(36))
        assert run(plugin.restore_tdp_after_steam_sync(False, 36))["ok"]
    assert backend.rails == {"pl1": 17, "pl2": 17, "pl3": 20}


def test_no_limit_in_steam_stays_within_the_makers_maximum(plugin, monkeypatch):
    limits = plugin._limits()
    monkeypatch.setattr(plugin, "_limits", lambda *_args: replace(limits, max_w=60, max_ac_w=60))
    monkeypatch.setattr(plugin, "_safe_limits", lambda: limits)
    run(plugin.adopt_steam_tdp(None))
    assert plugin._tdp_profiles.effective(None)["pl1"] == 40
    assert run(plugin.get_steam_tdp_sync())["max"] == 33


def test_a_choice_made_while_no_limit_is_applied_is_kept(plugin, monkeypatch):
    async def overlap():
        entered, go = asyncio.Event(), asyncio.Event()

        async def announce():
            if not entered.is_set():
                entered.set()
                await go.wait()

        monkeypatch.setattr(plugin, "_announce_tdp_choice", announce)
        lifting = asyncio.create_task(plugin.adopt_steam_tdp(None, None, False))
        await entered.wait()
        await plugin.set_tdp_watts(12, "global")
        go.set()
        await lifting

    run(overlap())
    assert plugin._tdp_profiles.effective(None)["pl1"] == 12


def test_an_edit_goes_to_the_game_it_was_made_in_after_it_closes(plugin):
    plugin._current_appid = "42"
    assert run(plugin.adopt_steam_tdp(9, "42", True))["ok"]
    plugin._current_appid = None
    run(plugin.set_tdp_watts(20, "global"))
    assert not run(plugin.adopt_steam_tdp(14, "42", True))["ok"]
    result = run(plugin.adopt_steam_tdp(14, "42", True, 0.0, True))
    assert result["ok"] and result["scope"] == "game"
    assert plugin._tdp_profiles.effective("42")["pl1"] == 14
    assert plugin._tdp_profiles.effective(None)["pl1"] == plugin.backend_double.rails["pl1"] == 20


def test_a_games_steam_profile_is_saved_with_its_power_in_one_go(plugin, monkeypatch):
    import tdp_profiles

    plugin._current_appid = "42"
    saved, save = [], tdp_profiles.atomic_json_save
    monkeypatch.setattr(tdp_profiles, "atomic_json_save", lambda path, data: saved.append(
        (plugin._tdp_profiles.is_following_global("42"), plugin._tdp_profiles.steams_game_profile("42") is None),
    ) or save(path, data))
    run(plugin.adopt_steam_tdp(9, "42", True))
    assert saved and all(following == not_steams for following, not_steams in saved)


class Refusing(GoS):
    refuse = False

    def set_levels(self, pl1, pl2, pl3, on_ac):
        return TdpResult(pl1, None, False, "refused") if self.refuse else super().set_levels(pl1, pl2, pl3, on_ac)


class NamedModes(Refusing):
    profile = "balanced"

    def read_profile(self):
        return self.profile

    def profile_choices(self):
        return ["balanced", "performance", "custom"]

    def set_profile(self, mode):
        if self.refuse:
            return False
        self.profile = mode
        if mode == "balanced":
            self.rails.update(pl1=17, pl2=17, pl3=20)
        return True

    def set_levels(self, *levels):
        if not self.refuse:
            self.profile = "custom"
        return super().set_levels(*levels)


def _lifted_and_refused(make_plugin, monkeypatch, *, mirrored, found=(17, 17, 20), backend_cls=Refusing, on_ac=False):
    clock = [5000.0]
    monkeypatch.setattr("time.monotonic", lambda: clock[0])
    found = dict(zip(("pl1", "pl2", "pl3"), found))
    plugin, backend = make_plugin(dict(found), backend_cls=backend_cls, on_ac=on_ac)
    plugin._seed_tdp_from_hardware()
    if mirrored:
        plugin._set_current_appid("42")
        asyncio.run(plugin.set_tdp_watts(25, "game", "42"))
        plugin._set_current_appid(None)
        asyncio.run(plugin._apply_tdp_now("lifecycle"))
    else:
        asyncio.run(plugin.set_tdp_watts(25, "global"))
        asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == found
    backend.rails.update(pl1=40, pl2=40, pl3=40)
    backend.refuse, backend.profile = True, "custom"
    asyncio.run(plugin.prepare_steam_tdp_release())
    for _ in range(2):
        assert not asyncio.run(plugin.restore_tdp_after_steam_sync(False, 40))["ok"]
        clock[0] += 2.5
    backend.refuse = False

    def wait():
        for _ in range(60):
            clock[0] += 2
            plugin._tdp_guard_tick(clock[0])

    return plugin, backend, wait


@pytest.mark.parametrize("found", ((17, 17, 20), (22, 18, 37), (4, 4, 4)))
@pytest.mark.parametrize("mirrored", (True, False))
def test_a_correction_the_firmware_refuses_is_tried_again(make_plugin, monkeypatch, mirrored, found):
    plugin, backend, wait = _lifted_and_refused(make_plugin, monkeypatch, mirrored=mirrored, found=found)
    wait()
    assert tuple(backend.rails.values()) == found
    backend.rails.update(pl1=12, pl2=12, pl3=12)
    wait()
    assert backend.rails == {"pl1": 12, "pl2": 12, "pl3": 12}


@pytest.mark.parametrize("mirrored", (True, False))
def test_a_power_chosen_after_a_refused_correction_stays(make_plugin, monkeypatch, mirrored):
    plugin, backend, wait = _lifted_and_refused(make_plugin, monkeypatch, mirrored=mirrored)
    backend.rails.update(pl1=12, pl2=12, pl3=12)
    wait()
    assert backend.rails == {"pl1": 12, "pl2": 12, "pl3": 12}


def test_choosing_for_one_profile_does_not_discard_an_edit_made_in_another(make_plugin):
    plugin, _ = make_plugin({"pl1": 17, "pl2": 17, "pl3": 20}, backend_cls=GoS)
    asyncio.run(plugin.set_tdp_watts(17, "global"))
    plugin._tdp_chosen_at = {}
    asyncio.run(plugin.set_tdp_watts(20, "game", "42"))
    assert asyncio.run(plugin.adopt_steam_tdp(12, None, False, 0.6, True))["scope"] == "global"
    assert plugin._tdp_profiles.effective(None)["pl1"] == 12
    assert plugin._tdp_profiles.effective("42")["pl1"] == 20
    for later in (lambda: plugin.set_tdp_watts(15, "global"), lambda: plugin.set_eco(False, 0)):
        plugin._tdp_chosen_at = {}
        asyncio.run(later())
        assert asyncio.run(plugin.adopt_steam_tdp(9, None, False, 0.6, True))["detail"] == "superseded"


def test_an_edit_left_behind_in_a_game_given_to_steam_never_reaches_its_profile(make_plugin):
    plugin, _ = make_plugin({"pl1": 17, "pl2": 17, "pl3": 20}, backend_cls=GoS)
    asyncio.run(plugin.set_tdp_watts(17, "global"))
    asyncio.run(plugin.set_tdp_watts(20, "game", "42"))
    plugin._tdp_chosen_at = {}
    owners = plugin._power_ownership
    plugin._game_power_ownership_supported = lambda: True
    owners.observe("42", "inactive")
    owners.set_owner("42", "steam", owners.state()["revision"])
    plugin._set_current_appid(None)
    owners.observe(None, "inactive")
    assert asyncio.run(plugin.adopt_steam_tdp(9, "42", False, 0.0, True))["scope"] == "global"
    assert asyncio.run(plugin.adopt_steam_tdp(6, "42", True, 0.0, True))["detail"] == "inactive"
    assert plugin._tdp_profiles.effective(None)["pl1"] == 9
    assert plugin._tdp_profiles.effective("42")["pl1"] == 20


@pytest.mark.parametrize("mirrored", (True, False))
def test_a_refused_correction_also_brings_back_the_firmware_mode(make_plugin, monkeypatch, mirrored):
    _, backend, wait = _lifted_and_refused(make_plugin, monkeypatch, mirrored=mirrored, backend_cls=NamedModes)
    wait()
    assert (backend.profile, backend.rails) == ("balanced", {"pl1": 17, "pl2": 17, "pl3": 20})


@pytest.mark.parametrize("own", ((13, 13, 15), (33, 33, 33)))
@pytest.mark.parametrize("on_battery", ("nothing", "control off", "steam's limit off"))
@pytest.mark.parametrize("mirrored", (True, False))
def test_a_refused_correction_waits_for_the_charger_it_belongs_to(make_plugin, monkeypatch, mirrored, on_battery, own):
    monkeypatch.setattr(Refusing, "power_per_source", True, raising=False)
    plugin, backend, wait = _lifted_and_refused(make_plugin, monkeypatch, mirrored=mirrored, on_ac=True)
    own = dict(zip(("pl1", "pl2", "pl3"), own))
    monkeypatch.setattr("main.read_on_ac", lambda root="/": False)
    backend.rails.update(own)
    wait()
    if on_battery == "control off":
        asyncio.run(plugin.set_tdp_control_enabled(False))
    elif on_battery == "steam's limit off" and mirrored:
        asyncio.run(plugin.prepare_steam_tdp_release())
        backend.rails.update(pl1=40, pl2=40, pl3=40)
        asyncio.run(plugin.restore_tdp_after_steam_sync(False, 40))
    wait()
    assert backend.rails == own
    monkeypatch.setattr("main.read_on_ac", lambda root="/": True)
    backend.rails.update(pl1=40, pl2=40, pl3=40)
    wait()
    assert backend.rails == {"pl1": 17, "pl2": 17, "pl3": 20}


def test_watts_picked_in_steam_right_after_a_return_are_what_a_game_leaves_behind(make_plugin):
    plugin, backend = make_plugin({"pl1": 17, "pl2": 17, "pl3": 20}, backend_cls=GoS)
    plugin._seed_tdp_from_hardware()
    asyncio.run(plugin.set_tdp_watts(25, "game", "42"))
    plugin._set_current_appid(None)
    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    asyncio.run(plugin.prepare_steam_tdp_release())
    backend.rails.update(pl1=12, pl2=12, pl3=12)
    asyncio.run(plugin.adopt_steam_tdp(12, None, False))
    plugin._set_current_appid("42")
    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    plugin._steam_release_until = 0.0
    plugin._set_current_appid(None)
    asyncio.run(plugin._apply_tdp_now("lifecycle"))
    assert backend.rails == {"pl1": 12, "pl2": 12, "pl3": 12}


@pytest.mark.parametrize("corrected", (True, False))
def test_a_debt_from_a_game_survives_the_control_going_off_and_on(make_plugin, monkeypatch, corrected):
    clock = [5000.0]
    monkeypatch.setattr("time.monotonic", lambda: clock[0])
    plugin, backend = make_plugin({"pl1": 17, "pl2": 17, "pl3": 20}, backend_cls=NamedModes)

    async def probed(force=False):
        return True

    plugin._probe_tdp_backend = probed
    plugin._seed_tdp_from_hardware()
    asyncio.run(plugin.set_tdp_watts(25, "game", "42"))
    backend.refuse = True
    asyncio.run(plugin.set_tdp_control_enabled(False))
    plugin._set_current_appid(None)
    asyncio.run(plugin.set_tdp_control_enabled(True))
    asyncio.run(plugin.prepare_steam_tdp_release())
    backend.rails.update(pl1=40, pl2=40, pl3=40)
    plugin._tdp_guard_tick(clock[0])
    clock[0] += 1
    if corrected:
        asyncio.run(plugin.restore_tdp_after_steam_sync(False, 40))
    backend.refuse = False
    for _ in range(60):
        clock[0] += 2
        plugin._tdp_guard_tick(clock[0])
    assert (backend.profile, backend.rails) == ("balanced", {"pl1": 17, "pl2": 17, "pl3": 20})


def test_a_global_edit_made_just_before_choosing_for_the_game_is_kept(make_plugin):
    plugin, _ = make_plugin({"pl1": 17, "pl2": 17, "pl3": 20}, backend_cls=GoS)
    asyncio.run(plugin.set_tdp_watts(17, "global"))
    plugin._set_current_appid("42")
    plugin._tdp_chosen_at = {}
    for watts in (19, 20):
        asyncio.run(plugin.set_tdp_watts(watts, "game", "42"))
    assert asyncio.run(plugin.adopt_steam_tdp(12, "42", False, 0.6))["scope"] == "global"
    assert plugin._tdp_profiles.effective(None)["pl1"] == 12
    assert plugin._tdp_profiles.effective("42")["pl1"] == 20
