import os
import inspect

import pytest

from device_registry import detect
from device_profiles import DEVICE_TABLE
from tdp.factory import select_backend
from tdp.firmware_attr import FirmwareAttrBackend
from tdp.runtime_lock import RuntimeSafetyLock
from tdp.types import RailReading, TdpLimits, TdpObservation

FALLBACK = TdpLimits(min_w=4, default_w=15, max_w=30, max_ac_w=30)
FLOW = next(profile for profile in DEVICE_TABLE if profile.key == "rog_flow_z13")


def _mk_attr(root, driver, attr, cur, mn, mx):
    d = os.path.join(root, "sys/class/firmware-attributes", driver, "attributes", attr)
    os.makedirs(d, exist_ok=True)
    for f, v in (("current_value", cur), ("min_value", mn), ("max_value", mx)):
        with open(os.path.join(d, f), "w") as fh:
            fh.write(str(v))


def _mk_full(root, driver="lenovo-wmi-other-0"):
    _mk_attr(root, driver, "ppt_pl1_spl", 35, 5, 35)
    _mk_attr(root, driver, "ppt_pl2_sppt", 37, 5, 37)
    _mk_attr(root, driver, "ppt_pl3_fppt", 45, 5, 45)


def _settling_backend(root, *delays, safety_lock_path=None):
    _mk_full(root)
    return FirmwareAttrBackend(
        "lenovo-wmi-other",
        FALLBACK,
        root=root,
        readback_settle_delays=delays,
        safety_lock_path=safety_lock_path,
    )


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


def _mk_profile(root, name="lenovo-wmi-gamezone", cur="balanced",
                choices="low-power balanced performance custom"):
    d = os.path.join(root, "sys/class/platform-profile/platform-profile-0")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "name"), "w") as f:
        f.write(name)
    with open(os.path.join(d, "profile"), "w") as f:
        f.write(cur)
    if choices is not None:
        with open(os.path.join(d, "choices"), "w") as f:
            f.write(choices)
    return os.path.join(d, "profile")


def test_unsupported_when_absent(tmp_path):
    b = FirmwareAttrBackend("lenovo-wmi-other", FALLBACK, root=str(tmp_path))
    assert b.supported is False


def test_matches_driver_by_prefix(tmp_path):
    _mk_full(str(tmp_path), "lenovo-wmi-other-0")
    b = FirmwareAttrBackend("lenovo-wmi-other", FALLBACK, root=str(tmp_path))
    assert b.supported is True


def test_recognised_get_limits_is_the_profile_not_firmware(tmp_path):
    # A recognised device's slider range comes from its PROFILE, never the firmware's
    # reported max — that value lies (low on battery / momentarily) and, cached, froze
    # users below the real limit. Firmware says 35 here; the profile (30) still wins.
    _mk_full(str(tmp_path))  # firmware pl1 max = 35
    b = FirmwareAttrBackend("lenovo-wmi-other", FALLBACK, root=str(tmp_path))
    lim = b.get_limits()
    assert (lim.min_w, lim.default_w, lim.max_w, lim.max_ac_w) == (4, 15, 30, 30)


def test_recognised_get_limits_ignores_a_low_firmware_read(tmp_path):
    # The whole point: firmware momentarily reports a low max (15). The profile still
    # gives the full range — no more "stuck at 15 W".
    _mk_attr(str(tmp_path), "lenovo-wmi-other-0", "ppt_pl1_spl", 13, 5, 15)
    b = FirmwareAttrBackend("lenovo-wmi-other", FALLBACK, root=str(tmp_path))
    assert b.get_limits().max_ac_w == 30  # profile, not the bogus 15


def test_flow_profile_can_narrow_its_published_range_to_live_firmware(tmp_path):
    root = str(tmp_path)
    _mk_attr(root, "asus-armoury", "ppt_pl1_spl", 20, 8, 50)
    _mk_attr(root, "asus-armoury", "ppt_pl2_sppt", 24, 10, 58)
    _mk_attr(root, "asus-armoury", "ppt_pl3_fppt", 28, 12, 60)
    fallback = TdpLimits.from_profile(FLOW)

    backend = FirmwareAttrBackend(
        "asus-armoury",
        fallback,
        root=root,
        trust_live_bounds=True,
    )

    assert backend.get_limits() == TdpLimits(
        min_w=8,
        default_w=20,
        max_w=50,
        max_ac_w=50,
    )
    assert backend.level_limits() == {
        "pl1": {"min": 8, "max": 50},
        "pl2": {"min": 10, "max": 58},
        "pl3": {"min": 12, "max": 60},
    }


def test_flow_live_bounds_never_expand_the_static_profile(tmp_path):
    root = str(tmp_path)
    for attr in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"):
        _mk_attr(root, "asus-armoury", attr, 20, 1, 150)
    fallback = TdpLimits.from_profile(FLOW)

    backend = FirmwareAttrBackend(
        "asus-armoury",
        fallback,
        root=root,
        trust_live_bounds=True,
    )

    assert backend.get_limits() == fallback
    levels = backend.level_limits()
    assert (levels["pl1"]["max"], levels["pl2"]["max"], levels["pl3"]["max"]) == (
        65,
        round(65 * 1.2),
        round(65 * 1.4),
    )


def test_flow_invalid_live_bounds_fall_back_without_publishing_impossible_limits(tmp_path):
    fallback = TdpLimits.from_profile(FLOW)
    cases = ((5, 0), (30, 20), (1, 4))

    for index, (mn, mx) in enumerate(cases):
        root = str(tmp_path / str(index))
        for attr in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"):
            _mk_attr(root, "asus-armoury", attr, 20, mn, mx)
        backend = FirmwareAttrBackend(
            "asus-armoury",
            fallback,
            root=root,
            trust_live_bounds=True,
        )

        assert backend.get_limits() == fallback
        assert all(
            limits["min"] > 0 and limits["min"] <= limits["max"]
            for limits in backend.level_limits().values()
        )


