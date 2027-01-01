import os

from battery.charge_limit import (
    ChargeTypesLimit,
    LenovoConservationMode,
    NullChargeLimit,
    SteamDeckChargeLimit,
    SysfsChargeLimit,
    select_charge_limit,
)


def _mk_conservation(root, value="0"):
    d = os.path.join(root, "sys/devices/pci0000:00/PNP0C09:00/VPC2004:00")
    os.makedirs(d, exist_ok=True)
    os.makedirs(os.path.join(root, "sys/bus/acpi/devices/VPC2004:00"), exist_ok=True)
    p = os.path.join(d, "conservation_mode")
    with open(p, "w") as f:
        f.write(value)
    return p


def _mk_bat(root, with_threshold=True, value="100"):
    d = os.path.join(root, "sys/class/power_supply", "BAT0")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "type"), "w") as f:
        f.write("Battery")
    if with_threshold:
        with open(os.path.join(d, "charge_control_end_threshold"), "w") as f:
            f.write(value)
    return d


def _mk_deck_hwmon(root, idx=3, value="0"):
    d = os.path.join(root, "sys/class/hwmon", f"hwmon{idx}")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "name"), "w") as f:
        f.write("steamdeck_hwmon")
    with open(os.path.join(d, "max_battery_charge_level"), "w") as f:
        f.write(value)
    return d


def test_unsupported_when_no_threshold_file(tmp_path):
    _mk_bat(str(tmp_path), with_threshold=False)
    cl = SysfsChargeLimit(root=str(tmp_path))
    assert cl.supported is False
    assert cl.get() is None


def test_reads_current_threshold(tmp_path):
    _mk_bat(str(tmp_path), value="80")
    cl = SysfsChargeLimit(root=str(tmp_path))
    assert cl.supported is True
    assert cl.get() == 80


def test_set_writes_and_readback_confirms(tmp_path):
    d = _mk_bat(str(tmp_path), value="100")
    cl = SysfsChargeLimit(root=str(tmp_path))
    assert cl.set(80) is True
    assert cl.get() == 80
    with open(os.path.join(d, "charge_control_end_threshold")) as f:
        assert f.read().strip() == "80"


def test_set_clamps_to_range(tmp_path):
    _mk_bat(str(tmp_path))
    cl = SysfsChargeLimit(root=str(tmp_path))
    lo, hi = cl.range()
    cl.set(hi + 50)
    assert cl.get() == hi
    cl.set(lo - 50)
    assert cl.get() == lo


def test_sysfs_disable_writes_max(tmp_path):
    _mk_bat(str(tmp_path), value="80")
    cl = SysfsChargeLimit(root=str(tmp_path))
    assert cl.disable() is True
    assert cl.get() == 100  # 100 = no cap on ASUS/Lenovo


def test_null_backend_is_unsupported():
    cl = NullChargeLimit()
    assert cl.supported is False
    assert cl.get() is None
    assert cl.set(80) is False
    assert cl.disable() is False


# --- Steam Deck (max_battery_charge_level; 0 = no cap) ---

def test_deck_reads_and_sets_level(tmp_path):
    _mk_deck_hwmon(str(tmp_path), value="0")
    cl = SteamDeckChargeLimit(root=str(tmp_path))
    assert cl.supported is True
    assert cl.get() == 0
    assert cl.set(80) is True
    assert cl.get() == 80


def test_deck_disable_writes_zero(tmp_path):
    _mk_deck_hwmon(str(tmp_path), value="80")
    cl = SteamDeckChargeLimit(root=str(tmp_path))
    assert cl.disable() is True
    assert cl.get() == 0  # 0 = no cap on the Deck


def test_deck_unsupported_without_chip(tmp_path):
    cl = SteamDeckChargeLimit(root=str(tmp_path))
    assert cl.supported is False


def test_select_returns_null_when_absent(tmp_path):
    _mk_bat(str(tmp_path), with_threshold=False)

    class Dev:
        key = "rog_ally_x"

    cl = select_charge_limit(Dev(), root=str(tmp_path))
    assert cl.supported is False


