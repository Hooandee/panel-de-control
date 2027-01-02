import os
import shutil

import pytest

from device_profiles import DEVICE_TABLE
from tdp.factory import select_backend
from tdp.firmware_attr import FirmwareAttrBackend
from tdp.reconcile import build_targets


_NO_RYZENADJ = lambda: None  # noqa: E731
_LEGACY = "sys/devices/platform/asus-nb-wmi"
_ARMOURY = "sys/class/firmware-attributes/asus-armoury/attributes"


def _p(key):
    return next(x for x in DEVICE_TABLE if x.key == key)


def _mk_dmi(root, vendor, product, board):
    base = os.path.join(root, "sys/class/dmi/id")
    os.makedirs(base, exist_ok=True)
    for name, value in (
        ("sys_vendor", vendor),
        ("product_name", product),
        ("board_name", board),
    ):
        with open(os.path.join(base, name), "w") as handle:
            handle.write(value)


def _mk_legacy(root, watts=17):
    base = os.path.join(root, _LEGACY)
    os.makedirs(base, exist_ok=True)
    for name in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_fppt"):
        with open(os.path.join(base, name), "w") as handle:
            handle.write(str(watts))


def _mk_armoury_without_limits(root):
    # #1012: Anatase 7.2.7 has no RC74XA power_limits entry; asus-armoury still
    # registers the ppt attributes but none of their values can be read.
    for attr in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"):
        for name in ("current_value", "min_value", "max_value"):
            # Present but unreadable: a directory makes open() fail like the kernel does.
            os.makedirs(os.path.join(root, _ARMOURY, attr, name), exist_ok=True)


def _mk_armoury_with_limits(root, mins=(7, 13, 19), maxes=(35, 45, 55), current=17):
    for attr, mn, mx in zip(
        ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"), mins, maxes
    ):
        base = os.path.join(root, _ARMOURY, attr)
        os.makedirs(base, exist_ok=True)
        for name, value in (
            ("current_value", current),
            ("min_value", mn),
            ("max_value", mx),
        ):
            with open(os.path.join(base, name), "w") as handle:
                handle.write(str(value))


def _read_legacy(root):
    out = {}
    for rail, name in (
        ("pl1", "ppt_pl1_spl"),
        ("pl2", "ppt_pl2_sppt"),
        ("pl3", "ppt_fppt"),
    ):
        with open(os.path.join(root, _LEGACY, name)) as handle:
            out[rail] = int(handle.read().strip())
    return out


def _rc74xa(root):
    _mk_dmi(root, "ASUS", "ROG XBOX Ally X RC74XA RC74XA", "RC74XA")


def _select(root, key="rog_xbox_ally_x20"):
    return select_backend(_p(key), root=root, ryzenadj_resolve=_NO_RYZENADJ)


def test_xbox_ally_x20_legacy_fallback_keeps_firmware_rail_minimums(tmp_path):
    root = str(tmp_path)
    _rc74xa(root)
    _mk_armoury_without_limits(root)
    _mk_legacy(root)
    _mk_asus_wmi_profile(root)

    backend = _select(root)
    result = backend.set_levels(17, 17, 17, ac=False)

    assert backend.name == "asus-nb-wmi"
    assert result.ok is True
    assert backend.hidden_overshoot_guard is True
    assert _read_legacy(root) == {"pl1": 17, "pl2": 17, "pl3": 19}
    limits = backend.level_limits()
    assert (limits["pl1"]["min"], limits["pl2"]["min"], limits["pl3"]["min"]) == (7, 13, 19)


def test_raised_boost_rails_read_as_a_boost_floor_not_a_device_minimum(tmp_path):
    root = str(tmp_path)
    _rc74xa(root)
    _mk_armoury_without_limits(root)
    _mk_legacy(root)
    backend = _select(root)

    targets = build_targets(
        {"pl1": 17, "pl2": 17, "pl3": 17},
        backend.level_limits(),
        backend.observe(),
    )

    assert targets.target == {"pl1": 17, "pl2": 17, "pl3": 19}
    assert targets.reasons == {"pl3": "safe_min"}


