import json

import pytest

from power_scenarios import BATTERY, CHARGER, LOW_BATTERY, RulingScenario, editing, viewing
from tdp_profiles import ProfileStore


def _store(tmp_path, default=15):
    return ProfileStore(str(tmp_path / "tdp_profiles.json"), default_watts=default)


def test_global_default_is_estable_and_flat(tmp_path):
    s = _store(tmp_path, default=15)
    eff = s.effective(None)
    assert eff["pl1"] == 15
    assert eff["pl2"] == 15 and eff["pl3"] == 15  # flat: SPPT = FPPT = PL1
    assert eff["mode"] == "estable"
    assert eff["watts"] == 15  # back-compat alias = pl1
    assert s.effective("1091500")["pl1"] == 15  # no game profile -> global


def test_apply_preset_persists_pl1_and_boost_in_one_save(tmp_path):
    # Atomicity: pl1 + boost must land in a single write so a crash can't strand a
    # half-applied preset (pl1 saved, boost not).
    s = _store(tmp_path)
    saves = {"n": 0}
    orig = s._save

    def counting():
        saves["n"] += 1
        orig()

    s._save = counting
    s.apply_preset("global", 20, {"mode": "custom", "off2": 8, "off3": 4})
    assert saves["n"] == 1
    eff = s.effective(None)
    assert (eff["pl1"], eff["pl2"], eff["pl3"]) == (20, 28, 32)
    assert eff["mode"] == "custom"
    # survives reload (both fields persisted together)
    eff2 = ProfileStore(str(tmp_path / "tdp_profiles.json"), default_watts=15).effective(None)
    assert (eff2["pl2"], eff2["pl3"]) == (28, 32)


def test_apply_preset_bad_offsets_do_not_raise(tmp_path):
    s = _store(tmp_path)
    s.apply_preset("global", 18, {"mode": "custom", "off2": "x", "off3": None})
    eff = s.effective(None)
    assert eff["pl1"] == 18 and eff["mode"] == "custom"
    assert eff["pl2"] == 18 and eff["pl3"] == 18  # bad offsets coerced to 0


def test_set_pl1_keeps_estable_flat(tmp_path):
    s = _store(tmp_path)
    s.set_pl1("global", 12)
    eff = s.effective(None)
    assert (eff["pl1"], eff["pl2"], eff["pl3"]) == (12, 12, 12)
    assert eff["mode"] == "estable"


def test_auto_mode_derives_managed_headroom(tmp_path):
    s = _store(tmp_path)
    s.set_pl1("global", 12)
    s.set_boost_mode("global", "auto")
    eff = s.effective(None)
    assert (eff["pl1"], eff["pl2"], eff["pl3"]) == (12, 14, 17)  # round(14.4)/round(16.8)
    assert eff["mode"] == "auto"


def test_set_offsets_goes_custom(tmp_path):
    s = _store(tmp_path)  # default pl1=15
    s.set_offsets("global", 8, 4)
    eff = s.effective(None)
    assert (eff["pl1"], eff["pl2"], eff["pl3"]) == (15, 23, 27)
    assert eff["mode"] == "custom"


def test_set_levels_absolute_api_stores_custom(tmp_path):
    s = _store(tmp_path)
    s.set_levels("global", 15, 25, 30)  # absolute API -> off2=10, off3=5
    eff = s.effective(None)
    assert (eff["pl1"], eff["pl2"], eff["pl3"]) == (15, 25, 30)
    assert eff["mode"] == "custom"


def test_set_pl1_preserves_custom_margins_no_bounce(tmp_path):
    s = _store(tmp_path)
    s.set_pl1("global", 17)
    s.set_offsets("global", 20, 10)
    assert s.effective(None)["pl2"] == 37 and s.effective(None)["pl3"] == 47
    s.set_pl1("global", 35)  # raise PL1: margins preserved (unclamped intent)
    assert s.effective(None)["pl2"] == 55 and s.effective(None)["pl3"] == 65
    s.set_pl1("global", 17)  # lower again: margins fully restored, no shrink
    assert s.effective(None)["pl2"] == 37 and s.effective(None)["pl3"] == 47