def test_flow_invalid_live_bounds_reject_every_write_before_touching_sysfs(tmp_path):
    root = str(tmp_path)
    fallback = TdpLimits.from_profile(FLOW)
    for attr in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"):
        _mk_attr(root, "asus-armoury", attr, 20, 5, 0)
    backend = FirmwareAttrBackend(
        "asus-armoury",
        fallback,
        root=root,
        trust_live_bounds=True,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is False
    assert result.detail == "firmware live bounds invalid"
    assert backend.read_applied() == 20
    assert backend.ready() is False

    for attr in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"):
        path = os.path.join(
            root,
            "sys/class/firmware-attributes/asus-armoury/attributes",
            attr,
            "max_value",
        )
        with open(path, "w") as handle:
            handle.write("50")

    assert backend.ready() is True


def test_set_tdp_writes_pl1_and_reads_back(tmp_path):
    root = str(tmp_path)
    _mk_full(root)
    b = FirmwareAttrBackend("lenovo-wmi-other", FALLBACK, root=root)
    res = b.set_tdp(25, ac=True)
    assert res.ok is True and res.applied_w == 25
    spl = open(os.path.join(root, "sys/class/firmware-attributes/lenovo-wmi-other-0/attributes/ppt_pl1_spl/current_value")).read().strip()
    assert spl == "25"
    assert b.read_applied() == 25


def test_set_levels_rechecks_async_readback_without_rewriting(
    tmp_path,
    monkeypatch,
):
    root = str(tmp_path)
    b = _settling_backend(root, 0)
    stale = _observation(b, 35, 37, 45)
    original_observe = b.observe
    observations = iter((stale,))

    def observe_after_firmware_settles():
        return next(observations, None) or original_observe()

    writes = []
    original_write = b._write

    def record_write(path, value):
        writes.append((path, value))
        return original_write(path, value)

    monkeypatch.setattr(b, "observe", observe_after_firmware_settles)
    monkeypatch.setattr(b, "_write", record_write)

    result = b.set_levels(20, 20, 20, ac=True)

    assert result.ok is True
    assert result.applied_w == 20
    assert [
        value
        for path, value in writes
        if path.endswith("current_value")
    ] == [20, 20, 20]


def test_set_levels_writes_nothing_when_primary_snapshot_is_unavailable(
    tmp_path,
    monkeypatch,
):
    root = str(tmp_path)
    b = _legion(root)
    pl2_path = b._attr("ppt_pl2_sppt")
    with open(pl2_path, "w") as f:
        f.write("invalid")
    writes = []
    original_write = b._write

    def record_write(path, value):
        writes.append((path, value))
        return original_write(path, value)

    monkeypatch.setattr(b, "_write", record_write)

    result = b.set_levels(20, 20, 20, ac=True)

    assert result.ok is False
    assert writes == []
    assert b.read_profile() == "performance"
    assert b._read_int(b._attr("ppt_pl1_spl")) == 35
    assert b._read_int(b._attr("ppt_pl3_fppt")) == 45
    assert "transaction snapshot unavailable" in result.detail
    assert f"{b.name}/pl2" in result.detail
    assert "no writes performed" in result.detail


def test_set_levels_writes_nothing_when_profile_snapshot_is_unavailable(
    tmp_path,
    monkeypatch,
):
    root = str(tmp_path)
    _mk_full(root)
    profile_path = _mk_profile(root, cur="performance")
    b = FirmwareAttrBackend(
        "lenovo-wmi-other",
        FALLBACK,
        root=root,
        profile_name="lenovo-wmi-gamezone",
    )
    os.remove(profile_path)
    writes = []
    original_write = b._write

    def record_write(path, value):
        writes.append((path, value))
        return original_write(path, value)

    monkeypatch.setattr(b, "_write", record_write)

    result = b.set_levels(20, 20, 20, ac=True)

    assert result.ok is False
    assert writes == []
    assert not os.path.exists(profile_path)
    assert b._read_int(b._attr("ppt_pl1_spl")) == 35
    assert b._read_int(b._attr("ppt_pl2_sppt")) == 37
    assert b._read_int(b._attr("ppt_pl3_fppt")) == 45
    assert "transaction snapshot unavailable" in result.detail
    assert "platform-profile" in result.detail
    assert "no writes performed" in result.detail


def test_set_levels_rolls_back_primary_rails_and_profile_after_write_error(
    tmp_path,
    monkeypatch,
):
    root = str(tmp_path)
    b = _legion(root)
    pl2_path = b._attr("ppt_pl2_sppt")
    original_write = b._write
    rejected_target = False

    def reject_target_pl2_once(path, value):
        nonlocal rejected_target
        if path == pl2_path and value == 20 and not rejected_target:
            rejected_target = True
            return False
        return original_write(path, value)

    monkeypatch.setattr(b, "_write", reject_target_pl2_once)

    result = b.set_levels(20, 20, 20, ac=True)

    assert result.ok is False
    assert b._read_int(b._attr("ppt_pl1_spl")) == 35
    assert b._read_int(b._attr("ppt_pl2_sppt")) == 37
    assert b._read_int(b._attr("ppt_pl3_fppt")) == 45
    assert b.read_profile() == "performance"
    assert f"{b.name}/pl2" in result.detail
    assert "rollback confirmed" in result.detail
    assert result.failure_kind is None


def test_set_levels_keeps_failure_when_async_readback_never_converges(
    tmp_path,
    monkeypatch,
):
    root = str(tmp_path)
    b = _settling_backend(root, 0, 0)
    stale = _observation(b, 35, 37, 45)
    monkeypatch.setattr(b, "observe", lambda: stale)

    result = b.set_levels(20, 20, 20, ac=True)

    assert result.ok is False
    assert result.applied_w == 35
    assert f"{b.name}/pl1=35" in result.detail
    assert b._read_int(b._attr("ppt_pl1_spl")) == 35
    assert b._read_int(b._attr("ppt_pl2_sppt")) == 37
    assert b._read_int(b._attr("ppt_pl3_fppt")) == 45
    assert "rollback confirmed" in result.detail
    assert result.failure_kind == "target_not_applied"


def test_set_levels_never_succeeds_when_primary_readback_disappears(
    tmp_path,
    monkeypatch,
):
    root = str(tmp_path)
    b = _settling_backend(root, 0)
    unavailable = TdpObservation(readable=False)
    monkeypatch.setattr(b, "observe", lambda: unavailable)

    result = b.set_levels(20, 20, 20, ac=True)

    assert result.ok is False
    assert result.applied_w is None
    assert f"{b.name}/pl1=unavailable" in result.detail
    assert result.failure_kind is None


def test_set_levels_never_succeeds_when_primary_sysfs_disappears_after_probe(
    tmp_path,
):
    root = str(tmp_path)
    b = _settling_backend(root, 0)
    for attr in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"):
        os.remove(b._attr(attr))

    result = b.set_levels(20, 20, 20, ac=True)

    assert result.ok is False
    assert result.applied_w is None
    assert f"{b.name}/pl1=unavailable" in result.detail


def test_set_levels_does_not_wait_after_a_write_error(tmp_path, monkeypatch):
    root = str(tmp_path)
    b = _settling_backend(root, 0)
    original_write = b._write
    pl2_path = b._attr("ppt_pl2_sppt")

    def reject_pl2(path, value):
        return False if path == pl2_path else original_write(path, value)

    observations = 0
    original_observe = b.observe

    def count_observations():
        nonlocal observations
        observations += 1
        return original_observe()

    monkeypatch.setattr(b, "_write", reject_pl2)
    monkeypatch.setattr(b, "observe", count_observations)

    result = b.set_levels(20, 20, 20, ac=True)

    assert result.ok is False
    assert observations == 1
    assert f"{b.name}/pl2" in result.detail


def test_set_levels_reports_failed_rollback_when_a_rail_cannot_be_restored(
    tmp_path,
    monkeypatch,
):
    root = str(tmp_path)
    safety_lock_path = str(tmp_path / "run" / "firmware-tdp.lock")
    b = _settling_backend(root, safety_lock_path=safety_lock_path)
    pl2_path = b._attr("ppt_pl2_sppt")
    pl3_path = b._attr("ppt_pl3_fppt")
    original_write = b._write

    writes = []

    def reject_target_and_restore(path, value):
        writes.append((path, value))
        if path == pl2_path and value == 20:
            return False
        if path == pl3_path and value == 45:
            return False
        return original_write(path, value)

    monkeypatch.setattr(b, "_write", reject_target_and_restore)

    result = b.set_levels(20, 20, 20, ac=True)

    assert result.ok is False
    assert b._read_int(pl3_path) == 20
    assert "rollback failed" in result.detail
    assert f"{b.name}/pl3=20" in result.detail
    assert b.ready() is False
    assert "rollback failed" in b.diagnostics()["write_circuit_open"]
    assert os.path.exists(safety_lock_path)

    writes_after_failure = len(writes)
    second = b.set_levels(15, 15, 15, ac=True)

    assert second.ok is False
    assert "circuit open" in second.detail
    assert len(writes) == writes_after_failure

    reloaded = FirmwareAttrBackend(
        "lenovo-wmi-other",
        FALLBACK,
        root=root,
        safety_lock_path=safety_lock_path,
    )
    assert reloaded.ready() is False
    assert "rollback failed" in reloaded.diagnostics()["write_circuit_open"]
    assert "circuit open" in reloaded.set_tdp(15, ac=True).detail


def test_transaction_lock_is_armed_before_firmware_write_and_cleared_on_success(
    tmp_path,
    monkeypatch,
):
    root = str(tmp_path)
    safety_lock_path = str(tmp_path / "run" / "firmware-tdp.lock")
    backend = _settling_backend(root, safety_lock_path=safety_lock_path)
    original_write = backend._write
    lock_seen = []

    def observe_lock(path, value):
        lock_seen.append(os.path.exists(safety_lock_path))
        return original_write(path, value)

    monkeypatch.setattr(backend, "_write", observe_lock)

    result = backend.set_levels(20, 20, 20, ac=True)

    assert result.ok is True
    assert lock_seen and all(lock_seen)
    assert not os.path.exists(safety_lock_path)


def test_firmware_write_is_blocked_when_transaction_lock_cannot_be_armed(
    tmp_path,
    monkeypatch,
):
    root = str(tmp_path)
    blocked_parent = tmp_path / "not-a-directory"
    blocked_parent.write_text("x", encoding="utf-8")
    backend = _settling_backend(
        root,
        safety_lock_path=str(blocked_parent / "firmware-tdp.lock"),
    )
    writes = []
    monkeypatch.setattr(backend, "_write", lambda *_args: writes.append(True) or True)

    result = backend.set_levels(20, 20, 20, ac=True)

    assert result.ok is False
    assert "no writes performed" in result.detail
    assert writes == []


def test_reload_recovers_prewrite_firmware_snapshot_before_rearming(tmp_path, monkeypatch):
    root = str(tmp_path)
    safety_lock_path = str(tmp_path / "run" / "firmware-tdp.lock")
    backend = _settling_backend(root, safety_lock_path=safety_lock_path)
    monkeypatch.setattr(backend._safety_lock, "clear", lambda: False)

    interrupted = backend.set_levels(20, 20, 20, ac=True)

    assert interrupted.ok is False
    assert os.path.exists(safety_lock_path)
    reloaded = FirmwareAttrBackend(
        "lenovo-wmi-other",
        FALLBACK,
        root=root,
        safety_lock_path=safety_lock_path,
    )
    assert reloaded.ready() is False

    recovered = reloaded.recover_runtime_transaction()

    assert recovered["ok"] is True
    assert reloaded.ready() is True
    assert reloaded._read_int(reloaded._attr("ppt_pl1_spl")) == 35
    assert reloaded._read_int(reloaded._attr("ppt_pl2_sppt")) == 37
    assert reloaded._read_int(reloaded._attr("ppt_pl3_fppt")) == 45
    assert not os.path.exists(safety_lock_path)


def test_set_tdp_clamps_to_profile_then_live_firmware(tmp_path):
    # Requested 999 → capped to the profile charger max (30), then the write clamps to
    # the live firmware ceiling (35 here, so 30 stands).
    root = str(tmp_path)
    _mk_full(root)  # firmware pl1 max = 35
    b = FirmwareAttrBackend("lenovo-wmi-other", FALLBACK, root=root)
    assert b.set_tdp(999, ac=True).applied_w == 30


def test_write_clamps_to_live_firmware_ceiling(tmp_path):
    # The firmware only accepts 25 right now (Ally on battery). Even asking 30 (within
    # the profile), the write clamps to the live ceiling and honestly applies 25 —
    # writing above it would be rejected/penalised by the firmware.
    root = str(tmp_path)
    _mk_attr(root, "asus-armoury", "ppt_pl1_spl", 13, 7, 25)
    _mk_attr(root, "asus-armoury", "ppt_pl2_sppt", 13, 7, 30)
    _mk_attr(root, "asus-armoury", "ppt_pl3_fppt", 13, 7, 35)
    fb = TdpLimits(min_w=7, default_w=17, max_w=25, max_ac_w=30)
    b = FirmwareAttrBackend("asus-armoury", fb, root=root)
    res = b.set_tdp(30, ac=True)
    assert res.ok is True and res.applied_w == 25


def test_bounds_are_read_live_not_cached(tmp_path):
    # The core fix: the firmware ceiling is re-read on every write, so an Ally that
    # rises from 25 (battery) to 30 (charger) reaches 30 without reloading the plugin.
    root = str(tmp_path)
    d = os.path.join(root, "sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl")
    _mk_attr(root, "asus-armoury", "ppt_pl1_spl", 13, 7, 25)
    _mk_attr(root, "asus-armoury", "ppt_pl2_sppt", 13, 7, 43)
    _mk_attr(root, "asus-armoury", "ppt_pl3_fppt", 13, 7, 53)
    fb = TdpLimits(min_w=7, default_w=17, max_w=25, max_ac_w=30)
    b = FirmwareAttrBackend("asus-armoury", fb, root=root)
    assert b.set_tdp(30, ac=True).applied_w == 25   # battery ceiling
    with open(os.path.join(d, "max_value"), "w") as f:
        f.write("30")                               # charger plugged
    assert b.set_tdp(30, ac=True).applied_w == 30   # picked up live, no reload


def test_write_never_exceeds_profile_ceiling_when_firmware_lies(tmp_path):
    # Safety invariant: a recognised device's WRITE clamp must bound to the profile
    # ceiling, not the firmware's live max. The Xbox Ally X firmware reports a bogus
    # ppt max of 150 W; a write must still land at the 35 W profile charger max — never
    # cook a 35 W handheld at 150 W, whatever value reaches set_levels.
    root = str(tmp_path)
    _mk_attr(root, "asus-armoury", "ppt_pl1_spl", 35, 5, 150)
    _mk_attr(root, "asus-armoury", "ppt_pl2_sppt", 42, 5, 150)
    _mk_attr(root, "asus-armoury", "ppt_pl3_fppt", 49, 5, 150)
    fb = TdpLimits(min_w=7, default_w=17, max_w=25, max_ac_w=35)
    b = FirmwareAttrBackend("asus-armoury", fb, root=root)
    # Even asked for the bogus 150 directly on every rail, each rail clamps to its
    # profile-derived ceiling (PL1 35, SPPT 42, FPPT 49).
    res = b.set_levels(150, 150, 150, ac=True)
    assert res.applied_w == 35
    p = os.path.join(root, "sys/class/firmware-attributes/asus-armoury/attributes")
    assert open(os.path.join(p, "ppt_pl2_sppt/current_value")).read().strip() == "42"
    assert open(os.path.join(p, "ppt_pl3_fppt/current_value")).read().strip() == "49"


def test_write_still_honours_a_low_live_firmware_ceiling(tmp_path):
    # The profile cap must not defeat the dynamic battery/charger behaviour: when the
    # firmware genuinely reports a LOWER live max (25 on battery) the write clamps to
    # min(firmware, profile) = 25, not the profile's 35.
    root = str(tmp_path)
    _mk_attr(root, "asus-armoury", "ppt_pl1_spl", 13, 7, 25)
    _mk_attr(root, "asus-armoury", "ppt_pl2_sppt", 13, 7, 30)
    _mk_attr(root, "asus-armoury", "ppt_pl3_fppt", 13, 7, 35)
    fb = TdpLimits(min_w=7, default_w=17, max_w=25, max_ac_w=35)
    b = FirmwareAttrBackend("asus-armoury", fb, root=root)
    assert b.set_levels(35, 42, 49, ac=True).applied_w == 25


def _mk_legacy(root, pl1="20", pl2="24", fppt="28"):
    # The ASUS legacy interface (asus-nb-wmi): direct ppt files, not the current_value/
    # min_value/max_value triplet. This is the second PL1 interface Steam/HHD write.
    d = os.path.join(root, "sys/devices/platform/asus-nb-wmi")
    os.makedirs(d, exist_ok=True)
    for f, v in (("ppt_pl1_spl", pl1), ("ppt_pl2_sppt", pl2), ("ppt_fppt", fppt)):
        with open(os.path.join(d, f), "w") as fh:
            fh.write(v)
    return d


def test_writes_both_pl1_interfaces_when_legacy_present(tmp_path):
    # On an ASUS device with the dual PL1 interface, a write must also assert the legacy
    # asus-nb-wmi nodes so our setpoint is the last writer and Steam/HHD/firmware can't
    # silently hold the effective PL1 higher. Firmware max lies (150) → both interfaces
    # land at the profile ceiling (PL1 35, SPPT 42, FPPT 49), never 150.
    root = str(tmp_path)
    _mk_attr(root, "asus-armoury", "ppt_pl1_spl", 35, 5, 150)
    _mk_attr(root, "asus-armoury", "ppt_pl2_sppt", 42, 5, 150)
    _mk_attr(root, "asus-armoury", "ppt_pl3_fppt", 49, 5, 150)
    legacy = _mk_legacy(root)
    fb = TdpLimits(min_w=7, default_w=17, max_w=25, max_ac_w=35)
    b = FirmwareAttrBackend("asus-armoury", fb, root=root)
    b.set_levels(150, 150, 150, ac=True)
    assert open(os.path.join(legacy, "ppt_pl1_spl")).read().strip() == "35"
    assert open(os.path.join(legacy, "ppt_pl2_sppt")).read().strip() == "42"
    assert open(os.path.join(legacy, "ppt_fppt")).read().strip() == "49"


def test_legacy_interface_absent_is_a_clean_noop(tmp_path):
    # No asus-nb-wmi (non-ASUS, or a kernel that dropped the legacy ppt nodes): the write
    # still succeeds via the firmware-attributes path, no error.
    root = str(tmp_path)
    _mk_full(root, "asus-armoury")
    fb = TdpLimits(min_w=7, default_w=17, max_w=25, max_ac_w=35)
    b = FirmwareAttrBackend("asus-armoury", fb, root=root)
    res = b.set_levels(20, 24, 28, ac=True)
    assert res.ok is True and res.applied_w == 20


def test_legacy_only_boost_rails_do_not_require_primary_readback(tmp_path):
    root = str(tmp_path)
    _mk_attr(root, "asus-armoury", "ppt_pl1_spl", 20, 7, 35)
    _mk_legacy(root, pl1="20", pl2="24", fppt="28")
    fb = TdpLimits(min_w=7, default_w=17, max_w=25, max_ac_w=35)
    b = FirmwareAttrBackend("asus-armoury", fb, root=root)

    result = b.set_levels(20, 24, 28, ac=True)

    assert result.ok is True
    assert result.applied_w == 20


def test_set_levels_fails_if_legacy_readback_disappears_after_write(
    tmp_path,
    monkeypatch,
):
    root = str(tmp_path)
    _mk_full(root, "asus-armoury")
    _mk_legacy(root)
    b = FirmwareAttrBackend("asus-armoury", FALLBACK, root=root)
    original_observe = b.observe

    def observe_after_legacy_disappears():
        os.remove(b._legacy["pl2"])
        return original_observe()

    monkeypatch.setattr(b, "observe", observe_after_legacy_disappears)

    result = b.set_levels(20, 24, 28, ac=True)

    assert result.ok is False
    assert "asus-nb-wmi/pl2=unavailable" in result.detail


def test_observe_reads_every_primary_rail_and_live_bound(tmp_path):
    root = str(tmp_path)
    _mk_attr(root, "asus-armoury", "ppt_pl1_spl", 10, 7, 30)
    _mk_attr(root, "asus-armoury", "ppt_pl2_sppt", 15, 15, 43)
    _mk_attr(root, "asus-armoury", "ppt_pl3_fppt", 15, 15, 53)
    b = FirmwareAttrBackend("asus-armoury", FALLBACK, root=root)
    obs = b.observe()
    rails = obs.surfaces["firmware-attr:asus-armoury"]
    assert rails["pl1"].as_dict() == {
        "applied": 10,
        "min": 7,
        "max": 30,
    }
    assert rails["pl2"].as_dict() == {
        "applied": 15,
        "min": 15,
        "max": 43,
    }
    assert rails["pl3"].as_dict() == {
        "applied": 15,
        "min": 15,
        "max": 53,
    }


def test_observe_includes_asus_legacy_surface(tmp_path):
    root = str(tmp_path)
    _mk_full(root, "asus-armoury")
    _mk_legacy(root, pl1="30", pl2="35", fppt="40")
    b = FirmwareAttrBackend("asus-armoury", FALLBACK, root=root)
    legacy = b.observe().surfaces["asus-nb-wmi"]
    assert {rail: value.applied_w for rail, value in legacy.items()} == {
        "pl1": 30,
        "pl2": 35,
        "pl3": 40,
    }


def test_set_levels_fails_if_one_legacy_rail_does_not_stick(
    tmp_path,
    monkeypatch,
):
    root = str(tmp_path)
    _mk_full(root, "asus-armoury")
    legacy = _mk_legacy(root)
    b = FirmwareAttrBackend("asus-armoury", FALLBACK, root=root)
    original_write = b._write

    def reject_legacy_pl2(path, value):
        if path == os.path.join(legacy, "ppt_pl2_sppt"):
            return False
        return original_write(path, value)

    monkeypatch.setattr(b, "_write", reject_legacy_pl2)
    res = b.set_levels(20, 24, 28, ac=True)
    assert res.ok is False
    assert "asus-nb-wmi/pl2" in res.detail


def test_set_levels_rolls_back_primary_and_legacy_surfaces_after_legacy_error(
    tmp_path,
    monkeypatch,
):
    root = str(tmp_path)
    _mk_full(root, "asus-armoury")
    legacy = _mk_legacy(root)
    b = FirmwareAttrBackend("asus-armoury", FALLBACK, root=root)
    legacy_pl2 = os.path.join(legacy, "ppt_pl2_sppt")
    original_write = b._write
    rejected_target = False

    def reject_target_legacy_pl2_once(path, value):
        nonlocal rejected_target
        if path == legacy_pl2 and value == 18 and not rejected_target:
            rejected_target = True
            return False
        return original_write(path, value)

    monkeypatch.setattr(b, "_write", reject_target_legacy_pl2_once)

    result = b.set_levels(15, 18, 21, ac=True)

    assert result.ok is False
    assert result.applied_w == 35
    assert {
        rail: b._read_int(b._attr(attr))
        for rail, attr in (
            ("pl1", "ppt_pl1_spl"),
            ("pl2", "ppt_pl2_sppt"),
            ("pl3", "ppt_pl3_fppt"),
        )
    } == {"pl1": 35, "pl2": 37, "pl3": 45}
    assert {
        "pl1": b._read_int(os.path.join(legacy, "ppt_pl1_spl")),
        "pl2": b._read_int(legacy_pl2),
        "pl3": b._read_int(os.path.join(legacy, "ppt_fppt")),
    } == {"pl1": 20, "pl2": 24, "pl3": 28}
    assert "asus-nb-wmi/pl2" in result.detail
    assert "rollback confirmed" in result.detail


def test_lenovo_profile_prestep_sets_custom(tmp_path):
    root = str(tmp_path)
    _mk_full(root)
    prof = _mk_profile(root)
    b = FirmwareAttrBackend("lenovo-wmi-other", FALLBACK, root=root, profile_name="lenovo-wmi-gamezone")
    b.set_tdp(20, ac=True)
    assert open(prof).read().strip() == "custom"


def _legion(root):
    _mk_full(root)
    _mk_profile(root, cur="performance")
    return FirmwareAttrBackend("lenovo-wmi-other", FALLBACK, root=root,
                               profile_name="lenovo-wmi-gamezone")


def test_read_profile(tmp_path):
    b = _legion(str(tmp_path))
    assert b.read_profile() == "performance"


def test_profile_choices(tmp_path):
    b = _legion(str(tmp_path))
    assert b.profile_choices() == ["low-power", "balanced", "performance", "custom"]


def test_set_profile_writes_and_confirms(tmp_path):
    root = str(tmp_path)
    b = _legion(root)
    assert b.set_profile("low-power") is True
    assert b.read_profile() == "low-power"


def test_set_profile_rejects_unknown_mode(tmp_path):
    root = str(tmp_path)
    b = _legion(root)
    assert b.set_profile("turbo") is False
    assert b.read_profile() == "performance"  # unchanged


def test_profile_helpers_none_without_profile_name(tmp_path):
    root = str(tmp_path)
    _mk_full(root)
    _mk_profile(root)
    b = FirmwareAttrBackend("lenovo-wmi-other", FALLBACK, root=root)  # no profile_name
    assert b.read_profile() is None
    assert b.profile_choices() == []
    assert b.set_profile("balanced") is False


def _mk_pl1(root, driver, cur, mn, mx):
    _mk_attr(root, driver, "ppt_pl1_spl", cur, mn, mx)


def test_bogus_firmware_pl1_max_is_capped_for_recognised_device(tmp_path):
    # A broken BIOS reporting 150 W must not expose a 150 W slider — fall back to
    # the profile charger ceiling (30).
    root = str(tmp_path)
    _mk_pl1(root, "asus-armoury", 20, 7, 150)
    b = FirmwareAttrBackend("asus-armoury", FALLBACK, root=root)
    assert b.get_limits().max_ac_w == 30


def test_rog_xbox_ally_z2a_bogus_100w_capped_to_profile(tmp_path):
    root = str(tmp_path)
    _mk_pl1(root, "asus-armoury", 15, 5, 100)
    fallback = TdpLimits.from_profile(detect(product_name="ROG Xbox Ally RC73YA_RC73YA"))
    lim = FirmwareAttrBackend("asus-armoury", fallback, root=root).get_limits()
    assert lim.max_ac_w == 20
    assert lim.max_w == 17


def test_generic_device_never_expands_conservative_pl1_max(tmp_path):
    root = str(tmp_path)
    _mk_pl1(root, "asus-armoury", 20, 7, 50)
    b = FirmwareAttrBackend("asus-armoury", FALLBACK, root=root, is_generic=True)
    assert b.get_limits().max_ac_w == FALLBACK.max_ac_w
    root2 = str(tmp_path / "b")
    _mk_pl1(root2, "asus-armoury", 20, 7, 150)
    b2 = FirmwareAttrBackend("asus-armoury", FALLBACK, root=root2, is_generic=True)
    assert b2.get_limits().max_ac_w == FALLBACK.max_ac_w


def test_generic_device_keeps_conservative_battery_max(tmp_path):
    root = str(tmp_path)
    _mk_pl1(root, "asus-armoury", 20, 5, 30)
    generic_fb = TdpLimits(min_w=4, default_w=10, max_w=15, max_ac_w=15)
    b = FirmwareAttrBackend("asus-armoury", generic_fb, root=root, is_generic=True)
    lim = b.get_limits()
    assert lim.max_w == 15
    assert lim.max_ac_w == 15


def test_contradictory_live_min_never_overrides_safe_ceiling(tmp_path):
    root = str(tmp_path)
    for attr in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"):
        _mk_attr(root, "asus-armoury", attr, 80, 80, 150)
    fb = TdpLimits(min_w=7, default_w=17, max_w=25, max_ac_w=35)
    b = FirmwareAttrBackend("asus-armoury", fb, root=root)
    result = b.set_levels(35, 42, 49, ac=True)
    assert result.ok is True
    assert result.applied_w == 35


def test_recognised_device_keeps_battery_policy_below_firmware(tmp_path):
    # A recognised device keeps its intentional on-battery policy even when the
    # firmware ceiling is higher (charger-only boost stays a charger-only boost).
    root = str(tmp_path)
    _mk_pl1(root, "asus-armoury", 20, 5, 35)
    fb = TdpLimits(min_w=5, default_w=15, max_w=25, max_ac_w=35)
    b = FirmwareAttrBackend("asus-armoury", fb, root=root)  # is_generic=False
    lim = b.get_limits()
    assert lim.max_w == 25       # battery policy preserved
    assert lim.max_ac_w == 35    # firmware ceiling on charger


def test_bogus_firmware_all_rails_fall_back_to_profile(tmp_path):
    # Some ASUS kernels report every ppt rail max as 150 W on the Xbox Ally X. With a
    # recognised profile (charger max 35) the whole set is distrusted: PL1 -> 35 and the
    # boost rails -> profile-scaled, so neither the slider nor Advanced exposes 150.
    root = str(tmp_path)
    for attr in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"):
        _mk_attr(root, "asus-armoury", attr, 7, 5, 150)
    fb = TdpLimits(min_w=7, default_w=17, max_w=25, max_ac_w=35)
    b = FirmwareAttrBackend("asus-armoury", fb, root=root)
    assert b.get_limits().max_ac_w == 35
    ll = b.level_limits()
    assert ll["pl1"]["max"] == 35
    assert ll["pl2"]["max"] == round(35 * 1.2)  # 42
    assert ll["pl3"]["max"] == round(35 * 1.4)  # 49


def test_recognised_level_limits_are_profile_derived(tmp_path):
    # Recognised device: the Advanced rails come from the profile (PL1 = charger max,
    # SPPT ×1.2, FPPT ×1.4), NOT the firmware's reported maxes — same reason as the
    # slider. Firmware here reports 45/55; the profile (charger 35) still drives it.
    root = str(tmp_path)
    _mk_attr(root, "asus-armoury", "ppt_pl1_spl", 17, 7, 35)
    _mk_attr(root, "asus-armoury", "ppt_pl2_sppt", 25, 13, 45)
    _mk_attr(root, "asus-armoury", "ppt_pl3_fppt", 33, 19, 55)
    fb = TdpLimits(min_w=7, default_w=17, max_w=25, max_ac_w=35)
    ll = FirmwareAttrBackend("asus-armoury", fb, root=root).level_limits()
    assert (ll["pl1"]["max"], ll["pl2"]["max"], ll["pl3"]["max"]) == (35, 42, 49)


def test_legion_go_s_reaches_profile_range_despite_low_firmware(tmp_path):
    # Firmware may under-report; the profile (charger 40) drives the slider + rails.
    root = str(tmp_path)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl1_spl", 13, 5, 15)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl2_sppt", 14, 5, 15)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl3_fppt", 15, 5, 20)
    fb = TdpLimits.from_profile(detect(product_name="83L3"))  # Legion Go S 5,15,33,40
    b = FirmwareAttrBackend("lenovo-wmi-other", fb, root=root,
                            profile_name="lenovo-wmi-gamezone")
    assert b.get_limits().max_ac_w == 40
    ll = b.level_limits()
    assert (ll["pl1"]["max"], ll["pl2"]["max"], ll["pl3"]["max"]) == (40, 48, 56)