def test_xbox_ally_x20_legacy_fallback_lifts_low_requests_to_minimums(tmp_path):
    root = str(tmp_path)
    _rc74xa(root)
    _mk_armoury_without_limits(root)
    _mk_legacy(root)
    _mk_asus_wmi_profile(root)

    backend = _select(root)

    assert backend.set_tdp(7, ac=False).ok is True
    assert _read_legacy(root) == {"pl1": 7, "pl2": 13, "pl3": 19}


def test_xbox_ally_x_legacy_fallback_reports_kernel_without_power_limits(tmp_path):
    root = str(tmp_path)
    _rc74xa(root)
    _mk_armoury_without_limits(root)
    _mk_legacy(root)

    backend = _select(root)

    assert backend.kernel_power_limits_missing is True
    assert backend.diagnostics()["kernel_power_limits_missing"] is True


def test_legacy_only_kernel_is_not_reported_as_missing_power_limits(tmp_path):
    root = str(tmp_path)
    _mk_dmi(root, "ASUSTeK COMPUTER INC.", "ROG Ally RC71L_RC71L", "RC71L")
    _mk_legacy(root, watts=15)

    backend = _select(root, "rog_ally")

    assert backend.name == "asus-nb-wmi"
    assert backend.kernel_power_limits_missing is False


def test_other_ally_models_keep_their_legacy_rails_unchanged(tmp_path):
    root = str(tmp_path)
    _mk_dmi(root, "ASUSTeK COMPUTER INC.", "ROG Ally RC71L_RC71L", "RC71L")
    _mk_armoury_without_limits(root)
    _mk_legacy(root, watts=15)

    backend = _select(root, "rog_ally")
    backend.set_tdp(7, ac=False)

    assert _read_legacy(root) == {"pl1": 7, "pl2": 7, "pl3": 7}
    assert backend.hidden_overshoot_guard is False
    limits = backend.level_limits()
    assert {limits[rail]["min"] for rail in limits} == {7}


@pytest.mark.parametrize(
    ("board", "product"),
    (
        ("RC73XA", "ROG Xbox Ally X RC73XA_RC73XA"),
        ("RC75XA", "ROG XBOX Ally X RC75XA RC75XA"),
    ),
)
def test_other_xbox_ally_x_boards_keep_legacy_rails(tmp_path, board, product):
    root = str(tmp_path)
    _mk_dmi(root, "ASUS", product, board)
    _mk_armoury_without_limits(root)
    _mk_legacy(root)

    backend = _select(root, "rog_xbox_ally_x")
    backend.set_tdp(7, ac=False)

    assert _read_legacy(root) == {"pl1": 7, "pl2": 7, "pl3": 7}
    assert backend.hidden_overshoot_guard is False
    assert backend.thermal_policy_reassert is False


def test_kernel_with_rc74xa_power_limits_moves_to_asus_armoury(tmp_path):
    root = str(tmp_path)
    _rc74xa(root)
    _mk_armoury_with_limits(root)
    _mk_legacy(root)

    backend = _select(root)

    assert backend.name == "firmware-attr:asus-armoury"
    assert getattr(backend, "kernel_power_limits_missing", False) is False


def _mk_thermal_policy(root, value=0):
    path = os.path.join(root, _LEGACY, "throttle_thermal_policy")
    with open(path, "w") as handle:
        handle.write(f"{value}\n")
    return path


def test_xbox_ally_x20_legacy_fallback_rewrites_the_same_thermal_policy(tmp_path):
    root = str(tmp_path)
    _rc74xa(root)
    _mk_armoury_without_limits(root)
    _mk_legacy(root)
    path = _mk_thermal_policy(root, 1)

    backend = _select(root)

    assert backend.thermal_policy_reassert is True
    assert backend.read_thermal_policy() == 1
    assert backend.reassert_thermal_policy() == {"ok": True, "policy": 1, "readback": 1}
    with open(path) as handle:
        assert handle.read().strip() == "1"


def test_thermal_policy_step_needs_the_node_and_the_board(tmp_path):
    no_node = str(tmp_path / "no-node")
    _rc74xa(no_node)
    _mk_armoury_without_limits(no_node)
    _mk_legacy(no_node)

    other = str(tmp_path / "other")
    _mk_dmi(other, "ASUSTeK COMPUTER INC.", "ROG Ally RC71L_RC71L", "RC71L")
    _mk_legacy(other, watts=15)
    _mk_thermal_policy(other)

    assert _select(no_node).thermal_policy_reassert is False
    assert _select(no_node).reassert_thermal_policy()["ok"] is False
    assert _select(other, "rog_ally").thermal_policy_reassert is False


