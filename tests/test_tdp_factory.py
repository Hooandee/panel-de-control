import dataclasses
import json
import os

import pytest

from device_profiles import DEVICE_TABLE, GENERIC
from tdp import factory
from tdp.backend import NullBackend
from tdp.factory import select_backend
from tdp.reconcile import build_targets
from tdp.types import RailReading, TdpObservation


def _p(key):
    return next(x for x in DEVICE_TABLE if x.key == key)


def _mk_fw(root, driver, pl1_max=35):
    base = os.path.join(root, "sys/class/firmware-attributes", driver, "attributes")
    for attr, mx in (("ppt_pl1_spl", pl1_max), ("ppt_pl2_sppt", 45), ("ppt_pl3_fppt", 55)):
        d = os.path.join(base, attr)
        os.makedirs(d, exist_ok=True)
        for f, v in (("current_value", 15), ("min_value", 5), ("max_value", mx)):
            with open(os.path.join(d, f), "w") as fh:
                fh.write(str(v))


def _mk_hwmon(root, slow=15, fast=15):
    d = os.path.join(root, "sys/class/hwmon/hwmon0")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "name"), "w") as f:
        f.write("amdgpu")
    with open(os.path.join(d, "power1_cap"), "w") as f:
        f.write(str(slow * 1_000_000))
    with open(os.path.join(d, "power1_label"), "w") as f:
        f.write("slowPPT")
    with open(os.path.join(d, "power2_cap"), "w") as f:
        f.write(str(fast * 1_000_000))
    with open(os.path.join(d, "power2_label"), "w") as f:
        f.write("fastPPT")


def _mk_dmi(root, vendor, product):
    base = os.path.join(root, "sys/class/dmi/id")
    os.makedirs(base, exist_ok=True)
    for name, value in (("sys_vendor", vendor), ("product_name", product)):
        with open(os.path.join(base, name), "w") as f:
            f.write(value)


def _mk_platform_profile(root, current="balanced"):
    base = os.path.join(root, "sys/class/platform-profile/platform-profile-0")
    os.makedirs(base, exist_ok=True)
    for name, value in (
        ("name", "lenovo-wmi-gamezone"),
        ("profile", current),
        ("choices", "low-power balanced performance custom"),
    ):
        with open(os.path.join(base, name), "w") as handle:
            handle.write(value)


def _mk_readable_ryzenadj(root):
    path = os.path.join(root, "fake-ryzenadj")
    with open(path, "w") as handle:
        handle.write(
            "#!/bin/sh\n"
            "if [ \"$1\" = \"-i\" ]; then\n"
            "  printf '| STAPM LIMIT | 15.000 | stapm-limit |\\n'\n"
            "fi\n"
        )
    os.chmod(path, 0o755)
    return path


def _mk_gpd_partial_readback_ryzenadj(root, initial_w=20, readback_offset=0):
    state = os.path.join(root, "gpd-ryzenadj-state")
    with open(state, "w") as handle:
        handle.write(str(initial_w))
    path = os.path.join(root, "gpd-ryzenadj")
    with open(path, "w") as handle:
        handle.write(
            "#!/bin/sh\n"
            f"state='{state}'\n"
            "if [ \"$1\" = \"-i\" ]; then\n"
            "  raw=$(cat \"$state\")\n"
            f"  watts=$((raw + {readback_offset}))\n"
            "  printf '| STAPM LIMIT | %s.000 | stapm-limit |\\n' \"$watts\"\n"
            "  exit 0\n"
            "fi\n"
            "target=\n"
            "with_temp=0\n"
            "while [ \"$#\" -gt 0 ]; do\n"
            "  case \"$1\" in\n"
            "    --stapm-limit) shift; target=$1 ;;\n"
            "    --tctl-temp) with_temp=1 ;;\n"
            "  esac\n"
            "  shift\n"
            "done\n"
            "if [ \"$with_temp\" -eq 1 ]; then exit 1; fi\n"
            "echo $((target / 1000)) > \"$state\"\n"
        )
    os.chmod(path, 0o755)
    return path, state


def _mk_asus_legacy(root):
    base = os.path.join(root, "sys/devices/platform/asus-nb-wmi")
    os.makedirs(base, exist_ok=True)
    for name in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_fppt"):
        with open(os.path.join(base, name), "w") as handle:
            handle.write("15")


def _set_fw_max(root, rail, value):
    path = os.path.join(
        root,
        "sys/class/firmware-attributes/lenovo-wmi-other-0/attributes",
        rail,
        "max_value",
    )
    with open(path, "w") as handle:
        handle.write(str(value))


def _set_fw_current(root, rail, value):
    path = os.path.join(
        root,
        "sys/class/firmware-attributes/lenovo-wmi-other-0/attributes",
        rail,
        "current_value",
    )
    with open(path, "w") as handle:
        handle.write(str(value))


def _mk_legion_firmware(root, product_name, profile, current=(21, 17, 36)):
    _mk_fw(root, "lenovo-wmi-other-0")
    _mk_dmi(root, "LENOVO", product_name)
    _mk_platform_profile(root, current=profile)
    for attr, value in zip(
        ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"),
        current,
    ):
        _set_fw_current(root, attr, value)


def _arm_lenovo_transaction_lock(root, profile, snapshot=None):
    lock_path = os.path.join(
        root,
        "run/panel-de-control/firmware-lenovo-wmi-other.lock",
    )
    os.makedirs(os.path.dirname(lock_path), exist_ok=True)
    with open(lock_path, "w") as handle:
        json.dump(
            {
                "state": "rollback_failed",
                "detail": "firmware transaction recovery failed",
                "snapshot": snapshot or {
                    "firmware-attr:lenovo-wmi-other/pl1": 25,
                    "firmware-attr:lenovo-wmi-other/pl2": 25,
                    "firmware-attr:lenovo-wmi-other/pl3": 25,
                },
                "profile": profile,
            },
            handle,
        )
    return lock_path