def test_lenovo_write_clamps_to_live_firmware_when_low(tmp_path):
    # Firmware accepts only 15 now: the slider stays 40 but the write applies 15;
    # when it recovers to 33 the same set reaches 30 (live re-read).
    root = str(tmp_path)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl1_spl", 13, 5, 15)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl2_sppt", 14, 5, 15)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl3_fppt", 15, 5, 20)
    _mk_profile(root)
    fb = TdpLimits.from_profile(detect(product_name="83L3"))
    b = FirmwareAttrBackend("lenovo-wmi-other", fb, root=root,
                            profile_name="lenovo-wmi-gamezone")
    assert b.set_tdp(30, ac=True).applied_w == 15   # clamped to live, honest
    p1 = os.path.join(root, "sys/class/firmware-attributes/lenovo-wmi-other-0/attributes/ppt_pl1_spl")
    with open(os.path.join(p1, "max_value"), "w") as f:
        f.write("33")                               # firmware recovered
    assert b.set_tdp(30, ac=True).applied_w == 30   # now reaches the setpoint


def test_lenovo_manual_ac_probe_writes_profile_target_above_live_max(tmp_path):
    root = str(tmp_path)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl1_spl", 15, 5, 15)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl2_sppt", 15, 5, 15)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl3_fppt", 20, 5, 20)
    _mk_profile(root, cur="custom")
    fb = TdpLimits.from_profile(detect(product_name="83L3"))
    backend = FirmwareAttrBackend(
        "lenovo-wmi-other",
        fb,
        root=root,
        profile_name="lenovo-wmi-gamezone",
        probe_live_max_on_ac=True,
    )

    result = backend.set_levels(22, 22, 22, ac=True)

    assert result.ok is True
    assert result.applied_w == 22
    rails = backend.observe().surfaces[backend.name]
    assert {rail: reading.applied_w for rail, reading in rails.items()} == {
        "pl1": 22,
        "pl2": 22,
        "pl3": 22,
    }


