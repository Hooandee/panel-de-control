import os

import pytest

from device_registry import detect


# (product_name as it appears in /sys/class/dmi/id/product_name) -> expected key
KNOWN = {
    "Jupiter": "steam_deck_lcd",
    "Galileo": "steam_deck_oled",
    "ROG Ally RC71L_RC71L": "rog_ally",
    "ROG Ally X RC72LA_RC72LA": "rog_ally_x",
    "ROG Xbox Ally X RC73XA": "rog_xbox_ally_x",
    "83E1": "legion_go",
    "83L3": "legion_go_s",           # Legion Go S 8ARP1 (Z1 Extreme / Z2 Go)
    "83L30030US": "legion_go_s",     # 8ARP1 SteamOS SKU
    "83N6": "legion_go_s",           # Legion Go S 8APU1 (Ryzen Z2 Go, 2025)
    "83N6000MSB": "legion_go_s",     # 8APU1 full SKU
    "83N0": "legion_go_2",           # Legion Go 2 — must NOT collide with 83N6
    "83N1": "legion_go_2",           # Legion Go 2 with the Ryzen Z2 (non-Extreme)
    "Claw 8 AI+ A2VM": "msi_claw_8_ai_plus",
    "ROG Xbox Ally RC73YA_RC73YA": "rog_xbox_ally",
}


def _detect_dmi(tmp_path, product_name, sys_vendor, board_name=""):
    dmi = tmp_path / "sys/class/dmi/id"
    dmi.mkdir(parents=True, exist_ok=True)
    (dmi / "product_name").write_text(product_name)
    (dmi / "sys_vendor").write_text(sys_vendor)
    (dmi / "board_name").write_text(board_name)
    return detect(root=str(tmp_path))


def test_steam_machine_is_a_validated_desktop_without_false_cpu_watt_presets(tmp_path):
    prof = _detect_dmi(tmp_path, "Fremont", "Valve", "Fremont")
    assert prof.is_generic is False
    assert prof.experimental is True
    assert prof.desktop_mode is True
    assert prof.tdp_max == 30
    assert prof.tdp_presets == ()


def test_detects_each_known_device():
    for product, key in KNOWN.items():
        prof = detect(product_name=product)
        assert prof.key == key, f"{product!r} -> {prof.key} (expected {key})"


def test_intel_vs_amd_vendor():
    assert detect(product_name="Galileo").vendor == "amd"
    assert detect(product_name="Claw 8 AI+ A2VM").vendor == "intel"


def test_unknown_falls_back_to_generic_visibly():
    prof = detect(product_name="Some Random Laptop 9000")
    assert prof.key == "generic"
    assert prof.is_generic is True


def test_onexplayer_apex_is_recognised_experimental():
    prof = detect(product_name="ONEXPLAYER APEX")
    assert prof.key == "onexplayer_apex"
    assert prof.is_generic is False
    assert prof.experimental is True
    assert prof.vendor == "amd"
    assert (prof.tdp_min, prof.tdp_default, prof.tdp_max,
            prof.tdp_max_charger) == (5, 20, 55, 80)
    assert prof.charger_only_extra is True
    assert prof.cooler_max == 120
    assert prof.cooler_charger_only is True


def test_onexplayer_apex_matches_case_insensitively():
    prof = detect(product_name="OneXPlayer Apex 2025")
    assert prof.key == "onexplayer_apex"

def test_onexplayer_superx_is_recognised_with_safe_limits(tmp_path):
    profile = _detect_dmi(
        tmp_path, "ONEXPLAYER SUPER X", "ONE-NETBOOK", "ONEXPLAYER SUPER X"
    )

    assert profile.key == "onexplayer_superx"
    assert profile.experimental is True
    assert profile.tdp_min == 10
    assert profile.tdp_default == 30
    assert profile.tdp_max == 55
    assert profile.tdp_max_charger == 75
    assert profile.charger_only_extra is True
    assert profile.panel == "oled"
    assert profile.hdr is True


