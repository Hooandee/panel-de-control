import pytest


from controllers import ip_profile as ip

# Full Legion Go 2 source capability set (superset — includes phantom paddles the
# device has no physical button for, and the system buttons we must NOT expose).
GO2_CAPS = [
    "Gamepad:Button:South", "Gamepad:Button:North", "Gamepad:Button:DPadUp",
    "Gamepad:Button:LeftPaddle1", "Gamepad:Button:LeftPaddle2",
    "Gamepad:Button:RightPaddle1", "Gamepad:Button:RightPaddle2",
    "Gamepad:Button:RightPaddle3",  # phantom on the Go 2 — no physical button
    "Gamepad:Button:LeftStickTouch", "Gamepad:Button:RightStickTouch",
    "Gamepad:Button:QuickAccess", "Gamepad:Button:QuickAccess2",
    "Gamepad:Button:Keyboard", "Gamepad:Button:Guide",
    "Gamepad:Axis:LeftStick",
]


def test_buttons_legion_go_2_silkscreen_map_grips_only():
    # Silkscreen (Y1/M1/…) -> source capability, GRIPS ONLY.
    # Phantoms (RightPaddle3) and system buttons (Guide/QuickAccess/…) are excluded.
    assert ip.buttons_for("legion_go_2", GO2_CAPS) == [
        ("LeftPaddle1", "Y1"),
        ("LeftPaddle2", "Y2"),
        ("RightPaddle1", "Y3"),
        ("RightStickTouch", "M1"),
        ("LeftStickTouch", "M2"),
        ("RightPaddle2", "M3"),
    ]


GO1_GRIPS = [
    "Gamepad:Button:LeftPaddle1", "Gamepad:Button:LeftPaddle2",
    "Gamepad:Button:RightPaddle1", "Gamepad:Button:RightPaddle2",
    "Gamepad:Button:RightPaddle3", "Gamepad:Button:Guide",
]


def test_buttons_legion_go_1_old_inputplumber_m2_is_left_stick_touch():
    caps = GO1_GRIPS + ["Gamepad:Button:LeftStickTouch", "Gamepad:Button:RightStickTouch"]
    assert ip.buttons_for("legion_go", caps) == [
        ("LeftPaddle1", "Y1"),
        ("LeftPaddle2", "Y2"),
        ("RightPaddle1", "Y3"),
        ("LeftStickTouch", "M2"),
        ("RightPaddle2", "M3"),
    ]


def test_buttons_legion_go_1_current_inputplumber_m2_is_right_stick_touch():
    caps = GO1_GRIPS + ["Gamepad:Button:RightStickTouch"]
    assert ip.buttons_for("legion_go", caps) == [
        ("LeftPaddle1", "Y1"),
        ("LeftPaddle2", "Y2"),
        ("RightPaddle1", "Y3"),
        ("RightStickTouch", "M2"),
        ("RightPaddle2", "M3"),
    ]


@pytest.mark.parametrize("key", ("msi_claw_8_ai_plus", "msi_claw_8_ex_ai_plus"))
def test_buttons_msi_claw_two_grips(key):
    caps = ["Gamepad:Button:South", "Gamepad:Button:LeftPaddle1",
            "Gamepad:Button:RightPaddle1", "Gamepad:Button:Guide"]
    # Same caps as a Legion Y1/Y3 but on the Claw they are the physical M1/M2.
    assert ip.buttons_for(key, caps) == [
        ("RightPaddle1", "M1"),
        ("LeftPaddle1", "M2"),
    ]


def test_buttons_msi_claw_a8_two_grips():
    caps = ["Gamepad:Button:South", "Gamepad:Button:LeftPaddle1",
            "Gamepad:Button:RightPaddle1", "Gamepad:Button:Guide"]
    assert ip.buttons_for("msi_claw_a8", caps) == [
        ("RightPaddle1", "M1"),
        ("LeftPaddle1", "M2"),
    ]


