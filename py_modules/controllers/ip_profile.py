"""Cooperative InputPlumber remap: which physical buttons a device exposes (by
their silkscreen name), and how to apply an override without clobbering the
device's default mappings.

Design:
- The remappable buttons come from a PER-DEVICE table (DEVICE_BUTTONS), NOT from the
  daemon's live Capabilities. Capabilities is a superset with phantoms (the Go 2
  advertises paddle caps no physical button emits) and it can't tell you the
  silkscreen name (M1 is reported as `RightStickTouch`); the SAME capability is a
  different physical button per device (LeftPaddle1 = Go2 "Y1" but Claw "M2"). So
  each entry maps a source capability to the literal silkscreen label. The table is
  intersected with the live capability set (defensive — never surface a button the
  daemon doesn't report).
- Applying an override PRESERVES the device's default profile: we read the current
  profile, replace only the edited button's target, and load it back. The YAML
  round-trip runs in the SYSTEM python (which has PyYAML) via subprocess — Decky's
  frozen backend may not bundle PyYAML. The MERGE itself is a pure function here so
  it's unit-tested; only load()/dump() live in the system-python helper.
"""

# The remappable PHYSICAL buttons per device, each mapping the source capability a
# button emits to its silkscreen label. This is a per-device table, NOT derived from
# the daemon's Capabilities property, because:
#   - Capabilities is a SUPERSET with phantoms (the Go 2 lists LeftPaddle3/
#     RightPaddle3 that no physical button emits) — deriving from it showed ghosts;
#   - the SAME capability is a DIFFERENT physical button per device (LeftPaddle1 is
#     the Go 2's "Y1" but the Claw's "M2") — labels must be per-device;
#   - a capability's normalized name (RightStickTouch) rarely matches the silkscreen
#     label printed on the device (M1).
# ONLY the grip/paddle buttons are listed: system buttons (Guide/QuickAccess/
# QuickAccess2/Keyboard) are deliberately omitted — remapping them breaks Steam/QAM
# navigation. Each entry is (source_capability, silkscreen_label). Labels are the
# literal names printed on the device and are NOT translated. An unlisted device
# degrades to an empty button list — never invents a mapping.
DEVICE_BUTTONS = {
    "legion_go_2": [
        ("LeftPaddle1", "Y1"), ("LeftPaddle2", "Y2"), ("RightPaddle1", "Y3"),
        ("RightStickTouch", "M1"), ("LeftStickTouch", "M2"), ("RightPaddle2", "M3"),
    ],
    "legion_go_s": [
        ("LeftPaddle1", "Y1"), ("RightPaddle1", "Y2"),
    ],
    "msi_claw_8_ai_plus": [
        ("RightPaddle1", "M1"), ("LeftPaddle1", "M2"),
    ],
    "msi_claw_a8": [
        ("RightPaddle1", "M1"), ("LeftPaddle1", "M2"),
    ],
    "msi_claw_8_ex_ai_plus": [
        ("RightPaddle1", "M1"), ("LeftPaddle1", "M2"),
    ],
    # InputPlumber's oxp8 capability map swaps the raw HID sides before profiles.
    "onexplayer_apex": [
        ("RightPaddle1", "M1"), ("LeftPaddle1", "M2"),
    ],
    "zotac_gaming_zone": [
        ("LeftPaddle1", "L"), ("RightPaddle1", "R"),
    ],
    "ayn_odin3": [
        ("LeftPaddle1", "M1"), ("RightPaddle1", "M2"),
    ],
}

# Buttons produced by a source device's capability map. InputPlumber computes the composite's
# Capabilities from raw evdev codes without that map, so these never appear there even though
# they reach profiles (AYN Odin 3: gpio-keys-paddles BTN_Z/BTN_C -> LeftPaddle1/RightPaddle1).
CAPABILITY_MAPPED_BUTTONS = {
    "ayn_odin3": frozenset({"LeftPaddle1", "RightPaddle1"}),
}

# InputPlumber's zone1 map translates KEY_HOME/KEY_END before profile matching.
ZONE_PADDLE_KEYS = frozenset({"Keyboard:KeyHome", "Keyboard:KeyEnd"})

# Recognised models whose controller has no extra button beyond the standard
# layout and the system buttons (AYN Thor: Back and AYN keys map to QuickAccess).
DEVICES_WITHOUT_EXTRA_BUTTONS = frozenset({"ayn_thor"})
# Consoles have no built-in controls; every pad is external and set up in Steam Input.
DEVICES_WITHOUT_BUILTIN_CONTROLS = frozenset({"playstation_5"})

# InputPlumber changed the normalized Xbox Ally paddle capabilities between shipped
# versions. Pick the generation that best matches the live daemon; ties prefer the
# current names. This keeps one physical M1/M2 pair in the UI instead of exposing
# duplicate aliases when a transitional daemon advertises both generations.
DEVICE_BUTTON_VARIANTS = {
    # Go 1 M1 sends mouse events. InputPlumber <= 0.77.6 sends M2 as LeftStickTouch and
    # advertises both touches (tie keeps the first); later versions use RightStickTouch.
    "legion_go": [
        [("LeftPaddle1", "Y1"), ("LeftPaddle2", "Y2"), ("RightPaddle1", "Y3"),
         ("LeftStickTouch", "M2"), ("RightPaddle2", "M3")],
        [("LeftPaddle1", "Y1"), ("LeftPaddle2", "Y2"), ("RightPaddle1", "Y3"),
         ("RightStickTouch", "M2"), ("RightPaddle2", "M3")],
    ],
    "rog_xbox_ally": [
        [("LeftPaddle2", "M2"), ("RightPaddle2", "M1")],
        [("LeftPaddle1", "M2"), ("RightPaddle1", "M1")],
    ],
    "rog_xbox_ally_x": [
        [("LeftPaddle2", "M2"), ("RightPaddle2", "M1")],
        [("LeftPaddle1", "M2"), ("RightPaddle1", "M1")],
    ],
    "rog_xbox_ally_x20": [
        [("LeftPaddle2", "M2"), ("RightPaddle2", "M1")],
        [("LeftPaddle1", "M2"), ("RightPaddle1", "M1")],
    ],
}