def test_new_experimental_profiles_require_exact_dmi(tmp_path):
    fixtures = (
        ("ZOTAC GAMING ZONE", "ZOTAC", "G0A1W", "zotac_gaming_zone"),
        ("ZOTAC GAMING ZONE", "zotac", "g1a1w", "zotac_gaming_zone"),
        ("ROG Flow Z13 GZ302EA_GZ302EA", "ASUSTeK COMPUTER INC.", "GZ302EA", "rog_flow_z13"),
        ("ONEXPLAYER F1", "ONE-NETBOOK", "ONEXPLAYER F1", "onexplayer_f1"),
        ("AYANEO 3", "AYANEO", "AYANEO 3", "ayaneo_3"),
    )
    for index, (product, vendor, board, key) in enumerate(fixtures):
        root = tmp_path / str(index)
        assert _detect_dmi(root, product, vendor, board).key == key


@pytest.mark.report(2011, 2019)
def test_verified_family_variants_do_not_depend_on_unstable_dmi_fields(tmp_path):
    fixtures = (
        ("Default string", "ZOTAC", "G0A1W", "zotac_gaming_zone"),
        ("GZ302EA-RU520WS", "ASUSTeK COMPUTER INC.", "GZ302EA", "rog_flow_z13"),
        ("ONEXPLAYER F1 EVA-01", "ONE-NETBOOK", "Default string", "onexplayer_f1"),
        ("ONEXPLAYER F1 EVA-02", "ONE-NETBOOK", "Default string", "onexplayer_f1"),
        ("ONEXPLAYER F1 OLED", "ONE-NETBOOK", "Default string", "onexplayer_f1"),
        ("G1617-02-L", "GPD", "Default string", "gpd_win_mini_2025"),
        ("G1638-01", "GPD", "G1638-01", "gpd_win_max_3"),
        ("G1618-04", "GPD", "G1618-04", "gpd_win_4"),
    )
    for index, (product, vendor, board, key) in enumerate(fixtures):
        root = tmp_path / f"variant-{index}"
        assert _detect_dmi(root, product, vendor, board).key == key


def test_new_profiles_reject_wrong_vendor_board_and_nearby_products(tmp_path):
    fixtures = (
        ("ONEXPLAYER SUPER X", "OTHER", "ONEXPLAYER SUPER X"),
        ("ZOTAC GAMING ZONE", "ZOTAC", "FUTURE-BOARD"),
        ("ROG Flow Z13 GZ302EA_GZ302EA", "ASUSTeK COMPUTER INC.", "OTHER"),
        ("AYANEO 3 Pro", "AYANEO", "AYANEO 3"),
        ("Fremont", "OTHER", "Fremont"),
        ("G1617-02-L", "OTHER", "G1617-02-L"),
        ("G1638-01", "OTHER", "G1638-01"),
    )
    for index, (product, vendor, board) in enumerate(fixtures):
        root = tmp_path / str(index)
        assert _detect_dmi(root, product, vendor, board).key == "generic"

    f1_pro = _detect_dmi(
        tmp_path / "f1pro", "ONEXPLAYER F1Pro", "ONE-NETBOOK", "ONEXPLAYER F1"
    )
    assert f1_pro.key == "onexplayer_f1pro"


def test_new_profiles_publish_defensive_power_ranges(tmp_path):
    fixtures = (
        ("ZOTAC GAMING ZONE", "ZOTAC", "G0A1W", (8, 15, 28, 28)),
        ("ROG Flow Z13 GZ302EA_GZ302EA", "ASUSTeK COMPUTER INC.", "GZ302EA", (5, 20, 54, 65)),
        ("ONEXPLAYER F1", "ONE-NETBOOK", "ONEXPLAYER F1", (15, 28, 30, 30)),
        ("AYANEO 3", "AYANEO", "AYANEO 3", (8, 15, 35, 35)),
    )
    for index, (product, vendor, board, limits) in enumerate(fixtures):
        profile = _detect_dmi(tmp_path / str(index), product, vendor, board)
        assert (
            profile.tdp_min,
            profile.tdp_default,
            profile.tdp_max,
            profile.tdp_max_charger,
        ) == limits
        assert profile.experimental is True