def test_select_returns_sysfs_for_asus(tmp_path):
    _mk_bat(str(tmp_path), value="90")

    class Dev:
        key = "rog_ally_x"

    cl = select_charge_limit(Dev(), root=str(tmp_path))
    assert isinstance(cl, SysfsChargeLimit)
    assert cl.get() == 90


# --- Lenovo conservation mode (boolean, fixed cap, not adjustable) ---

def test_lenovo_conservation_is_boolean_toggle(tmp_path):
    _mk_conservation(str(tmp_path), value="0")
    cl = LenovoConservationMode(root=str(tmp_path))
    assert cl.supported is True
    assert cl.adjustable is False
    assert cl.get() is None  # no known percent read from sysfs
    assert cl.fixed_percent is None
    assert cl.set(80) is True  # percent ignored -> writes 1 (on)
    assert cl.disable() is True


def test_charge_limit_backend_names_are_stable(tmp_path):
    _mk_bat(str(tmp_path), value="80")
    _mk_deck_hwmon(str(tmp_path), value="0")
    _mk_conservation(str(tmp_path), value="0")

    assert NullChargeLimit().name == "unsupported"
    assert SysfsChargeLimit(root=str(tmp_path)).name == "sysfs-threshold"
    assert SteamDeckChargeLimit(root=str(tmp_path)).name == "steamdeck-hwmon"
    assert LenovoConservationMode(root=str(tmp_path)).name == "lenovo-conservation"


def test_lenovo_conservation_unsupported_without_file(tmp_path):
    cl = LenovoConservationMode(root=str(tmp_path))
    assert cl.supported is False


def test_lenovo_conservation_skips_the_device_walk_without_lenovo_acpi(tmp_path, monkeypatch):
    import battery.charge_limit as charge_limit

    walked = []
    real_glob = charge_limit.glob.glob
    monkeypatch.setattr(
        charge_limit.glob,
        "glob",
        lambda pattern, *a, **k: walked.append(pattern) or real_glob(pattern, *a, **k),
    )
    cl = LenovoConservationMode(root=str(tmp_path))
    assert cl.supported is False
    assert not any("sys/devices" in pattern for pattern in walked)


def test_select_stops_at_the_first_supported_backend(tmp_path, monkeypatch):
    import battery.charge_limit as charge_limit

    _mk_bat(str(tmp_path), value="80")
    _mk_conservation(str(tmp_path), value="0")
    built = []
    monkeypatch.setattr(
        charge_limit.LenovoConservationMode,
        "__init__",
        lambda self, root="/": built.append(root) or None,
    )
    cl = select_charge_limit(_Generic(), root=str(tmp_path))
    assert isinstance(cl, SysfsChargeLimit)
    assert built == []


def test_lenovo_conservation_found_via_acpi_flat_path(tmp_path):
    # The stable flat ACPI location (no recursive /sys/devices walk).
    d = os.path.join(str(tmp_path), "sys/bus/acpi/devices/VPC2004:00")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "conservation_mode"), "w") as f:
        f.write("1")
    cl = LenovoConservationMode(root=str(tmp_path))
    assert cl.supported is True
    assert cl.disable() is True


def test_sysfs_is_adjustable(tmp_path):
    _mk_bat(str(tmp_path), value="80")
    assert SysfsChargeLimit(root=str(tmp_path)).adjustable is True


def test_select_legion_falls_back_to_conservation(tmp_path):
    # No standard threshold present, only conservation_mode.
    _mk_conservation(str(tmp_path), value="0")

    class Dev:
        key = "legion_go_2"

    cl = select_charge_limit(Dev(), root=str(tmp_path))
    assert isinstance(cl, LenovoConservationMode)
    assert cl.adjustable is False


def test_select_returns_deck_backend_for_deck(tmp_path):
    _mk_deck_hwmon(str(tmp_path), value="0")

    class Dev:
        key = "steam_deck_oled"

    cl = select_charge_limit(Dev(), root=str(tmp_path))
    assert isinstance(cl, SteamDeckChargeLimit)
    assert cl.supported is True