def test_set_pl1_preserves_custom_margins_in_game_scope(tmp_path):
    s = _store(tmp_path)
    s.set_offsets("game", 8, 4, appid="42")  # creates custom game profile
    s.set_pl1("game", 20, appid="42")
    eff = s.effective("42")
    assert eff["pl2"] == 28 and eff["pl3"] == 32 and eff["mode"] == "custom"


def test_set_boost_mode_switches_between_modes(tmp_path):
    s = _store(tmp_path)
    s.set_offsets("global", 8, 4)
    assert s.effective(None)["mode"] == "custom"
    s.set_boost_mode("global", "auto")
    assert s.effective(None)["mode"] == "auto" and s.effective(None)["pl2"] == 18
    s.set_boost_mode("global", "estable")
    eff = s.effective(None)
    assert eff["mode"] == "estable" and eff["pl2"] == 15 and eff["pl3"] == 15
    # switching back to custom keeps the stored margins
    s.set_boost_mode("global", "custom")
    assert s.effective(None)["pl2"] == 23 and s.effective(None)["pl3"] == 27


def test_set_boost_mode_unknown_falls_back_to_estable(tmp_path):
    s = _store(tmp_path)
    s.set_boost_mode("global", "turbo")  # not a real mode
    assert s.effective(None)["mode"] == "estable"


def test_deck_ppt_migration_forces_stable_without_losing_stored_offsets(tmp_path):
    store = _store(tmp_path)
    store.set_offsets("global", 10, 5)
    store.set_offsets("game", 8, 4, appid="42")

    changed = store.migrate_deck_ppt_stable()

    assert changed is True
    assert store.effective(None)["mode"] == "estable"
    assert store.effective("42")["mode"] == "estable"
    assert store.game_profile("42")["off2"] == 8
    assert store.game_profile("42")["off3"] == 4


def test_auto_to_custom_seeds_offsets_from_derived_rails(tmp_path):
    s = _store(tmp_path)
    s.set_pl1("global", 20)
    s.set_boost_mode("global", "auto")  # rails 20/24/28
    s.set_boost_mode("global", "custom")  # seed offsets so it doesn't drop to flat
    eff = s.effective(None)
    assert eff["mode"] == "custom" and (eff["pl2"], eff["pl3"]) == (24, 28)


def test_estable_to_custom_stays_flat(tmp_path):
    s = _store(tmp_path)  # default estable, no margins
    s.set_boost_mode("global", "custom")
    eff = s.effective(None)
    assert eff["mode"] == "custom" and (eff["pl2"], eff["pl3"]) == (15, 15)


def test_custom_margins_survive_mode_roundtrip(tmp_path):
    s = _store(tmp_path)
    s.set_offsets("global", 8, 4)  # custom 15/23/27
    s.set_boost_mode("global", "estable")
    s.set_boost_mode("global", "custom")  # must NOT be overwritten by seeding
    eff = s.effective(None)
    assert (eff["pl2"], eff["pl3"]) == (23, 27)


def test_clean_tolerates_null_offsets_with_mode(tmp_path):
    # A malformed/partial persisted profile must never crash the shape-validator.
    path = str(tmp_path / "tdp_profiles.json")
    with open(path, "w") as f:
        json.dump({"global": {"pl1": 15, "mode": "auto", "off2": None}}, f)
    s = ProfileStore(path, default_watts=15)
    eff = s.effective(None)
    assert eff["mode"] == "auto" and eff["pl1"] == 15  # loaded, no crash