@pytest.mark.parametrize(
    "os_release",
    (
        'ID=bazzite\nPRETTY_NAME="Bazzite 43"\n',
        'ID=bazzite\nPRETTY_NAME="Bazzite 44"\n',
        'ID=steamos\nPRETTY_NAME="SteamOS Holo"\n',
        'ID=cachyos\nPRETTY_NAME="CachyOS"\n',
    ),
)
def test_new_machine_recognition_is_independent_of_linux_distribution(
    tmp_path,
    os_release,
):
    fixtures = (
        ("Fremont", "Valve", "Fremont", "steam_machine"),
        ("ONEXPLAYER SUPER X", "ONE-NETBOOK", "ONEXPLAYER SUPER X", "onexplayer_superx"),
        ("ZOTAC GAMING ZONE", "ZOTAC", "G0A1W", "zotac_gaming_zone"),
        ("ROG Flow Z13 GZ302EA_GZ302EA", "ASUSTeK COMPUTER INC.", "GZ302EA", "rog_flow_z13"),
        ("ONEXPLAYER F1", "ONE-NETBOOK", "ONEXPLAYER F1", "onexplayer_f1"),
        ("G1617-02", "GPD", "G1617-02", "gpd_win_mini_2025"),
        ("AYANEO 3", "AYANEO", "AYANEO 3", "ayaneo_3"),
    )
    for index, (product, vendor, board, key) in enumerate(fixtures):
        root = tmp_path / str(index)
        os_release_path = root / "etc/os-release"
        os_release_path.parent.mkdir(parents=True, exist_ok=True)
        os_release_path.write_text(os_release)

        profile = _detect_dmi(root, product, vendor, board)

        assert profile.key == key
        assert profile.is_generic is False
        assert profile.experimental is True


def test_aokzoe_a1x_is_recognised_experimental():
    prof = detect(product_name="AOKZOE A1X")
    assert prof.key == "aokzoe_a1x"
    assert prof.is_generic is False
    assert prof.experimental is True
    assert prof.vendor == "amd"
    assert prof.tdp_max == 30
    assert prof.tdp_presets == (12, 18, 30, 30)


def test_aokzoe_a1x_matches_case_insensitively():
    prof = detect(product_name="AOKZOE A1X Handheld")
    assert prof.key == "aokzoe_a1x"


def test_gpd_win_mini_2025_is_recognised_experimental(tmp_path):
    prof = _detect_dmi(tmp_path, "G1617-02", "GPD", "G1617-02")
    assert prof.key == "gpd_win_mini_2025"
    assert prof.is_generic is False
    assert prof.experimental is True
    assert prof.vendor == "amd"
    assert prof.tdp_min == 20
    assert prof.tdp_default == 20
    assert prof.tdp_max == 35
    assert prof.tdp_max_charger == 35
    assert prof.experimental_tdp_max_ac is None
    assert prof.tdp_presets == (20, 25, 30, 35)


def test_msi_claw_a8_is_recognised_experimental():
    prof = detect(product_name="Claw A8 BZ2EM")
    assert prof.key == "msi_claw_a8"
    assert prof.is_generic is False
    assert prof.experimental is True
    assert prof.vendor == "amd"
    assert prof.tdp_max == 35
    assert prof.tdp_presets == (10, 20, 33, 33)


def test_msi_claw_a8_is_not_the_intel_claw():
    assert detect(product_name="Claw A8 BZ2EM").key == "msi_claw_a8"
    assert detect(product_name="Claw 8 AI+ A2VM").key == "msi_claw_8_ai_plus"


def test_rog_xbox_ally_z2a_is_recognised_and_capped():
    prof = detect(product_name="ROG Xbox Ally RC73YA_RC73YA")
    assert prof.key == "rog_xbox_ally"
    assert prof.experimental is True
    assert prof.vendor == "amd"
    assert prof.tdp_max == 17
    assert prof.tdp_max_charger == 20
    assert prof.tdp_presets == (10, 15, 17, 20)


def test_rog_xbox_ally_x20_is_recognised_with_oled_hdr_120hz():
    prof = detect(product_name="ROG XBOX Ally X RC74XA RC74XA")
    assert prof.key == "rog_xbox_ally_x20"
    assert prof.display_name == "ROG Xbox Ally X20"
    assert prof.chip == "AMD Ryzen AI Z2 Extreme"
    assert prof.experimental is False
    assert prof.vendor == "amd"
    assert prof.panel == "oled"
    assert prof.hdr is True
    assert prof.display_refresh_hz == 120
    assert prof.tdp_min == 7
    assert prof.tdp_default == 17
    assert prof.tdp_max == 25
    assert prof.tdp_max_charger == 35
    assert prof.tdp_presets == (13, 17, 25, 30)


def test_rog_xbox_ally_z2a_is_not_the_x():
    assert detect(product_name="ROG Xbox Ally RC73YA_RC73YA").key == "rog_xbox_ally"
    assert detect(product_name="ROG Xbox Ally X RC73XA").key == "rog_xbox_ally_x"
    assert detect(product_name="ROG XBOX Ally X RC74XA RC74XA").key == "rog_xbox_ally_x20"