def test_fremont_never_claims_accessory_or_steamdeck_charge_controls(tmp_path):
    _mk_bat(str(tmp_path), value="80")
    _mk_deck_hwmon(str(tmp_path), value="70")

    class Fremont:
        key = "steam_machine"

    cl = select_charge_limit(Fremont(), root=str(tmp_path))
    assert isinstance(cl, NullChargeLimit)
    assert cl.supported is False


class _ZotacZone:
    key = "zotac_gaming_zone"


def test_bazzite_43_zotac_without_standard_threshold_is_honestly_unsupported(tmp_path):
    _mk_deck_hwmon(str(tmp_path), value="70")
    _mk_conservation(str(tmp_path), value="0")

    cl = select_charge_limit(_ZotacZone(), root=str(tmp_path))

    assert isinstance(cl, NullChargeLimit)


def test_bazzite_44_zotac_adopts_standard_kernel_threshold_when_present(tmp_path):
    _mk_bat(str(tmp_path), value="85")

    cl = select_charge_limit(_ZotacZone(), root=str(tmp_path))

    assert isinstance(cl, SysfsChargeLimit)
    assert cl.set(80) is True
    assert cl.get() == 80


class _Generic:
    key = "generic"


def test_select_generic_uses_standard_threshold(tmp_path):
    _mk_bat(str(tmp_path), value="85")
    cl = select_charge_limit(_Generic(), root=str(tmp_path))
    assert isinstance(cl, SysfsChargeLimit)
    assert cl.get() == 85


def test_select_generic_finds_conservation_mode(tmp_path):
    _mk_conservation(str(tmp_path), value="0")
    cl = select_charge_limit(_Generic(), root=str(tmp_path))
    assert isinstance(cl, LenovoConservationMode)


def test_select_generic_finds_deck_level(tmp_path):
    _mk_deck_hwmon(str(tmp_path), value="0")
    cl = select_charge_limit(_Generic(), root=str(tmp_path))
    assert isinstance(cl, SteamDeckChargeLimit)


class _OxpApex:
    key = "onexplayer_apex"


def test_select_oxp_unsupported_without_known_node(tmp_path):
    # No known/safe charge-limit node on this device -> honestly unsupported.
    cl = select_charge_limit(_OxpApex(), root=str(tmp_path))
    assert cl.supported is False


def test_select_oxp_uses_standard_threshold_if_present(tmp_path):
    # If the kernel does expose the standard threshold, the generic path catches it.
    _mk_bat(str(tmp_path), value="85")
    cl = select_charge_limit(_OxpApex(), root=str(tmp_path))
    assert isinstance(cl, SysfsChargeLimit)
    assert cl.get() == 85


def _qcom_battery(tmp_path, value="0"):
    import os

    bat = tmp_path / "sys/class/power_supply/battery"
    bat.mkdir(parents=True)
    (bat / "charge_control_end_threshold").write_text(value + "\n")
    (bat / "uevent").write_text("DEVTYPE=power_supply\nOF_NAME=pmic-glink\nOF_COMPATIBLE_0=qcom,sm8550-pmic-glink\n")
    return str(tmp_path), os.path.join(str(bat), "charge_control_end_threshold")


def test_qcom_reports_no_limit_as_zero_and_disable_is_a_no_op(tmp_path):
    from types import SimpleNamespace

    from battery.charge_limit import select_charge_limit

    root, _ = _qcom_battery(tmp_path)
    backend = select_charge_limit(SimpleNamespace(key="ayn_thor", arch="arm"), root=root)
    assert backend.name == "qcom-battmgr"
    assert backend.disable() is True


def test_qcom_firmware_that_ignores_the_limit_turns_the_feature_off(tmp_path, monkeypatch):
    import battery.charge_limit as charge_limit

    root, _ = _qcom_battery(tmp_path)
    monkeypatch.setattr(charge_limit, "write_str", lambda path, value: True)
    backend = charge_limit.QcomBattmgrChargeLimit(root)
    assert backend.supported is True
    assert backend.set(80) is False
    assert backend.supported is True
    assert backend.set(80) is False
    assert backend.supported is False


