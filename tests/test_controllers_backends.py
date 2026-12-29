from controllers import hhd_config, inputplumber
from controllers.store import RemapStore


def _store(tmp_path, data=None):
    """A real (file-backed) RemapStore, optionally seeded with a raw dict."""
    import json
    p = tmp_path / "remap.json"
    if data is not None:
        p.write_text(json.dumps(data))
    return RemapStore(str(p))


class FakeDbus:
    """Emulates a device exposing two paddles + a quick-access button."""

    def __init__(self, caps=None):
        self._caps = caps or [
            "Gamepad:Button:South", "Gamepad:Button:LeftPaddle1",
            "Gamepad:Button:RightPaddle1", "Gamepad:Button:QuickAccess",
        ]
        self.loaded = None
        self.reset_called = False
        self._profile = "version: 1\nkind: DeviceProfile\nname: Default\nmapping: []\n"

    def capabilities(self):
        return list(self._caps)

    def get_profile_yaml(self):
        return self._profile

    def load_profile_yaml(self, yaml):
        self.loaded = yaml
        return True

    def reset_default(self):
        self.reset_called = True
        return True


class InvalidatingDbus(FakeDbus):
    def __init__(self):
        super().__init__(caps=["Gamepad:Button:LeftPaddle1"])
        self.capability_reads = 0

    def capabilities(self):
        self.capability_reads += 1
        return (
            ["Gamepad:Button:LeftPaddle1"]
            if self.capability_reads == 1
            else []
        )

    def reset_default(self):
        self.reset_called = True
        return False


# ---- InputPlumber backend --------------------------------------------------

CLAW = "msi_claw_8_ai_plus"  # caps LeftPaddle1/RightPaddle1 → silkscreen M2/M1


_MERGE = lambda baseline, overrides: "merged-yaml"  # noqa: E731 — the real one shells to system python


def test_zone_source_map_recovers_left_paddle_without_replacing_right(tmp_path):
    right = [{"gamepad": "RightStick"}]
    store = _store(tmp_path, {"global": {"RightPaddle1": right}, "games": {}})
    # PDC-PKN3 retained KeyEnd but cut the keyboard list at F16. Exercise
    # both the partial capture and the full source pair from zone1.
    caps = ["Gamepad:Button:RightPaddle1", "Keyboard:KeyEnd"]
    key = "zotac_gaming_zone"
    dbus = FakeDbus(caps)
    dbus.version = "0.78.0"
    assert [b["label"] for b in inputplumber.get_config(store, dbus, key)["buttons"]] == ["R"]
    dbus = FakeDbus([*caps, "Keyboard:KeyHome"])
    assert [b["label"] for b in inputplumber.get_config(store, dbus, key)["buttons"]] == ["R"]
    dbus.version = "0.78.0"
    left = [{"key": "KeySpace"}]
    cfg = inputplumber.set_button(store, dbus, key, "LeftPaddle1", left, merge=_MERGE)
    assert [(b["label"], b["target"]) for b in cfg["buttons"]] == [("L", left), ("R", right)]
    assert store.effective_overrides(None) == {"LeftPaddle1": left, "RightPaddle1": right}


def test_ip_get_config_lists_device_buttons_with_silkscreen_labels(tmp_path):
    cfg = inputplumber.get_config(_store(tmp_path), FakeDbus(), CLAW)
    assert cfg["kind"] == "remap"
    assert cfg["device_key"] == CLAW
    assert cfg["device_known"] is True
    # Per-device table order; the Claw's two grips carry real silkscreen labels.
    assert [(b["source"], b["label"]) for b in cfg["buttons"]] == [
        ("RightPaddle1", "M1"), ("LeftPaddle1", "M2"),
    ]
    # Untouched buttons have no override yet.
    assert all(b["target"] is None for b in cfg["buttons"])
    assert "South" in cfg["gamepad_targets"] and "KeyEsc" in cfg["key_targets"]
    # No game → follows global, no own profile.
    assert cfg["follows_global"] is True and cfg["has_game_profile"] is False


def test_ip_get_config_unknown_device_has_no_buttons_but_stays_honest(tmp_path):
    cfg = inputplumber.get_config(_store(tmp_path), FakeDbus(), "unknown_device")
    assert cfg["kind"] == "remap"
    assert cfg["device_known"] is False
    assert cfg["buttons"] == []


def test_ip_get_config_lists_xbox_ally_macro_buttons(tmp_path):
    dbus = FakeDbus(caps=[
        "Gamepad:Button:LeftPaddle2",
        "Gamepad:Button:RightPaddle2",
    ])

    cfg = inputplumber.get_config(
        _store(tmp_path),
        dbus,
        "rog_xbox_ally",
    )

    assert [(button["source"], button["label"]) for button in cfg["buttons"]] == [
        ("LeftPaddle2", "M2"),
        ("RightPaddle2", "M1"),
    ]