def test_onexplayer_f1pro_is_recognised_experimental():
    prof = detect(product_name="ONEXPLAYER F1Pro")
    assert prof.key == "onexplayer_f1pro"
    assert prof.experimental is True
    assert prof.tdp_max == 30
    assert prof.tdp_presets == (12, 18, 30, 30)


def test_gpd_win5_is_recognised_experimental():
    prof = detect(product_name="G1618-05")
    assert prof.key == "gpd_win5"
    assert prof.experimental is True
    assert prof.tdp_max == 55
    assert prof.tdp_presets == (15, 30, 50, 50)
    assert prof.cooler_max == 75  # cooler-attached ceiling (opt-in)


def test_only_win5_has_cooler_max():
    assert detect(product_name="G1619-05").cooler_max is None  # GPD Win Max 2
    assert detect(product_name="ONEXPLAYER F1Pro").cooler_max is None
    assert detect(product_name="ONEXPLAYER SUPER X").cooler_max is None
    assert detect(product_name="Some Random Laptop").cooler_max is None


def test_gpd_win_max_2_is_recognised_experimental():
    prof = detect(product_name="G1619-05")
    assert prof.key == "gpd_win_max_2"
    assert prof.experimental is True
    assert prof.tdp_max == 35


def test_known_devices_are_not_experimental():
    for product in ("Galileo", "ROG Ally X RC72LA_RC72LA", "83N0", "83N1", "Claw 8 AI+ A2VM"):
        assert detect(product_name=product).experimental is False


def test_generic_fallback_is_not_experimental():
    assert detect(product_name="Some Random Laptop 9000").experimental is False


def _mk_cpuinfo(root, vendor_id, model_name):
    os.makedirs(os.path.join(root, "proc"), exist_ok=True)
    with open(os.path.join(root, "proc", "cpuinfo"), "w") as f:
        f.write(f"vendor_id\t: {vendor_id}\nmodel name\t: {model_name}\n")


def test_generic_reads_real_vendor_and_chip_amd(tmp_path):
    root = str(tmp_path)
    _mk_cpuinfo(root, "AuthenticAMD", "AMD Ryzen Z2 Extreme w/ Radeon 890M")
    prof = detect(product_name="Unknown Handheld", root=root)
    assert prof.is_generic is True
    assert prof.vendor == "amd"
    assert "Ryzen Z2 Extreme" in prof.chip


def test_generic_reads_real_vendor_intel(tmp_path):
    root = str(tmp_path)
    _mk_cpuinfo(root, "GenuineIntel", "Intel Core Ultra 7 258V")
    prof = detect(product_name="Unknown Handheld", root=root)
    assert prof.is_generic is True
    assert prof.vendor == "intel"
    assert "Core Ultra" in prof.chip


def test_generic_defaults_to_amd_when_cpuinfo_absent(tmp_path):
    prof = detect(product_name="Unknown Handheld", root=str(tmp_path))
    assert prof.is_generic is True
    assert prof.vendor == "amd"


def test_generic_profile_ceiling_allows_modern_amd_range():
    # An unrecognised AMD handheld on the ryzenadj path has no firmware bounds to read,
    # so the generic profile ceiling IS the slider max. It must not strand a capable
    # handheld at 15 W — the category sustains ~30 W with active cooling.
    from device_profiles import GENERIC
    assert GENERIC.tdp_max >= 30
    assert GENERIC.tdp_max_charger >= 30


def test_ally_x_has_charger_boost():
    prof = detect(product_name="ROG Ally X RC72LA_RC72LA")
    assert prof.tdp_max == 25
    assert prof.tdp_max_charger == 30
    assert prof.tdp_max_charger > prof.tdp_max


def test_legion_go_s_reaches_firmware_ceilings():
    for name in ("83L3", "83N6"):
        prof = detect(product_name=name)
        assert prof.key == "legion_go_s"
        assert prof.tdp_max == 33          # sustained ceiling on battery
        assert prof.tdp_max_charger == 40  # extra reachable only on charger
        assert prof.charger_only_extra is True


def test_deck_has_no_charger_boost():
    prof = detect(product_name="Galileo")
    assert prof.tdp_max == 15
    assert prof.tdp_max_charger == prof.tdp_max  # no boost