def test_buttons_legion_go_s_two_grips():
    caps = [
        "Gamepad:Button:South",
        "Gamepad:Button:LeftPaddle1",
        "Gamepad:Button:RightPaddle1",
        "Gamepad:Button:QuickAccess",
    ]
    assert ip.buttons_for("legion_go_s", caps) == [
        ("LeftPaddle1", "Y1"),
        ("RightPaddle1", "Y2"),
    ]


def test_zotac_palettes_require_live_inputplumber_capabilities():
    assert ip.buttons_for("zotac_gaming_zone", [
        "Gamepad:Button:LeftPaddle1",
        "Gamepad:Button:RightPaddle1",
    ]) == [
        ("LeftPaddle1", "L"),
        ("RightPaddle1", "R"),
    ]
    assert ip.buttons_for("zotac_gaming_zone", []) == []


def test_zotac_capabilities_are_never_reused_on_another_machine():
    caps = [
        "Gamepad:Button:LeftPaddle1",
        "Gamepad:Button:RightPaddle1",
    ]
    assert ip.buttons_for("onexplayer_f1", caps) == []


def test_buttons_rog_xbox_ally_family_two_macro_buttons():
    caps = [
        "Gamepad:Button:South",
        "Gamepad:Button:LeftPaddle2",
        "Gamepad:Button:RightPaddle2",
        "Gamepad:Button:QuickAccess",
    ]
    expected = [
        ("LeftPaddle2", "M2"),
        ("RightPaddle2", "M1"),
    ]
    assert ip.buttons_for("rog_xbox_ally", caps) == expected
    assert ip.buttons_for("rog_xbox_ally_x", caps) == expected
    assert ip.buttons_for("rog_xbox_ally_x20", caps) == expected


def test_buttons_rog_xbox_ally_family_supports_legacy_paddle_capabilities():
    caps = [
        "Gamepad:Button:South",
        "Gamepad:Button:LeftPaddle1",
        "Gamepad:Button:RightPaddle1",
        "Gamepad:Button:QuickAccess",
    ]
    expected = [
        ("LeftPaddle1", "M2"),
        ("RightPaddle1", "M1"),
    ]
    assert ip.buttons_for("rog_xbox_ally", caps) == expected
    assert ip.buttons_for("rog_xbox_ally_x", caps) == expected
    assert ip.buttons_for("rog_xbox_ally_x20", caps) == expected


def test_buttons_rog_xbox_ally_prefers_one_capability_generation():
    caps = [
        "Gamepad:Button:LeftPaddle1",
        "Gamepad:Button:RightPaddle1",
        "Gamepad:Button:LeftPaddle2",
        "Gamepad:Button:RightPaddle2",
    ]
    expected = [
        ("LeftPaddle2", "M2"),
        ("RightPaddle2", "M1"),
    ]
    assert ip.buttons_for("rog_xbox_ally_x", caps) == expected
    assert ip.buttons_for("rog_xbox_ally_x20", caps) == expected


def test_buttons_defensively_intersect_live_capabilities():
    # A known device that (for whatever reason) doesn't report a capability →
    # that button is omitted, never invented.
    caps = ["Gamepad:Button:LeftPaddle1", "Gamepad:Button:RightPaddle1"]
    assert ip.buttons_for("legion_go_2", caps) == [
        ("LeftPaddle1", "Y1"),
        ("RightPaddle1", "Y3"),
    ]


def test_buttons_unknown_device_is_empty():
    assert ip.buttons_for("some_new_handheld", GO2_CAPS) == []
    assert ip.buttons_for(None, GO2_CAPS) == []
    assert ip.buttons_for("legion_go_2", []) == []
    assert ip.buttons_for("legion_go_2", None) == []


def test_is_known_device():
    assert ip.is_known_device("legion_go_2") is True
    assert ip.is_known_device("msi_claw_8_ai_plus") is True
    assert ip.is_known_device("msi_claw_a8") is True
    assert ip.is_known_device("legion_go_s") is True
    assert ip.is_known_device("rog_xbox_ally") is True
    assert ip.is_known_device("rog_xbox_ally_x") is True
    assert ip.is_known_device("rog_xbox_ally_x20") is True
    assert ip.is_known_device(None) is False