def _locked_legion_backend(
    root,
    product_name="83L3",
    current_profile="low-power",
    saved_profile=None,
    snapshot=None,
):
    _mk_legion_firmware(root, product_name, current_profile)
    lock_path = _arm_lenovo_transaction_lock(
        root,
        saved_profile or current_profile,
        snapshot=snapshot,
    )
    backend = select_backend(
        _p("legion_go_s"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )
    return backend, lock_path


def _observation(backend, pl1, pl2, pl3):
    return TdpObservation(
        readable=True,
        surfaces={
            backend.name: {
                "pl1": RailReading(pl1),
                "pl2": RailReading(pl2),
                "pl3": RailReading(pl3),
            },
        },
    )


_NO_RYZENADJ = lambda: None  # noqa: E731


def test_rog_uses_asus_armoury_firmware_attr(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "asus-armoury")
    b = select_backend(_p("rog_xbox_ally_x"), root=root, ryzenadj_resolve=_NO_RYZENADJ)
    assert b.supported and "asus-armoury" in b.name
    assert b.probe_trace == ({
        "candidate": "asus",
        "backend": "firmware-attr:asus-armoury",
        "supported": True,
    },)
    assert b.diagnostics()["readback_settle_ms"] == 0
    assert b.low_battery_hold_strategy == "primary"
    assert b.auto_tdp_safe is True


def test_flow_uses_asus_armoury_and_publishes_live_narrowed_limits(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "asus-armoury", pl1_max=42)
    backend = select_backend(
        _p("rog_flow_z13"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert backend.name == "firmware-attr:asus-armoury"
    assert backend.get_limits().max_w == 42
    assert backend.get_limits().max_ac_w == 42


def _flow_with_model_minimums(root):
    base = os.path.join(root, "sys/class/firmware-attributes/asus-armoury/attributes")
    for node, watts, high in (
        ("ppt_pl1_spl", 28, 80), ("ppt_pl2_sppt", 32, 92), ("ppt_pl3_fppt", 45, 93),
    ):
        os.makedirs(os.path.join(base, node), exist_ok=True)
        for leaf, value in (("current_value", watts), ("min_value", watts), ("max_value", high)):
            with open(os.path.join(base, node, leaf), "w") as handle:
                handle.write(str(value))
    legacy = os.path.join(root, "sys/devices/platform/asus-nb-wmi")
    os.makedirs(legacy, exist_ok=True)
    for node, watts in (("ppt_pl1_spl", 28), ("ppt_pl2_sppt", 32), ("ppt_fppt", 45)):
        with open(os.path.join(legacy, node), "w") as handle:
            handle.write(str(watts))
    return base, legacy


def _flow_backend(root):
    return select_backend(_p("rog_flow_z13"), root=root, ryzenadj_resolve=_NO_RYZENADJ)


def _watts(*path):
    with open(os.path.join(*path)) as handle:
        return int(handle.read())


@pytest.mark.report(1405)
def test_flow_goes_below_the_minimums_of_its_driver_table(tmp_path):
    root = str(tmp_path)
    armoury, legacy = _flow_with_model_minimums(root)
    backend = _flow_backend(root)

    assert backend.get_limits().min_w == 5
    result = backend.set_levels(10, 10, 10, ac=False)

    assert (result.ok, result.applied_w) == (True, 10)
    assert [_watts(legacy, node) for node in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_fppt")] == [
        10, 10, 10,
    ]
    for node in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"):
        assert _watts(armoury, node, "current_value") >= _watts(armoury, node, "min_value")
    targets = build_targets(
        {"pl1": 10, "pl2": 10, "pl3": 10}, backend.level_limits(), backend.observe(),
    )
    assert targets.target == {"pl1": 10, "pl2": 10, "pl3": 10}
    assert {
        reading.applied_w
        for rails in backend.observe().surfaces.values() for reading in rails.values()
    } == {10}

    # Another writer moving asus-armoury, even to its own minimum, is seen.
    with open(os.path.join(armoury, "ppt_pl1_spl", "current_value"), "w") as handle:
        handle.write("28")
    assert backend.read_applied() == 28

    assert backend.set_levels(40, 40, 45, ac=False).ok
    assert _watts(armoury, "ppt_pl1_spl", "current_value") == 40
    assert _watts(legacy, "ppt_pl1_spl") == 40


def test_flow_returns_to_the_driver_minimums_when_low_watts_are_refused(tmp_path, monkeypatch):
    root = str(tmp_path)
    armoury, legacy = _flow_with_model_minimums(root)
    backend = _flow_backend(root)
    write = backend._write
    monkeypatch.setattr(
        backend, "_write",
        lambda path, value: False if path.startswith(legacy) and int(value) < 28
        else write(path, value),
    )

    assert backend.set_levels(10, 10, 10, ac=False).ok is False
    assert _watts(armoury, "ppt_pl1_spl", "current_value") == 28
    assert backend.get_limits().min_w == 28

    retry = backend.set_levels(10, 10, 10, ac=False)
    assert (retry.ok, retry.applied_w) == (True, 28)
    assert backend.diagnostics()["low_rails"] == "refused"


def test_flow_keeps_the_driver_minimums_without_the_legacy_interface(tmp_path):
    root = str(tmp_path)
    _armoury, legacy = _flow_with_model_minimums(root)
    for node in os.listdir(legacy):
        os.remove(os.path.join(legacy, node))

    backend = _flow_backend(root)

    assert backend.get_limits().min_w == 28
    assert backend.set_levels(10, 10, 10, ac=False).applied_w == 28


def test_flow_keeps_recoverable_firmware_backend_but_reports_invalid_bounds_unready(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "asus-armoury", pl1_max=0)

    backend = select_backend(
        _p("rog_flow_z13"),
        root=root,
        ryzenadj_resolve=lambda: "/bin/true",
    )

    assert backend.name == "firmware-attr:asus-armoury"
    assert backend.supported is True
    assert backend.ready() is False


@pytest.mark.parametrize(
    "os_release",
    (
        'ID=bazzite\nPRETTY_NAME="Bazzite 43"\n',
        'ID=bazzite\nPRETTY_NAME="Bazzite 44"\n',
        'ID=steamos\nPRETTY_NAME="SteamOS Holo"\n',
        'ID=cachyos\nPRETTY_NAME="CachyOS"\n',
    ),
)
def test_tdp_backend_selection_is_independent_of_linux_distribution(
    tmp_path,
    os_release,
):
    root = str(tmp_path)
    os.makedirs(os.path.join(root, "etc"), exist_ok=True)
    with open(os.path.join(root, "etc/os-release"), "w") as handle:
        handle.write(os_release)
    _mk_fw(root, "asus-armoury", pl1_max=42)

    backend = select_backend(
        _p("rog_flow_z13"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert backend.name == "firmware-attr:asus-armoury"
    assert backend.get_limits().max_w == 42


def test_only_exact_dual_interface_xbox_ally_x_gets_authoritative_reassert(tmp_path):
    exact_root = str(tmp_path / "exact")
    _mk_fw(exact_root, "asus-armoury")
    _mk_asus_legacy(exact_root)
    _mk_dmi(
        exact_root,
        "ASUSTeK COMPUTER INC.",
        "ROG Xbox Ally X RC73XA_RC73XA",
    )
    exact = select_backend(
        _p("rog_xbox_ally_x"),
        root=exact_root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    missing_legacy_root = str(tmp_path / "missing-legacy")
    _mk_fw(missing_legacy_root, "asus-armoury")
    _mk_dmi(
        missing_legacy_root,
        "ASUSTeK COMPUTER INC.",
        "ROG Xbox Ally X RC73XA_RC73XA",
    )
    missing_legacy = select_backend(
        _p("rog_xbox_ally_x"),
        root=missing_legacy_root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    partial_primary_root = str(tmp_path / "partial-primary")
    _mk_fw(partial_primary_root, "asus-armoury")
    _mk_asus_legacy(partial_primary_root)
    _mk_dmi(
        partial_primary_root,
        "ASUSTeK COMPUTER INC.",
        "ROG Xbox Ally X RC73XA_RC73XA",
    )
    partial_pl3 = os.path.join(
        partial_primary_root,
        "sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl3_fppt",
    )
    for name in ("current_value", "min_value", "max_value"):
        os.remove(os.path.join(partial_pl3, name))
    os.rmdir(partial_pl3)
    partial_primary = select_backend(
        _p("rog_xbox_ally_x"),
        root=partial_primary_root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    other_root = str(tmp_path / "other")
    _mk_fw(other_root, "asus-armoury")
    _mk_asus_legacy(other_root)
    _mk_dmi(other_root, "ASUSTeK COMPUTER INC.", "ROG Ally X RC72LA")
    other = select_backend(
        _p("rog_ally_x"),
        root=other_root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert exact.authoritative_reassert_s == 15.0
    assert missing_legacy.authoritative_reassert_s is None
    assert partial_primary.authoritative_reassert_s is None
    assert other.authoritative_reassert_s is None


def test_legion_uses_lenovo_firmware_attr(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "lenovo-wmi-other-0")
    b = select_backend(_p("legion_go_2"), root=root, ryzenadj_resolve=_NO_RYZENADJ)
    assert b.supported and "lenovo-wmi-other" in b.name
    assert b.diagnostics()["readback_settle_ms"] == 0
    assert b.low_battery_hold_strategy == "primary"


def test_exact_legion_go_2_83n0_waits_for_async_readback_before_rollback(
    tmp_path,
    monkeypatch,
):
    root = str(tmp_path)
    _mk_legion_firmware(root, "83N0", "custom", current=(21, 17, 36))
    backend = select_backend(
        _p("legion_go_2"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )
    lock_path = os.path.join(
        root,
        "run/panel-de-control/firmware-lenovo-wmi-other.lock",
    )
    original_write = backend._write
    target_writes = []
    settle_delays = []
    settled = False

    def delayed_firmware_write(path, value):
        if path.endswith("current_value") and value == 8:
            target_writes.append(path)
            if len(target_writes) == 3:
                for attr, transient in zip(
                    ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"),
                    (25, 25, 30),
                ):
                    _set_fw_current(root, attr, transient)
            return True
        if target_writes and path.endswith("current_value") and not settled:
            return False
        return original_write(path, value)

    def finish_delayed_write(delay):
        nonlocal settled
        settle_delays.append(delay)
        if len(settle_delays) < 4:
            return
        settled = True
        for attr in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"):
            _set_fw_current(root, attr, 8)

    monkeypatch.setattr(backend, "_write", delayed_firmware_write)
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", finish_delayed_write)

    result = backend.set_levels(8, 8, 8, ac=False)

    assert result.ok is True
    assert result.applied_w == 8
    assert backend.safety_locked is False
    assert not os.path.exists(lock_path)
    assert settle_delays == [0.25, 0.5, 1.0, 2.0]
    assert backend.diagnostics()["readback_settle_ms"] == 3750


def test_exact_legion_go_2_83n0_recovers_delayed_persisted_transaction(
    tmp_path,
    monkeypatch,
):
    root = str(tmp_path)
    _mk_legion_firmware(root, "83N0", "custom", current=(25, 25, 30))
    lock_path = _arm_lenovo_transaction_lock(
        root,
        "custom",
        snapshot={
            "firmware-attr:lenovo-wmi-other/pl1": 8,
            "firmware-attr:lenovo-wmi-other/pl2": 8,
            "firmware-attr:lenovo-wmi-other/pl3": 8,
        },
    )
    backend = select_backend(
        _p("legion_go_2"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )
    original_write = backend._write
    settle_delays = []

    def accept_delayed_restore(path, value):
        if path.endswith("current_value"):
            return True
        return original_write(path, value)

    def finish_delayed_restore(delay):
        settle_delays.append(delay)
        if len(settle_delays) < 4:
            return
        for attr in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"):
            _set_fw_current(root, attr, 8)

    monkeypatch.setattr(backend, "_write", accept_delayed_restore)
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", finish_delayed_restore)

    recovered = backend.recover_runtime_transaction()

    assert recovered == {"ok": True, "detail": "no firmware recovery pending"}
    assert backend.read_applied() == 8
    assert backend.safety_locked is False
    assert not os.path.exists(lock_path)
    assert settle_delays == [0.25, 0.5, 1.0, 2.0]


def _go_2_firmware_out_of_custom(backend, root, rail_writes_fail=False):
    # The gamezone profile still reads "custom" while the firmware runs its performance
    # preset and drops rail writes until the profile leaves and re-enters "custom".
    profile_path = os.path.join(
        root, "sys/class/platform-profile/platform-profile-0/profile",
    )
    firmware = {"armed": False, "left_custom": False, "profiles": [], "arms": True}
    original_write = backend._write

    def firmware_write(path, value):
        backend._last_write_error = None
        if path == profile_path:
            firmware["profiles"].append(str(value))
            if str(value) != "custom":
                firmware["left_custom"] = True
            elif firmware["left_custom"] and firmware["arms"]:
                firmware["armed"] = True
            return original_write(path, value)
        if firmware["armed"]:
            return original_write(path, value)
        for attr, preset in zip(
            ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"), (23, 19, 38),
        ):
            _set_fw_current(root, attr, preset)
        if rail_writes_fail:
            backend._last_write_error = "EBUSY"
            return False
        return True

    backend._write = firmware_write
    return firmware


def test_exact_legion_go_2_83n0_rearms_custom_when_firmware_left_it(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    root = str(tmp_path)
    _mk_legion_firmware(root, "83N0", "custom", current=(28, 28, 30))
    backend = select_backend(_p("legion_go_2"), root=root, ryzenadj_resolve=_NO_RYZENADJ)
    firmware = _go_2_firmware_out_of_custom(backend, root)
    lock_path = os.path.join(root, "run/panel-de-control/firmware-lenovo-wmi-other.lock")

    result = backend.set_levels(18, 18, 18, ac=True)

    assert result.ok is True
    assert backend.read_applied() == 18
    assert firmware["profiles"] == ["custom", "balanced", "custom"]
    assert backend.read_profile() == "custom"
    assert backend.safety_locked is False
    assert not os.path.exists(lock_path)
    assert backend.diagnostics()["custom_rearm"] == {
        "last": "recovered",
        "return_pending": False,
    }


@pytest.mark.parametrize("rail_writes_fail", [True, False])
def test_exact_legion_go_2_83n0_recovers_lock_by_rearming_custom(
    tmp_path,
    monkeypatch,
    rail_writes_fail,
):
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    root = str(tmp_path)
    _mk_legion_firmware(root, "83N0", "custom", current=(28, 28, 30))
    lock_path = _arm_lenovo_transaction_lock(
        root,
        "custom",
        snapshot={
            "firmware-attr:lenovo-wmi-other/pl1": 35,
            "firmware-attr:lenovo-wmi-other/pl2": 37,
            "firmware-attr:lenovo-wmi-other/pl3": 45,
        },
    )
    backend = select_backend(_p("legion_go_2"), root=root, ryzenadj_resolve=_NO_RYZENADJ)
    assert backend.ready() is False
    assert backend.diagnostics()["transaction_lock"]["snapshot"] == {
        "firmware-attr:lenovo-wmi-other/pl1": 35,
        "firmware-attr:lenovo-wmi-other/pl2": 37,
        "firmware-attr:lenovo-wmi-other/pl3": 45,
    }
    firmware = _go_2_firmware_out_of_custom(
        backend, root, rail_writes_fail=rail_writes_fail,
    )

    recovered = backend.recover_runtime_transaction()

    assert recovered == {"ok": True, "detail": "no firmware recovery pending"}
    assert {rail: reading.applied_w for rail, reading in (
        backend.observe().surfaces[backend.name].items()
    )} == {"pl1": 35, "pl2": 37, "pl3": 45}
    assert firmware["profiles"][-2:] == ["balanced", "custom"]
    assert backend.read_profile() == "custom"
    assert backend.ready() is True
    assert not os.path.exists(lock_path)
    assert "transaction_lock" not in backend.diagnostics()
    assert backend.diagnostics()["custom_rearm"]["last"] == "rollback_recovered"


def _stuck_go_2_lock(tmp_path, monkeypatch, choices=None):
    clock = {"now": 1000.0}
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    monkeypatch.setattr("tdp.firmware_attr.time.monotonic", lambda: clock["now"])
    root = str(tmp_path)
    _mk_legion_firmware(root, "83N0", "custom", current=(28, 28, 30))
    if choices is not None:
        with open(
            os.path.join(root, "sys/class/platform-profile/platform-profile-0/choices"), "w",
        ) as handle:
            handle.write(choices)
    lock_path = _arm_lenovo_transaction_lock(
        root,
        "custom",
        snapshot={
            "firmware-attr:lenovo-wmi-other/pl1": 35,
            "firmware-attr:lenovo-wmi-other/pl2": 37,
            "firmware-attr:lenovo-wmi-other/pl3": 45,
        },
    )
    backend = select_backend(_p("legion_go_2"), root=root, ryzenadj_resolve=_NO_RYZENADJ)
    firmware = _go_2_firmware_out_of_custom(backend, root, rail_writes_fail=True)
    firmware["arms"] = False
    return backend, firmware, lock_path, clock


def test_exact_legion_go_2_83n0_hands_off_to_balanced_when_rearm_fails(
    tmp_path,
    monkeypatch,
):
    backend, firmware, lock_path, _clock = _stuck_go_2_lock(tmp_path, monkeypatch)

    recovered = backend.recover_runtime_transaction()

    assert recovered == {"ok": True, "detail": "firmware handed off to balanced"}
    assert backend.read_profile() == "balanced"
    assert backend.ready() is True
    assert not os.path.exists(lock_path)
    assert "transaction_lock" not in backend.diagnostics()
    assert backend.diagnostics()["firmware_handoff"] == {
        "profile": "balanced",
        "observed_profile": "balanced",
        "attempts": 0,
        "retry_in_s": 30,
    }
    assert backend.diagnostics()["custom_rearm"]["last"] == "rollback_not_recovered"


def test_exact_legion_go_2_83n0_handoff_retries_with_backoff_until_firmware_answers(
    tmp_path,
    monkeypatch,
):
    backend, firmware, lock_path, clock = _stuck_go_2_lock(tmp_path, monkeypatch)
    backend.recover_runtime_transaction()
    rail_writes = []
    model_write = backend._write

    def counting_write(path, value):
        if path.endswith("current_value"):
            rail_writes.append(value)
        return model_write(path, value)

    backend._write = counting_write

    waiting = backend.set_levels(18, 18, 18, ac=True)
    assert waiting.ok is False
    assert "retry pending" in waiting.detail
    assert rail_writes == []

    clock["now"] += 31
    still_stuck = backend.set_levels(18, 18, 18, ac=True)
    assert still_stuck.ok is False
    assert "rollback confirmed" in still_stuck.detail
    assert backend.read_profile() == "balanced"
    assert not os.path.exists(lock_path)

    assert backend.diagnostics()["firmware_handoff"]["attempts"] == 1
    assert backend.diagnostics()["firmware_handoff"]["retry_in_s"] == 60

    firmware["arms"] = True
    clock["now"] += 31
    assert "retry pending" in backend.set_levels(18, 18, 18, ac=True).detail
    clock["now"] += 30
    answered = backend.set_levels(18, 18, 18, ac=True)

    assert answered.ok is True
    assert backend.read_applied() == 18
    assert backend.read_profile() == "custom"
    assert "firmware_handoff" not in backend.diagnostics()


def test_exact_legion_go_2_83n0_handoff_backoff_holds_for_changing_requests(
    tmp_path,
    monkeypatch,
):
    backend, firmware, _lock_path, clock = _stuck_go_2_lock(tmp_path, monkeypatch)
    backend.recover_runtime_transaction()
    clock["now"] += 31
    backend.set_levels(18, 18, 18, ac=True)
    firmware["arms"] = True

    for watts in (12, 14, 16):
        clock["now"] += 5
        assert "retry pending" in backend.set_levels(watts, watts, watts, ac=True).detail

    backend.expedite_handoff_retry()
    resumed = backend.set_levels(16, 16, 16, ac=True)

    assert resumed.ok is True
    assert backend.read_applied() == 16


def test_exact_legion_go_2_83n0_handoff_backoff_survives_a_restart(tmp_path, monkeypatch):
    backend, firmware, _lock_path, clock = _stuck_go_2_lock(tmp_path, monkeypatch)
    backend.recover_runtime_transaction()
    restarted = select_backend(
        _p("legion_go_2"), root=str(tmp_path), ryzenadj_resolve=_NO_RYZENADJ,
    )
    stuck = _go_2_firmware_out_of_custom(restarted, str(tmp_path), rail_writes_fail=True)
    stuck["arms"] = False
    stuck["left_custom"] = True

    failed = restarted.set_levels(18, 18, 18, ac=True)

    assert failed.ok is False
    assert restarted.read_profile() == "balanced"
    assert restarted.diagnostics()["firmware_handoff"]["attempts"] == 0
    assert "retry pending" in restarted.set_levels(18, 18, 18, ac=True).detail


def test_exact_legion_go_2_83n0_failed_rollback_lock_reports_its_age(tmp_path, monkeypatch):
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    root = str(tmp_path)
    _mk_legion_firmware(root, "83N0", "custom", current=(28, 28, 30))
    backend = select_backend(_p("legion_go_2"), root=root, ryzenadj_resolve=_NO_RYZENADJ)
    firmware = _go_2_firmware_out_of_custom(backend, root, rail_writes_fail=True)
    firmware["arms"] = False

    result = backend.set_levels(18, 18, 18, ac=True)

    assert result.ok is False
    lock = backend.diagnostics()["transaction_lock"]
    assert lock["state"] == "rollback_failed"
    assert lock["locked_s"] >= 0
    assert lock["recovery_failures"] == 0


def test_exact_legion_go_2_83n0_keeps_lock_when_balanced_is_unavailable(
    tmp_path,
    monkeypatch,
):
    backend, firmware, lock_path, _clock = _stuck_go_2_lock(
        tmp_path, monkeypatch, choices="low-power performance custom",
    )

    first = backend.recover_runtime_transaction()
    backend._last_custom_rearm_at = None
    second = backend.recover_runtime_transaction()

    assert first["ok"] is False
    assert "pl1!EBUSY" in first["detail"]
    assert "custom re-arm not confirmed" in first["detail"]
    assert "custom re-arm" not in second["detail"]
    assert firmware["profiles"].count("low-power") == 1
    assert backend.ready() is False
    assert os.path.exists(lock_path)
    lock = backend.diagnostics()["transaction_lock"]
    assert lock["state"] == "rollback_failed"
    assert lock["custom_rearm_attempted"] is True
    assert lock["recovery_failures"] == 2
    assert "locked_s" not in lock
    with open(lock_path) as handle:
        assert json.load(handle)["custom_rearm_attempted"] is True
    assert "firmware_handoff" not in backend.diagnostics()


def test_exact_legion_go_2_83n0_unreadable_rail_does_not_rearm_on_recovery(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    root = str(tmp_path)
    _mk_legion_firmware(root, "83N0", "custom", current=(28, 28, 30))
    lock_path = _arm_lenovo_transaction_lock(root, "custom")
    backend = select_backend(_p("legion_go_2"), root=root, ryzenadj_resolve=_NO_RYZENADJ)
    firmware = _go_2_firmware_out_of_custom(backend, root, rail_writes_fail=True)
    pl3 = backend._attr("ppt_pl3_fppt")
    original_read = backend._read_int
    monkeypatch.setattr(
        backend, "_read_int", lambda path: None if path == pl3 else original_read(path),
    )

    recovered = backend.recover_runtime_transaction()

    assert recovered["ok"] is False
    assert "pl3=unavailable" in recovered["detail"]
    assert "balanced" not in firmware["profiles"]
    assert os.path.exists(lock_path)


def test_exact_legion_go_2_83n0_rails_held_at_live_max_do_not_rearm(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    root = str(tmp_path)
    _mk_legion_firmware(root, "83N0", "custom", current=(35, 30, 30))
    attributes = os.path.join(root, "sys/class/firmware-attributes/lenovo-wmi-other-0/attributes")
    for attr, live_max in (("ppt_pl2_sppt", 37), ("ppt_pl3_fppt", 45)):
        with open(os.path.join(attributes, attr, "max_value"), "w") as handle:
            handle.write(str(live_max))
    backend = select_backend(_p("legion_go_2"), root=root, ryzenadj_resolve=_NO_RYZENADJ)
    profiles = []
    original_write = backend._write
    live_max = {backend._attr("ppt_pl2_sppt"): 37, backend._attr("ppt_pl3_fppt"): 45}

    def firmware_caps(path, value):
        if path.endswith("/profile"):
            profiles.append(str(value))
        return original_write(path, min(int(value), live_max[path]) if path in live_max else value)

    backend._write = firmware_caps

    result = backend.set_levels(35, 42, 49, ac=True)

    assert result.ok is False
    assert "balanced" not in profiles
    assert backend.diagnostics()["custom_rearm"]["last"] is None


def test_exact_legion_go_2_83n0_partial_convergence_does_not_rearm(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    root = str(tmp_path)
    _mk_legion_firmware(root, "83N0", "custom", current=(28, 28, 30))
    backend = select_backend(_p("legion_go_2"), root=root, ryzenadj_resolve=_NO_RYZENADJ)
    profiles = []
    pl1 = backend._attr("ppt_pl1_spl")
    original_write = backend._write

    def pl1_only(path, value):
        if path.endswith("/profile"):
            profiles.append(str(value))
            return original_write(path, value)
        return original_write(path, value) if path == pl1 or value != 18 else True

    backend._write = pl1_only

    result = backend.set_levels(18, 18, 18, ac=True)

    assert result.ok is False
    assert "balanced" not in profiles
    assert backend.diagnostics()["custom_rearm"]["last"] is None


def test_legion_go_2_83n1_keeps_existing_strict_readback(tmp_path):
    root = str(tmp_path)
    _mk_legion_firmware(root, "83N1", "custom")

    backend = select_backend(
        _p("legion_go_2"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert backend.diagnostics()["readback_settle_ms"] == 0
    assert "custom_rearm" not in backend.diagnostics()


def test_new_experimental_profile_defers_ryzenadj_probe_and_rejects_before_write(tmp_path):
    backend = select_backend(
        _p("onexplayer_f1"),
        root=str(tmp_path),
        ryzenadj_resolve=lambda: "/bin/true",
    )

    assert backend.supported is True
    assert backend.name == "ryzenadj"
    assert backend.low_battery_hold_strategy == "primary"
    assert [item["candidate"] for item in backend.probe_trace] == [
        "asus",
        "lenovo",
        "msi",
        "ryzenadj",
    ]
    result = backend.set_tdp(20, ac=True)
    assert result.ok is False
    assert "readback unavailable before write" in result.detail


@pytest.mark.parametrize(
    "payload",
    (
        "circuit_open_restored",
        "circuit_open_unresolved",
        json.dumps({
            "state": "circuit_open_transaction",
            "baseline": {"stapm": 55, "fast": 55, "slow": 55},
            "experimental": True,
        }),
    ),
)
def test_factory_keeps_runtime_locked_gpd_backend_available_for_safe_recovery(
    tmp_path,
    payload,
):
    _mk_dmi(str(tmp_path), "GPD", "G1617-02")
    binary, _state = _mk_gpd_partial_readback_ryzenadj(str(tmp_path))
    lock = tmp_path / "run/panel-de-control/ryzenadj-gpd_win_mini_2025.lock"
    lock.parent.mkdir(parents=True)
    lock.write_text(payload, encoding="utf-8")

    backend = select_backend(
        _p("gpd_win_mini_2025"),
        root=str(tmp_path),
        ryzenadj_resolve=lambda: binary,
    )

    assert backend.name == "ryzenadj"
    assert backend.supported is False
    assert backend.safety_locked is True
    assert backend.recover_runtime_transaction() == {
        "ok": True,
        "detail": "ryzenadj safe-range recovery pending",
    }

    result = backend.set_tdp(25, ac=True)

    assert result.ok is True
    assert result.applied_w == 25
    assert backend.safety_locked is False
    assert lock.exists() is False


def test_gpd_recovery_keeps_lock_when_tolerated_readback_exceeds_oem_ceiling(
    tmp_path,
):
    root = str(tmp_path)
    _mk_dmi(root, "GPD", "G1617-02")
    binary, _state = _mk_gpd_partial_readback_ryzenadj(
        root,
        readback_offset=2,
    )
    lock = tmp_path / "run/panel-de-control/ryzenadj-gpd_win_mini_2025.lock"
    lock.parent.mkdir(parents=True)
    lock.write_text("circuit_open_restored", encoding="utf-8")
    backend = select_backend(
        _p("gpd_win_mini_2025"),
        root=root,
        ryzenadj_resolve=lambda: binary,
    )

    assert backend.recover_runtime_transaction()["ok"] is True

    result = backend.set_tdp(35, ac=True)

    assert result.ok is True
    assert result.applied_w == 37
    assert backend.safety_locked is True
    assert lock.exists() is True


def _mk_bios(root, version):
    with open(os.path.join(root, "sys/class/dmi/id/bios_version"), "w") as f:
        f.write(version + "\n")


def test_unverified_83n6_bios_keeps_the_boost_rail_floors_everywhere(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "lenovo-wmi-other-0")
    _mk_dmi(root, "LENOVO", "83N6")
    _mk_bios(root, "S0CN20WW")

    backend = select_backend(
        _p("legion_go_s"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert backend._rail_floors == {"pl2": 15, "pl3": 20}
    assert backend.menu_rail_floors == {}


_BOOST_RAILS = ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt")


def _go_s_83n6_s0cn26ww(root):
    """#1931 (PL1 5 W in a game, 15 W drawn): rails and ranges as the report read them."""
    _mk_fw(root, "lenovo-wmi-other-0")
    base = os.path.join(root, "sys/class/firmware-attributes/lenovo-wmi-other-0/attributes")
    for attr, current, maximum in zip(_BOOST_RAILS, (5, 15, 20), (33, 33, 35)):
        for leaf, value in (("current_value", current), ("max_value", maximum)):
            with open(os.path.join(base, attr, leaf), "w") as handle:
                handle.write(str(value))
    _mk_dmi(root, "LENOVO", "83N6")
    _mk_bios(root, "S0CN26WW")

    def rails():
        out = []
        for attr in _BOOST_RAILS:
            with open(os.path.join(base, attr, "current_value")) as handle:
                out.append(int(handle.read()))
        return tuple(out)

    backend = select_backend(_p("legion_go_s"), root=root, ryzenadj_resolve=_NO_RYZENADJ)
    return backend, rails


@pytest.mark.report(1931)
def test_s0cn26ww_applies_the_low_boost_rails_the_user_picked(tmp_path):
    backend, rails = _go_s_83n6_s0cn26ww(str(tmp_path))

    result = backend.set_levels(5, 5, 5, ac=False)

    assert result.ok is True
    assert rails() == (5, 5, 5)
    assert backend.menu_rail_floors == {"pl2": 15, "pl3": 20}


@pytest.mark.parametrize("accepts_write", [True, False], ids=["ignored", "rejected"])
def test_s0cn26ww_goes_back_to_the_floors_when_the_firmware_refuses(
    tmp_path, monkeypatch, accepts_write,
):
    backend, rails = _go_s_83n6_s0cn26ww(str(tmp_path))
    backend._readback_settle_delays = ()
    original_write = backend._write

    def refuse_low_boost(path, value):
        if "ppt_pl2_sppt" in path and str(value).isdigit() and int(value) < 15:
            return accepts_write
        return original_write(path, value)

    monkeypatch.setattr(backend, "_write", refuse_low_boost)

    assert backend.set_levels(7, 7, 7, ac=False).ok is False
    retry = backend.set_levels(7, 7, 7, ac=False)

    assert retry.ok is True
    assert rails() == (7, 15, 20)
    assert backend.level_limits()["pl2"]["min"] == 15


@pytest.mark.report(1931)
def test_s0cn26ww_keeps_low_boost_when_steamos_writes_at_the_same_time(tmp_path, monkeypatch):
    backend, rails = _go_s_83n6_s0cn26ww(str(tmp_path))
    backend._readback_settle_delays = ()
    original_write, original_observe = backend._write, backend.observe

    def steamos_flattens_then_observe():
        for rail in ("pl1", "pl2", "pl3"):
            original_write(backend._attr(_BOOST_RAILS[int(rail[-1]) - 1]), 9)
        return original_observe()

    monkeypatch.setattr(backend, "observe", steamos_flattens_then_observe)
    assert backend.set_levels(7, 7, 7, ac=False).ok is False
    monkeypatch.setattr(backend, "observe", original_observe)

    assert backend.set_levels(7, 7, 7, ac=False).ok is True
    assert rails() == (7, 7, 7)


def test_s0cn26ww_keeps_low_boost_after_an_unrelated_write_failure(tmp_path, monkeypatch):
    backend, _rails = _go_s_83n6_s0cn26ww(str(tmp_path))
    original_write = backend._write
    monkeypatch.setattr(
        backend, "_write",
        lambda path, value: "ppt_pl1_spl" not in path and original_write(path, value),
    )

    assert backend.set_levels(7, 7, 7, ac=False).ok is False
    assert backend.menu_rail_floors == {"pl2": 15, "pl3": 20}


def test_83n6_without_a_readable_bios_keeps_the_boost_rail_floors(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "lenovo-wmi-other-0")
    _mk_dmi(root, "LENOVO", "83N6")

    backend = select_backend(
        _p("legion_go_s"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert backend._rail_floors == {"pl2": 15, "pl3": 20}
    assert backend.menu_rail_floors == {}


def test_only_exact_legion_go_s_83n6_gets_menu_only_rail_floors(tmp_path):
    exact_root = str(tmp_path / "exact")
    _mk_fw(exact_root, "lenovo-wmi-other-0")
    _mk_dmi(exact_root, "LENOVO", "83N6")
    _mk_bios(exact_root, "S0CN27WW")
    exact = select_backend(
        _p("legion_go_s"),
        root=exact_root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    nearby_root = str(tmp_path / "nearby")
    _mk_fw(nearby_root, "lenovo-wmi-other-0")
    _mk_dmi(nearby_root, "LENOVO", "83L3")
    nearby = select_backend(
        _p("legion_go_s"),
        root=nearby_root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert exact.menu_rail_floors == {"pl2": 15, "pl3": 20}
    assert getattr(exact, "_rail_floors", None) == {}
    assert {rail: bound["min"] for rail, bound in exact.level_limits().items()} == {
        "pl1": 5,
        "pl2": 5,
        "pl3": 5,
    }
    assert nearby.menu_rail_floors == {}
    assert getattr(nearby, "_rail_floors", None) == {}
    assert nearby.low_battery_hold_strategy is None


def test_only_exact_legion_go_s_83n6_gets_the_unverified_low_battery_route(tmp_path):
    exact_root = str(tmp_path / "exact")
    _mk_dmi(exact_root, "LENOVO", "83N6")
    exact = factory.select_low_battery_hold_backend(
        _p("legion_go_s"),
        root=exact_root,
        ryzenadj_resolve=lambda: "/usr/bin/ryzenadj",
    )

    nearby_root = str(tmp_path / "nearby")
    _mk_dmi(nearby_root, "LENOVO", "83L3")
    nearby = factory.select_low_battery_hold_backend(
        _p("legion_go_s"),
        root=nearby_root,
        ryzenadj_resolve=lambda: "/usr/bin/ryzenadj",
    )

    generic_root = str(tmp_path / "generic")
    _mk_dmi(generic_root, "LENOVO", "83N6")
    generic = factory.select_low_battery_hold_backend(
        GENERIC,
        root=generic_root,
        ryzenadj_resolve=lambda: "/usr/bin/ryzenadj",
    )

    assert exact is not None
    assert exact.name == "ryzenadj-low-battery-hold"
    assert exact.low_battery_hold_strategy == "legion-go-s-83n6"
    assert exact.low_battery_level_limits() == {
        "pl1": {"min": 5, "max": 33},
        "pl2": {"min": 15, "max": 33},
        "pl3": {"min": 20, "max": 33},
    }
    assert exact.diagnostics()["readback_required"] is False
    assert exact.diagnostics()["unverified_hold_allowed"] is True
    assert exact.diagnostics()["unverified_hold_restore"] == {
        "pl1": 15,
        "pl2": 15,
        "pl3": 20,
    }
    assert nearby is None
    assert generic is None


@pytest.mark.parametrize("product_name", ("83L3", "83N6"))
@pytest.mark.parametrize("profile", ("low-power", "balanced", "performance"))
def test_exact_legion_go_s_recovers_named_profile_without_restoring_rails(
    tmp_path,
    monkeypatch,
    profile,
    product_name,
):
    root = str(tmp_path)
    backend, lock_path = _locked_legion_backend(
        root,
        product_name=product_name,
        current_profile=profile,
    )
    original_write = backend._write

    def firmware_owns_rails(path, value):
        if path.endswith("current_value"):
            return False
        return original_write(path, value)

    monkeypatch.setattr(backend, "_write", firmware_owns_rails)

    recovered = backend.recover_runtime_transaction()

    assert recovered["ok"] is True
    assert backend.read_profile() == profile
    assert backend.read_applied() == 21
    assert not os.path.exists(lock_path)


def test_exact_legion_go_s_83l3_confirms_named_profile_rollback_with_live_rails(
    tmp_path,
    monkeypatch,
):
    root = str(tmp_path)
    _mk_legion_firmware(root, "83L3", "low-power", current=(25, 25, 25))
    backend = select_backend(
        _p("legion_go_s"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )
    profile_path = os.path.join(
        root,
        "sys/class/platform-profile/platform-profile-0/profile",
    )
    original_write = backend._write

    def recalculate_named_profile_rails(path, value):
        if path.endswith("ppt_pl3_fppt/current_value") and value == 15:
            return original_write(path, 20)
        written = original_write(path, value)
        if path == profile_path and value == "low-power":
            _set_fw_current(root, "ppt_pl1_spl", 21)
            _set_fw_current(root, "ppt_pl2_sppt", 17)
            _set_fw_current(root, "ppt_pl3_fppt", 36)
        return written

    monkeypatch.setattr(backend, "_write", recalculate_named_profile_rails)

    result = backend.set_levels(15, 15, 15, ac=False)

    assert result.ok is False
    assert result.applied_w == 21
    assert "rollback confirmed" in result.detail
    assert backend.read_profile() == "low-power"
    assert backend.safety_locked is False
    assert backend.ready() is True


def test_exact_legion_go_s_83n6_low_power_boot_rollback_does_not_lock_tdp(
    tmp_path,
    monkeypatch,
):
    root = str(tmp_path)
    _mk_legion_firmware(root, "83N6", "low-power", current=(21, 17, 36))
    attrs = os.path.join(
        root,
        "sys/class/firmware-attributes/lenovo-wmi-other-0/attributes",
    )
    for attr, mx in (("ppt_pl1_spl", 15), ("ppt_pl2_sppt", 15), ("ppt_pl3_fppt", 20)):
        with open(os.path.join(attrs, attr, "max_value"), "w") as handle:
            handle.write(str(mx))
    backend = select_backend(
        _p("legion_go_s"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )
    profile_path = os.path.join(
        root,
        "sys/class/platform-profile/platform-profile-0/profile",
    )
    original_write = backend._write

    def low_power_firmware(path, value):
        profile = backend.read_profile()
        if path.endswith("ppt_pl1_spl/current_value") and profile == "custom":
            return original_write(path, 30)
        if path.endswith("current_value") and profile != "custom":
            return False
        written = original_write(path, value)
        if path == profile_path and value == "low-power":
            _set_fw_current(root, "ppt_pl1_spl", 21)
            _set_fw_current(root, "ppt_pl2_sppt", 17)
            _set_fw_current(root, "ppt_pl3_fppt", 36)
        return written

    monkeypatch.setattr(backend, "_write", low_power_firmware)
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)

    result = backend.set_levels(5, 15, 20, ac=False)

    assert result.ok is False
    assert "rollback confirmed" in result.detail
    assert backend.read_profile() == "low-power"
    assert backend.safety_locked is False
    assert backend.ready() is True


@pytest.mark.parametrize(
    ("product_name", "profile"),
    (("83L3", "custom"), ("83N6", "custom")),
)
def test_legion_go_s_keeps_strict_recovery_for_custom_profile(
    tmp_path,
    monkeypatch,
    product_name,
    profile,
):
    root = str(tmp_path)
    backend, lock_path = _locked_legion_backend(
        root,
        product_name=product_name,
        current_profile=profile,
    )
    original_write = backend._write

    def reject_rail_restore(path, value):
        if path.endswith("current_value"):
            return False
        return original_write(path, value)

    monkeypatch.setattr(backend, "_write", reject_rail_restore)

    recovered = backend.recover_runtime_transaction()

    assert recovered["ok"] is False
    assert backend.safety_locked is True
    assert os.path.exists(lock_path)


def test_exact_legion_go_s_83l3_without_platform_profile_recovers_strictly(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "lenovo-wmi-other-0")
    _mk_dmi(root, "LENOVO", "83L3")
    for attr, value in zip(
        ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"),
        (21, 17, 36),
    ):
        _set_fw_current(root, attr, value)
    lock_path = _arm_lenovo_transaction_lock(root, None)
    backend = select_backend(
        _p("legion_go_s"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    recovered = backend.recover_runtime_transaction()

    assert recovered["ok"] is True
    assert backend.read_applied() == 25
    assert not os.path.exists(lock_path)


@pytest.mark.parametrize(
    ("failure", "expected_detail"),
    (
        ("profile-unreadable", "platform-profile=unavailable"),
        ("lock-clear", "runtime lock clear failed"),
        ("unknown-profile", "firmware transaction profile invalid"),
        ("surface-changed", "firmware transaction surfaces changed"),
        ("rail-unreadable", "pl2=unavailable"),
    ),
)
@pytest.mark.parametrize("product_name", ("83L3", "83N6"))
def test_exact_legion_go_s_named_recovery_fails_closed(
    tmp_path,
    monkeypatch,
    failure,
    expected_detail,
    product_name,
):
    root = str(tmp_path)
    backend, lock_path = _locked_legion_backend(
        root,
        product_name=product_name,
        saved_profile="turbo" if failure == "unknown-profile" else None,
        snapshot=(
            {"firmware-attr:lenovo-wmi-other/pl1": 25}
            if failure == "surface-changed"
            else None
        ),
    )
    if failure == "profile-unreadable":
        monkeypatch.setattr(backend, "read_profile", lambda: None)
        monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    elif failure == "lock-clear":
        monkeypatch.setattr(backend._safety_lock, "clear", lambda: False)
    elif failure == "rail-unreadable":
        _set_fw_current(root, "ppt_pl2_sppt", "invalid")

    recovered = backend.recover_runtime_transaction()

    assert recovered["ok"] is False
    assert expected_detail in recovered["detail"]
    assert backend.safety_locked is True
    assert os.path.exists(lock_path)


@pytest.mark.parametrize("product_name", ("83L3", "83N6"))
def test_exact_legion_go_s_waits_for_async_firmware_readback(
    tmp_path,
    monkeypatch,
    product_name,
):
    root = str(tmp_path)
    _mk_fw(root, "lenovo-wmi-other-0")
    _mk_dmi(root, "LENOVO", product_name)
    backend = select_backend(
        _p("legion_go_s"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )
    stale = _observation(backend, 15, 15, 15)
    original_observe = backend.observe
    observations = iter((stale, stale, stale))

    def observe_after_firmware_settles():
        return next(observations, None) or original_observe()

    sleeps = []
    monkeypatch.setattr(backend, "observe", observe_after_firmware_settles)
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", sleeps.append)

    result = backend.set_levels(20, 20, 20, ac=True)

    assert result.ok is True
    assert result.applied_w == 20
    assert sleeps == [0.05, 0.10, 0.20]
    assert backend.diagnostics()["readback_settle_ms"] == 750


def test_exact_legion_go_s_83n6_applies_profile_safe_target_despite_low_firmware_max(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "lenovo-wmi-other-0", pl1_max=15)
    _mk_dmi(root, "LENOVO", "83N6")
    _set_fw_max(root, "ppt_pl2_sppt", 15)
    _set_fw_max(root, "ppt_pl3_fppt", 20)

    backend = select_backend(
        _p("legion_go_s"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )
    requested = {"pl1": 30, "pl2": 30, "pl3": 30}
    targets = build_targets(
        requested,
        backend.level_limits(),
        backend.observe(),
        probe_live_max=backend.probe_live_max_on_ac,
    )
    result = backend.apply_targets(targets.target, ac=True)

    assert targets.target == requested
    assert result.ok is True
    assert result.applied_w == 30


def test_exact_legion_go_s_83n6_does_not_unlock_unverified_boost_range(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "lenovo-wmi-other-0", pl1_max=15)
    _mk_dmi(root, "LENOVO", "83N6")
    _set_fw_max(root, "ppt_pl2_sppt", 15)
    _set_fw_max(root, "ppt_pl3_fppt", 20)
    backend = select_backend(
        _p("legion_go_s"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    targets = build_targets(
        {"pl1": 999, "pl2": 999, "pl3": 999},
        backend.level_limits(),
        backend.observe(),
        probe_live_max=backend.probe_live_max_on_ac,
    )

    assert targets.target == {"pl1": 40, "pl2": 40, "pl3": 40}


def test_exact_legion_go_s_83n6_uses_non_sentinel_live_max(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "lenovo-wmi-other-0", pl1_max=25)
    _mk_dmi(root, "LENOVO", "83N6")
    _set_fw_max(root, "ppt_pl2_sppt", 30)
    _set_fw_max(root, "ppt_pl3_fppt", 35)
    backend = select_backend(
        _p("legion_go_s"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    rails = backend.observe().surfaces[backend.name]

    assert {rail: reading.max_w for rail, reading in rails.items()} == {
        "pl1": 25,
        "pl2": 30,
        "pl3": 35,
    }


def test_exact_legion_go_s_83n6_diagnostics_keep_reported_sentinel_max(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "lenovo-wmi-other-0", pl1_max=15)
    _mk_dmi(root, "LENOVO", "83N6")
    _set_fw_max(root, "ppt_pl2_sppt", 15)
    _set_fw_max(root, "ppt_pl3_fppt", 20)
    backend = select_backend(
        _p("legion_go_s"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert backend.diagnostics() == {
        "boost_capped_to_active": True,
        "ignored_live_maxes": {},
        "probe_live_max_on_ac": True,
        "readback_settle_ms": 750,
        "reported_live_bounds": {
            "pl1": {"min": 5, "max": 15},
            "pl2": {"min": 5, "max": 15},
            "pl3": {"min": 5, "max": 20},
        },
    }


def test_exact_legion_go_s_83l3_battery_still_honours_low_firmware_max(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "lenovo-wmi-other-0", pl1_max=15)
    _mk_dmi(root, "LENOVO", "83L3")
    _set_fw_max(root, "ppt_pl2_sppt", 15)
    _set_fw_max(root, "ppt_pl3_fppt", 20)
    backend = select_backend(
        _p("legion_go_s"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    targets = build_targets(
        {"pl1": 30, "pl2": 30, "pl3": 30},
        backend.level_limits(),
        backend.observe(),
        probe_live_max=False,
    )

    assert backend.probe_live_max_on_ac is True
    assert targets.target == {"pl1": 15, "pl2": 15, "pl3": 20}


def test_exact_legion_go_s_83n6_without_pl1_firmware_attr_uses_ryzenadj(tmp_path):
    root = str(tmp_path)
    base = os.path.join(
        root,
        "sys/class/firmware-attributes/lenovo-wmi-other-0/attributes",
    )
    for attr in ("ppt_cpu_cl", "ppt_pl2_sppt", "ppt_pl3_fppt"):
        path = os.path.join(base, attr)
        os.makedirs(path, exist_ok=True)
        with open(os.path.join(path, "current_value"), "w") as handle:
            handle.write("15")
    _mk_dmi(root, "LENOVO", "83N6")

    backend = select_backend(
        _p("legion_go_s"),
        root=root,
        ryzenadj_resolve=lambda: "/usr/bin/ryzenadj",
    )

    assert backend.name == "ryzenadj"
    assert [item["candidate"] for item in backend.probe_trace] == [
        "lenovo",
        "asus",
        "msi",
        "ryzenadj",
    ]


def test_generic_device_does_not_get_83n6_rail_floors_from_dmi_alone(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "lenovo-wmi-other-0")
    _mk_dmi(root, "LENOVO", "83N6")

    backend = select_backend(
        GENERIC,
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert getattr(backend, "_rail_floors", None) == {}
    assert backend.menu_rail_floors == {}


def test_msi_uses_msi_firmware_attr(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "msi-wmi-platform")
    b = select_backend(_p("msi_claw_8_ai_plus"), root=root, ryzenadj_resolve=_NO_RYZENADJ)
    assert b.supported and "msi-wmi-platform" in b.name
    assert b.low_battery_hold_strategy == "primary"


def test_msi_claw_a8_never_uses_intel_msi_firmware_attr(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "msi-wmi-platform")

    backend = select_backend(
        _p("msi_claw_a8"),
        root=root,
        ryzenadj_resolve=lambda: "/usr/bin/ryzenadj",
    )

    assert backend.supported is True
    assert backend.name == "ryzenadj"
    assert [item["candidate"] for item in backend.probe_trace] == ["msi_a8", "ryzenadj"]


def test_msi_claw_a8_without_ryzenadj_fails_closed(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "msi-wmi-platform")

    backend = select_backend(
        _p("msi_claw_a8"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert isinstance(backend, NullBackend)
    assert [item["candidate"] for item in backend.probe_trace] == ["msi_a8", "ryzenadj"]


def test_steam_deck_uses_hwmon(tmp_path):
    root = str(tmp_path)
    _mk_hwmon(root)
    b = select_backend(_p("steam_deck_oled"), root=root, ryzenadj_resolve=_NO_RYZENADJ)
    assert b.supported and b.name == "steamdeck-hwmon"
    assert b.low_battery_hold_strategy == "primary"
    assert b.auto_tdp_safe is True


def test_steam_deck_without_fast_ppt_keeps_manual_tdp_but_disables_auto(tmp_path):
    root = str(tmp_path)
    _mk_hwmon(root)
    os.remove(os.path.join(root, "sys/class/hwmon/hwmon0/power2_cap"))

    backend = select_backend(
        _p("steam_deck_oled"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is True
    assert backend.auto_tdp_safe is False


@pytest.mark.parametrize("fast_ppt_state", ("unreadable", "unwritable"))
def test_steam_deck_unverifiable_fast_ppt_keeps_manual_tdp_but_disables_auto(
    tmp_path,
    monkeypatch,
    fast_ppt_state,
):
    root = str(tmp_path)
    _mk_hwmon(root)
    fast_ppt = os.path.join(root, "sys/class/hwmon/hwmon0/power2_cap")
    assert os.path.exists(fast_ppt)

    import tdp.steamdeck_hwmon as steamdeck_hwmon

    if fast_ppt_state == "unreadable":
        original_read = steamdeck_hwmon.read_int
        monkeypatch.setattr(
            steamdeck_hwmon,
            "read_int",
            lambda path: None if path == fast_ppt else original_read(path),
        )
    else:
        original_access = steamdeck_hwmon.os.access
        monkeypatch.setattr(
            steamdeck_hwmon.os,
            "access",
            lambda path, mode: (
                False if path == fast_ppt else original_access(path, mode)
            ),
        )

    backend = select_backend(
        _p("steam_deck_oled"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is True
    assert backend.auto_tdp_safe is False


def test_firmware_partial_primary_rails_keep_manual_tdp_but_disable_auto(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "asus-armoury")
    _mk_asus_legacy(root)
    rail_dir = os.path.join(
        root,
        "sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl3_fppt",
    )
    for leaf in ("current_value", "min_value", "max_value"):
        os.remove(os.path.join(rail_dir, leaf))
    os.rmdir(rail_dir)

    backend = select_backend(GENERIC, root=root, ryzenadj_resolve=_NO_RYZENADJ)

    result = backend.set_tdp(20, ac=True)

    assert result.ok is True
    assert backend.auto_tdp_safe is False


def test_asus_legacy_partial_rails_keep_manual_tdp_but_disable_auto(tmp_path):
    root = str(tmp_path)
    _mk_asus_legacy(root)
    os.remove(os.path.join(root, "sys/devices/platform/asus-nb-wmi/ppt_fppt"))

    backend = select_backend(
        _p("rog_ally_x"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is True
    assert backend.auto_tdp_safe is False


def test_asus_legacy_complete_rails_enable_auto_tdp(tmp_path):
    root = str(tmp_path)
    _mk_asus_legacy(root)

    backend = select_backend(
        _p("rog_ally_x"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert backend.name == "asus-nb-wmi"
    assert backend.auto_tdp_safe is True


def test_exact_steam_deck_factory_preserves_the_reported_overclock_baseline(tmp_path):
    root = str(tmp_path)
    _mk_hwmon(root, slow=25, fast=30)

    backend = select_backend(
        _p("steam_deck_oled"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert backend.name == "steamdeck-hwmon"
    assert backend.configured_tdp_state()["max_w"] == 25


def test_exact_steam_deck_never_falls_through_to_generic_amd_backends(tmp_path):
    backend = select_backend(
        _p("steam_deck_oled"),
        root=str(tmp_path),
        ryzenadj_resolve=lambda: "/usr/bin/ryzenadj",
    )

    assert isinstance(backend, NullBackend)
    assert [item["candidate"] for item in backend.probe_trace] == ["deck"]


def test_steam_machine_does_not_claim_ryzenadj_from_binary_presence(tmp_path):
    # Physical Fremont returns "unsupported model 124" from ryzenadj and exposes no
    # readable CPU watts/limit. A binary on disk is not a supported CPU TDP backend.
    backend = select_backend(
        _p("steam_machine"), root=str(tmp_path),
        ryzenadj_resolve=lambda: "/usr/bin/ryzenadj")
    assert backend.supported is False
    assert backend.name == "unsupported"
    assert "ryzenadj" not in [item["candidate"] for item in backend.probe_trace]


def test_falls_back_to_null_when_nothing_present(tmp_path):
    b = select_backend(_p("rog_ally_x"), root=str(tmp_path), ryzenadj_resolve=_NO_RYZENADJ)
    assert b.supported is False and b.name == "unsupported"
    assert [item["candidate"] for item in b.probe_trace] == [
        "asus",
        "asus_nb_wmi",
        "lenovo",
        "msi",
        "ryzenadj",
        "alib",
    ]
    assert all(item["supported"] is False for item in b.probe_trace)


def test_generic_amd_uses_ryzenadj_when_present(tmp_path):
    b = select_backend(GENERIC, root=str(tmp_path), ryzenadj_resolve=lambda: "/usr/bin/ryzenadj")
    assert b.supported and b.name == "ryzenadj"
    assert [item["candidate"] for item in b.probe_trace] == [
        "asus",
        "lenovo",
        "msi",
        "ryzenadj",
    ]


def test_only_exact_gpd_enables_ryzenadj_power_only_retry(tmp_path):
    root = str(tmp_path)
    _mk_dmi(root, "GPD", "G1617-02")
    binary = _mk_readable_ryzenadj(root)

    exact = select_backend(
        _p("gpd_win_mini_2025"),
        root=root,
        ryzenadj_resolve=lambda: binary,
    )
    other = select_backend(
        _p("onexplayer_f1pro"),
        root=root,
        ryzenadj_resolve=lambda: "/usr/bin/ryzenadj",
    )

    assert exact._power_only_retry is True
    assert other._power_only_retry is False


def test_gpd_profile_with_unrecognised_dmi_keeps_default_ryzenadj(tmp_path):
    root = str(tmp_path)
    _mk_dmi(root, "GPD", "G1617-03")
    binary = _mk_readable_ryzenadj(root)

    backend = select_backend(
        _p("gpd_win_mini_2025"),
        root=root,
        ryzenadj_resolve=lambda: binary,
    )

    assert backend._power_only_retry is False


@pytest.mark.parametrize("product", ("G1617-02", "G1617-02-L"))
def test_gpd_safe_range_survives_partial_readback_and_temperature_rejection(
    tmp_path,
    product,
):
    root = str(tmp_path)
    _mk_dmi(root, "GPD", product)
    binary, _state = _mk_gpd_partial_readback_ryzenadj(root)
    backend = select_backend(
        _p("gpd_win_mini_2025"),
        root=root,
        ryzenadj_resolve=lambda: binary,
    )

    result = backend.set_tdp(25, ac=True)

    assert backend.name == "ryzenadj"
    assert result.ok is True
    assert result.applied_w == 25
    assert "variant=power-only" in result.detail


def test_gpd_partial_readback_route_disables_auto_tdp(tmp_path):
    root = str(tmp_path)
    _mk_dmi(root, "GPD", "G1617-02")
    binary, _state = _mk_gpd_partial_readback_ryzenadj(root)

    backend = select_backend(
        _p("gpd_win_mini_2025"),
        root=root,
        ryzenadj_resolve=lambda: binary,
    )

    assert backend.auto_tdp_supported is False


def test_gpd_unvalidated_55w_request_stays_within_oem_ceiling(tmp_path):
    root = str(tmp_path)
    _mk_dmi(root, "GPD", "G1617-02")
    binary, state = _mk_gpd_partial_readback_ryzenadj(root)
    device = dataclasses.replace(
        _p("gpd_win_mini_2025"),
        experimental_tdp_max_ac=55,
    )
    backend = select_backend(
        device,
        root=root,
        ryzenadj_resolve=lambda: binary,
    )

    result = backend.set_tdp(55, ac=True)

    assert result.ok is True
    assert result.applied_w == 35
    with open(state) as handle:
        assert handle.read().strip() == "35"


def test_backend_probe_failure_is_recorded_and_falls_through(tmp_path, monkeypatch):
    calls = []

    def broken():
        calls.append("broken")
        raise OSError("probe failed")

    def working():
        calls.append("working")

        class Working(NullBackend):
            supported = True
            name = "working"

        return Working("x")

    def unreachable():
        calls.append("unreachable")
        raise AssertionError("lazy selection continued after a match")

    monkeypatch.setattr(
        factory,
        "_candidates",
        lambda *args, **kwargs: [broken, working, unreachable],
    )

    backend = select_backend(
        GENERIC,
        root=str(tmp_path),
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert backend.name == "working"
    assert calls == ["broken", "working"]
    assert backend.probe_trace == (
        {
            "candidate": "broken",
            "backend": None,
            "supported": False,
            "error": "OSError",
        },
        {
            "candidate": "working",
            "backend": "working",
            "supported": True,
        },
    )


def test_factory_continues_after_a_present_candidate_is_not_ready(
    tmp_path,
    monkeypatch,
):
    calls = []

    def unavailable():
        calls.append("unavailable")

        class Unavailable(NullBackend):
            supported = True
            name = "unavailable"

            def selection_ready(self):
                return False

        return Unavailable("x")

    def working():
        calls.append("working")

        class Working(NullBackend):
            supported = True
            name = "working"

        return Working("x")

    monkeypatch.setattr(
        factory,
        "_candidates",
        lambda *args, **kwargs: [unavailable, working],
    )

    backend = select_backend(
        GENERIC,
        root=str(tmp_path),
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert backend.name == "working"
    assert calls == ["unavailable", "working"]
    assert backend.probe_trace[0] == {
        "candidate": "unavailable",
        "backend": "unavailable",
        "supported": True,
        "ready": False,
    }


def _mk_rapl(root, base="intel-rapl-mmio/intel-rapl-mmio:0"):
    d = os.path.join(root, "sys/devices/virtual/powercap", base)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "name"), "w") as f:
        f.write("package-0")
    for i, name, uw in (
        (0, "long_term", 30_000_000),
        (1, "short_term", 37_000_000),
    ):
        with open(os.path.join(d, f"constraint_{i}_name"), "w") as f:
            f.write(name)
        with open(os.path.join(d, f"constraint_{i}_power_limit_uw"), "w") as f:
            f.write(str(uw))


def test_generic_amd_probes_firmware_attr_before_ryzenadj(tmp_path):
    # An unrecognised AMD handheld that exposes a firmware-attributes chip must use
    # it (real rails) instead of falling straight to ryzenadj.
    root = str(tmp_path)
    _mk_fw(root, "asus-armoury")
    b = select_backend(GENERIC, root=root, ryzenadj_resolve=lambda: "/usr/bin/ryzenadj")
    assert b.supported and "asus-armoury" in b.name


def test_generic_amd_uses_lenovo_firmware_attr_when_present(tmp_path):
    root = str(tmp_path)
    _mk_fw(root, "lenovo-wmi-other-0")
    b = select_backend(GENERIC, root=root, ryzenadj_resolve=_NO_RYZENADJ)
    assert b.supported and "lenovo-wmi-other" in b.name


def test_generic_intel_uses_rapl_and_not_ryzenadj(tmp_path):
    # An unrecognised Intel handheld must not be captured by ryzenadj (AMD-only)
    # just because the binary exists; RAPL powercap is the correct path.
    root = str(tmp_path)
    _mk_rapl(root)
    intel = dataclasses.replace(GENERIC, vendor="intel")
    b = select_backend(intel, root=root, ryzenadj_resolve=lambda: "/usr/bin/ryzenadj")
    assert b.supported and b.name == "intel-rapl"
    assert b.low_battery_hold_strategy == "primary"


def test_only_msi_claw_enables_dual_surface_rapl_auto_tdp(tmp_path):
    root = str(tmp_path)
    _mk_rapl(root)
    _mk_rapl(root, "intel-rapl/intel-rapl:0")
    _mk_dmi(root, "Micro-Star International Co., Ltd.", "Claw 8 AI+ A2VM")

    claw = select_backend(
        _p("msi_claw_8_ai_plus"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )
    generic = select_backend(
        dataclasses.replace(GENERIC, vendor="intel"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert claw.auto_tdp_safe is True
    assert claw._safety_lock._path == os.path.join(
        root,
        "run/panel-de-control/intel-rapl-transaction.lock",
    )
    assert claw._ownership_lock._path == os.path.join(
        root,
        "run/panel-de-control/ownership-intel-rapl.lock",
    )
    assert generic.auto_tdp_safe is False

    _mk_dmi(root, "Other Vendor", "Claw 8 AI+ A2VM")
    wrong_vendor = select_backend(
        _p("msi_claw_8_ai_plus"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert wrong_vendor.supported is True
    assert wrong_vendor.auto_tdp_safe is False
    assert wrong_vendor.set_tdp(18, ac=True).ok is True


def test_generic_intel_never_uses_ryzenadj(tmp_path):
    intel = dataclasses.replace(GENERIC, vendor="intel")
    b = select_backend(intel, root=str(tmp_path), ryzenadj_resolve=lambda: "/usr/bin/ryzenadj")
    assert b.name != "ryzenadj"


def test_known_rog_falls_through_to_ryzenadj(tmp_path):
    # Robustness: if a kernel update drops the ASUS chip, a known AMD device still
    # finds its AMD fallback (ryzenadj) instead of Null. intel-rapl is NOT used on
    # AMD — a RAPL write there can confirm without changing real TDP.
    root = str(tmp_path)
    _mk_rapl(root)
    b = select_backend(_p("rog_ally_x"), root=root, ryzenadj_resolve=lambda: "/usr/bin/ryzenadj")
    assert b.supported and b.name == "ryzenadj"
    assert b.low_battery_hold_strategy is None


def test_amd_never_uses_intel_rapl(tmp_path):
    # Even with RAPL present and no ryzenadj, an AMD device must not pick intel-rapl.
    root = str(tmp_path)
    _mk_rapl(root)
    b = select_backend(GENERIC, root=root, ryzenadj_resolve=_NO_RYZENADJ)
    assert b.name != "intel-rapl"


def _mk_acpi_call(root):
    d = os.path.join(root, "proc/acpi")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "call"), "w") as f:
        f.write("not called")


def test_generic_amd_uses_alib_when_acpi_call_present(tmp_path):
    # An unrecognised AMD handheld with no firmware-attributes chip drives TDP
    # via the ALIB acpi_call path (no bundled ryzenadj needed).
    root = str(tmp_path)
    _mk_acpi_call(root)
    b = select_backend(GENERIC, root=root, ryzenadj_resolve=_NO_RYZENADJ)
    assert b.supported and b.name == "acpi-alib"
    assert b.low_battery_hold_strategy is None


def test_ryzenadj_precedes_alib(tmp_path):
    # With both generic-AMD backends available, ryzenadj is selected before ALIB.
    root = str(tmp_path)
    _mk_acpi_call(root)
    b = select_backend(GENERIC, root=root, ryzenadj_resolve=lambda: "/usr/bin/ryzenadj")
    assert b.name == "ryzenadj"


def test_onexplayer_apex_prefers_readable_ryzenadj_over_alib(tmp_path):
    root = str(tmp_path)
    _mk_acpi_call(root)

    backend = select_backend(
        _p("onexplayer_apex"),
        root=root,
        ryzenadj_resolve=lambda: "/usr/bin/ryzenadj",
    )

    assert backend.name == "ryzenadj"
    assert [item["candidate"] for item in backend.probe_trace] == ["ryzenadj"]


def test_onexplayer_apex_alib_reaches_cooler_ceiling_only_on_charger(tmp_path):
    root = str(tmp_path)
    _mk_acpi_call(root)
    backend = select_backend(_p("onexplayer_apex"), root=root,
                             ryzenadj_resolve=_NO_RYZENADJ)

    assert backend.name == "acpi-alib"
    assert backend._write_limits.max_ac_w == 120
    assert backend._write_limits.max_w == 55


def test_onexplayer_apex_falls_back_to_alib_without_ryzenadj(tmp_path):
    root = str(tmp_path)
    _mk_acpi_call(root)

    backend = select_backend(
        _p("onexplayer_apex"),
        root=root,
        ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert backend.name == "acpi-alib"
    assert [item["candidate"] for item in backend.probe_trace] == [
        "ryzenadj",
        "ryzenadj_unverified",
        "alib",
    ]


def _mk_unreadable_ryzenadj(root):
    log = os.path.join(root, "unreadable-ryzenadj-writes")
    path = os.path.join(root, "unreadable-ryzenadj")
    with open(path, "w") as handle:
        handle.write(
            "#!/bin/sh\n"
            "if [ \"$1\" = \"-i\" ]; then\n"
            "  echo 'Unable to get memory access' >&2\n"
            "  exit 255\n"
            "fi\n"
            f"echo \"$@\" >> '{log}'\n"
        )
    os.chmod(path, 0o755)
    return path, log


def _f1_marker(root):
    return os.path.join(
        root, "run/panel-de-control/ryzenadj-onexplayer_f1.unreadable"
    )


def test_onexplayer_f1_unreadable_ryzenadj_yields_without_writing(tmp_path):
    root = str(tmp_path)
    binary, writes = _mk_unreadable_ryzenadj(root)
    backend = select_backend(
        _p("onexplayer_f1"), root=root, ryzenadj_resolve=lambda: binary,
    )
    assert backend.name == "ryzenadj"

    assert backend.probe() is False

    assert backend.safety_locked is False
    assert backend.yields_to_next_route is True
    assert backend.reselection_safe_after_use is True
    assert backend.selection_ready() is False
    assert os.path.exists(writes) is False
    with open(_f1_marker(root)) as handle:
        marker = json.loads(handle.read())
    assert marker == {
        "rc": 255,
        "stderr": "Unable to get memory access",
        "stdout_head": "",
    }
    assert backend.diagnostics()["last_read_error"] == marker
    assert backend.set_tdp(20, ac=True).ok is False
    assert os.path.exists(writes) is False


def test_onexplayer_f1_reselects_unconfirmed_ryzenadj_after_unreadable_boot(tmp_path):
    root = str(tmp_path)
    binary, _writes = _mk_unreadable_ryzenadj(root)
    _mk_acpi_call(root)
    select_backend(
        _p("onexplayer_f1"), root=root, ryzenadj_resolve=lambda: binary,
    ).probe()

    backend = select_backend(
        _p("onexplayer_f1"), root=root, ryzenadj_resolve=lambda: binary,
    )

    assert backend.name == "ryzenadj-unverified"
    trace = backend.probe_trace
    assert [item["candidate"] for item in trace] == [
        "asus", "lenovo", "msi", "ryzenadj", "ryzenadj_unverified",
    ]
    assert trace[3]["ready"] is False
    assert trace[3]["readback_state"] == "unreadable_this_boot"
    assert "Unable to get memory access" in trace[3]["read_error"]
    assert backend._write_limits.max_w == 30


def test_onexplayer_f1_without_ryzenadj_uses_alib(tmp_path):
    root = str(tmp_path)
    _mk_acpi_call(root)

    backend = select_backend(
        _p("onexplayer_f1"), root=root, ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert backend.name == "acpi-alib"
    assert [item["candidate"] for item in backend.probe_trace][-3:] == [
        "ryzenadj", "ryzenadj_unverified", "alib",
    ]


def test_onexplayer_f1_unconfirmed_ryzenadj_has_no_auto_or_extra_range(tmp_path):
    root = str(tmp_path)
    binary, writes = _mk_unreadable_ryzenadj(root)
    select_backend(
        _p("onexplayer_f1"), root=root, ryzenadj_resolve=lambda: binary,
    ).probe()

    backend = select_backend(
        _p("onexplayer_f1"), root=root, ryzenadj_resolve=lambda: binary,
    )

    assert backend.name == "ryzenadj-unverified"
    assert [item["candidate"] for item in backend.probe_trace][-1] == "ryzenadj_unverified"
    assert backend.readback is False
    assert backend.auto_tdp_supported is False
    assert backend.auto_tdp_safe is False
    result = backend.set_tdp(40, ac=True)
    assert result.ok is True
    assert result.applied_w is None
    assert backend.manual_write_max_ac == 30
    with open(writes) as handle:
        lines = handle.read().splitlines()
    assert lines and all(
        line == "--stapm-limit 30000 --fast-limit 30000 --slow-limit 30000"
        for line in lines
    )


def _mk_static_ryzenadj(root, watts=28):
    path = os.path.join(root, "readable-ryzenadj")
    with open(path, "w") as handle:
        handle.write(
            "#!/bin/sh\n"
            "if [ \"$1\" = \"-i\" ]; then\n"
            f"  printf '| STAPM LIMIT | {watts}.000 | stapm-limit |\\n'\n"
            f"  printf '| PPT LIMIT FAST | {watts}.000 | fast-limit |\\n'\n"
            f"  printf '| PPT LIMIT SLOW | {watts}.000 | slow-limit |\\n'\n"
            "fi\n"
        )
    os.chmod(path, 0o755)
    return path


def test_onexplayer_f1_readable_ryzenadj_keeps_strict_route(tmp_path):
    root = str(tmp_path)
    binary = _mk_static_ryzenadj(root)
    _mk_acpi_call(root)

    backend = select_backend(
        _p("onexplayer_f1"), root=root, ryzenadj_resolve=lambda: binary,
    )

    assert backend.name == "ryzenadj"
    assert backend.probe() is True
    assert backend.yields_to_next_route is False
    assert os.path.exists(_f1_marker(root)) is False


def test_onexplayer_f1_later_read_failure_does_not_mark_the_boot(tmp_path):
    root = str(tmp_path)
    binary = _mk_static_ryzenadj(root)
    backend = select_backend(
        _p("onexplayer_f1"), root=root, ryzenadj_resolve=lambda: binary,
    )
    assert backend.probe() is True
    os.chmod(binary, 0o644)

    assert backend.set_tdp(20, ac=True).ok is False

    assert backend.yields_to_next_route is False
    assert os.path.exists(_f1_marker(root)) is False


def _apex_marker(root):
    return os.path.join(
        root, "run/panel-de-control/ryzenadj-onexplayer_apex.unreadable"
    )


def test_onexplayer_apex_readable_ryzenadj_stays_after_probe(tmp_path):
    root = str(tmp_path)
    binary = _mk_static_ryzenadj(root)
    _mk_acpi_call(root)
    backend = select_backend(
        _p("onexplayer_apex"), root=root, ryzenadj_resolve=lambda: binary,
    )

    assert backend.probe_pending is True
    assert backend.probe() is True
    assert backend.probe_pending is False
    assert backend.yields_to_next_route is False
    assert backend.auto_tdp_safe is True
    assert os.path.exists(_apex_marker(root)) is False


def test_onexplayer_apex_unreadable_ryzenadj_yields_to_unconfirmed_writes(tmp_path):
    root = str(tmp_path)
    binary, writes = _mk_unreadable_ryzenadj(root)
    _mk_acpi_call(root)
    first = select_backend(
        _p("onexplayer_apex"), root=root, ryzenadj_resolve=lambda: binary,
    )
    assert first.name == "ryzenadj"

    assert first.probe() is False
    assert first.safety_locked is False
    assert first.reselection_safe_after_use is True
    assert os.path.exists(writes) is False

    backend = select_backend(
        _p("onexplayer_apex"), root=root, ryzenadj_resolve=lambda: binary,
    )
    assert backend.name == "ryzenadj-unverified"
    assert [item["candidate"] for item in backend.probe_trace] == [
        "ryzenadj", "ryzenadj_unverified",
    ]


def test_onexplayer_apex_without_alib_keeps_unconfirmed_ryzenadj(tmp_path):
    root = str(tmp_path)
    binary, _writes = _mk_unreadable_ryzenadj(root)
    select_backend(
        _p("onexplayer_apex"), root=root, ryzenadj_resolve=lambda: binary,
    ).probe()

    backend = select_backend(
        _p("onexplayer_apex"), root=root, ryzenadj_resolve=lambda: binary,
    )

    assert backend.name == "ryzenadj-unverified"
    assert backend.auto_tdp_supported is False
    assert backend.set_tdp(55, ac=False).ok is True


@pytest.mark.parametrize(
    "key", ("onexplayer_superx", "rog_flow_z13", "ayaneo_3"),
)
def test_strict_ryzenadj_handhelds_yield_when_unreadable(tmp_path, key):
    root = str(tmp_path)
    binary, writes = _mk_unreadable_ryzenadj(root)
    _mk_acpi_call(root)
    first = select_backend(_p(key), root=root, ryzenadj_resolve=lambda: binary)
    assert first.name == "ryzenadj"

    assert first.probe() is False
    assert first.yields_to_next_route is True
    assert os.path.exists(writes) is False

    backend = select_backend(_p(key), root=root, ryzenadj_resolve=lambda: binary)
    assert backend.name == "ryzenadj-unverified"


@pytest.mark.parametrize("key", ("zotac_gaming_zone", "gpd_win_mini_2025", "aokzoe_a1x"))
def test_unreadable_yield_leaves_other_ryzenadj_routes_alone(tmp_path, key):
    root = str(tmp_path)
    binary, _writes = _mk_unreadable_ryzenadj(root)
    _mk_acpi_call(root)
    backend = select_backend(_p(key), root=root, ryzenadj_resolve=lambda: binary)

    assert backend.name == "ryzenadj"
    backend.probe()
    assert backend.yields_to_next_route is False
    assert [item["candidate"] for item in backend.probe_trace][-1] == "ryzenadj"


def test_firmware_attr_still_wins_over_alib(tmp_path):
    # A firmware-attributes chip must still be chosen ahead of ALIB (real rails).
    root = str(tmp_path)
    _mk_fw(root, "asus-armoury")
    _mk_acpi_call(root)
    b = select_backend(GENERIC, root=root, ryzenadj_resolve=_NO_RYZENADJ)
    assert "asus-armoury" in b.name


def test_known_rog_falls_through_to_ryzenadj_before_alib(tmp_path):
    # If a kernel update drops the ASUS chip, a known AMD device reaches its AMD
    # fallback: ryzenadj first, then ALIB. With both available, ryzenadj wins.
    root = str(tmp_path)
    _mk_acpi_call(root)
    b = select_backend(_p("rog_ally_x"), root=root, ryzenadj_resolve=lambda: "/usr/bin/ryzenadj")
    assert b.name == "ryzenadj"


def test_known_rog_falls_through_to_alib_when_no_ryzenadj(tmp_path):
    # ALIB still catches a known AMD device when the ryzenadj binary is absent.
    root = str(tmp_path)
    _mk_acpi_call(root)
    b = select_backend(_p("rog_ally_x"), root=root, ryzenadj_resolve=_NO_RYZENADJ)
    assert b.name == "acpi-alib"


def test_generic_intel_never_uses_alib(tmp_path):
    # ALIB is an AMD path; an Intel host must not pick it even if acpi_call exists.
    root = str(tmp_path)
    _mk_acpi_call(root)
    intel = dataclasses.replace(GENERIC, vendor="intel")
    b = select_backend(intel, root=root, ryzenadj_resolve=lambda: "/usr/bin/ryzenadj")
    assert b.name != "acpi-alib"


def test_ryzenadj_still_used_when_no_alib(tmp_path):
    # No acpi_call interface -> ALIB unsupported -> ryzenadj remains the fallback.
    b = select_backend(GENERIC, root=str(tmp_path), ryzenadj_resolve=lambda: "/usr/bin/ryzenadj")
    assert b.name == "ryzenadj"


def _mk_amdgpu_powercap(root):
    d = os.path.join(root, "sys/class/hwmon/hwmon0")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "name"), "w") as f:
        f.write("amdgpu")
    with open(os.path.join(d, "power1_cap"), "w") as f:
        f.write("15000000")


def test_amd_does_not_hijack_gpu_power_cap_as_tdp(tmp_path):
    # steamdeck-hwmon matches any power*_cap chip, incl. amdgpu's GPU cap. A non-Deck
    # AMD device must NOT drive the GPU cap as TDP — it falls to ryzenadj.
    root = str(tmp_path)
    _mk_amdgpu_powercap(root)
    b = select_backend(_p("rog_ally_x"), root=root, ryzenadj_resolve=lambda: "/usr/bin/ryzenadj")
    assert b.name != "steamdeck-hwmon"
    assert b.name == "ryzenadj"


def _ignore_rails_until_custom_rearm(backend, root):
    profile_path = os.path.join(
        root, "sys/class/platform-profile/platform-profile-0/profile",
    )
    firmware = {"armed": False, "left_custom": False}
    original_write = backend._write

    def firmware_write(path, value):
        if path == profile_path:
            if str(value) != "custom":
                firmware["left_custom"] = True
            elif firmware["left_custom"]:
                firmware["armed"] = True
            return original_write(path, value)
        return original_write(path, value) if firmware["armed"] else True

    backend._write = firmware_write


@pytest.mark.report(755)
def test_go_s_83l3_selected_backend_recovers_firmware_that_ignores_custom_writes(tmp_path):
    root = str(tmp_path)
    _mk_legion_firmware(root, "83L3", "custom", current=(30, 15, 20))
    backend = select_backend(_p("legion_go_s"), root=root, ryzenadj_resolve=_NO_RYZENADJ)
    _ignore_rails_until_custom_rearm(backend, root)
    before = backend.observe()
    safe = {rail: {"min": 5, "max": 33} for rail in ("pl1", "pl2", "pl3")}
    targets = build_targets({"pl1": 8, "pl2": 8, "pl3": 8}, safe, before)

    result = backend.set_levels(
        targets.target["pl1"], targets.target["pl2"], targets.target["pl3"], ac=False,
    )

    assert backend.name == "firmware-attr:lenovo-wmi-other"
    assert result.ok is True
    rails = backend.observe().surfaces[backend.name]
    assert {rail: reading.applied_w for rail, reading in rails.items()} == {
        "pl1": 8, "pl2": 8, "pl3": 8,
    }
    assert backend.diagnostics()["custom_rearm"] == {"last": "recovered", "return_pending": False}


def test_custom_rearm_is_not_selected_for_other_legion_go_s_dmi(tmp_path):
    root = str(tmp_path)
    _mk_legion_firmware(root, "83N6", "custom", current=(30, 15, 20))
    backend = select_backend(_p("legion_go_s"), root=root, ryzenadj_resolve=_NO_RYZENADJ)

    assert "custom_rearm" not in backend.diagnostics()


_AMD_RYZENADJ_KEYS = (
    "rog_xbox_ally_x20",
    "rog_xbox_ally_x",
    "rog_xbox_ally",
    "rog_ally_x",
    "rog_ally",
    "legion_go_2",
    "legion_go_s",
    "legion_go",
    "onexplayer_apex",
    "onexplayer_superx",
    "zotac_gaming_zone",
    "rog_flow_z13",
    "onexplayer_f1",
    "ayaneo_3",
    "aokzoe_a1x",
    "gpd_win_mini_2025",
    "msi_claw_a8",
    "onexplayer_f1pro",
    "gpd_win5",
    "gpd_win_max_2",
)


@pytest.mark.parametrize("key", _AMD_RYZENADJ_KEYS)
def test_every_ryzenadj_handheld_keeps_auto_tdp(tmp_path, key):
    backend = select_backend(
        _p(key),
        root=str(tmp_path),
        ryzenadj_resolve=lambda: "/usr/bin/ryzenadj",
    )

    assert backend.name == "ryzenadj"
    assert backend.auto_tdp_supported is True
    assert backend.auto_tdp_safe is True


def test_generic_amd_ryzenadj_keeps_auto_tdp(tmp_path):
    backend = select_backend(
        GENERIC,
        root=str(tmp_path),
        ryzenadj_resolve=lambda: "/usr/bin/ryzenadj",
    )

    assert backend.name == "ryzenadj"
    assert backend.auto_tdp_safe is True


def test_route_not_honored_this_boot_moves_to_the_next_route(tmp_path):
    root = str(tmp_path)
    binary, _writes = _mk_unreadable_ryzenadj(root)
    _mk_acpi_call(root)
    select_backend(
        _p("onexplayer_apex"), root=root, ryzenadj_resolve=lambda: binary,
    ).probe()
    assert factory.mark_route_not_honored(
        _p("onexplayer_apex"), "ryzenadj-unverified", "70W at 30W", root=root,
    )

    backend = select_backend(
        _p("onexplayer_apex"), root=root, ryzenadj_resolve=lambda: binary,
    )

    assert backend.name == "acpi-alib"
    assert backend.measured_verification is True
    assert backend.measured_not_honored is False
    assert backend.probe_trace[1]["not_honored_this_boot"] is True


def test_last_route_not_honored_is_kept_instead_of_dropping_tdp(tmp_path):
    root = str(tmp_path)
    _mk_acpi_call(root)
    factory.mark_route_not_honored(
        _p("onexplayer_apex"), "acpi-alib", "70W at 30W", root=root,
    )

    backend = select_backend(
        _p("onexplayer_apex"), root=root, ryzenadj_resolve=_NO_RYZENADJ,
    )

    assert backend.name == "acpi-alib"
    assert backend.supported is True
    assert backend.measured_not_honored is True


def test_strict_ryzenadj_recovers_after_a_transient_read_loss(tmp_path):
    root = str(tmp_path)
    binary = _mk_static_ryzenadj(root)
    backend = select_backend(
        _p("onexplayer_superx"), root=root, ryzenadj_resolve=lambda: binary,
    )
    assert backend.probe() is True
    assert backend.set_tdp(28, ac=True).ok is True
    os.chmod(binary, 0o644)
    assert backend.set_tdp(30, ac=True).ok is False
    assert backend.supported is False
    assert backend.probe_pending is True

    assert backend.probe() is False
    os.chmod(binary, 0o755)
    assert backend.probe() is True

    assert backend.supported is True
    assert backend.safety_locked is False
    assert backend.diagnostics()["readback_state"] == "ready"


def test_go_2_lock_with_changed_surfaces_hands_off_instead_of_retrying_forever(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    root = str(tmp_path)
    _mk_legion_firmware(root, "83N0", "custom", current=(28, 28, 30))
    lock_path = _arm_lenovo_transaction_lock(
        root,
        "custom",
        snapshot={"firmware-attr:lenovo-wmi-other/pl9": 35},
    )
    backend = select_backend(_p("legion_go_2"), root=root, ryzenadj_resolve=_NO_RYZENADJ)

    recovered = backend.recover_runtime_transaction()

    assert recovered == {"ok": True, "detail": "firmware handed off to balanced"}
    assert backend.read_profile() == "balanced"
    assert not os.path.exists(lock_path)


def test_lock_with_changed_surfaces_and_no_handoff_profile_stays_locked(tmp_path):
    root = str(tmp_path)
    _mk_legion_firmware(root, "83E1", "custom")
    lock_path = _arm_lenovo_transaction_lock(
        root,
        "custom",
        snapshot={"firmware-attr:lenovo-wmi-other/pl9": 35},
    )
    backend = select_backend(_p("legion_go"), root=root, ryzenadj_resolve=_NO_RYZENADJ)

    recovered = backend.recover_runtime_transaction()

    assert recovered["ok"] is False
    assert "surfaces changed" in recovered["detail"]
    assert os.path.exists(lock_path)


def test_playstation_5_does_not_claim_ryzenadj_from_binary_presence(tmp_path):
    # ryzenadj on the PS5 APU answers "Fam17h: unsupported model 72"
    # with exit 255, so a bundled binary must not become a TDP capability.
    backend = select_backend(
        _p("playstation_5"), root=str(tmp_path),
        ryzenadj_resolve=lambda: "/usr/bin/ryzenadj")
    assert backend.supported is False
    assert list(backend.probe_trace) == []


def test_go2_handoff_reconfirms_fallback_after_profile_changes(tmp_path, monkeypatch):
    backend, firmware, _lock, clock = _stuck_go_2_lock(tmp_path, monkeypatch)
    backend.recover_runtime_transaction()
    backend.set_profile("custom")
    waiting = backend.set_levels(18, 18, 18, ac=True)
    assert "handed off to balanced" not in waiting.detail
    assert backend.diagnostics()["firmware_handoff"]["observed_profile"] == "custom"
    clock["now"] += 31
    failed = backend.set_levels(18, 18, 18, ac=True)
    assert not failed.ok
    assert failed.failure_kind is None
    assert backend.read_profile() == "balanced"
    assert backend.diagnostics()["firmware_handoff"]["retry_in_s"] == 60
    firmware["arms"] = True
    clock["now"] += 61
    assert backend.set_levels(18, 18, 18, ac=True).ok
    assert backend.read_applied() == 18
    assert "firmware_handoff" not in backend.diagnostics()


@pytest.mark.parametrize("failure", ["write", "readback"])
def test_go2_failed_fallback_stays_locked_until_confirmed(tmp_path, monkeypatch, failure):
    backend, _firmware, lock_path, clock = _stuck_go_2_lock(tmp_path, monkeypatch)
    backend.recover_runtime_transaction()
    backend.set_profile("custom")
    model_write = backend._write

    def reject_fallback(path, value):
        if path.endswith("/profile") and value == "balanced":
            return failure == "readback"
        return model_write(path, value)

    backend._write = reject_fallback
    clock["now"] += 31
    assert not backend.set_levels(18, 18, 18, ac=True).ok
    assert backend.safety_locked
    assert os.path.exists(lock_path)
    assert backend.diagnostics()["transaction_lock"]["state"] == "handoff_pending"
    assert not backend.recover_runtime_transaction()["ok"]
    assert backend.safety_locked
    backend._write = model_write
    assert backend.recover_runtime_transaction()["ok"]
    assert backend.read_profile() == "balanced"
    assert not backend.safety_locked
    assert not os.path.exists(lock_path)


def test_go2_pending_handoff_recovers_after_plugin_restart(tmp_path, monkeypatch):
    backend, _firmware, lock_path, clock = _stuck_go_2_lock(tmp_path, monkeypatch)
    backend.recover_runtime_transaction()
    backend.set_profile("custom")
    model_write = backend._write
    backend._write = lambda path, value: (
        False if path.endswith("/profile") and value == "balanced"
        else model_write(path, value)
    )
    clock["now"] += 31
    backend.set_levels(18, 18, 18, ac=True)
    assert backend.safety_locked
    restarted = select_backend(
        _p("legion_go_2"), root=str(tmp_path), ryzenadj_resolve=_NO_RYZENADJ,
    )
    assert restarted.safety_locked
    assert restarted.recover_runtime_transaction()["ok"]
    assert restarted.read_profile() == "balanced"
    assert not restarted.safety_locked
    assert not os.path.exists(lock_path)


@pytest.mark.parametrize("failure,stage", [
    ("write", "profile_write"), ("readback", "profile_readback"),
    ("clear", "lock_clear"), (None, "confirmed"),
])
def test_go2_handoff_journal_identifies_failure_stage(tmp_path, monkeypatch, failure, stage):
    import journal
    from types import SimpleNamespace
    backend, _firmware, _lock, _clock = _stuck_go_2_lock(tmp_path, monkeypatch)
    events = []
    monkeypatch.setattr(journal, "active", SimpleNamespace(
        write=lambda *args, **data: events.append((args, data)),
    ))
    original_write = backend._write
    if failure in ("write", "readback"):
        backend._write = lambda path, value: (
            failure == "readback" if path.endswith("/profile")
            else original_write(path, value)
        )
    if failure == "clear":
        monkeypatch.setattr(backend._safety_lock, "clear", lambda: False)
    assert backend._hand_off_to_firmware() is (failure is None)
    event = events[-1][1]
    assert event["operation"] == "firmware_handoff"
    assert event["result"]["stage"] == stage
    if failure == "readback":
        assert event["result"]["observed_profile"] == "custom"


_MSI = "Micro-Star International Co., Ltd."


def _mk_claw_ex_dmi(root):
    d = os.path.join(root, "sys/class/dmi/id")
    os.makedirs(d, exist_ok=True)
    for name, value in (
        ("sys_vendor", _MSI),
        ("product_name", "Claw 8 EX AI+ CG3EM"),
        ("board_name", "MS-1T91"),
    ):
        with open(os.path.join(d, name), "w") as handle:
            handle.write(value)


def test_claw_8_ex_drives_both_rapl_surfaces_instead_of_unhonored_firmware(tmp_path):
    # msi-wmi-platform echoes the write while RAPL keeps the firmware 40/50 W.
    root = str(tmp_path)
    _mk_claw_ex_dmi(root)
    _mk_fw(root, "msi-wmi-platform")
    _mk_rapl(root)
    _mk_rapl(root, base="intel-rapl/intel-rapl:0")

    backend = select_backend(
        _p("msi_claw_8_ex_ai_plus"), root=root, ryzenadj_resolve=_NO_RYZENADJ
    )

    assert backend.supported is True
    assert backend.name.startswith("intel-rapl")
    assert backend.auto_tdp_safe is False
    assert backend.set_tdp(12, False).ok is True
    for base in ("intel-rapl-mmio/intel-rapl-mmio:0", "intel-rapl/intel-rapl:0"):
        path = os.path.join(
            root, "sys/devices/virtual/powercap", base, "constraint_0_power_limit_uw"
        )
        with open(path) as handle:
            assert int(handle.read()) == 12_000_000
    with open(os.path.join(
        root,
        "sys/class/firmware-attributes/msi-wmi-platform/attributes/ppt_pl1_spl/current_value",
    )) as handle:
        assert handle.read() == "15"


def test_claw_8_ex_keeps_firmware_route_when_rapl_is_absent(tmp_path):
    root = str(tmp_path)
    _mk_claw_ex_dmi(root)
    _mk_fw(root, "msi-wmi-platform")

    backend = select_backend(
        _p("msi_claw_8_ex_ai_plus"), root=root, ryzenadj_resolve=_NO_RYZENADJ
    )

    assert backend.supported is True
    assert "msi-wmi-platform" in backend.name
    assert [item["candidate"] for item in backend.probe_trace] == ["intel", "msi"]


def test_every_intel_handheld_drives_both_rapl_surfaces(tmp_path):
    root = str(tmp_path)
    _mk_rapl(root)
    _mk_rapl(root, base="intel-rapl/intel-rapl:0")

    backend = select_backend(_p("msi_claw_8_ai_plus"), root=root, ryzenadj_resolve=_NO_RYZENADJ)

    assert backend.name.startswith("intel-rapl")
    assert backend.set_tdp(12, False).ok is True
    for base in ("intel-rapl-mmio/intel-rapl-mmio:0", "intel-rapl/intel-rapl:0"):
        path = os.path.join(root, "sys/devices/virtual/powercap", base, "constraint_0_power_limit_uw")
        with open(path) as handle:
            assert int(handle.read()) == 12_000_000
    assert backend.release() is True
    for base, firmware in (
        ("intel-rapl-mmio/intel-rapl-mmio:0", 30_000_000),
        ("intel-rapl/intel-rapl:0", 30_000_000),
    ):
        path = os.path.join(root, "sys/devices/virtual/powercap", base, "constraint_0_power_limit_uw")
        with open(path) as handle:
            assert int(handle.read()) == firmware


def test_exact_legion_go_2_83n1_low_battery_pin_does_not_lock_tdp(tmp_path, monkeypatch):
    # The 83N1 firmware runs its own rails at <=20 % battery and ignores
    # writes; nothing Panel wrote is left, so TDP must stay available.
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    root = str(tmp_path)
    _mk_legion_firmware(root, "83N1", "custom", current=(30, 30, 30))
    backend = select_backend(_p("legion_go_2"), root=root, ryzenadj_resolve=_NO_RYZENADJ)
    _go_2_firmware_out_of_custom(backend, root)
    lock_path = os.path.join(root, "run/panel-de-control/firmware-lenovo-wmi-other.lock")

    result = backend.set_levels(17, 17, 17, ac=False)

    assert result.ok is False
    assert result.failure_kind == "target_not_applied"
    assert backend.ready() is True
    assert not os.path.exists(lock_path)


def test_flow_puts_the_chip_back_below_its_driver_minimums_after_a_refusal(tmp_path, monkeypatch):
    _armoury, legacy = _flow_with_model_minimums(str(tmp_path))
    backend = _flow_backend(str(tmp_path))
    nodes = ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_fppt")
    chip, write = {}, backend._write

    def last_write_wins(path, value):
        if path == os.path.join(legacy, "ppt_pl1_spl") and int(value) == 12:
            return False
        node = "ppt_fppt" if "ppt_pl3_fppt" in path else next((name for name in nodes if name in path), None)
        chip[node] = int(value)
        return write(path, value)

    monkeypatch.setattr(backend, "_write", last_write_wins)
    assert backend.set_levels(15, 15, 15, ac=True).ok
    assert not backend.set_levels(12, 12, 12, ac=True).ok
    assert [chip[node] for node in nodes] == [15, 15, 15]
    assert backend.read_applied() == 15


def test_predator_atlas_8_drives_rapl_within_its_own_limits(tmp_path):
    root = str(tmp_path)
    _mk_rapl(root)
    backend = select_backend(_p("acer_predator_atlas_8"), root=root, ryzenadj_resolve=_NO_RYZENADJ)
    limits = backend.get_limits()
    assert (backend.name, limits.min_w, limits.max_w, limits.max_ac_w) == ("intel-rapl", 8, 35, 40)
    assert backend.auto_tdp_safe is False


def test_panels_own_profile_writes_are_told_apart_from_other_programs(tmp_path):
    from tdp import profile_writes
    from tdp.profile_bands import BandedProfile

    root = str(tmp_path)
    _mk_legion_firmware(root, "83E1", "balanced")
    legion = select_backend(_p("legion_go"), root=root, ryzenadj_resolve=_NO_RYZENADJ)
    before = profile_writes.count()
    assert legion.set_profile("performance")
    assert profile_writes.count() == before + 1

    node = tmp_path / "asus/sys/class/platform-profile/platform-profile-0"
    node.mkdir(parents=True)
    (node / "name").write_text("asus-wmi")
    (node / "choices").write_text("quiet balanced performance")
    (node / "profile").write_text("balanced")
    bands = BandedProfile(
        str(tmp_path / "asus"), "asus-wmi", ((12, ("quiet",)), (None, ("performance",))),
        state_path=str(tmp_path / "found"),
    )
    before = profile_writes.count()
    assert bands.follow(10) and bands.follow(9) and bands.follow(25) and bands.give_back()
    assert profile_writes.count() == before + 3