def test_ally_family_curated_presets():
    for name in ("ROG Ally X RC72LA_RC72LA", "ROG Xbox Ally X RC73XA"):
        prof = detect(product_name=name)
        assert prof.tdp_presets == (13, 17, 25, 30)


def test_other_devices_have_no_curated_presets():
    assert detect(product_name="Galileo").tdp_presets == ()  # falls back to rail limits


def test_gpu_generation():
    from device_registry import gpu_generation
    assert gpu_generation("intel", "Intel Core Ultra 7 258V") == "intel"
    assert gpu_generation("amd", "AMD Sephiroth") == "rdna2"
    assert gpu_generation("amd", "AMD Van Gogh") == "rdna2"
    # Panel shows the real CPU model, which on Steam Deck is Valve's APU code, not the family name.
    assert gpu_generation("amd", "AMD Custom APU 0405") == "rdna2"
    assert gpu_generation("amd", "AMD Custom APU 0932") == "rdna2"
    assert gpu_generation("amd", "AMD Z1 Extreme") == "rdna3"
    assert gpu_generation("amd", "AMD Ryzen Z2 Go") == "rdna2"
    # Every handheld chip by its own name, not only the Extreme ones
    assert gpu_generation("amd", "AMD Ryzen Z1") == "rdna3"
    assert gpu_generation("amd", "AMD Ryzen Z2") == "rdna3"
    assert gpu_generation("amd", "AMD Ryzen Z2 Extreme") == "rdna35"
    assert gpu_generation("amd", "AMD Ryzen AI Z2 Extreme") == "rdna35"
    assert gpu_generation("amd", "AMD Ryzen Z2 A") == "rdna2"
    assert gpu_generation("amd", "AMD Ryzen 7 6800U with Radeon Graphics") == "rdna2"
    assert gpu_generation("amd", "AMD Ryzen 7 7735U") == "rdna2"
    assert gpu_generation("amd", "AMD Ryzen 7 7840U w/ Radeon 780M Graphics") == "rdna3"
    assert gpu_generation("amd", "AMD Ryzen 5 7640U") == "rdna3"
    assert gpu_generation("amd", "AMD Custom APU 1234") == "unknown"


def _card(root, index, vendor, device):
    folder = root / f"sys/class/drm/card{index}/device"
    folder.mkdir(parents=True)
    (folder / "vendor").write_text(vendor + "\n")
    (folder / "device").write_text(device + "\n")


@pytest.mark.parametrize(("vendor", "device", "expected"), [
    ("0x1002", "0x15bf", "rdna3"), ("0x1002", "0x1681", "rdna2"), ("0x1002", "0x150e", "rdna35"),
    ("0x1002", "0x7550", "rdna4"), ("0x1002", "0x9999", "rdna3"), ("0x8086", "0x64a0", "intel"),
])
def test_an_unnamed_chip_falls_back_to_its_gpu_pci_id(tmp_path, vendor, device, expected):
    from device_registry import gpu_generation
    _card(tmp_path, 0, vendor, device)
    assert gpu_generation("amd", "AMD Custom APU 1234", str(tmp_path)) == expected


@pytest.mark.parametrize("igpu", ["0x15bf", "0x150e", "0x1681"])
@pytest.mark.parametrize("discrete", ["0x7590", "0x7550"])
def test_a_radeon_rdna4_card_wins_over_an_igpu_listed_first(tmp_path, igpu, discrete):
    from device_registry import gpu_generation
    _card(tmp_path, 0, "0x1002", igpu)
    _card(tmp_path, 1, "0x1002", discrete)
    assert gpu_generation("amd", "AMD Custom APU 1234", str(tmp_path)) == "rdna4"


@pytest.mark.parametrize(("vendor", "device", "expected"), (
    ("0x8086", "0x64a0", True), ("0x8086", "0x56a0", True),
    ("0x8086", "0xe20b", True), ("0x8086", "0xb080", True),
    ("0x8086", "0xb082", True), ("0x8086", "0xb081", True),
    ("0x8086", "0x7d51", True), ("0x8086", "0xb090", False),
    ("0x8086", "0x6420", False), ("0x8086", "0x7d55", False),
    ("0x8086", "0x9a49", False), ("0x1002", "0x64a0", False),
))
def test_xemfg_requires_known_intel_arc_pci_id(vendor, device, expected):
    from device_registry import intel_arc_mfg

    assert intel_arc_mfg([{"card": "card0", "vendor": vendor, "device": device}]) is expected
    assert intel_arc_mfg([]) is False