def test_qcom_range_matches_the_driver_clamp(tmp_path):
    import battery.charge_limit as charge_limit

    root, path = _qcom_battery(tmp_path)
    backend = charge_limit.QcomBattmgrChargeLimit(root)
    assert backend.range() == (55, 100)
    assert backend.set(30) is True
    assert backend.get() == 55


def test_qcom_firmware_that_applies_the_limit_keeps_it(tmp_path):
    import battery.charge_limit as charge_limit

    root, path = _qcom_battery(tmp_path)
    backend = charge_limit.QcomBattmgrChargeLimit(root)
    assert backend.set(80) is True
    assert backend.get() == 80
    assert backend.supported is True


def test_non_qualcomm_arm_keeps_the_standard_threshold(tmp_path):
    from types import SimpleNamespace

    from battery.charge_limit import select_charge_limit

    bat = tmp_path / "sys/class/power_supply/BAT0"
    bat.mkdir(parents=True)
    (bat / "charge_control_end_threshold").write_text("100\n")
    (bat / "uevent").write_text("POWER_SUPPLY_NAME=BAT0\n")
    backend = select_charge_limit(SimpleNamespace(key="generic_arm", arch="arm"), root=str(tmp_path))
    assert backend.name == "sysfs-threshold"


def test_qcom_disable_also_lifts_the_resume_threshold(tmp_path):
    import battery.charge_limit as charge_limit

    root, path = _qcom_battery(tmp_path, value="60")
    start = tmp_path / "sys/class/power_supply/battery/charge_control_start_threshold"
    start.write_text("55\n")
    backend = charge_limit.QcomBattmgrChargeLimit(root)
    assert backend.disable() is True
    assert backend.get() == 100
    assert start.read_text().strip() == "95"


def test_qcom_disable_repairs_a_low_resume_threshold_left_at_full(tmp_path):
    import battery.charge_limit as charge_limit

    root, _ = _qcom_battery(tmp_path, value="100")
    start = tmp_path / "sys/class/power_supply/battery/charge_control_start_threshold"
    start.write_text("55\n")
    assert charge_limit.QcomBattmgrChargeLimit(root).disable() is True
    assert start.read_text().strip() == "95"


def test_qcom_full_charge_to_100_also_lifts_the_resume_threshold(tmp_path):
    import battery.charge_limit as charge_limit

    root, _ = _qcom_battery(tmp_path, value="80")
    start = tmp_path / "sys/class/power_supply/battery/charge_control_start_threshold"
    start.write_text("75\n")
    backend = charge_limit.QcomBattmgrChargeLimit(root)
    assert backend.set(100) is True
    assert start.read_text().strip() == "95"
    assert backend.set(80) is True
    assert start.read_text().strip() == "95"


# --- Kernel charge_types ---

def _mk_charge_types(root, value="[Standard] Long_Life", name="BATT"):
    d = os.path.join(root, "sys/class/power_supply", name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "type"), "w") as f:
        f.write("Battery")
    p = os.path.join(d, "charge_types")
    with open(p, "w") as f:
        f.write(value)
    return p


class _Go1:
    key = "legion_go"


def test_select_legion_go_uses_charge_types_long_life(tmp_path):
    _mk_charge_types(str(tmp_path))
    cl = select_charge_limit(_Go1(), root=str(tmp_path))
    assert isinstance(cl, ChargeTypesLimit)
    assert cl.supported is True
    assert cl.adjustable is False
    assert cl.name == "charge-types"


def test_charge_types_set_writes_long_life_and_confirms(tmp_path):
    p = _mk_charge_types(str(tmp_path))
    cl = ChargeTypesLimit(root=str(tmp_path))
    assert cl.set(80) is True
    assert open(p).read() == "Long_Life"
    assert cl.active() == "Long_Life"