def test_lenovo_live_max_probe_stays_disabled_on_battery(tmp_path):
    root = str(tmp_path)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl1_spl", 15, 5, 15)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl2_sppt", 15, 5, 15)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl3_fppt", 20, 5, 20)
    _mk_profile(root, cur="custom")
    fb = TdpLimits.from_profile(detect(product_name="83L3"))
    backend = FirmwareAttrBackend(
        "lenovo-wmi-other",
        fb,
        root=root,
        profile_name="lenovo-wmi-gamezone",
        probe_live_max_on_ac=True,
    )

    result = backend.set_levels(22, 22, 22, ac=False)

    assert result.ok is True
    assert result.applied_w == 15


def test_measured_rail_floors_turn_flat_15w_into_confirmed_15_15_20(tmp_path):
    assert "rail_floors" in inspect.signature(FirmwareAttrBackend).parameters
    root = str(tmp_path)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl1_spl", 30, 5, 15)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl2_sppt", 15, 5, 15)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl3_fppt", 20, 5, 20)
    _mk_profile(root)
    fb = TdpLimits.from_profile(detect(product_name="83N6"))
    b = FirmwareAttrBackend(
        "lenovo-wmi-other",
        fb,
        root=root,
        profile_name="lenovo-wmi-gamezone",
        rail_floors={"pl2": 15, "pl3": 20},
    )

    assert b.level_limits()["pl2"]["min"] == 15
    assert b.level_limits()["pl3"]["min"] == 20
    result = b.set_tdp(15, ac=True)
    assert result.ok is True
    assert result.applied_w == 15
    rails = b.observe().surfaces[b.name]
    assert {rail: reading.applied_w for rail, reading in rails.items()} == {
        "pl1": 15,
        "pl2": 15,
        "pl3": 20,
    }