def test_create_game_copies_global_then_overrides(tmp_path):
    s = _store(tmp_path)
    s.set_levels("global", 18, 20, 22)
    s.create_game_from_global("1091500")
    assert s.has_game("1091500")
    g = s.effective("1091500")
    assert g["pl1"] == 18 and g["pl2"] == 20 and g["mode"] == "custom"
    s.set_levels("game", 10, 12, 14, appid="1091500")
    assert s.effective("1091500")["pl3"] == 14
    assert s.effective(None)["pl1"] == 18  # global unchanged


def test_follow_global_applies_global_but_keeps_own_value(tmp_path):
    s = _store(tmp_path)
    s.set_pl1("global", 25)
    s.set_pl1("game", 10, appid="42")  # game has its own value
    assert s.effective("42")["pl1"] == 10
    s.set_follow_global("42", True)     # follow global WITHOUT deleting own
    assert s.effective("42")["pl1"] == 25   # global applied
    assert s.has_game("42")                  # own value preserved
    assert s.is_following_global("42") is True
    s.set_follow_global("42", False)    # switch back to own
    assert s.effective("42")["pl1"] == 10   # own value restored, never lost
    assert s.is_following_global("42") is False


def test_game_without_profile_follows_global(tmp_path):
    s = _store(tmp_path)
    assert s.is_following_global("999") is True  # no own value → follows global


def test_follow_global_defaults_false_and_persists(tmp_path):
    path = str(tmp_path / "p.json")
    s1 = ProfileStore(path, default_watts=15)
    s1.set_pl1("game", 8, appid="42")
    assert s1.is_following_global("42") is False  # a fresh own profile is active
    s1.set_follow_global("42", True)
    s2 = ProfileStore(path, default_watts=15)
    assert s2.is_following_global("42") is True
    assert s2.effective("42")["pl1"] == 15  # global default applied on reload


def test_editing_game_value_reactivates_own(tmp_path):
    s = _store(tmp_path)
    s.set_pl1("global", 25)
    s.set_pl1("game", 10, appid="42")
    s.set_follow_global("42", True)
    assert s.effective("42")["pl1"] == 25          # following global
    s.set_pl1("game", 12, appid="42")              # user edits the game value
    assert s.is_following_global("42") is False     # editing re-activates own
    assert s.effective("42")["pl1"] == 12


def test_auto_tdp_per_scope_follows_global(tmp_path):
    s = _store(tmp_path)
    assert s.auto_tdp(None) is False            # default off
    s.set_auto_tdp("global", True)
    assert s.auto_tdp(None) is True
    assert s.auto_tdp("42") is True             # no own profile → global
    s.set_auto_tdp("game", False, appid="42")   # game overrides (activates own)
    assert s.auto_tdp("42") is False
    assert s.auto_tdp(None) is True             # global untouched
    s.set_follow_global("42", True)             # follow global → global's auto
    assert s.auto_tdp("42") is True


def test_auto_config_defaults_to_profile_tdp(tmp_path):
    s = _store(tmp_path, default=15)

    assert s.auto_config(None) == {
        "enabled": False,
        "target_fps": 40,
        "initial_tdp": 15,
        "min_tdp": None,
        "max_tdp": None,
    }


def test_auto_config_persists_complete_values_per_scope(tmp_path):
    path = str(tmp_path / "p.json")
    s1 = ProfileStore(path, default_watts=15)
    s1.set_auto_config("global", target_fps=57, initial_tdp=18)
    s1.set_auto_tdp("global", True)
    s1.set_auto_config("game", target_fps=72, initial_tdp=22, appid="42")

    s2 = ProfileStore(path, default_watts=15)
    assert s2.auto_config(None) == {
        "enabled": True,
        "target_fps": 57,
        "initial_tdp": 18,
        "min_tdp": None,
        "max_tdp": None,
    }
    assert s2.auto_config("42") == {
        "enabled": True,
        "target_fps": 72,
        "initial_tdp": 22,
        "min_tdp": None,
        "max_tdp": None,
    }