def _rc73ya(root):
    _mk_dmi(root, "ASUSTeK COMPUTER INC.", "ROG Xbox Ally RC73YA_RC73YA", "RC73YA")


def test_xbox_ally_z2a_legacy_fallback_watches_real_power_without_inventing_floors(tmp_path):
    root = str(tmp_path)
    _rc73ya(root)
    _mk_armoury_without_limits(root)
    _mk_legacy(root)
    _mk_thermal_policy(root, 1)

    backend = _select(root, "rog_xbox_ally")
    backend.set_tdp(7, ac=False)

    assert backend.name == "asus-nb-wmi"
    assert backend.hidden_overshoot_guard is True
    assert backend.thermal_policy_reassert is True
    assert backend.diagnostics()["overshoot_guard"] is True
    assert _read_legacy(root) == {"pl1": 7, "pl2": 7, "pl3": 7}
    assert "rail_floors" not in backend.diagnostics()


def _mk_amdgpu_ppt(root):
    """#1469: rails of the reporting RC73YA, at the 20 W they kept while Panel asked for 11."""
    base = os.path.join(root, "sys/class/hwmon/hwmon6")
    os.makedirs(base)
    for name, value in (
        ("name", "amdgpu"),
        ("power1_label", "slowPPT"), ("power1_cap", "20000000"),
        ("power1_cap_min", "0"), ("power1_cap_max", "29000000"),
        ("power2_label", "fastPPT"), ("power2_cap", "20000000"),
        ("power2_cap_min", "0"), ("power2_cap_max", "30000000"),
    ):
        with open(os.path.join(base, name), "w") as handle:
            handle.write(value)

    def caps():
        out = []
        for name in ("power1_cap", "power2_cap"):
            with open(os.path.join(base, name)) as handle:
                out.append(int(handle.read()) / 1_000_000)
        return tuple(out)

    return caps


@pytest.mark.report(1469)
def test_xbox_ally_z2a_limits_the_chip_instead_of_the_rails_its_firmware_ignores(tmp_path):
    root = str(tmp_path)
    _rc73ya(root)
    _mk_armoury_without_limits(root)
    _mk_legacy(root)
    _mk_thermal_policy(root, 0)
    caps = _mk_amdgpu_ppt(root)

    backend = _select(root, "rog_xbox_ally")

    assert backend.auto_tdp_safe and backend.hidden_overshoot_guard
    assert not backend.kernel_power_limits_missing
    assert backend.set_levels(11, 11, 11, ac=False).ok
    assert caps() == (11, 11)
    assert backend.read_applied() == 11
    assert backend.set_levels(15, 18, 22, ac=False).ok
    assert caps() == (15, 22)
    assert backend.set_levels(40, 40, 40, ac=True).ok
    assert caps() == (29, 29)
    assert backend.manual_write_max_ac == 29
    assert _read_legacy(root) == {"pl1": 17, "pl2": 17, "pl3": 17}


def test_xbox_ally_z2a_with_armoury_limits_keeps_armoury(tmp_path):
    root = str(tmp_path)
    _rc73ya(root)
    _mk_armoury_with_limits(root)
    _mk_legacy(root)

    backend = _select(root, "rog_xbox_ally")

    assert backend.name == "firmware-attr:asus-armoury"


def _mk_asus_wmi_profile(root, current="balanced", choices="low-power balanced performance"):
    base = os.path.join(root, "sys/class/platform-profile/platform-profile-1")
    os.makedirs(base, exist_ok=True)
    for name, value in (("name", "asus-wmi"), ("profile", current), ("choices", choices)):
        with open(os.path.join(base, name), "w") as handle:
            handle.write(value)
    return os.path.join(base, "profile")


def _read(path):
    with open(path) as handle:
        return handle.read().strip()