def test_invalid_rail_floors_are_ignored_without_breaking_backend_init(tmp_path):
    _mk_full(str(tmp_path))

    backend = FirmwareAttrBackend(
        "lenovo-wmi-other",
        FALLBACK,
        root=str(tmp_path),
        rail_floors={"pl2": "invalid", "pl3": -1, "unknown": 20},
    )

    assert backend.supported is True
    assert backend._rail_floors == {}


def test_rail_floor_never_writes_above_live_ceiling(tmp_path):
    root = str(tmp_path)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl1_spl", 15, 5, 15)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl2_sppt", 10, 5, 10)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl3_fppt", 12, 5, 12)
    backend = FirmwareAttrBackend(
        "lenovo-wmi-other",
        FALLBACK,
        root=root,
        rail_floors={"pl2": 15, "pl3": 20},
    )

    backend.set_tdp(15, ac=True)

    rails = backend.observe().surfaces[backend.name]
    assert rails["pl2"].applied_w == 10
    assert rails["pl3"].applied_w == 12


def test_legion_go_2_profile_bumped_to_35(tmp_path):
    # Legion Go 2 (Z2 Extreme) sustains 35 W on battery (measured). Its profile drives
    # the range; the firmware read is irrelevant to the ceiling.
    dev = detect(product_name="83N0")
    assert (dev.tdp_max, dev.tdp_max_charger) == (30, 35)