def test_editing_auto_config_activates_game_profile_without_changing_global(tmp_path):
    s = _store(tmp_path)
    s.set_auto_config("global", target_fps=57, initial_tdp=19)

    assert s.auto_config("42") == {
        "enabled": False,
        "target_fps": 57,
        "initial_tdp": 19,
        "min_tdp": None,
        "max_tdp": None,
    }
    s.set_auto_config("game", target_fps=72, initial_tdp=16, appid="42")

    assert s.is_following_global("42") is False
    assert s.auto_config("42")["target_fps"] == 72
    assert s.auto_config(None)["target_fps"] == 57
    s.set_follow_global("42", True)
    assert s.auto_config("42")["target_fps"] == 57


def test_auto_config_clamps_free_target_to_the_supported_range(tmp_path):
    s = _store(tmp_path)

    s.set_auto_config("global", target_fps=19, initial_tdp=15)
    assert s.auto_config(None)["target_fps"] == 20

    s.set_auto_config("global", target_fps=241, initial_tdp=15)
    assert s.auto_config(None)["target_fps"] == 240


def test_auto_range_persists_per_scope_and_legacy_edits_preserve_endpoints(tmp_path):
    s = _store(tmp_path)
    s.set_auto_config("global", 40, 18, min_tdp=8, max_tdp=30)
    s.set_auto_config("game", 60, 20, appid="42", min_tdp=12, max_tdp=25)
    s.set_auto_config("game", 50, 22, appid="42")
    loaded = _store(tmp_path)
    assert (loaded.auto_config(None)["min_tdp"], loaded.auto_config(None)["max_tdp"]) == (8, 30)
    assert (loaded.auto_config("42")["min_tdp"], loaded.auto_config("42")["max_tdp"]) == (12, 25)
    loaded.set_auto_config("game", 50, 22, appid="42", min_tdp=None)
    assert (loaded.auto_config("42")["min_tdp"], loaded.auto_config("42")["max_tdp"]) == (None, 25)
    loaded.set_follow_global("42", True)
    assert loaded.auto_config("42")["min_tdp"] == 8


def test_auto_range_sanitize_uses_storage_bounds_and_recovers_invalid_order(tmp_path):
    s = _store(tmp_path)
    s.set_auto_config("global", 40, 40, min_tdp=2, max_tdp=99)
    assert s.sanitize(5, 35) is True
    assert (s.auto_config(None)["min_tdp"], s.auto_config(None)["max_tdp"]) == (5, 35)
    s.set_auto_config("global", 40, 15, min_tdp=30, max_tdp=10)
    assert s.auto_config(None)["min_tdp"] <= s.auto_config(None)["max_tdp"]
    s.set_auto_config("global", 40, 15, min_tdp="broken", max_tdp=-1)
    assert (s.auto_config(None)["min_tdp"], s.auto_config(None)["max_tdp"]) == (None, None)


def test_auto_config_recovers_from_malformed_values_and_sanitizes_tdp(tmp_path):
    path = str(tmp_path / "p.json")
    with open(path, "w") as f:
        json.dump({
            "global": {
                "pl1": 15,
                "mode": "estable",
                "auto_target_fps": "broken",
                "auto_initial_tdp": 999,
            },
        }, f)

    s = ProfileStore(path, default_watts=15)
    assert s.auto_config(None)["target_fps"] == 40
    assert s.sanitize(5, 35) is True
    assert s.auto_config(None)["initial_tdp"] == 35


def test_effective_at_keeps_boost_shape_without_mutating_profile(tmp_path):
    s = _store(tmp_path)
    s.set_pl1("global", 20)
    s.set_offsets("global", 8, 4)

    assert s.effective_at(None, 14) == {
        "pl1": 14,
        "pl2": 22,
        "pl3": 26,
        "watts": 14,
        "mode": "custom",
    }
    assert s.effective(None) == {
        "pl1": 20,
        "pl2": 28,
        "pl3": 32,
        "watts": 20,
        "mode": "custom",
    }