def test_ip_set_button_stores_and_applies(tmp_path):
    store, dbus = _store(tmp_path), FakeDbus()
    cfg = inputplumber.set_button(store, dbus, CLAW, "LeftPaddle1", [{"gamepad": "South"}],
                                  merge=_MERGE)
    assert store.overrides_for("global")["LeftPaddle1"] == [{"gamepad": "South"}]
    assert dbus.reset_called is True   # rebuilt from the pristine default
    assert dbus.loaded == "merged-yaml"  # the merged profile was loaded
    by_src = {b["source"]: b["target"] for b in cfg["buttons"]}
    assert by_src["LeftPaddle1"] == [{"gamepad": "South"}]


def test_ip_set_failure_does_not_return_stale_buttons(tmp_path):
    store = _store(tmp_path)
    dbus = InvalidatingDbus()

    cfg = inputplumber.set_button(
        store,
        dbus,
        CLAW,
        "LeftPaddle1",
        [{"gamepad": "South"}],
        merge=_MERGE,
    )

    assert dbus.capability_reads == 2
    assert cfg["buttons"] == []
    assert store.overrides_for("global") == {}


def test_ip_set_button_empty_reverts_to_default(tmp_path):
    store = _store(tmp_path, {"LeftPaddle1": [{"gamepad": "South"}]})
    inputplumber.set_button(store, FakeDbus(), CLAW, "LeftPaddle1", [{"key": "bad"}], merge=_MERGE)
    assert "LeftPaddle1" not in store.overrides_for("global")  # cleared → device default


def test_ip_set_button_ignores_source_not_on_this_device(tmp_path):
    # RightPaddle2 is a real Legion cap but the Claw has no such physical button.
    store, dbus = _store(tmp_path), FakeDbus()
    inputplumber.set_button(store, dbus, CLAW, "RightPaddle2", [{"gamepad": "South"}], merge=_MERGE)
    assert store.overrides_for("global") == {}
    assert dbus.loaded is None


def test_ip_reset_clears_and_loads_default(tmp_path):
    store = _store(tmp_path, {"LeftPaddle1": [{"gamepad": "South"}]})
    dbus = FakeDbus()
    inputplumber.reset(store, dbus)
    assert store.overrides_for("global") == {}
    assert dbus.reset_called is True


def test_ip_per_game_scope_is_independent_from_global(tmp_path):
    # A game remap doesn't touch global, activates its own profile, and shows in its scope.
    store, dbus = _store(tmp_path, {"RightPaddle1": [{"gamepad": "North"}]}), FakeDbus()
    inputplumber.set_button(store, dbus, CLAW, "LeftPaddle1", [{"gamepad": "South"}],
                            scope="game", appid="1234", merge=_MERGE)
    assert store.overrides_for("game", "1234")["LeftPaddle1"] == [{"gamepad": "South"}]
    assert "LeftPaddle1" not in store.overrides_for("global")   # global untouched
    assert store.overrides_for("global")["RightPaddle1"] == [{"gamepad": "North"}]
    # Editing a game value activated its own profile, and get_config (effective) now
    # shows THAT game's remap — not the global one — for the running game.
    cfg = inputplumber.get_config(store, dbus, CLAW, appid="1234")
    assert cfg["follows_global"] is False and cfg["has_game_profile"] is True
    by_src = {b["source"]: b["target"] for b in cfg["buttons"]}
    assert by_src["LeftPaddle1"] == [{"gamepad": "South"}]  # game's own value, effective


def test_ip_apply_effective_uses_global_when_following(tmp_path):
    store, dbus = _store(tmp_path, {"LeftPaddle1": [{"gamepad": "South"}]}), FakeDbus()
    # A game with no own profile follows global → applies the global overrides.
    assert inputplumber.apply_effective(store, dbus, "999", merge=_MERGE) is True
    assert dbus.loaded == "merged-yaml"


# ---- HHD config ------------------------------------------------------------

def _hhd_state(mode="uinput", paddles="noob"):
    cm = {"mode": mode, mode: {"paddles_as": paddles}}
    return {"controllers": {"rog_ally": {"controller_mode": cm}}}


def test_hhd_device_key_from_state():
    assert hhd_config.device_key(_hhd_state()) == "rog_ally"
    assert hhd_config.device_key({}) is None
    assert hhd_config.device_key(None) is None