def _gos_83l3_ignoring_firmware(tmp_path, rearm=True):
    root = str(tmp_path)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl1_spl", 30, 5, 33)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl2_sppt", 15, 5, 33)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl3_fppt", 20, 5, 35)
    profile_path = _mk_profile(root, cur="custom")
    backend = FirmwareAttrBackend(
        "lenovo-wmi-other",
        TdpLimits.from_profile(detect(product_name="83L3")),
        root=root,
        profile_name="lenovo-wmi-gamezone",
        named_profile_owns_rails=True,
        rearm_custom_on_ignored_writes=rearm,
    )
    firmware = {"armed": False, "left_custom": False, "profiles": []}
    original_write = backend._write

    def firmware_write(path, value):
        if path == profile_path:
            firmware["profiles"].append(str(value))
            if str(value) != "custom":
                firmware["left_custom"] = True
            elif firmware["left_custom"]:
                firmware["armed"] = True
            return original_write(path, value)
        if not firmware["armed"]:
            return True
        return original_write(path, value)

    backend._write = firmware_write
    return backend, firmware


def _rails(backend):
    return {
        rail: reading.applied_w
        for rail, reading in backend.observe().surfaces[backend.name].items()
    }


def test_gos_83l3_rearms_custom_when_firmware_ignores_every_rail(tmp_path):
    backend, firmware = _gos_83l3_ignoring_firmware(tmp_path)

    result = backend.set_levels(8, 8, 8, ac=False)

    assert result.ok is True
    assert _rails(backend) == {"pl1": 8, "pl2": 8, "pl3": 8}
    assert firmware["profiles"] == ["custom", "balanced", "custom"]
    assert backend.read_profile() == "custom"
    assert backend.diagnostics()["custom_rearm"]["last"] == "recovered"


def test_gos_83l3_rearm_failure_keeps_strict_rollback_and_is_rate_limited(tmp_path):
    backend, firmware = _gos_83l3_ignoring_firmware(tmp_path)
    firmware["left_custom"] = False

    def never_arms(path, value):
        if str(value) == "custom":
            firmware["left_custom"] = False
        return FirmwareAttrBackend._write(backend, path, value) if path.endswith("profile") else True

    backend._write = never_arms

    first = backend.set_levels(8, 8, 8, ac=False)
    second = backend.set_levels(8, 8, 8, ac=False)

    assert first.ok is False and second.ok is False
    assert "custom re-arm not confirmed" in first.detail
    assert "; rollback confirmed" in first.detail
    assert "custom re-arm" not in second.detail
    assert _rails(backend) == {"pl1": 30, "pl2": 15, "pl3": 20}
    assert backend.read_profile() == "custom"
    assert backend.diagnostics()["custom_rearm"]["last"] == "not_recovered"


def test_ignored_write_rearm_is_opt_in(tmp_path):
    backend, firmware = _gos_83l3_ignoring_firmware(tmp_path, rearm=False)

    result = backend.set_levels(8, 8, 8, ac=False)

    assert result.ok is False
    assert firmware["profiles"].count("balanced") == 0
    assert "custom_rearm" not in backend.diagnostics()


def test_partial_rail_change_is_not_treated_as_ignored_write(tmp_path):
    backend, firmware = _gos_83l3_ignoring_firmware(tmp_path)
    firmware["armed"] = True
    pl3 = backend._attr("ppt_pl3_fppt")
    original_write = backend._write
    backend._write = lambda path, value: True if path == pl3 else original_write(path, value)

    result = backend.set_levels(8, 8, 8, ac=False)

    assert result.ok is False
    assert firmware["profiles"].count("balanced") == 0


def test_failed_rail_write_reports_the_system_error(tmp_path):
    root = str(tmp_path)
    _mk_full(root)
    _mk_profile(root, cur="custom")
    backend = FirmwareAttrBackend(
        "lenovo-wmi-other", FALLBACK, root=root, profile_name="lenovo-wmi-gamezone",
    )
    pl3 = backend._attr("ppt_pl3_fppt")
    os.chmod(pl3, 0o444)
    try:
        result = backend.set_levels(10, 10, 10, ac=False)
    finally:
        os.chmod(pl3, 0o644)

    assert result.ok is False
    assert "firmware-attr:lenovo-wmi-other/pl3!EACCES" in result.detail


def _gos_83l3_profile_moving_firmware(tmp_path, custom_failures):
    root = str(tmp_path)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl1_spl", 30, 5, 33)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl2_sppt", 15, 5, 33)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl3_fppt", 20, 5, 35)
    profile_path = _mk_profile(root, cur="custom")
    lock_path = os.path.join(root, "run/panel-de-control/firmware-lenovo-wmi-other.lock")
    backend = FirmwareAttrBackend(
        "lenovo-wmi-other",
        TdpLimits.from_profile(detect(product_name="83L3")),
        root=root,
        profile_name="lenovo-wmi-gamezone",
        named_profile_owns_rails=True,
        rearm_custom_on_ignored_writes=True,
        safety_lock_path=lock_path,
    )
    firmware = {"profile": "custom", "armed": False, "custom_failures": custom_failures}
    original_write = backend._write

    def firmware_write(path, value):
        backend._last_write_error = None
        if path == profile_path:
            value = str(value)
            if value == "custom" and firmware["profile"] != "custom" and firmware["custom_failures"]:
                firmware["custom_failures"] -= 1
                backend._last_write_error = "EIO"
                return False
            if value == "custom" and firmware["profile"] != "custom":
                firmware["armed"] = True
            firmware["profile"] = value
            original_write(path, value)
            if value != "custom":
                for attr, watts in zip(("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"), (22, 18, 37)):
                    original_write(backend._attr(attr), watts)
            return True
        if firmware["profile"] != "custom":
            backend._last_write_error = "EBUSY"
            return False
        return original_write(path, value) if firmware["armed"] else True

    backend._write = firmware_write
    return backend, firmware, lock_path


def test_gos_83l3_rearm_retries_the_return_to_custom(tmp_path, monkeypatch):
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    backend, firmware, lock_path = _gos_83l3_profile_moving_firmware(tmp_path, custom_failures=2)

    result = backend.set_levels(8, 8, 8, ac=False)

    assert result.ok is True
    assert backend.read_profile() == "custom"
    assert _rails(backend) == {"pl1": 8, "pl2": 8, "pl3": 8}
    assert backend.diagnostics()["custom_rearm"] == {"last": "recovered", "return_pending": False}
    assert "write_circuit_open" not in backend.diagnostics()
    assert not os.path.exists(lock_path)


def test_gos_83l3_failed_return_to_custom_never_locks_and_self_recovers(tmp_path, monkeypatch):
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    backend, firmware, lock_path = _gos_83l3_profile_moving_firmware(tmp_path, custom_failures=99)

    stuck = backend.set_levels(8, 8, 8, ac=False)

    assert stuck.ok is False
    assert "custom return pending" in stuck.detail
    assert "write_circuit_open" not in backend.diagnostics()
    assert backend.ready()
    assert backend.diagnostics()["custom_rearm"]["return_pending"] is True
    assert os.path.exists(lock_path)

    waiting = backend.set_levels(8, 8, 8, ac=False)
    assert waiting.ok is False
    assert "no rail writes performed" in waiting.detail

    firmware["custom_failures"] = 0
    recovered = backend.set_levels(8, 8, 8, ac=False)

    assert recovered.ok is True
    assert backend.read_profile() == "custom"
    assert _rails(backend) == {"pl1": 8, "pl2": 8, "pl3": 8}
    assert backend.diagnostics()["custom_rearm"]["return_pending"] is False
    assert not os.path.exists(lock_path)


def test_pending_custom_return_is_recovered_from_the_lock_after_restart(tmp_path, monkeypatch):
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    backend, firmware, lock_path = _gos_83l3_profile_moving_firmware(tmp_path, custom_failures=99)
    backend.set_levels(8, 8, 8, ac=False)

    restarted = FirmwareAttrBackend(
        "lenovo-wmi-other",
        TdpLimits.from_profile(detect(product_name="83L3")),
        root=str(tmp_path),
        profile_name="lenovo-wmi-gamezone",
        named_profile_owns_rails=True,
        rearm_custom_on_ignored_writes=True,
        safety_lock_path=lock_path,
    )
    recovery = restarted.recover_runtime_transaction()

    assert recovery["ok"] is True
    assert restarted.read_profile() == "custom"
    assert not os.path.exists(lock_path)