def test_an_rdna4_card_beats_a_name_matched_apu_in_gpu_facts(tmp_path):
    from device_registry import gpu_facts
    _card(tmp_path, 0, "0x1002", "0x15bf")
    _card(tmp_path, 1, "0x1002", "0x7590")
    facts = gpu_facts("amd", "AMD Ryzen 7 7840HS", str(tmp_path))
    assert (facts["generation"], facts["source"]) == ("rdna4", "pci")


def test_a_steam_deck_stays_rdna2_without_a_discrete_card(tmp_path):
    from device_registry import gpu_facts
    _card(tmp_path, 0, "0x1002", "0x163f")
    assert gpu_facts("amd", "AMD Custom APU 0932", str(tmp_path))["generation"] == "rdna2"


def test_no_gpu_found_stays_unknown(tmp_path):
    from device_registry import gpu_generation
    assert gpu_generation("amd", "", str(tmp_path)) == "unknown"
    assert gpu_generation("amd", "AMD Ryzen AI Z2 Extreme") == "rdna35"
    assert gpu_generation("amd", "AMD Ryzen AI 9 HX 370") == "rdna35"
    assert gpu_generation("amd", "AMD Ryzen AI Max+ 395") == "rdna35"
    assert gpu_generation("amd", "AMD Ryzen Z2 A") == "rdna2"
    assert gpu_generation("amd", "Desconocido") == "unknown"


def test_onexplayer_x2_mini_pro_is_recognised_with_official_limits(tmp_path):
    profile = _detect_dmi(
        tmp_path, "ONEXPLAYER X2Mini PRO", "ONE-NETBOOK", "ONEXPLAYER X2Mini PRO"
    )

    assert profile.key == "onexplayer_x2_mini_pro"
    assert profile.is_generic is False
    assert profile.experimental is True
    assert (profile.tdp_min, profile.tdp_default, profile.tdp_max,
            profile.tdp_max_charger) == (6, 30, 55, 80)
    assert profile.charger_only_extra is True
    assert profile.cooler_max == 120
    assert profile.panel == "oled"
    assert profile.display_refresh_hz == 144


def test_onexplayer_3_is_recognised_as_intel(tmp_path):
    profile = _detect_dmi(tmp_path, "ONEXPLAYER 3", "ONE-NETBOOK", "ONEXPLAYER 3")

    assert profile.key == "onexplayer_3"
    assert profile.vendor == "intel"
    assert profile.experimental is True
    assert (profile.tdp_min, profile.tdp_default, profile.tdp_max,
            profile.tdp_max_charger) == (8, 20, 35, 35)
    assert profile.experimental_tdp_max_ac == 40
    assert profile.panel == "oled"
    assert profile.hdr is True
    assert profile.display_refresh_hz == 144


@pytest.mark.parametrize(
    ("product", "vendor", "board"),
    (
        ("ONEXPLAYER X2Mini PRO", "OTHER", "ONEXPLAYER X2Mini PRO"),
        ("ONEXPLAYER X2Mini", "ONE-NETBOOK", "ONEXPLAYER X2Mini"),
        ("ONEXPLAYER 3", "OTHER", "ONEXPLAYER 3"),
        ("ONEXPLAYER 3 PRO", "ONE-NETBOOK", "ONEXPLAYER 3 PRO"),
    ),
)
def test_new_onexplayer_profiles_require_exact_dmi(tmp_path, product, vendor, board):
    assert _detect_dmi(tmp_path, product, vendor, board).is_generic is True


def _mk_host(root, chassis, supplies=()):
    dmi = root / "sys/class/dmi/id"
    dmi.mkdir(parents=True, exist_ok=True)
    (dmi / "product_name").write_text("Z590\n")
    (dmi / "sys_vendor").write_text("INTEL\n")
    (dmi / "board_name").write_text("Z590\n")
    if chassis is not None:
        (dmi / "chassis_type").write_text(f"{chassis}\n")
    (root / "sys/class/power_supply").mkdir(parents=True, exist_ok=True)
    for name, kind, scope in supplies:
        supply = root / "sys/class/power_supply" / name
        supply.mkdir()
        (supply / "type").write_text(f"{kind}\n")
        if scope is not None:
            (supply / "scope").write_text(f"{scope}\n")
    return detect(root=str(root))