@pytest.fixture
def x20(tmp_path, monkeypatch):
    """RC74XA with BIOS 303 on SteamOS, as its report shows it: watts 17/17/19, profile balanced."""
    root = str(tmp_path)
    monkeypatch.setattr("tdp.profile_bands.time.sleep", lambda _s: None)
    _rc74xa(root)
    with open(os.path.join(root, "sys/class/dmi/id/bios_version"), "w") as handle:
        handle.write("RC74XA.303")
    _mk_armoury_with_limits(root)
    _mk_legacy(root)
    _mk_asus_wmi_profile(root)
    return root


@pytest.mark.parametrize("armoury", (True, False))
@pytest.mark.parametrize(
    ("choices", "watts", "expected"),
    (
        ("quiet balanced performance", 7, "quiet"),
        ("quiet balanced performance", 13, "quiet"),
        ("low-power balanced performance", 13, "low-power"),
        ("low-power balanced performance", 14, "balanced"),
        ("low-power balanced performance", 19, "balanced"),
        ("low-power balanced performance", 20, "performance"),
        ("low-power balanced performance", 35, "performance"),
    ),
)
def test_x20_profile_follows_the_requested_watts(x20, armoury, choices, watts, expected):
    if not armoury:
        _without_armoury_limits(x20)
    path = _mk_asus_wmi_profile(x20, choices.split()[0], choices)
    backend = _select(x20)
    levels = build_targets(
        {"pl1": watts, "pl2": watts, "pl3": watts}, backend.level_limits(), backend.observe()
    ).target

    assert backend.apply_targets(levels, True).ok is True
    assert _read(path) == expected
    assert _read_legacy(x20)["pl1"] == watts
    assert backend.auto_tdp_safe is False
    # Panel's firmware modes belong to the Legion Go: here the profile is not one of them.
    assert backend.read_profile() is None


def test_x20_boost_above_its_minimum_lifts_the_profile(x20):
    path = _mk_asus_wmi_profile(x20)
    assert _select(x20).set_levels(17, 25, 30, ac=False).ok is True
    assert _read(path) == "performance"


@pytest.mark.parametrize(("let_go", "left"), (("release", "balanced"), ("disown", "low-power")))
def test_x20_profile_goes_back_on_release_and_stays_when_disowned(x20, let_go, left):
    path = _mk_asus_wmi_profile(x20)
    backend = _select(x20)
    backend.set_tdp(25, ac=False)
    backend.set_tdp(10, ac=False)
    assert _read(path) == "low-power"

    assert getattr(backend, let_go)() is True
    assert _read(path) == left
    assert _select(x20).release() is True
    assert _read(path) == left


def _without_armoury_limits(root):
    for attr in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"):
        for name in ("current_value", "min_value", "max_value"):
            os.unlink(os.path.join(root, _ARMOURY, attr, name))
    _mk_armoury_without_limits(root)


@pytest.mark.parametrize(("bios", "honoured"), (("303", False), ("304", True)))
def test_x20_watts_without_a_profile_to_move_count_only_where_the_bios_honours_them(x20, bios, honoured):
    shutil.rmtree(os.path.join(x20, "sys/class/platform-profile"))
    with open(os.path.join(x20, "sys/class/dmi/id/bios_version"), "w") as handle:
        handle.write(f"RC74XA.{bios}")
    backend = _select(x20)
    assert backend.set_tdp(7, ac=False).ok is honoured

    path = _mk_asus_wmi_profile(x20)  # the driver loaded after Panel
    assert backend.set_tdp(7, ac=False).ok is True
    assert _read(path) == "low-power"


@pytest.mark.parametrize("armoury", (True, False))
def test_x20_refused_watts_are_rolled_back_after_the_profile(x20, monkeypatch, armoury):
    if not armoury:
        _without_armoury_limits(x20)
    path = _mk_asus_wmi_profile(x20)
    backend = _select(x20)
    assert backend.set_tdp(15, ac=False).ok is True
    before = _read_legacy(x20)
    move, write = backend._banded._write, backend._write

    def firmware_reloads_its_limits(profile):
        moved = move(profile)
        _mk_legacy(x20)
        return moved

    def refuse(target, value):
        if value == 25:
            backend._last_write_error = "EIO"
            return False
        return write(target, value)

    monkeypatch.setattr(backend._banded, "_write", firmware_reloads_its_limits)
    monkeypatch.setattr(backend, "_write", refuse)
    assert backend.set_tdp(25, ac=False).ok is False
    assert _read(path) == "balanced"
    assert _read_legacy(x20) == before


