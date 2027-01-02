import os


def _read_dmi(root: str, field: str) -> str:
    try:
        with open(os.path.join(root, "sys/class/dmi/id", field)) as handle:
            return handle.read().strip()
    except OSError:
        return ""


def fixed_charge_cap(device, root: str = "/") -> int | None:
    """Where the firmware's on/off charge limit stops. Lenovo's own varies by model (60-80 %),
    so only its handhelds are known; Acer's battery health mode is 80 % on every model."""
    if getattr(device, "key", "").startswith("legion") or _read_dmi(root, "sys_vendor").casefold() == "acer":
        return 80
    return None


def is_gpd_win_mini_2025(device, root: str = "/") -> bool:
    return (
        getattr(device, "key", None) == "gpd_win_mini_2025"
        and _read_dmi(root, "sys_vendor").casefold() == "gpd"
        and _read_dmi(root, "product_name").casefold() == "g1617-02"
    )


def gpd_fan_board(device, root: str = "/") -> str | None:
    """The `gpd_fan_board` whose EC registers match a model the driver has no DMI entry for."""
    key = getattr(device, "key", None)
    if _read_dmi(root, "sys_vendor").casefold() != "gpd":
        return None
    if key == "gpd_win_max_3":
        return "duo"
    if (
        key == "gpd_win_4"
        and _read_dmi(root, "product_version") == "Version 1.0"
        and _read_dmi(root, "board_version") not in {"Default string", "Ver. 1.0", "Ver.1.0"}  # the driver's own
    ):
        return "wm2"
    return None


def is_gpd_win_mini_2025_tdp_recovery(device, root: str = "/") -> bool:
    return (
        getattr(device, "key", None) == "gpd_win_mini_2025"
        and _read_dmi(root, "sys_vendor").casefold() == "gpd"
        and _read_dmi(root, "product_name").casefold()
        in {"g1617-02", "g1617-02-l"}
    )


def is_msi_claw_8_ai_plus_a2vm(device, root: str = "/") -> bool:
    return (
        getattr(device, "key", None) == "msi_claw_8_ai_plus"
        and _read_dmi(root, "sys_vendor").casefold()
        == "micro-star international co., ltd."
        and _read_dmi(root, "product_name").casefold() == "claw 8 ai+ a2vm"
    )


def asus_tdp_authoritative_reassert_s(device, root: str = "/") -> float | None:
    vendor = _read_dmi(root, "sys_vendor").casefold()
    product = _read_dmi(root, "product_name").casefold()
    if (
        getattr(device, "key", None) == "rog_xbox_ally_x"
        and vendor == "asustek computer inc."
        and product == "rog xbox ally x rc73xa_rc73xa"
    ):
        return 15.0
    return None


def xbox_ally_x20_legacy_rail_floors(device, root: str = "/") -> dict[str, int]:
    # asus-nb-wmi does not enforce the firmware minimums that asus-armoury publishes
    # for this board (kernel power_limits: 7/13/19 W). Below them the firmware
    # keeps its own profile limits while the legacy node echoes the write.
    return {"pl2": 13, "pl3": 19} if _is_xbox_ally_x20(device, root) else {}


def _is_xbox_ally_x20(device, root: str = "/") -> bool:
    return (
        getattr(device, "key", None) in {"rog_xbox_ally_x", "rog_xbox_ally_x20"}
        and _read_dmi(root, "board_name").casefold() == "rc74xa"
    )


# Last BIOS known to ignore the watts written through asus-armoury and asus-nb-wmi.
_X20_LAST_BIOS_IGNORING_WATTS = 303


def xbox_ally_x20_profile_bands(device, root: str = "/") -> dict | None:
    """On this board only the asus-wmi platform profile caps the package power: about 13 W in
    quiet, 16-21 W in balanced and 25-35 W in performance. The watts are written as well, so a
    BIOS that honours them needs nothing else. Auto TDP moves one watt at a time, which the known
    BIOS versions turn into jumps between profiles."""
    if not _is_xbox_ally_x20(device, root):
        return None
    version = _read_dmi(root, "bios_version").rpartition(".")[2]
    return {
        "driver": "asus-wmi",
        "bands": (
            (13, ("quiet", "low-power")),
            (19, ("balanced",)),
            (None, ("performance",)),
        ),
        "auto_tdp_allowed": version.isdigit() and int(version) > _X20_LAST_BIOS_IGNORING_WATTS,
    }