def _gos_capped_by_firmware(tmp_path, probe=True):
    root = str(tmp_path)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl1_spl", 22, 5, 15)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl2_sppt", 18, 5, 15)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl3_fppt", 37, 5, 20)
    _mk_profile(root, cur="custom")
    backend = FirmwareAttrBackend(
        "lenovo-wmi-other",
        TdpLimits.from_profile(detect(product_name="83N6")),
        root=root,
        profile_name="lenovo-wmi-gamezone",
        probe_live_max_on_ac=probe,
    )
    attempted = []
    write = backend._write

    def reject_above_max(path, value):
        if path.endswith("current_value"):
            attempted.append((os.path.basename(os.path.dirname(path)), int(value)))
            with open(os.path.join(os.path.dirname(path), "max_value")) as f:
                if int(value) > int(f.read()):
                    backend._last_write_error = "EINVAL"
                    return False
        return write(path, value)

    backend._write = reject_above_max
    return backend, attempted


def test_lenovo_probe_rejected_by_firmware_cap_rolls_back_within_live_max(tmp_path):
    backend, attempted = _gos_capped_by_firmware(tmp_path)

    result = backend.set_levels(25, 30, 35, ac=True)

    assert result.ok is False
    assert result.failure_kind == "live_max_rejected"
    assert "rollback confirmed" in result.detail
    assert backend.safety_locked is False
    assert attempted[0] == ("ppt_pl3_fppt", 35)
    caps = {"ppt_pl1_spl": 15, "ppt_pl2_sppt": 15, "ppt_pl3_fppt": 20}
    assert all(value <= caps[attr] for attr, value in attempted[1:])
    assert _rails(backend) == {"pl1": 15, "pl2": 15, "pl3": 20}


def test_lenovo_rejection_without_probe_keeps_previous_failure_kind(tmp_path):
    backend, _attempted = _gos_capped_by_firmware(tmp_path, probe=False)
    backend._write = lambda path, value: (
        setattr(backend, "_last_write_error", "EINVAL") or False
        if path.endswith("current_value")
        else True
    )

    result = backend.set_levels(10, 10, 10, ac=True)

    assert result.ok is False
    assert result.failure_kind is None


def _gos_83l3_firmware_answering_eio(tmp_path, monkeypatch):
    import builtins
    import errno
    import tdp.firmware_attr as firmware_attr

    root = str(tmp_path)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl1_spl", 25, 5, 33)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl2_sppt", 25, 5, 33)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl3_fppt", 25, 5, 35)
    _mk_profile(root, cur="custom")
    backend = FirmwareAttrBackend(
        "lenovo-wmi-other",
        TdpLimits.from_profile(detect(product_name="83L3")),
        root=root,
        profile_name="lenovo-wmi-gamezone",
        named_profile_owns_rails=True,
        rearm_custom_on_ignored_writes=True,
    )
    attempts = []

    def eio_open(path, mode="r", *args, **kwargs):
        if "w" in mode and str(path).startswith(root + "/sys/"):
            attempts.append(os.path.basename(os.path.dirname(path)) or path)
            raise OSError(errno.EIO, "Input/output error")
        return builtins.open(path, mode, *args, **kwargs)

    monkeypatch.setattr(firmware_attr, "open", eio_open, raising=False)
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    return backend, attempts


def test_gos_83l3_eio_rollback_skips_rails_that_never_changed(tmp_path, monkeypatch):
    backend, attempts = _gos_83l3_firmware_answering_eio(tmp_path, monkeypatch)

    result = backend.set_levels(33, 33, 35, ac=False)

    assert result.ok is False
    assert len(attempts) == 1
    assert _rails(backend) == {"pl1": 25, "pl2": 25, "pl3": 25}
    assert backend.read_profile() == "custom"


def test_gos_83l3_eio_rollback_still_restores_a_rail_that_moved(tmp_path, monkeypatch):
    backend, attempts = _gos_83l3_firmware_answering_eio(tmp_path, monkeypatch)
    backend._firmware_io_error = True
    pl1 = backend._attr("ppt_pl1_spl")
    with open(pl1, "w") as fh:
        fh.write("33")

    surfaces = backend._transaction_surfaces({"pl1": 33, "pl2": 33, "pl3": 35})
    restored, failures = backend._rollback_transaction(
        surfaces, {path: 25 for _surface, _rail, path in surfaces}, "custom",
    )

    assert restored is False
    assert attempts == ["ppt_pl1_spl"]


def _legion_go_2_low_battery(root, rails, safety_lock_path):
    # 83N1: at <=20 % battery the firmware pins its own rails
    # and ignores every write, so neither the target nor the rollback ever lands.
    driver = "lenovo-wmi-other-0"
    _mk_attr(root, driver, "ppt_pl1_spl", rails[0], 5, 35)
    _mk_attr(root, driver, "ppt_pl2_sppt", rails[1], 5, 37)
    _mk_attr(root, driver, "ppt_pl3_fppt", rails[2], 5, 45)
    _mk_profile(root, cur="custom")
    return FirmwareAttrBackend(
        "lenovo-wmi-other",
        FALLBACK,
        root=root,
        profile_name="lenovo-wmi-gamezone",
        safety_lock_path=safety_lock_path,
        probe_live_max_on_ac=True,
    )


def _pin_rails(backend, monkeypatch, pinned, error=None):
    original_write = backend._write
    rail_paths = [
        backend._attr(attr)
        for attr in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt")
    ]

    def firmware_write(path, value):
        if path not in rail_paths:
            return original_write(path, value)
        if error is not None:
            backend._last_write_error = error
            return False
        return True

    for path, value in zip(rail_paths, pinned):
        with open(path, "w") as fh:
            fh.write(str(value))
    monkeypatch.setattr(backend, "_write", firmware_write)


def test_low_battery_firmware_pin_keeps_tdp_available(tmp_path, monkeypatch):
    root = str(tmp_path)
    safety_lock_path = str(tmp_path / "run" / "firmware-tdp.lock")
    b = _legion_go_2_low_battery(root, (30, 30, 30), safety_lock_path)
    original_capture = b._capture_transaction

    def capture_then_firmware_pins(surfaces):
        captured = original_capture(surfaces)
        _pin_rails(b, monkeypatch, (25, 25, 30))
        return captured

    monkeypatch.setattr(b, "_capture_transaction", capture_then_firmware_pins)

    result = b.set_levels(17, 17, 17, ac=False)

    assert result.ok is False
    assert result.failure_kind == "target_not_applied"
    assert "firmware holds rails" in result.detail
    assert b.ready() is True
    assert b.safety_locked is False
    assert not os.path.exists(safety_lock_path)


def test_rail_left_at_the_target_still_locks_after_a_failed_rollback(
    tmp_path,
    monkeypatch,
):
    root = str(tmp_path)
    safety_lock_path = str(tmp_path / "run" / "firmware-tdp.lock")
    b = _legion_go_2_low_battery(root, (30, 30, 30), safety_lock_path)
    original_capture = b._capture_transaction

    def capture_then_pin_one_rail_at_target(surfaces):
        captured = original_capture(surfaces)
        _pin_rails(b, monkeypatch, (17, 25, 30))
        return captured

    monkeypatch.setattr(b, "_capture_transaction", capture_then_pin_one_rail_at_target)

    result = b.set_levels(17, 17, 17, ac=False)

    assert result.ok is False
    assert "rollback failed" in result.detail
    assert b.ready() is False
    assert os.path.exists(safety_lock_path)


def test_target_read_before_io_failure_keeps_rollback_locked(tmp_path, monkeypatch):
    lock = tmp_path / "run" / "firmware-tdp.lock"
    b = _legion_go_2_low_battery(str(tmp_path), (30, 30, 30), str(lock))
    rollback = b._rollback_transaction
    read = b._read_int
    pl1 = b._attr("ppt_pl1_spl")

    def rollback_with_partial_write(*args, **kwargs):
        _pin_rails(b, monkeypatch, (17, 25, 30))
        result = rollback(*args, **kwargs)
        readings = iter([17])
        monkeypatch.setattr(
            b, "_read_int", lambda path: next(readings, None) if path == pl1 else read(path),
        )
        return result

    _pin_rails(b, monkeypatch, (30, 30, 30))
    monkeypatch.setattr(b, "_rollback_transaction", rollback_with_partial_write)
    result = b.set_levels(17, 17, 17, ac=False)

    assert "rollback failed" in result.detail
    assert b.safety_locked
    assert lock.exists()