def test_x20_refused_watts_keep_the_profile_someone_picked_meanwhile(x20, monkeypatch):
    path = _mk_asus_wmi_profile(x20)
    backend = _select(x20)

    def pick_and_refuse(_target, _value):
        with open(path, "w") as handle:
            handle.write("performance")
        backend._last_write_error = "EIO"
        return False

    monkeypatch.setattr(backend, "_write", pick_and_refuse)
    assert backend.set_tdp(17, ac=False).ok is False
    assert _read(path) == "performance"


def test_x20_profile_panel_failed_to_set_is_not_its_own(x20, monkeypatch):
    path = _mk_asus_wmi_profile(x20)
    backend = _select(x20)
    backend.set_tdp(25, ac=False)
    with monkeypatch.context() as broken:
        broken.setattr(backend._banded, "_write", lambda _value: False)
        assert backend.set_tdp(10, ac=False).ok is False
    with open(path, "w") as handle:
        handle.write("low-power")

    assert _select(x20).release() is True
    assert _read(path) == "low-power"


def test_x20_profile_is_back_before_the_machine_watts_are(x20, monkeypatch):
    path = _mk_asus_wmi_profile(x20)
    backend = _select(x20)
    backend.set_tdp(25, ac=False)
    seen = []
    write = backend._write
    monkeypatch.setattr(backend, "_write", lambda *args: seen.append(_read(path)) or write(*args))

    assert backend.give_back_targets({"pl1": 17, "pl2": 17, "pl3": 19}, False).ok is True
    assert set(seen) == {"balanced"}


def test_x20_profile_chosen_by_someone_else_is_kept(x20):
    path = _mk_asus_wmi_profile(x20)
    backend = _select(x20)
    backend.set_tdp(10, ac=False)
    with open(path, "w") as handle:
        handle.write("performance")

    backend.release()
    assert _read(path) == "performance"

    backend.set_tdp(10, ac=False)
    backend.release()
    assert _read(path) == "performance"


def test_x20_profile_found_survives_a_plugin_restart(x20):
    path = _mk_asus_wmi_profile(x20)
    _select(x20).set_tdp(25, ac=False)

    restarted = _select(x20)
    restarted.set_tdp(10, ac=False)
    assert restarted.release() is True
    assert _read(path) == "balanced"


def test_x20_refused_watts_leave_the_profile_as_it_was(x20, monkeypatch):
    path = _mk_asus_wmi_profile(x20)
    backend = _select(x20)
    write = backend._write

    def refuse(target, value):
        if target.endswith("ppt_pl1_spl/current_value") and value == 25:
            backend._last_write_error = "EIO"
            return False
        return write(target, value)

    monkeypatch.setattr(backend, "_write", refuse)
    assert backend.set_tdp(25, ac=False).ok is False
    assert _read(path) == "balanced"


def test_x20_auto_tdp_waits_for_a_bios_that_may_honour_the_watts(x20):
    path = _mk_asus_wmi_profile(x20)
    with open(os.path.join(x20, "sys/class/dmi/id/bios_version"), "w") as handle:
        handle.write("RC74XA.304")
    backend = _select(x20)

    assert backend.auto_tdp_safe is True
    for watts in (19, 20, 12):
        backend.apply_auto_targets({"pl1": watts, "pl2": watts, "pl3": watts}, False)
        assert _read(path) == "performance"


@pytest.mark.parametrize(
    ("key", "vendor", "product", "board"),
    (
        ("rog_xbox_ally_x", "ASUSTeK COMPUTER INC.", "ROG Xbox Ally X RC73XA_RC73XA", "RC73XA"),
        ("rog_xbox_ally", "ASUSTeK COMPUTER INC.", "ROG Xbox Ally RC73YA_RC73YA", "RC73YA"),
        ("rog_ally_x", "ASUSTeK COMPUTER INC.", "ROG Ally X RC72LA_RC72LA", "RC72LA"),
        ("rog_ally", "ASUSTeK COMPUTER INC.", "ROG Ally RC71L_RC71L", "RC71L"),
    ),
)
def test_other_asus_boards_never_touch_the_profile(tmp_path, key, vendor, product, board):
    root = str(tmp_path)
    _mk_dmi(root, vendor, product, board)
    _mk_armoury_with_limits(root)
    _mk_legacy(root)
    path = _mk_asus_wmi_profile(root)

    backend = _select(root, key)
    assert type(backend) is FirmwareAttrBackend
    assert backend.auto_tdp_safe is True
    assert backend.set_tdp(20, ac=False).ok is True
    assert backend.release() is True
    assert _read(path) == "balanced"