@pytest.mark.parametrize("chassis", ("3", "6", "7", "35", "1", "2"))
def test_batteryless_non_portable_host_is_a_firmware_owned_desktop(tmp_path, chassis):
    # Desktops whose only batteries belong to controllers.
    profile = _mk_host(tmp_path, chassis, supplies=(
        ("nintendo_switch_controller_battery_0003", "Battery", "Device"),
        ("hidpp_battery_0", "Battery", "Device"),
    ))

    assert profile.key == "desktop_pc"
    assert profile.is_generic is False
    assert profile.desktop_mode is True


@pytest.mark.parametrize(
    ("chassis", "supplies"),
    (
        ("3", (("BAT0", "Battery", None),)),
        ("3", (("BATT", "Battery", "System"),)),
        ("11", ()),
        ("9", ()),
        ("32", ()),
        (None, ()),
    ),
)
def test_hosts_that_may_be_portable_stay_generic(tmp_path, chassis, supplies):
    assert _mk_host(tmp_path, chassis, supplies).key == "generic"


def test_known_profiles_win_over_desktop_detection(tmp_path):
    dmi = tmp_path / "sys/class/dmi/id"
    dmi.mkdir(parents=True)
    for field, value in (("product_name", "Fremont"), ("sys_vendor", "Valve"),
                         ("board_name", "Fremont"), ("chassis_type", "3")):
        (dmi / field).write_text(value)
    (tmp_path / "sys/class/power_supply").mkdir(parents=True)
    assert detect(root=str(tmp_path)).key == "steam_machine"


def test_playstation_5_is_detected_by_exact_dmi(tmp_path):
    prof = _detect_dmi(tmp_path, "PlayStation 5", "Sony Interactive Entertainment")
    assert prof.key == "playstation_5"
    assert prof.display_name == "PlayStation 5"
    assert prof.is_generic is False
    assert prof.experimental is True
    assert prof.tdp_presets == ()


def test_playstation_5_name_from_another_vendor_stays_generic(tmp_path):
    assert _detect_dmi(tmp_path, "PlayStation 5", "OTHER").key == "generic"


@pytest.mark.parametrize(
    "product", ("Claw 8 EX AI+ CG3EM", "Claw 8 EX AI+ CG3EM Launch Pack")
)
def test_msi_claw_8_ex_is_recognised_by_board(tmp_path, product):
    profile = _detect_dmi(
        tmp_path, product, "Micro-Star International Co., Ltd.", "MS-1T91"
    )

    assert profile.key == "msi_claw_8_ex_ai_plus"
    assert profile.vendor == "intel"
    assert profile.experimental is True
    assert (profile.tdp_min, profile.tdp_default, profile.tdp_max,
            profile.tdp_max_charger) == (8, 17, 35, 35)


def test_msi_claw_8_ai_plus_a2vm_stays_on_its_profile(tmp_path):
    profile = _detect_dmi(
        tmp_path, "Claw 8 AI+ A2VM", "Micro-Star International Co., Ltd.", "MS-1T52"
    )

    assert profile.key == "msi_claw_8_ai_plus"


def test_reports_say_where_the_gpu_generation_came_from(tmp_path):
    from device_registry import gpu_facts
    _card(tmp_path, 0, "0x1002", "0x15c8")
    assert gpu_facts("amd", "AMD Ryzen Z1", str(tmp_path)) == {
        "generation": "rdna3", "source": "name", "pci": [{"card": "card0", "vendor": "0x1002", "device": "0x15c8"}]}
    assert gpu_facts("amd", "AMD Custom APU 1234", str(tmp_path))["source"] == "pci"
    assert gpu_facts("amd", "AMD Custom APU 1234", str(tmp_path / "none")) == {"generation": "unknown", "source": "unknown", "pci": []}


@pytest.mark.parametrize("vendor, product, key", (
    ("Acer", "Predator PA08-I51", "acer_predator_atlas_8"),
    ("Acer", "Predator PH315-53", "generic"),
))
def test_predator_atlas_8_is_recognised_by_its_exact_model(tmp_path, vendor, product, key):
    dmi = tmp_path / "sys/class/dmi/id"
    dmi.mkdir(parents=True)
    (dmi / "sys_vendor").write_text(f"{vendor}\n")
    (dmi / "product_name").write_text(f"{product}\n")
    (dmi / "chassis_type").write_text("10\n")
    assert detect(root=str(tmp_path)).key == key