def test_charge_types_disable_restores_standard(tmp_path):
    p = _mk_charge_types(str(tmp_path), value="Standard [Long_Life]")
    cl = ChargeTypesLimit(root=str(tmp_path))
    assert cl.active() == "Long_Life"
    assert cl.disable() is True
    assert open(p).read() == "Standard"


def test_charge_types_without_long_life_is_unsupported(tmp_path):
    _mk_charge_types(str(tmp_path), value="[Fast] Standard")
    assert ChargeTypesLimit(root=str(tmp_path)).supported is False


def test_charge_types_set_fails_when_firmware_keeps_standard(tmp_path, monkeypatch):
    _mk_charge_types(str(tmp_path))
    import battery.charge_limit as charge_limit

    cl = ChargeTypesLimit(root=str(tmp_path))
    monkeypatch.setattr(charge_limit, "write_str", lambda path, value: True)
    assert cl.set(80) is False


def test_standard_threshold_still_wins_over_charge_types(tmp_path):
    _mk_bat(str(tmp_path), value="80")
    _mk_charge_types(str(tmp_path))
    assert isinstance(select_charge_limit(_Go1(), root=str(tmp_path)), SysfsChargeLimit)


def test_unrecognised_machine_uses_charge_types(tmp_path):
    p = _mk_charge_types(str(tmp_path), name="BAT1")
    cl = select_charge_limit(_Generic(), root=str(tmp_path))
    assert cl.supported and cl.set(80) and open(p).read() == "Long_Life"


def test_charge_types_of_a_controller_battery_is_left_alone(tmp_path):
    p = _mk_charge_types(str(tmp_path), name="ps-controller-battery")
    with open(os.path.join(os.path.dirname(p), "scope"), "w") as f:
        f.write("Device")
    assert select_charge_limit(_Generic(), root=str(tmp_path)).supported is False


def test_charge_types_active_is_cached_and_invalidated_on_write(tmp_path):
    path = _mk_charge_types(str(tmp_path), "[Standard] Long_Life")
    now = [0.0]
    backend = ChargeTypesLimit(root=str(tmp_path), clock=lambda: now[0])
    assert backend.active() == "Standard"
    with open(path, "w") as f:
        f.write("Standard [Long_Life]")
    now[0] = 10.0
    assert backend.active() == "Standard"  # served from the cache
    now[0] = 31.0
    assert backend.active() == "Long_Life"  # TTL expired
    with open(path, "w") as f:
        f.write("[Standard] Long_Life")
    assert backend.disable() is True  # a write drops the cache
    assert backend.active() == "Standard"


def test_charge_types_read_straddling_a_write_is_not_cached(tmp_path, monkeypatch):
    # A slow poll that started before the limit was written must not leave the old mode cached.
    p = _mk_charge_types(str(tmp_path), value="[Standard] Long_Life")
    cl = ChargeTypesLimit(root=str(tmp_path))
    import battery.charge_limit as module
    real_read = module.read_str

    fired = []

    def slow_read(path):
        value = real_read(path)
        if not fired:
            fired.append(True)
            cl.set(80)  # the write lands while this read is still in flight
        return value

    monkeypatch.setattr(module, "read_str", slow_read)
    assert cl.active() == "Standard"
    monkeypatch.setattr(module, "read_str", real_read)
    assert open(p).read() == "Long_Life"
    assert cl.active() == "Long_Life"



def test_the_fixed_cap_has_a_percentage_only_where_it_is_known(tmp_path):
    _mk_charge_types(str(tmp_path))
    dmi = tmp_path / "sys/class/dmi/id"
    dmi.mkdir(parents=True)

    def cap(device, vendor):
        (dmi / "sys_vendor").write_text(vendor)
        return select_charge_limit(device, root=str(tmp_path)).fixed_percent

    assert cap(_Generic(), "Acer") == 80
    assert cap(_Go1(), "LENOVO") == 80
    assert cap(_Generic(), "LENOVO") is None  # IdeaPads stop anywhere from 60 to 80 %
    assert cap(_Generic(), "Unknown") is None