def test_x20_original_profile_survives_a_failed_write(x20, monkeypatch):
    path = _mk_asus_wmi_profile(x20)
    backend = _select(x20)
    backend.set_tdp(25, ac=False)
    with monkeypatch.context() as broken:
        broken.setattr(backend._banded, "_write", lambda _value: False)
        assert backend.set_tdp(10, ac=False).ok is False
    assert _read(path) == "performance"

    assert backend.release() is True
    assert _read(path) == "balanced"


@pytest.mark.parametrize("reached", (False, True))
def test_x20_original_profile_survives_dying_around_the_write(x20, monkeypatch, reached):
    path = _mk_asus_wmi_profile(x20)
    backend = _select(x20)
    backend.set_tdp(25, ac=False)
    write = backend._banded._write

    def die(value):
        if reached:
            write(value)
        raise KeyboardInterrupt

    monkeypatch.setattr(backend._banded, "_write", die)
    with pytest.raises(KeyboardInterrupt):
        backend.set_tdp(10, ac=False)

    assert _select(x20).release() is True
    assert _read(path) == "balanced"


def test_x20_unreadable_profile_keeps_what_was_found(x20, monkeypatch):
    path = _mk_asus_wmi_profile(x20)
    backend = _select(x20)
    backend.set_tdp(25, ac=False)
    with monkeypatch.context() as unreadable:
        unreadable.setattr(backend._banded, "read", lambda: None)
        assert backend.release() is False

    assert _select(x20).release() is True
    assert _read(path) == "balanced"


def test_x20_profile_of_an_earlier_band_chosen_by_someone_is_kept(x20):
    path = _mk_asus_wmi_profile(x20)
    backend = _select(x20)
    backend.set_tdp(25, ac=False)
    backend.set_tdp(10, ac=False)
    with open(path, "w") as handle:
        handle.write("performance")

    backend.release()
    assert _read(path) == "performance"


def _profile_writes(backend, monkeypatch):
    seen, write = [], backend._banded._write
    monkeypatch.setattr(backend._banded, "_write", lambda value: seen.append(value) or write(value))
    return seen


def _circuit_open(backend):
    backend._write_circuit_open = "rollback failed"


def _source_moved(backend):
    backend.power_per_source = True
    sources = iter(["charger", "battery"])
    backend.read_power_source = lambda: next(sources, "battery")


def _rails_unreadable(backend):
    capture = backend._capture_transaction
    backend._capture_transaction = lambda surfaces: (*capture(surfaces)[:2], ["pl1=unavailable"])


@pytest.mark.parametrize("blocked", (_circuit_open, _source_moved, _rails_unreadable))
def test_x20_profile_stays_when_no_watts_will_be_written(x20, monkeypatch, blocked):
    _mk_asus_wmi_profile(x20)
    backend = _select(x20)
    seen = _profile_writes(backend, monkeypatch)
    blocked(backend)

    assert backend.set_tdp(25, ac=False).ok is False
    assert seen == []


def test_x20_profile_stays_when_the_legacy_rails_cannot_be_read(tmp_path, monkeypatch):
    root = str(tmp_path)
    _rc74xa(root)
    _mk_armoury_without_limits(root)
    _mk_legacy(root)
    _mk_asus_wmi_profile(root)
    backend = _select(root)
    seen = _profile_writes(backend, monkeypatch)
    monkeypatch.setattr(backend, "_read_snapshot", lambda: None)

    assert backend.set_tdp(25, ac=False).ok is False
    assert seen == []