def test_sanitize_targets():
    assert ip.sanitize_target({"gamepad": "South"}) == {"gamepad": "South"}
    assert ip.sanitize_target({"key": "KeyEsc"}) == {"key": "KeyEsc"}
    assert ip.sanitize_target({"gamepad": "Bogus"}) is None
    assert ip.sanitize_targets([{"gamepad": "South"}, {"key": "bad"}]) == [{"gamepad": "South"}]


def test_apply_override_replaces_only_that_button_and_preserves_the_rest():
    profile = {
        "version": 1,
        "kind": "DeviceProfile",
        "name": "Default",
        "mapping": [
            {"name": "LeftPaddle1", "source_event": {"gamepad": {"button": "LeftPaddle1"}},
             "target_events": [{"gamepad": {"button": "LeftPaddle1"}}]},
            # A dial mapping must be preserved untouched.
            {"name": "Left Dial clockwise",
             "source_event": {"gamepad": {"dial": {"name": "LeftStickDial", "direction": "clockwise"}}},
             "target_events": [{"keyboard": "KeyVolumeUp"}]},
        ],
    }
    out = ip.apply_overrides_to_profile(profile, {"LeftPaddle1": [{"gamepad": "South"}]})
    entries = {m["name"]: m for m in out["mapping"]}
    # Dial preserved.
    assert entries["Left Dial clockwise"]["target_events"] == [{"keyboard": "KeyVolumeUp"}]
    # Paddle retargeted.
    lp = next(m for m in out["mapping"] if m["source_event"]["gamepad"].get("button") == "LeftPaddle1")
    assert lp["target_events"] == [{"gamepad": {"button": "South"}}]
    # Original profile not mutated.
    assert profile["mapping"][0]["target_events"] == [{"gamepad": {"button": "LeftPaddle1"}}]


def test_apply_override_to_keyboard_key():
    out = ip.apply_overrides_to_profile({"mapping": []}, {"RightPaddle1": [{"key": "KeyEsc"}]})
    assert out["mapping"] == [{
        "name": "RightPaddle1",
        "source_event": {"gamepad": {"button": "RightPaddle1"}},
        "target_events": [{"keyboard": "KeyEsc"}],
    }]


def test_apply_empty_override_reverts_button_to_default():
    profile = {"mapping": [
        {"name": "LeftPaddle1", "source_event": {"gamepad": {"button": "LeftPaddle1"}},
         "target_events": [{"gamepad": {"button": "South"}}]},
    ]}
    out = ip.apply_overrides_to_profile(profile, {"LeftPaddle1": [{"key": "bad"}]})
    # No valid target → our entry is dropped so the daemon's default takes over.
    assert out["mapping"] == []


def test_source_renames_follow_the_button_to_its_new_capability():
    caps = GO1_GRIPS + ["Gamepad:Button:RightStickTouch"]
    assert ip.source_renames("legion_go", caps) == {"LeftStickTouch": "RightStickTouch"}


def test_source_renames_follow_a_daemon_downgrade_too():
    caps = GO1_GRIPS + ["Gamepad:Button:LeftStickTouch", "Gamepad:Button:RightStickTouch"]
    assert ip.source_renames("legion_go", caps) == {"RightStickTouch": "LeftStickTouch"}


def test_source_renames_empty_without_live_capabilities():
    assert ip.source_renames("legion_go", []) == {}
    assert ip.source_renames("legion_go_2", GO2_CAPS) == {}


def test_source_renames_xbox_ally_old_paddle_names():
    caps = ["Gamepad:Button:LeftPaddle2", "Gamepad:Button:RightPaddle2"]
    assert ip.source_renames("rog_xbox_ally_x", caps) == {
        "LeftPaddle1": "LeftPaddle2", "RightPaddle1": "RightPaddle2"}