def test_gpu_clock_per_scope_follows_global(tmp_path):
    s = _store(tmp_path)
    s.set_gpu_clock("global", True, 800, 2000)
    assert s.gpu_clock(None) == {"manual": True, "min": 800, "max": 2000}
    assert s.gpu_clock("42") == {"manual": True, "min": 800, "max": 2000}  # global
    s.set_gpu_clock("game", False, 0, 0, appid="42")  # game overrides (own)
    assert s.gpu_clock("42")["manual"] is False
    s.set_follow_global("42", True)
    assert s.gpu_clock("42")["manual"] is True   # back to global


def test_auto_tdp_and_gpu_persist(tmp_path):
    path = str(tmp_path / "p.json")
    s1 = ProfileStore(path, default_watts=15)
    s1.set_auto_tdp("game", True, appid="42")
    s1.set_gpu_clock("game", True, 1200, 2400, appid="42")
    s2 = ProfileStore(path, default_watts=15)
    assert s2.auto_tdp("42") is True
    assert s2.gpu_clock("42") == {"manual": True, "min": 1200, "max": 2400}


def test_persists_and_lists(tmp_path):
    path = str(tmp_path / "tdp_profiles.json")
    s1 = ProfileStore(path, default_watts=15)
    s1.set_levels("global", 20, 30, 35)
    s1.set_pl1("game", 8, appid="42")
    s2 = ProfileStore(path, default_watts=15)
    assert s2.effective(None)["pl1"] == 20 and s2.effective(None)["pl3"] == 35
    assert s2.effective(None)["mode"] == "custom"
    assert s2.effective("42")["pl1"] == 8 and s2.effective("42")["mode"] == "estable"
    assert s2.list_games() == ["42"]


# ---- migration ----------------------------------------------------------------

def test_migrates_old_auto_default_to_estable(tmp_path):
    """The old silent default (off2/off3=None -> derived 1.2x/1.4x boost) migrates to
    flat, so a stale install stops over-drawing at the same TDP number."""
    path = str(tmp_path / "tdp_profiles.json")
    with open(path, "w") as f:
        json.dump({"global": {"pl1": 15, "off2": None, "off3": None}}, f)
    s = ProfileStore(path, default_watts=15)
    eff = s.effective(None)
    assert eff["mode"] == "estable"
    assert eff["pl2"] == 15 and eff["pl3"] == 15


def test_migrates_old_custom_offsets_to_custom(tmp_path):
    path = str(tmp_path / "tdp_profiles.json")
    with open(path, "w") as f:
        json.dump({"global": {"pl1": 17, "off2": 8, "off3": 4}}, f)
    s = ProfileStore(path, default_watts=15)
    eff = s.effective(None)
    assert eff["mode"] == "custom" and (eff["pl2"], eff["pl3"]) == (25, 29)


def test_migrates_mixed_offsets_to_estable(tmp_path):
    path = str(tmp_path / "tdp_profiles.json")
    with open(path, "w") as f:
        json.dump({"global": {"pl1": 15, "off3": 5}}, f)  # off2 missing -> None
    s = ProfileStore(path, default_watts=15)
    assert s.effective(None)["mode"] == "estable" and s.effective(None)["pl2"] == 15


def test_migrates_old_watts_shape_to_estable(tmp_path):
    path = str(tmp_path / "tdp_profiles.json")
    with open(path, "w") as f:
        json.dump({"global": {"watts": 22}, "games": {"7": {"watts": 9}}}, f)
    s = ProfileStore(path, default_watts=15)
    assert s.effective(None)["pl1"] == 22 and s.effective(None)["mode"] == "estable"
    assert s.effective(None)["pl2"] == 22 and s.effective(None)["pl3"] == 22
    assert s.effective("7")["pl1"] == 9