@pytest.mark.parametrize(("bios", "ignored"), (("303", True), ("", True), ("304", False)))
def test_x20_says_when_its_bios_ignores_the_watts(x20, bios, ignored):
    with open(os.path.join(x20, "sys/class/dmi/id/bios_version"), "w") as handle:
        handle.write(f"RC74XA.{bios}" if bios else "")
    assert _select(x20).ignores_watts is ignored


def _firmware(root, monkeypatch, refused=(), misses=0):
    """asus-wmi as the firmware runs it: every accepted profile reloads the limits. `refused` profiles are not
    taken, and the first `misses` readings of performance fail."""
    from tdp import profile_bands

    write, read = profile_bands.write_str, profile_bands.read_str
    missed = iter(range(misses))

    def write_profile(path, value):
        if value in refused or not write(path, value):
            return False
        _mk_legacy(root, 30)
        return True

    def read_profile(path):
        value = read(path)
        return None if value == "performance" and next(missed, None) is not None else value

    monkeypatch.setattr(profile_bands, "write_str", write_profile)
    monkeypatch.setattr(profile_bands, "read_str", read_profile)


def _refuse_watts(backend, monkeypatch, refused):
    write = backend._write

    def refuse(target, value):
        if value == refused:
            backend._last_write_error = "EIO"
            return False
        return write(target, value)

    monkeypatch.setattr(backend, "_write", refuse)


def test_x20_recovery_is_not_confirmed_until_the_profile_is_back_too(x20, monkeypatch):
    path = _mk_asus_wmi_profile(x20)
    backend = _select(x20)
    before = _read_legacy(x20)
    with monkeypatch.context() as broken:
        _firmware(x20, broken, refused=("balanced",))
        _refuse_watts(backend, broken, 25)
        result = backend.set_tdp(25, ac=False)
        assert not result.ok and "rollback failed" in result.detail
        assert _read(path) == "performance" and backend.safety_locked

    restarted = _select(x20)
    assert restarted.safety_locked
    assert restarted.recover_runtime_transaction()["ok"] is True
    assert _read(path) == "balanced" and _read_legacy(x20) == before
    assert not restarted.safety_locked


@pytest.mark.parametrize("armoury", (True, False))
def test_x20_profile_moved_without_a_reading_is_undone_with_its_watts(x20, monkeypatch, armoury):
    if not armoury:
        _without_armoury_limits(x20)
    path = _mk_asus_wmi_profile(x20)
    backend = _select(x20)
    before = _read_legacy(x20)
    _firmware(x20, monkeypatch, misses=4)
    assert backend.set_tdp(25, ac=False).ok is False
    assert _read(path) == "balanced" and _read_legacy(x20) == before


@pytest.mark.parametrize("armoury", (True, False))
def test_x20_profile_read_late_still_counts(x20, monkeypatch, armoury):
    if not armoury:
        _without_armoury_limits(x20)
    path = _mk_asus_wmi_profile(x20)
    backend = _select(x20)
    _firmware(x20, monkeypatch, misses=1)
    assert backend.set_tdp(25, ac=False).ok is True
    assert _read(path) == "performance" and _read_legacy(x20)["pl1"] == 25


def test_x20_profile_found_is_still_owed_while_its_driver_is_gone(x20):
    _mk_asus_wmi_profile(x20)
    backend = _select(x20)
    backend.set_tdp(25, ac=False)
    shutil.rmtree(os.path.join(x20, "sys/class/platform-profile"))
    assert backend.release() is False

    path = _mk_asus_wmi_profile(x20, "performance")
    assert _select(x20).release() is True
    assert _read(path) == "balanced"


def test_x20_profile_record_that_could_not_be_saved_claims_no_other_profile(x20, monkeypatch):
    path = _mk_asus_wmi_profile(x20)
    backend = _select(x20)
    backend.set_tdp(25, ac=False)
    record = backend._banded._record
    persist, saved = record.persist_payload, []

    def fail_once_moved(payload):
        saved.append(payload)
        return len(saved) != 2 and persist(payload)

    monkeypatch.setattr(record, "persist_payload", fail_once_moved)
    assert backend.set_tdp(10, ac=False).ok is True
    assert backend.targets_unmet({"pl1": 10}) is False  # saved with the next check
    with open(path, "w") as handle:
        handle.write("performance")

    for owner in (_select(x20), backend):
        assert owner.release() is True
        assert _read(path) == "performance"