# Gamepad buttons offered as remap targets (what an extra button can become).
GAMEPAD_TARGETS = (
    "South", "North", "East", "West",
    "LeftBumper", "RightBumper", "LeftTrigger", "RightTrigger",
    "LeftStick", "RightStick",
    "DPadUp", "DPadDown", "DPadLeft", "DPadRight",
    "Start", "Select", "Guide",
    "LeftPaddle1", "RightPaddle1", "LeftPaddle2", "RightPaddle2",
    "Screenshot",
)

# Keyboard keys offered as remap targets (common shortcuts).
KEY_TARGETS = (
    "KeyEsc", "KeyEnter", "KeySpace", "KeyTab",
    "KeyVolumeUp", "KeyVolumeDown", "KeyMute",
    "KeyBrightnessUp", "KeyBrightnessDown",
    "KeyLeftCtrl", "KeyLeftShift", "KeyLeftAlt",
)


def _capability_names(capabilities) -> set:
    """Short names ('RightPaddle1') of the live capability strings
    ('Gamepad:Button:RightPaddle1')."""
    return {
        cap.rsplit(":", 1)[-1]
        for cap in (capabilities or [])
        if isinstance(cap, str)
    }


def buttons_for(device_key, capabilities, *, version=None) -> list:
    """The remappable physical buttons for this device as [(capability, silkscreen)],
    in display order. The per-device table is the source of truth for which buttons
    and what to call them; it's intersected with the LIVE capability set so we only
    surface a button the daemon actually reports (defensive — never invent one). An
    unknown device (not in the table) yields an empty list."""
    key = device_key or ""
    have = _capability_names(capabilities)
    if have:
        have |= CAPABILITY_MAPPED_BUTTONS.get(key, frozenset())
    if (key == "zotac_gaming_zone" and version in ("0.78.0", "0.79.0") and "RightPaddle1" in have
            and ZONE_PADDLE_KEYS.issubset(capabilities)):
        have.add("LeftPaddle1")
    variants = DEVICE_BUTTON_VARIANTS.get(key)
    entries = DEVICE_BUTTONS.get(key, [])
    if variants:
        entries = max(
            variants,
            key=lambda variant: sum(cap in have for cap, _label in variant),
        )
    return [
        (cap, label)
        for (cap, label) in entries
        if cap in have
    ]


def source_renames(device_key, capabilities) -> dict:
    """{old source: current source} for buttons whose capability changed between
    daemon versions, so a stored remap follows its physical button."""
    current = {label: cap for cap, label in buttons_for(device_key, capabilities)}
    renames = {}
    for variant in DEVICE_BUTTON_VARIANTS.get(device_key or "", []):
        for cap, label in variant:
            new = current.get(label)
            if new is not None and new != cap and cap not in current.values():
                renames[cap] = new
    return renames


def is_known_device(device_key) -> bool:
    """Whether we have a known button map for this device."""
    return (
        device_key in DEVICE_BUTTONS
        or device_key in DEVICE_BUTTON_VARIANTS
        or device_key in DEVICES_WITHOUT_EXTRA_BUTTONS
        or device_key in DEVICES_WITHOUT_BUILTIN_CONTROLS
    )


def has_extra_buttons(device_key) -> bool:
    return device_key not in DEVICES_WITHOUT_EXTRA_BUTTONS


def has_builtin_controls(device_key) -> bool:
    return device_key not in DEVICES_WITHOUT_BUILTIN_CONTROLS


def sanitize_target(target: dict):
    """Coerce one target to {"gamepad"|"key": name}, or None if invalid."""
    if not isinstance(target, dict):
        return None
    if target.get("gamepad") in GAMEPAD_TARGETS:
        return {"gamepad": target["gamepad"]}
    if target.get("key") in KEY_TARGETS:
        return {"key": target["key"]}
    return None


def sanitize_targets(targets) -> list:
    if not isinstance(targets, (list, tuple)):
        return []
    return [s for t in targets if (s := sanitize_target(t)) is not None]


def _target_event(target: dict) -> dict:
    """Our internal target → an InputPlumber target_event dict."""
    if "gamepad" in target:
        return {"gamepad": {"button": target["gamepad"]}}
    return {"keyboard": target["key"]}


def _mapping_entry(button: str, targets: list) -> dict:
    return {
        "name": button,
        "source_event": {"gamepad": {"button": button}},
        "target_events": [_target_event(t) for t in targets],
    }


def apply_overrides_to_profile(profile: dict, overrides: dict) -> dict:
    """Return a copy of `profile` with each override applied to its button's entry.

    Pure: preserves every existing mapping (dials, untouched buttons) and only
    replaces the target of an overridden button (adding an entry if absent). An
    empty/absent override list removes our entry so the button reverts to default.
    """
    prof = dict(profile or {})
    mapping = list(prof.get("mapping") or [])

    def source_button(entry):
        se = entry.get("source_event", {}) if isinstance(entry, dict) else {}
        return se.get("gamepad", {}).get("button")

    for button, targets in overrides.items():
        clean = sanitize_targets(targets)
        mapping = [e for e in mapping if source_button(e) != button]  # drop old
        if clean:
            mapping.append(_mapping_entry(button, clean))
    prof["mapping"] = mapping
    return prof