def test_migrates_old_absolute_flat_to_estable_scaled_to_custom(tmp_path):
    path = str(tmp_path / "tdp_profiles.json")
    with open(path, "w") as f:
        json.dump({"global": {"pl1": 15, "pl2": 15, "pl3": 15},
                   "games": {"7": {"pl1": 15, "pl2": 25, "pl3": 30}}}, f)
    s = ProfileStore(path, default_watts=15)
    assert s.effective(None)["mode"] == "estable"  # flat old absolute -> estable
    g = s.effective("7")
    assert g["mode"] == "custom" and (g["pl1"], g["pl2"], g["pl3"]) == (15, 25, 30)


def test_new_mode_shape_round_trips(tmp_path):
    path = str(tmp_path / "tdp_profiles.json")
    s1 = ProfileStore(path, default_watts=15)
    s1.set_boost_mode("global", "auto")
    s2 = ProfileStore(path, default_watts=15)
    assert s2.effective(None)["mode"] == "auto" and s2.effective(None)["pl2"] == 18


def test_sanitize_corrects_corrupt_stored_tdp_to_device_ceiling(tmp_path):
    # A profile persisted by an older version at a bogus 150 W (firmware-max leak) is
    # corrected to the device ceiling on load — not just clamped on read — and rewritten
    # to disk so the landmine is gone for good. Valid values and the global are untouched.
    path = str(tmp_path / "tdp_profiles.json")
    with open(path, "w") as f:
        json.dump({
            "global": {"pl1": 17, "mode": "auto", "off2": 3, "off3": 2},
            "games": {
                "990080": {"pl1": 150, "mode": "auto", "off2": 0, "off3": 0},
                "1593500": {"pl1": 150, "mode": "custom", "off2": 30, "off3": 30},
                "555": {"pl1": 25, "mode": "estable", "off2": 0, "off3": 0},
            },
        }, f)
    s = ProfileStore(path, default_watts=17)
    assert s.sanitize(7, 35) is True
    assert s.game_profile("990080")["pl1"] == 35
    assert s.game_profile("1593500")["pl1"] == 35
    assert s.game_profile("1593500")["off2"] <= 35
    assert s.game_profile("1593500")["off3"] <= 35
    assert s.game_profile("555")["pl1"] == 25   # a valid value is untouched
    assert s.effective(None)["pl1"] == 17       # global untouched
    on_disk = json.load(open(path))
    assert on_disk["games"]["990080"]["pl1"] == 35


def test_sanitize_is_noop_and_no_write_when_all_valid(tmp_path):
    s = _store(tmp_path, default=15)
    s.set_pl1("global", 20)
    s.set_pl1("game", 25, appid="42")
    assert s.sanitize(5, 30) is False
    assert s.effective(None)["pl1"] == 20
    assert s.effective("42")["pl1"] == 25


def test_sanitize_raises_below_minimum(tmp_path):
    path = str(tmp_path / "tdp_profiles.json")
    with open(path, "w") as f:
        json.dump({"global": {"pl1": 3, "mode": "estable", "off2": 0, "off3": 0},
                   "games": {}}, f)
    s = ProfileStore(path, default_watts=15)
    assert s.sanitize(7, 35) is True
    assert s.effective(None)["pl1"] == 7


def test_fresh_install_waits_to_seed_from_hardware(tmp_path):
    assert _store(tmp_path).seed_pending is True


def test_existing_install_never_seeds(tmp_path):
    path = tmp_path / "tdp_profiles.json"
    path.write_text(json.dumps({"global": {"pl1": 12, "mode": "estable"}, "games": {}}))
    assert _store(tmp_path).seed_pending is False


def test_mirroring_keeps_hardware_boost_and_the_wait(tmp_path):
    s = _store(tmp_path)
    s.mirror_machine_power(22, 22, 35)
    eff = s.effective(None)
    assert (eff["pl1"], eff["pl2"], eff["pl3"], eff["mode"]) == (22, 22, 35, "custom")
    reloaded = _store(tmp_path)
    assert reloaded.seed_pending is True
    assert reloaded.effective(None)["pl3"] == 35