def test_restart_recovery_releases_a_low_battery_firmware_pin(tmp_path, monkeypatch):
    root = str(tmp_path)
    safety_lock_path = str(tmp_path / "run" / "firmware-tdp.lock")
    labels = [f"firmware-attr:lenovo-wmi-other/{rail}" for rail in ("pl1", "pl2", "pl3")]
    RuntimeSafetyLock(safety_lock_path).persist_payload({
        "state": "rollback_failed",
        "detail": "rollback failed",
        "snapshot": dict(zip(labels, (35, 37, 45))),
        "targets": dict(zip(labels, (17, 17, 17))),
        "profile": "custom",
    })
    b = _legion_go_2_low_battery(root, (35, 30, 35), safety_lock_path)
    _pin_rails(b, monkeypatch, (35, 30, 35), error="EBUSY")
    assert b.ready() is False

    assert b.recover_runtime_transaction()["ok"] is True
    assert b.ready() is True
    assert not os.path.exists(safety_lock_path)


def test_restart_recovery_without_saved_targets_stays_locked(tmp_path, monkeypatch):
    root = str(tmp_path)
    safety_lock_path = str(tmp_path / "run" / "firmware-tdp.lock")
    labels = [f"firmware-attr:lenovo-wmi-other/{rail}" for rail in ("pl1", "pl2", "pl3")]
    RuntimeSafetyLock(safety_lock_path).persist_payload({
        "state": "rollback_failed",
        "detail": "rollback failed",
        "snapshot": dict(zip(labels, (35, 37, 45))),
        "profile": "custom",
    })
    b = _legion_go_2_low_battery(root, (35, 30, 35), safety_lock_path)
    _pin_rails(b, monkeypatch, (35, 30, 35), error="EBUSY")

    assert b.recover_runtime_transaction()["ok"] is False
    assert b.ready() is False


def _gos_83l3_dropping_to_firmware_defaults(tmp_path, safety_lock_path, start=14):
    # Mid-transaction the firmware drops back to its own 30/15/20 in "custom" and
    # ignores the rollback.
    from device_quirks import legion_go_s_83l3_firmware_attr_quirks

    root = str(tmp_path)
    dmi = tmp_path / "sys/class/dmi/id"
    dmi.mkdir(parents=True)
    (dmi / "sys_vendor").write_text("LENOVO")
    (dmi / "product_name").write_text("83L3")
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl1_spl", start, 5, 33)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl2_sppt", start, 5, 33)
    _mk_attr(root, "lenovo-wmi-other-0", "ppt_pl3_fppt", start, 5, 35)
    _mk_profile(root, cur="custom")
    device = detect(product_name="83L3")
    backend = FirmwareAttrBackend(
        "lenovo-wmi-other",
        TdpLimits.from_profile(device),
        root=root,
        profile_name="lenovo-wmi-gamezone",
        safety_lock_path=safety_lock_path,
        **legion_go_s_83l3_firmware_attr_quirks(device, root),
    )
    return backend


@pytest.mark.parametrize(("start", "target"), [(14, 13), (14, 15), (16, 15), (14, 20)])
def test_gos_83l3_firmware_defaults_mid_game_keep_tdp_available(
    tmp_path, monkeypatch, start, target,
):
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    safety_lock_path = str(tmp_path / "run" / "firmware-tdp.lock")
    backend = _gos_83l3_dropping_to_firmware_defaults(tmp_path, safety_lock_path, start)
    original_capture = backend._capture_transaction

    def capture_then_firmware_resets(surfaces):
        captured = original_capture(surfaces)
        _pin_rails(backend, monkeypatch, (30, 15, 20))
        return captured

    monkeypatch.setattr(backend, "_capture_transaction", capture_then_firmware_resets)

    result = backend.set_levels(target, target, target, ac=False)

    assert result.ok is False
    assert result.failure_kind == "target_not_applied"
    assert "firmware holds rails" in result.detail
    assert backend.ready() is True
    assert not os.path.exists(safety_lock_path)


@pytest.mark.parametrize("target", [13, 15])
def test_gos_83l3_restart_recovery_releases_firmware_defaults(
    tmp_path, monkeypatch, target,
):
    monkeypatch.setattr("tdp.firmware_attr.time.sleep", lambda _delay: None)
    safety_lock_path = str(tmp_path / "run" / "firmware-tdp.lock")
    labels = [f"firmware-attr:lenovo-wmi-other/{rail}" for rail in ("pl1", "pl2", "pl3")]
    RuntimeSafetyLock(safety_lock_path).persist_payload({
        "state": "rollback_failed",
        "detail": "rollback failed",
        "snapshot": dict(zip(labels, (14, 14, 14))),
        "targets": dict(zip(labels, (target,) * 3)),
        "profile": "custom",
    })
    backend = _gos_83l3_dropping_to_firmware_defaults(tmp_path, safety_lock_path)
    _pin_rails(backend, monkeypatch, (30, 15, 20))
    assert backend.ready() is False

    assert backend.recover_runtime_transaction()["ok"] is True
    assert backend.ready() is True
    assert not os.path.exists(safety_lock_path)


def test_flow_z13_rollback_below_the_drivers_minimum_leaves_the_chip_where_it_was(tmp_path):
    armoury = tmp_path / "sys/class/firmware-attributes/asus-armoury/attributes"
    legacy = tmp_path / "sys/devices/platform/asus-nb-wmi"
    legacy.mkdir(parents=True)
    nodes = {"ppt_pl1_spl": "ppt_pl1_spl", "ppt_pl2_sppt": "ppt_pl2_sppt", "ppt_pl3_fppt": "ppt_fppt"}
    rail_of = {}
    for attribute, node in nodes.items():
        (armoury / attribute).mkdir(parents=True)
        for name, value in (("current_value", 45), ("min_value", 28), ("max_value", 80)):
            (armoury / attribute / name).write_text(str(value))
        (legacy / node).write_text("45")
        rail_of[str(armoury / attribute / "current_value")] = rail_of[str(legacy / node)] = node
    backend = FirmwareAttrBackend(
        "asus-armoury", TdpLimits(15, 45, 80, 80), root=str(tmp_path), trust_live_bounds=True,
        low_rails_via_legacy=True, safety_lock_path=str(tmp_path / "lock"),
        ownership_lock_path=str(tmp_path / "owned"), clamp_ownership_snapshot=True,
    )
    chip, write, refused = {}, backend._write, []

    def last_write_wins(path, value):
        if refused and path == refused[0] and int(value) == 40:
            return False
        if path in rail_of:
            chip[rail_of[path]] = int(value)
        return write(path, value)

    backend._write = last_write_wins
    assert backend.set_levels(15, 15, 15, True).ok
    refused.append(str(legacy / "ppt_pl1_spl"))
    assert not backend.set_levels(40, 40, 40, True).ok
    assert set(chip.values()) == {15} and backend.read_applied() == 15


@pytest.mark.parametrize("os_id", ["steamos", "anatase"])
def test_rollback_and_release_never_end_on_the_legacy_placeholder(tmp_path, os_id):
    armoury = tmp_path / "sys/class/firmware-attributes/asus-armoury/attributes"
    legacy = tmp_path / "sys/devices/platform/asus-nb-wmi"
    legacy.mkdir(parents=True)
    rail_of, found = {}, {"ppt_pl1_spl": 17, "ppt_pl2_sppt": 20, "ppt_fppt": 25}
    for attribute, node, low, high in (
        ("ppt_pl1_spl", "ppt_pl1_spl", 7, 25),
        ("ppt_pl2_sppt", "ppt_pl2_sppt", 15, 30),
        ("ppt_pl3_fppt", "ppt_fppt", 15, 35),
    ):
        (armoury / attribute).mkdir(parents=True)
        for name, value in (("current_value", found[node]), ("min_value", low), ("max_value", high)):
            (armoury / attribute / name).write_text(str(value))
        (legacy / node).write_text("5")
        rail_of[str(armoury / attribute / "current_value")] = rail_of[str(legacy / node)] = node
    device = next(profile for profile in DEVICE_TABLE if profile.key == "rog_ally_x")
    backend = select_backend(device, root=str(tmp_path), ryzenadj_resolve=lambda: None, os_id=os_id)
    assert backend.name == "firmware-attr:asus-armoury"
    chip, write, refused = dict(found), backend._write, [str(legacy / "ppt_pl1_spl")]

    def last_write_wins(path, value):
        if path in refused:
            refused.remove(path)
            return False
        if path in rail_of:
            chip[rail_of[path]] = int(value)
        return write(path, value)

    backend._write = last_write_wins
    assert not backend.set_levels(15, 15, 15, False).ok
    assert chip == found
    assert backend.set_levels(15, 15, 15, False).ok
    assert backend.release()
    assert chip == (found if os_id == "anatase" else {rail: 15 for rail in found})