def asus_legacy_overshoot_guard(device, root: str = "/") -> bool:
    # ROG Xbox Ally (Z2A, RC73YA): kernels without its asus-armoury power table leave only
    # asus-nb-wmi, whose readback echoed 5 W while the APU drew 18-22 W in a game.
    return bool(xbox_ally_x20_legacy_rail_floors(device, root)) or (
        getattr(device, "key", None) == "rog_xbox_ally"
        and _read_dmi(root, "board_name").casefold() == "rc73ya"
    )


def legion_go_2_83n0_firmware_attr_quirks(device, root: str = "/") -> dict:
    if (
        getattr(device, "key", None) != "legion_go_2"
        or _read_dmi(root, "sys_vendor").casefold() != "lenovo"
        or _read_dmi(root, "product_name").casefold() != "83n0"
    ):
        return {}
    return {
        "readback_settle_delays": (0.25, 0.50, 1.0, 2.0),
        "rearm_custom_on_unapplied_writes": True,
        "named_profile_owns_rails": True,
        "firmware_handoff_profile": "balanced",
        "low_battery_pins_rails": True,
    }


# Second SKU of the same board and chip: 83Q2 is an 83L3 (Z2 Go), 83Q3 an 83N6 (Z1 Extreme).
_LEGION_GO_S_83L3 = frozenset({"83l3", "83q2"})
_LEGION_GO_S_83N6 = frozenset({"83n6", "83q3"})


def lenovo_legion_firmware_attr_quirks(device, root: str = "/") -> dict:
    product_by_key = {
        "legion_go": {"83e1"},
        "legion_go_s": _LEGION_GO_S_83L3 | _LEGION_GO_S_83N6,
        "legion_go_2": {"83n0", "83n1"},
    }
    products = product_by_key.get(getattr(device, "key", None), set())
    if (
        _read_dmi(root, "sys_vendor").casefold() != "lenovo"
        or _read_dmi(root, "product_name").casefold() not in products
    ):
        return {}
    return {"probe_live_max_on_ac": True}


def is_legion_go_s_83n6(device, root: str = "/") -> bool:
    return (
        getattr(device, "key", None) == "legion_go_s"
        and _read_dmi(root, "sys_vendor").casefold() == "lenovo"
        and _read_dmi(root, "product_name").casefold() in _LEGION_GO_S_83N6
    )


def legion_go_s_83l3_firmware_attr_quirks(device, root: str = "/") -> dict:
    if (
        getattr(device, "key", None) != "legion_go_s"
        or _read_dmi(root, "sys_vendor").casefold() != "lenovo"
        or _read_dmi(root, "product_name").casefold() not in _LEGION_GO_S_83L3
    ):
        return {}
    return {
        "readback_settle_delays": (0.05, 0.10, 0.20, 0.40),
        "named_profile_owns_rails": True,
        "rearm_custom_on_ignored_writes": True,
        "firmware_fallback_rails": {"pl1": 30, "pl2": 15, "pl3": 20},
        "low_battery_pins_rails": True,
    }


def legion_go_s_83n6_rail_floors(device, root: str = "/") -> dict[str, int]:
    if is_legion_go_s_83n6(device, root):
        return {"pl2": 15, "pl3": 20}
    return {}


# 83N6 BIOS versions that take boost rails below 15/20 W in games. Any other BIOS keeps
# those floors there too.
_LEGION_GO_S_83N6_LOW_BOOST_BIOS = frozenset({"s0cn26ww", "s0cn27ww"})
# Publishes a 5 W minimum on every rail, but only S0CN27WW was measured holding it.
_LEGION_GO_S_83N6_UNPROVEN_LOW_BOOST_BIOS = frozenset({"s0cn26ww"})


def legion_go_s_83n6_boost_floors_menu_only(device, root: str = "/") -> bool:
    return (
        is_legion_go_s_83n6(device, root)
        and _read_dmi(root, "bios_version").casefold() in _LEGION_GO_S_83N6_LOW_BOOST_BIOS
    )


def legion_go_s_83n6_low_boost_unproven(device, root: str = "/") -> bool:
    return (
        is_legion_go_s_83n6(device, root)
        and _read_dmi(root, "bios_version").casefold()
        in _LEGION_GO_S_83N6_UNPROVEN_LOW_BOOST_BIOS
    )


def legion_go_s_83n6_firmware_attr_quirks(device, root: str = "/") -> dict:
    if not is_legion_go_s_83n6(device, root):
        return {}
    return {
        "cap_boost_to_active": True,
        "readback_settle_delays": (0.05, 0.10, 0.20, 0.40),
        "named_profile_owns_rails": True,
    }