def test_seed_with_flat_hardware_stays_estable(tmp_path):
    s = _store(tmp_path)
    s.mirror_machine_power(33, 33, 33)
    eff = s.effective(None)
    assert (eff["pl1"], eff["mode"]) == (33, "estable")
    assert s.auto_config(None)["initial_tdp"] == 33


def test_seed_orders_rails_a_firmware_reports_out_of_order(tmp_path):
    s = _store(tmp_path)
    s.mirror_machine_power(21, 17, 36)
    eff = s.effective(None)
    assert (eff["pl1"], eff["pl2"], eff["pl3"]) == (21, 21, 36)


def test_pending_seed_survives_restart_until_hardware_is_read(tmp_path):
    s = _store(tmp_path)
    s.sanitize(5, 12)
    assert (tmp_path / "tdp_profiles.json").exists()
    assert _store(tmp_path).seed_pending is True


def test_user_change_cancels_pending_seed(tmp_path):
    s = _store(tmp_path)
    s.set_pl1("global", 10)
    assert s.seed_pending is False
    assert _store(tmp_path).seed_pending is False
    s.mirror_machine_power(30, 30, 30)
    assert s.effective(None)["pl1"] == 10


def test_the_first_watts_chosen_are_flat_whatever_boost_the_machine_ran(tmp_path):
    s = _store(tmp_path)
    s.mirror_machine_power(30, 43, 53)
    s.set_pl1("global", 18)
    eff = s.effective(None)
    assert (eff["pl1"], eff["pl2"], eff["pl3"], eff["mode"]) == (18, 18, 18, "estable")


def test_a_damaged_global_profile_keeps_the_games_ones(tmp_path):
    path = tmp_path / "tdp_profiles.json"
    path.write_text('{"global": {"pl1": 0}, "games": {"42": {"pl1": 11, "mode": "estable"}}}')
    for _ in range(2):
        store = ProfileStore(str(path), default_watts=15)
        assert store.seed_pending and store.effective("42")["pl1"] == 11


def test_power_chosen_only_on_the_charger_leaves_the_battery_unchosen_for_an_older_version(tmp_path):
    path, ruling = str(tmp_path / "tdp_profiles.json"), RulingScenario()
    store = ProfileStore(path, default_watts=15, ruling=ruling)
    store.mirror_machine_power(30, 43, 53)
    with editing(CHARGER):
        store.set_pl1("global", 20)
    with open(path) as f:
        assert json.load(f)["seed_pending"] is True


@pytest.mark.parametrize("scope, appid", [("global", None), ("game", "7")])
def test_the_first_watts_of_low_battery_do_not_take_the_machines_boost(tmp_path, scope, appid):
    store = ProfileStore(str(tmp_path / "tdp_profiles.json"), default_watts=15, ruling=RulingScenario())
    store.mirror_machine_power(15, 25, 35)
    for tab in (BATTERY, LOW_BATTERY) if appid else (LOW_BATTERY,):
        with editing(tab):
            store.set_auto_tdp(scope, True, appid)
            store.set_auto_tdp(scope, False, appid)
    with editing(LOW_BATTERY):
        store.set_pl1(scope, 8, appid)
    with viewing(LOW_BATTERY):
        assert [store.effective(appid)[rail] for rail in ("pl1", "pl2", "pl3")] == [8, 8, 8]


def test_a_repeated_migration_keeps_the_chargers_own_values(tmp_path):
    path = str(tmp_path / "tdp_profiles.json")
    store = ProfileStore(path, default_watts=15, ruling=RulingScenario())
    for tab, watts in ((BATTERY, 12), (CHARGER, 28)):
        with editing(tab):
            store.set_pl1("global", watts)
    again = ProfileStore(path, default_watts=15, ruling=RulingScenario())
    again.start_equal()
    with viewing(CHARGER):
        assert again.effective(None)["pl1"] == 28