def test_hhd_get_config_reads_mode_and_paddles():
    cfg = hhd_config.get_config(_hhd_state(mode="uinput", paddles="steam_input"))
    assert cfg["kind"] == "settings"
    assert cfg["mode"] == "uinput"
    assert cfg["paddles_as"] == "steam_input"
    assert cfg["mode_options"][0] == "uinput"


def test_hhd_get_config_hides_paddles_for_non_paddle_mode():
    cfg = hhd_config.get_config(_hhd_state(mode="hori_steam"))
    assert cfg["paddles_as"] is None


def test_hhd_get_config_none_without_controllers():
    assert hhd_config.get_config({})["kind"] == "none"


def test_hhd_build_payload_paths():
    assert hhd_config.build_payload("rog_ally", "uinput", "mode", "dualsense") == {
        "controllers": {"rog_ally": {"controller_mode": {"mode": "dualsense"}}}
    }
    assert hhd_config.build_payload("rog_ally", "uinput", "paddles_as", "steam_input") == {
        "controllers": {"rog_ally": {"controller_mode": {"uinput": {"paddles_as": "steam_input"}}}}
    }
    assert hhd_config.build_payload("rog_ally", "uinput", "bogus", "x") == {}


class OdinDbus(FakeDbus):
    def __init__(self, target):
        super().__init__(caps=["Gamepad:Button:South", "Gamepad:Button:QuickAccess", "NotImplemented"])
        self._target = target

    def target_capabilities(self):
        return self._target


def test_ip_odin3_flags_paddles_the_emulated_pad_drops(tmp_path):
    series = OdinDbus(["Gamepad:Button:South", "Gamepad:Button:East"])
    cfg = inputplumber.get_config(_store(tmp_path), series, "ayn_odin3")
    assert [b["label"] for b in cfg["buttons"]] == ["M1", "M2"]
    assert cfg["unmapped_dropped"] is True


def test_ip_odin3_paddles_are_fine_when_remapped_or_carried(tmp_path):
    elite = OdinDbus(["Gamepad:Button:LeftPaddle1", "Gamepad:Button:RightPaddle1"])
    assert inputplumber.get_config(_store(tmp_path), elite, "ayn_odin3")["unmapped_dropped"] is False
    store = _store(tmp_path, {"global": {"LeftPaddle1": [{"gamepad": "South"}],
                                         "RightPaddle1": [{"gamepad": "East"}]}})
    series = OdinDbus(["Gamepad:Button:South"])
    assert inputplumber.get_config(store, series, "ayn_odin3")["unmapped_dropped"] is False


def test_ip_other_models_never_read_the_target(tmp_path):
    cfg = inputplumber.get_config(_store(tmp_path), OdinDbus([]), "legion_go_s")
    assert "unmapped_dropped" not in cfg


def test_ip_get_config_console_says_it_has_no_builtin_controls(tmp_path):
    # The PS5 has no composite device; every pad is external.
    cfg = inputplumber.get_config(_store(tmp_path), FakeDbus(caps=[]), "playstation_5")
    assert cfg["builtin_controls"] is False
    assert cfg["device_known"] is True
    assert cfg["buttons"] == []
    assert inputplumber.get_config(_store(tmp_path), FakeDbus(), CLAW)["builtin_controls"] is True


GO1_NEW_CAPS = [
    "Gamepad:Button:LeftPaddle1", "Gamepad:Button:LeftPaddle2",
    "Gamepad:Button:RightPaddle1", "Gamepad:Button:RightPaddle2",
    "Gamepad:Button:RightStickTouch",
]


def test_ip_m2_remap_survives_the_inputplumber_capability_change(tmp_path):
    store = _store(tmp_path, {"LeftStickTouch": [{"key": "KeyEsc"}]})
    dbus = FakeDbus(caps=GO1_NEW_CAPS)
    cfg = inputplumber.get_config(store, dbus, "legion_go")
    m2 = next(b for b in cfg["buttons"] if b["label"] == "M2")
    assert m2 == {"source": "RightStickTouch", "label": "M2", "target": [{"key": "KeyEsc"}]}


def test_ip_apply_effective_migrates_before_loading(tmp_path):
    store = _store(tmp_path, {"LeftStickTouch": [{"key": "KeyEsc"}]})
    seen = {}

    def merge(baseline, overrides):
        seen.update(overrides)
        return "merged-yaml"

    dbus = FakeDbus(caps=GO1_NEW_CAPS)
    assert inputplumber.apply_effective(store, dbus, None, merge=merge, device_key="legion_go") is True
    assert seen == {"RightStickTouch": [{"key": "KeyEsc"}]}
