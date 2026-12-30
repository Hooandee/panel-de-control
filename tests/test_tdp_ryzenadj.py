import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from tdp import ryzenadj
from tdp.ryzenadj import RyzenadjBackend
from tdp.types import TdpLimits

FALLBACK = TdpLimits(min_w=5, default_w=15, max_w=25, max_ac_w=30)

INFO_OUTPUT = """\
| Name                | Value    | Parameter        |
| STAPM LIMIT         |   15.000 | stapm-limit      |
| STAPM VALUE         |    3.500 |                  |
| PPT LIMIT FAST      |   15.000 | fast-limit       |
"""


def test_hud_uses_the_same_limits_as_ryzenadj():
    fixture = Path(__file__).resolve().parents[1] / "shared/contracts/hud/fixtures/ryzen-power.json"
    case = json.loads(fixture.read_text(encoding="utf-8"))
    labels = ("STAPM LIMIT", "STAPM VALUE", "PPT LIMIT FAST", "PPT VALUE FAST", "PPT LIMIT SLOW", "PPT VALUE SLOW")
    output = "\n".join(f"| {label} | {value:.3f} |" for label, value in zip(labels, case["fields"], strict=True))
    assert ryzenadj._parse_snapshot(output) == case["limits"]
    assert ryzenadj._parse_stapm(output) == case["limits"]["stapm"]


class FakeRun:
    def __init__(self, info=INFO_OUTPUT, rc=0):
        self.calls = []
        self._info = info
        self._rc = rc

    def __call__(self, argv, **kwargs):
        self.calls.append((argv, kwargs))

        class R:
            returncode = self._rc
            stdout = self._info if "-i" in argv or "--info" in argv else ""
            stderr = ""

        return R()


def test_ensure_executable_adds_exec_bit(tmp_path):
    # The bundled binary can arrive mode 0o644 (a plain zip extract drops the exec
    # bit). Even root gets EACCES on a file with no exec bits set, so we self-heal.
    p = tmp_path / "ryzenadj"
    p.write_bytes(b"\x7fELF")
    os.chmod(p, 0o644)
    ryzenadj._ensure_executable(str(p))
    assert os.stat(p).st_mode & 0o111 == 0o111


def test_ensure_executable_missing_path_is_silent(tmp_path):
    # Never raises on a path that isn't there.
    ryzenadj._ensure_executable(str(tmp_path / "does-not-exist"))


def test_unsupported_when_binary_missing():
    b = RyzenadjBackend(FALLBACK, resolve=lambda: None)
    assert b.supported is False
    assert b.set_tdp(15, ac=True).ok is False


def test_strict_backend_offers_auto_tdp_before_any_readback():
    strict = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=FakeRun(),
        require_readback=True,
    )

    assert strict.auto_tdp_safe is True


def test_normal_backend_offers_auto_tdp_from_startup():
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=FakeRun(),
    )

    assert backend.auto_tdp_supported is True
    assert backend.auto_tdp_safe is True
    assert backend.diagnostics()["auto_readback"] == "unknown"


def test_normal_backend_with_stapm_only_readback_keeps_auto_on_the_primary_rail():
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=FakeRun(info=INFO_OUTPUT),
    )

    observation = backend.observe()

    assert set(observation.surfaces[backend.name]) == {"pl1"}
    assert backend.auto_tdp_safe is True
    assert backend.diagnostics()["auto_readback"] == "stapm_only"
    assert backend.auto_physical_levels({
        "pl1": 15,
        "pl2": 15,
        "pl3": 15,
    }) == {"pl1": 15}


def test_normal_backend_without_stapm_readback_hides_auto_tdp():
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=FakeRun(info=_unreadable_info()),
    )

    backend.observe()
    assert backend.auto_tdp_safe is True

    backend.observe()

    assert backend.auto_tdp_safe is False
    assert backend.diagnostics()["auto_readback"] == "unreadable"


def test_normal_backend_recovers_auto_tdp_when_stapm_readback_returns():
    fake = FakeRun(info=_unreadable_info())
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
    )
    backend.observe()
    backend.observe()
    assert backend.auto_tdp_safe is False
    fake._info = _snapshot_info(15)

    assert backend.set_tdp(15, ac=True).ok is True
    assert backend.auto_tdp_safe is True
    assert backend.diagnostics()["auto_readback"] == "three_rail"


def test_strict_auto_observation_exposes_hidden_boost_rail_drift():
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=FakeRun(info=_snapshot_info(18, fast=26, slow=24)),
        require_readback=True,
    )

    observation = backend.observe()
    rails = observation.surfaces[backend.name]

    assert {rail: reading.applied_w for rail, reading in rails.items()} == {
        "pl1": 18,
        "pl2": 24,
        "pl3": 26,
    }
    assert backend.auto_physical_levels({
        "pl1": 18,
        "pl2": 18,
        "pl3": 18,
    }) == {"pl1": 18, "pl2": 18, "pl3": 18}


def test_failed_limit_read_keeps_the_last_auto_verdict():
    fake = FakeRun(info=_snapshot_info(18))
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
    )
    backend.observe()
    fake._info = "ryzenadj: unable to init\n"
    fake._rc = 1

    backend.observe()

    assert backend.auto_tdp_safe is True
    assert backend.diagnostics()["auto_readback"] == "three_rail"
    assert backend.diagnostics()["auto_readback_limits"] == {
        "stapm": 18,
        "fast": 18,
        "slow": 18,
    }


def test_gpd_recovery_reports_auto_readback_as_unsupported():
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=FakeRun(info=_snapshot_info(18)),
        power_only_retry=True,
    )

    observation = backend.observe()

    assert set(observation.surfaces[backend.name]) == {"pl1"}
    assert backend.auto_tdp_supported is False
    assert backend.auto_tdp_safe is False
    assert backend.diagnostics()["auto_readback"] == "unsupported"


def test_normal_observation_exposes_hidden_boost_rail_drift():
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=FakeRun(info=_snapshot_info(18, fast=26, slow=24)),
    )

    observation = backend.observe()
    rails = observation.surfaces[backend.name]

    assert {rail: reading.applied_w for rail, reading in rails.items()} == {
        "pl1": 18,
        "pl2": 24,
        "pl3": 26,
    }
    assert backend.auto_physical_levels({
        "pl1": 18,
        "pl2": 18,
        "pl3": 18,
    }) == {"pl1": 18, "pl2": 18, "pl3": 18}
    assert backend.physical_levels({
        "pl1": 18,
        "pl2": 18,
        "pl3": 18,
    }) == {"pl1": 18}


def test_normal_backend_losing_boost_readback_falls_back_to_primary_levels():
    fake = FakeRun(info=_snapshot_info(18))
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
    )
    backend.observe()
    fake._info = INFO_OUTPUT

    observation = backend.observe()

    assert set(observation.surfaces[backend.name]) == {"pl1"}
    assert backend.auto_tdp_safe is True
    assert backend.auto_physical_levels({
        "pl1": 18,
        "pl2": 18,
        "pl3": 18,
    }) == {"pl1": 18}


def test_set_tdp_sends_milliwatts_to_all_three_limits():
    fake = FakeRun()
    b = RyzenadjBackend(FALLBACK, resolve=lambda: "/usr/bin/ryzenadj", runner=fake)
    b.set_tdp(15, ac=True)
    set_call = next(c for c in fake.calls if "--stapm-limit" in c[0])
    argv = set_call[0]
    assert "15000" in argv  # milliwatts
    assert "--stapm-limit" in argv and "--fast-limit" in argv and "--slow-limit" in argv
    # LD_LIBRARY_PATH cleared in env
    env = set_call[1].get("env", {})
    assert env.get("LD_LIBRARY_PATH", "") == ""


def test_read_applied_parses_watts_from_info():
    fake = FakeRun()
    b = RyzenadjBackend(FALLBACK, resolve=lambda: "/usr/bin/ryzenadj", runner=fake)
    assert b.read_applied() == 15
    assert b.guard_interval_s == 15.0
    assert b.read_tolerance_w == 2
    assert b.blocking is True


def test_set_tdp_clamps():
    fake = FakeRun(info=INFO_OUTPUT.replace("15.000", "25.000"))
    b = RyzenadjBackend(FALLBACK, resolve=lambda: "/usr/bin/ryzenadj", runner=fake)
    res = b.set_tdp(99, ac=True)
    # requested clamped to 30 (max_ac); applied read back from (faked) info
    assert res.requested_w == 99


def test_read_applied_none_when_stapm_absent():
    # No stapm/sustained rail in the output — report unreadable, never guess
    # from another rail.
    info = "| Name | Value | Parameter |\n| PPT FAST | 30.000 | fast-limit |\n"
    fake = FakeRun(info=info)
    b = RyzenadjBackend(FALLBACK, resolve=lambda: "/usr/bin/ryzenadj", runner=fake)
    assert b.read_applied() is None


def test_set_tdp_when_readback_unavailable_assumes_applied():
    # No STAPM limit line to read back. We can't confirm, but the write itself didn't
    # error, and this quirk doesn't mean the write failed — assume applied (unconfirmed)
    # rather than reporting a failure on a device that may well be fine.
    info = "| Name | Value | Parameter |\n| PPT FAST | 30.000 | fast-limit |\n"
    fake = FakeRun(info=info)
    b = RyzenadjBackend(FALLBACK, resolve=lambda: "/usr/bin/ryzenadj", runner=fake)
    res = b.set_tdp(20, ac=True)
    assert res.ok is True and res.applied_w is None
    assert "readback unavailable" in res.detail


def test_strict_backend_defers_initial_readback_until_first_offloaded_write():
    fake = FakeRun(info=_unreadable_info())

    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        require_readback=True,
    )

    assert backend.supported is True
    assert fake.calls == []

    result = backend.set_tdp(20, ac=True)

    assert result.ok is False
    assert backend.supported is False
    assert "required readback unavailable before write" in result.detail
    assert not any("--stapm-limit" in argv for argv, _kwargs in fake.calls)


def test_strict_probe_requires_all_power_rails_and_never_writes():
    fake = FakeRun(info=INFO_OUTPUT)
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        require_readback=True,
    )

    assert backend.probe() is False
    assert backend.supported is False
    assert not any("--stapm-limit" in argv for argv, _kwargs in fake.calls)


def test_strict_probe_recovers_from_a_transient_incomplete_read_without_writing():
    fake = ScriptedRun(
        write_rcs=[],
        infos=[_unreadable_info(), _snapshot_info(20)],
    )
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        require_readback=True,
    )

    assert backend.probe() is True
    assert backend.supported is True
    assert not fake.writes


def test_strict_backend_confirms_all_three_power_rails():
    fake = ScriptedRun(
        write_rcs=[0],
        infos=[_snapshot_info(15), _snapshot_info(20)],
    )
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        require_readback=True,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is True
    assert result.applied_w == 20
    assert backend.diagnostics()["readback_state"] == "ready"


def test_strict_backend_restores_baseline_and_opens_circuit_if_readback_disappears():
    fake = ScriptedRun(
        write_rcs=[0, 0],
        infos=[_snapshot_info(15), _unreadable_info(), _snapshot_info(15)],
    )
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        require_readback=True,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is False
    assert result.applied_w is None
    assert "required readback lost" in result.detail
    assert "baseline restore confirmed" in result.detail
    assert backend.supported is False
    assert len(fake.writes) == 2

    second = backend.set_tdp(18, ac=True)

    assert second.ok is False
    assert "circuit open" in second.detail
    assert len(fake.writes) == 2


def test_strict_backend_records_unresolved_restore_when_readback_stays_missing():
    fake = ScriptedRun(
        write_rcs=[0, 0],
        infos=[_snapshot_info(15), _unreadable_info(), _unreadable_info()],
    )
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        require_readback=True,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is False
    assert "baseline restore unresolved" in result.detail
    assert backend.diagnostics()["readback_state"] == "circuit_open_unresolved"


def test_strict_backend_restores_every_power_rail_and_never_changes_thermal_limit():
    fake = ScriptedRun(
        write_rcs=[0, 0],
        infos=[
            _snapshot_info(15, fast=20, slow=18),
            _unreadable_info(),
            _snapshot_info(15, fast=20, slow=18),
        ],
    )
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        require_readback=True,
    )

    result = backend.set_tdp(25, ac=True)

    assert result.ok is False
    target, restore = fake.writes
    assert "--tctl-temp" not in target
    assert "--tctl-temp" not in restore
    assert restore[restore.index("--stapm-limit") + 1] == "15000"
    assert restore[restore.index("--fast-limit") + 1] == "20000"
    assert restore[restore.index("--slow-limit") + 1] == "18000"


def test_write_max_widens_the_write_clamp():
    base = FakeRun()
    RyzenadjBackend(FALLBACK, resolve=lambda: "/usr/bin/ryzenadj", runner=base).set_tdp(70, ac=True)
    argv = next(c for c in base.calls if "--stapm-limit" in c[0])[0]
    assert "30000" in argv
    boosted = FakeRun()
    b = RyzenadjBackend(FALLBACK, resolve=lambda: "/usr/bin/ryzenadj", runner=boosted, write_max=75)
    b.set_tdp(70, ac=True)
    argv = next(c for c in boosted.calls if "--stapm-limit" in c[0])[0]
    assert "70000" in argv
    assert b.get_limits().max_ac_w == 30


def test_experimental_ac_write_max_never_widens_battery_clamp():
    limits = TdpLimits(min_w=20, default_w=20, max_w=35, max_ac_w=35)
    on_battery = FakeRun()
    backend = RyzenadjBackend(
        limits,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=on_battery,
        write_max_ac=55,
    )

    backend.set_tdp(55, ac=False)

    argv = next(call for call in on_battery.calls if "--stapm-limit" in call[0])[0]
    assert argv[argv.index("--stapm-limit") + 1] == "35000"

    on_ac = FakeRun()
    backend = RyzenadjBackend(
        limits,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=on_ac,
        write_max_ac=55,
    )
    backend.set_tdp(55, ac=True)
    argv = next(call for call in on_ac.calls if "--stapm-limit" in call[0])[0]
    assert argv[argv.index("--stapm-limit") + 1] == "55000"


def test_rejected_experimental_ceiling_opens_until_explicit_safe_recovery():
    limits = TdpLimits(min_w=20, default_w=20, max_w=35, max_ac_w=35)
    fake = ScriptedRun(
        write_rcs=[0, 0, 0, 0],
        infos=[
            _snapshot_info(35),
            _snapshot_info(35),
            _snapshot_info(35),
            _snapshot_info(35),
            _snapshot_info(35),
            _snapshot_info(35),
        ],
    )
    backend = RyzenadjBackend(
        limits,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        write_max_ac=55,
        require_readback=True,
        lock_experimental=True,
    )

    rejected = backend.set_tdp(55, ac=True)

    assert rejected.ok is False
    assert backend.supported is False
    assert backend.diagnostics()["readback_state"] == "circuit_open_restored"
    writes_after_rejection = len(fake.writes)
    assert backend.set_tdp(55, ac=True).ok is False
    assert len(fake.writes) == writes_after_rejection

    assert backend.recover_safe_range() is True
    assert backend.diagnostics()["readback_state"] == "recovery_pending"
    safe = backend.set_tdp(35, ac=True)

    assert safe.ok is True
    assert backend.diagnostics()["readback_state"] == "ready"
    assert len(fake.writes) == writes_after_rejection + 1


def test_failed_safe_recovery_keeps_experimental_writes_circuit_broken():
    limits = TdpLimits(min_w=20, default_w=20, max_w=35, max_ac_w=35)
    fake = ScriptedRun(
        write_rcs=[0, 0, 0, 0, 0, 0],
        infos=[
            _snapshot_info(35),
            _snapshot_info(35),
            _snapshot_info(35),
            _snapshot_info(35),
            _snapshot_info(35),
            _snapshot_info(30),
            _snapshot_info(30),
            _snapshot_info(35),
        ],
    )
    backend = RyzenadjBackend(
        limits,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        write_max_ac=55,
        require_readback=True,
        lock_experimental=True,
    )

    assert backend.set_tdp(55, ac=True).ok is False
    assert backend.recover_safe_range() is True
    assert backend.diagnostics()["readback_state"] == "recovery_pending"

    safe = backend.set_tdp(35, ac=True)

    assert safe.ok is False
    assert backend.supported is False
    assert backend.diagnostics()["readback_state"] == "circuit_open_restored"
    writes_after_safe_failure = len(fake.writes)
    assert backend.set_tdp(55, ac=True).ok is False
    assert len(fake.writes) == writes_after_safe_failure


def test_experimental_circuit_survives_reload_until_confirmed_safe_recovery(tmp_path):
    limits = TdpLimits(min_w=20, default_w=20, max_w=35, max_ac_w=35)
    safety_lock_path = str(tmp_path / "run" / "ryzenadj-tdp.lock")
    rejected_run = ScriptedRun(
        write_rcs=[0, 0, 0],
        infos=[
            _snapshot_info(35),
            _snapshot_info(35),
            _snapshot_info(35),
            _snapshot_info(35),
        ],
    )
    rejected = RyzenadjBackend(
        limits,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=rejected_run,
        write_max_ac=55,
        require_readback=True,
        lock_experimental=True,
        safety_lock_path=safety_lock_path,
    )

    assert rejected.set_tdp(55, ac=True).ok is False
    assert os.path.exists(safety_lock_path)

    recovery_run = ScriptedRun(
        write_rcs=[0],
        infos=[_snapshot_info(35), _snapshot_info(35)],
    )
    reloaded = RyzenadjBackend(
        limits,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=recovery_run,
        write_max_ac=55,
        require_readback=True,
        lock_experimental=True,
        safety_lock_path=safety_lock_path,
    )
    assert reloaded.supported is False
    assert reloaded.diagnostics()["readback_state"] == "circuit_open_restored"
    assert reloaded.set_tdp(55, ac=True).ok is False
    assert recovery_run.writes == []

    assert reloaded.recover_safe_range() is True
    assert reloaded.set_tdp(35, ac=True).ok is True
    assert not os.path.exists(safety_lock_path)


def test_transaction_lock_is_armed_before_ryzenadj_write_and_cleared_on_success(
    tmp_path,
):
    safety_lock_path = str(tmp_path / "run" / "ryzenadj-tdp.lock")
    scripted = ScriptedRun(
        write_rcs=[0],
        infos=[_snapshot_info(15), _snapshot_info(20)],
    )
    lock_seen = []

    def runner(argv, **kwargs):
        if "--stapm-limit" in argv:
            lock_seen.append(os.path.exists(safety_lock_path))
        return scripted(argv, **kwargs)

    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=runner,
        require_readback=True,
        safety_lock_path=safety_lock_path,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is True
    assert lock_seen == [True]
    assert not os.path.exists(safety_lock_path)


def test_ryzenadj_write_is_blocked_when_transaction_lock_cannot_be_armed(tmp_path):
    blocked_parent = tmp_path / "not-a-directory"
    blocked_parent.write_text("x", encoding="utf-8")
    scripted = ScriptedRun(write_rcs=[], infos=[_snapshot_info(15)])
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=scripted,
        require_readback=True,
        safety_lock_path=str(blocked_parent / "ryzenadj-tdp.lock"),
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is False
    assert "no writes performed" in result.detail
    assert scripted.writes == []


def test_reload_recovers_prewrite_ryzenadj_snapshot_before_rearming(
    tmp_path,
    monkeypatch,
):
    safety_lock_path = str(tmp_path / "run" / "ryzenadj-tdp.lock")
    initial_run = ScriptedRun(
        write_rcs=[0],
        infos=[_snapshot_info(15), _snapshot_info(20)],
    )
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=initial_run,
        require_readback=True,
        safety_lock_path=safety_lock_path,
    )
    monkeypatch.setattr(backend._safety_lock, "clear", lambda: False)

    interrupted = backend.set_tdp(20, ac=True)

    assert interrupted.ok is True
    assert os.path.exists(safety_lock_path)
    recovery_run = ScriptedRun(
        write_rcs=[0],
        infos=[_snapshot_info(15)],
    )
    reloaded = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=recovery_run,
        require_readback=True,
        safety_lock_path=safety_lock_path,
    )
    assert reloaded.supported is False

    recovered = reloaded.recover_runtime_transaction()

    assert recovered["ok"] is True
    assert reloaded.supported is True
    assert reloaded.diagnostics()["readback_state"] == "ready"
    assert not os.path.exists(safety_lock_path)


def test_interrupted_experimental_write_restores_baseline_but_stays_locked(
    tmp_path,
    monkeypatch,
):
    limits = TdpLimits(min_w=20, default_w=20, max_w=35, max_ac_w=35)
    safety_lock_path = str(tmp_path / "run" / "ryzenadj-tdp.lock")
    initial_run = ScriptedRun(
        write_rcs=[0],
        infos=[_snapshot_info(35), _snapshot_info(55)],
    )
    backend = RyzenadjBackend(
        limits,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=initial_run,
        write_max_ac=55,
        require_readback=True,
        lock_experimental=True,
        safety_lock_path=safety_lock_path,
    )
    monkeypatch.setattr(backend._safety_lock, "clear", lambda: False)
    assert backend.set_tdp(55, ac=True).ok is True

    recovery_run = ScriptedRun(
        write_rcs=[0, 0],
        infos=[
            _snapshot_info(35),
            _snapshot_info(35),
            _snapshot_info(35),
        ],
    )
    reloaded = RyzenadjBackend(
        limits,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=recovery_run,
        write_max_ac=55,
        require_readback=True,
        lock_experimental=True,
        safety_lock_path=safety_lock_path,
    )

    recovered = reloaded.recover_runtime_transaction()

    assert recovered["ok"] is True
    assert reloaded.supported is False
    assert reloaded.diagnostics()["readback_state"] == "circuit_open_restored"
    assert os.path.exists(safety_lock_path)
    assert reloaded.recover_safe_range() is True
    assert reloaded.set_tdp(35, ac=True).ok is True
    assert not os.path.exists(safety_lock_path)


class StickyRun:
    """Fake ryzenadj. `-i` reports the STAPM limit it currently holds. A write only
    lands once `obey_from` write attempts have happened (models amd_pmf clobbering the
    first write, then the re-assert landing); until then it holds `clobber_w` — a real,
    non-target value (a rejected/clamped write), NOT an unreadable one."""

    def __init__(self, obey_from=99, clobber_w=10):
        self.calls = []
        self._writes = 0
        self._held = clobber_w
        self._obey_from = obey_from

    def __call__(self, argv, **kwargs):
        self.calls.append((argv, kwargs))
        if "--stapm-limit" in argv:
            self._writes += 1
            if self._writes >= self._obey_from:
                mw = argv[argv.index("--stapm-limit") + 1]
                self._held = round(int(mw) / 1000)

        held = self._held

        class R:
            returncode = 0
            stdout = f"| STAPM LIMIT | {held}.000 | stapm-limit |\n" if (
                "-i" in argv or "--info" in argv) else ""
            stderr = ""

        return R()

    @property
    def write_count(self):
        return sum(1 for c in self.calls if "--stapm-limit" in c[0])


class ScriptedRun:
    def __init__(
        self,
        *,
        write_rcs,
        infos,
        info_rcs=None,
        write_stdout="",
        write_stderr="",
    ):
        self.calls = []
        self._write_rcs = list(write_rcs)
        self._infos = list(infos)
        self._info_rcs = list(info_rcs or [0] * len(self._infos))
        self._write_stdout = write_stdout
        self._write_stderr = write_stderr

    def __call__(self, argv, **kwargs):
        self.calls.append((argv, kwargs))
        if "-i" in argv or "--info" in argv:
            return SimpleNamespace(
                returncode=self._info_rcs.pop(0),
                stdout=self._infos.pop(0),
                stderr="",
            )
        return SimpleNamespace(
            returncode=self._write_rcs.pop(0),
            stdout=self._write_stdout,
            stderr=self._write_stderr,
        )

    @property
    def writes(self):
        return [call[0] for call in self.calls if "--stapm-limit" in call[0]]


def _stapm(watts):
    return f"| STAPM LIMIT | {watts}.000 | stapm-limit |\n"


def _snapshot_info(stapm, *, fast=None, slow=None):
    fast = stapm if fast is None else fast
    slow = stapm if slow is None else slow
    return (
        f"| STAPM LIMIT | {stapm}.000 | stapm-limit |\n"
        f"| PPT LIMIT FAST | {fast}.000 | fast-limit |\n"
        f"| PPT LIMIT SLOW | {slow}.000 | slow-limit |\n"
    )


def _unreadable_info():
    return "| Name | Value | Parameter |\n| PPT FAST | 20.000 | fast-limit |\n"


def test_strict_rollback_restores_fractional_limits_without_rounding(tmp_path):
    baseline = (
        '| STAPM LIMIT | 15.125 | stapm-limit |\n'
        '| PPT LIMIT FAST | 24.875 | fast-limit |\n'
        '| PPT LIMIT SLOW | 18.375 | slow-limit |\n'
    )
    mismatch = _snapshot_info(15)
    runner = ScriptedRun(
        write_rcs=[0, 0, 0],
        infos=[baseline, mismatch, mismatch, baseline],
    )
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: '/usr/bin/ryzenadj',
        runner=runner,
        require_readback=True,
        safety_lock_path=str(tmp_path / 'ryzenadj.lock'),
    )

    result = backend.set_tdp(25, ac=True)

    assert not result.ok
    assert 'baseline restore confirmed' in result.detail
    assert runner.writes[-1][1:] == [
        '--stapm-limit', '15125', '--fast-limit', '24875', '--slow-limit', '18375',
    ]


def test_capped_ryzenadj_rejects_over_limit_request_without_reading_or_writing(tmp_path):
    runner = ScriptedRun(write_rcs=[], infos=[])
    backend = _capped_backend(tmp_path, runner)

    result = backend.set_tdp(26, ac=True)

    assert not result.ok
    assert "exceeds hardware write ceiling" in result.detail
    assert runner.calls == []


def test_capped_auto_tdp_uses_the_same_transaction_as_manual_tdp(tmp_path):
    baseline = _snapshot_info(20, fast=24, slow=22)
    at_cap = _snapshot_info(25)
    runner = ScriptedRun(
        write_rcs=[0, 0, 0],
        infos=[baseline, at_cap, at_cap, _snapshot_info(15), _snapshot_info(15), baseline],
    )
    backend = _capped_backend(tmp_path, runner)

    assert backend.auto_tdp_supported
    for targets in (dict(pl1=25, pl2=24, pl3=25), dict(pl1=26, pl2=26, pl3=26)):
        assert not backend.apply_auto_targets(targets, ac=True).ok
    assert runner.calls == []
    assert backend.apply_auto_targets(dict(pl1=25, pl2=25, pl3=25), ac=True).ok
    assert backend.apply_auto_targets(dict(pl1=15, pl2=15, pl3=15), ac=True).ok
    assert backend.release()
    assert [argv[2::2] for argv in runner.writes] == [
        ["25000", "25000", "25000"],
        ["15000", "15000", "15000"],
        ["20000", "24000", "22000"],
    ]
    assert not (tmp_path / "ryzenadj.lock").exists()


def test_capped_observation_does_not_confirm_rounded_rail_values(tmp_path):
    info = _snapshot_info(25).replace("25.000 | fast-limit", "25.001 | fast-limit")
    info = info.replace("25.000 | slow-limit", "24.999 | slow-limit")
    backend = _capped_backend(tmp_path, ScriptedRun(write_rcs=[], infos=[info]))

    rails = backend.observe().surfaces[backend.name]

    assert [rails[rail].applied_w for rail in ("pl1", "pl2", "pl3")] == [25, None, None]


@pytest.mark.parametrize("unexpected", [_snapshot_info(18), _snapshot_info(25).replace(
    "25.000 | fast-limit", "25.001 | fast-limit",
), ""])
def test_capped_write_yields_when_live_limits_are_unreadable_or_unrecognized(tmp_path, unexpected):
    baseline = _snapshot_info(28, fast=55, slow=45)
    runner = ScriptedRun(write_rcs=[0], infos=[baseline, unexpected])
    result = _capped_backend(tmp_path, runner).set_tdp(25, ac=True)
    assert not result.ok
    assert len(runner.writes) == 1
    assert (tmp_path / "ryzenadj.lock").exists()


def test_capped_ryzenadj_restores_a_partial_write_and_rearms_on_verified_release(tmp_path):
    baseline = _snapshot_info(28, fast=55, slow=45)
    partial = _snapshot_info(25, fast=55, slow=25)
    runner = ScriptedRun(write_rcs=[0, 0], infos=[baseline, partial, baseline])
    result = _capped_backend(tmp_path, runner).set_tdp(25, ac=True)
    assert not result.ok
    assert "baseline restore confirmed" in result.detail
    assert [argv[2::2] for argv in runner.writes] == [
        ["25000", "25000", "25000"], ["28000", "55000", "45000"],
    ]

    recovery = ScriptedRun(write_rcs=[], infos=[_snapshot_info(25), baseline])
    restarted = _capped_backend(tmp_path, recovery)
    assert not restarted.release()
    assert restarted.safety_locked
    assert restarted.release()
    assert restarted.supported and not restarted.safety_locked
    assert recovery.writes == []
    assert not (tmp_path / "ryzenadj.lock").exists()


def test_capped_ryzenadj_blocks_invalid_restart_baseline(tmp_path):
    lock = tmp_path / "ryzenadj.lock"
    lock.write_text(json.dumps({
        "state": "circuit_open_transaction",
        "baseline_mw": {"stapm": 20000, "fast": 2**32, "slow": 22000},
    }), encoding="utf-8")
    runner = ScriptedRun(write_rcs=[], infos=[])

    result = _capped_backend(tmp_path, runner).recover_runtime_transaction()

    assert not result["ok"]
    assert runner.calls == []
    assert lock.exists()


def test_capped_ryzenadj_release_restores_original_baseline_after_two_applies(tmp_path):
    baseline = _snapshot_info(28, fast=55, slow=45).replace("55.000 | fast-limit", "55.125 | fast-limit")
    at_cap = _snapshot_info(25)
    runner = ScriptedRun(
        write_rcs=[0, 0, 0],
        infos=[baseline, at_cap, at_cap, _snapshot_info(15), _snapshot_info(15), baseline],
    )
    backend = _capped_backend(tmp_path, runner)

    assert backend.set_tdp(25, ac=True).ok
    assert not backend.safety_locked
    assert backend.set_tdp(15, ac=True).ok
    assert backend.release()
    assert backend.release()
    assert not (tmp_path / "ryzenadj.lock").exists()
    assert [argv[2::2] for argv in runner.writes] == [
        ["25000", "25000", "25000"],
        ["15000", "15000", "15000"],
        ["28000", "55125", "45000"],
    ]


def test_capped_ryzenadj_does_not_reassert_after_external_limit_change(tmp_path):
    runner = ScriptedRun(
        write_rcs=[0],
        infos=[_snapshot_info(20), _snapshot_info(25), _snapshot_info(25, fast=24)],
    )
    backend = _capped_backend(tmp_path, runner)
    assert backend.set_tdp(25, ac=True).ok
    lock = tmp_path / "ryzenadj.lock"
    active = lock.read_bytes()

    result = backend.set_tdp(15, ac=True)

    assert not result.ok
    assert "changed outside Panel" in result.detail
    assert len(runner.writes) == 1
    assert lock.read_bytes() == active


def test_capped_ryzenadj_release_does_not_restore_over_external_limits(tmp_path):
    runner = ScriptedRun(
        write_rcs=[0],
        infos=[_snapshot_info(20), _snapshot_info(25), _snapshot_info(25, fast=24)],
    )
    backend = _capped_backend(tmp_path, runner)
    assert backend.set_tdp(25, ac=True).ok
    lock = tmp_path / "ryzenadj.lock"
    active = lock.read_bytes()

    assert not backend.release()
    assert len(runner.writes) == 1
    assert lock.read_bytes() == active


def test_capped_ryzenadj_recovers_original_baseline_after_restart(tmp_path):
    baseline = _snapshot_info(28, fast=55, slow=45)
    runner = ScriptedRun(write_rcs=[0], infos=[baseline, _snapshot_info(25)])
    assert _capped_backend(tmp_path, runner).set_tdp(25, ac=True).ok

    recovery = ScriptedRun(write_rcs=[0], infos=[_snapshot_info(25), baseline])
    restarted = _capped_backend(tmp_path, recovery)
    assert restarted.safety_locked
    assert not restarted.set_tdp(15, ac=False).ok
    assert recovery.calls == []

    assert restarted.recover_runtime_transaction()["ok"]
    assert not restarted.safety_locked
    assert not (tmp_path / "ryzenadj.lock").exists()
    assert [argv[2::2] for argv in recovery.writes] == [["28000", "55000", "45000"]]


def test_capped_ryzenadj_restart_clears_journal_if_baseline_already_restored(tmp_path):
    baseline = _snapshot_info(20, fast=24, slow=22)
    initial = ScriptedRun(write_rcs=[0], infos=[baseline, _snapshot_info(25)])
    assert _capped_backend(tmp_path, initial).set_tdp(25, ac=True).ok

    recovery = ScriptedRun(write_rcs=[], infos=[baseline])
    restarted = _capped_backend(tmp_path, recovery)

    assert restarted.recover_runtime_transaction()["ok"]
    assert not restarted.safety_locked
    assert not (tmp_path / "ryzenadj.lock").exists()
    assert recovery.writes == []


def test_capped_ryzenadj_defers_restore_until_baseline_power_source_returns(tmp_path):
    on_ac = True
    baseline = _snapshot_info(28, fast=55, slow=45)
    target = _snapshot_info(15)
    runner = ScriptedRun(write_rcs=[0, 0], infos=[baseline, target, target, target, target, target, baseline])
    backend = _capped_backend(tmp_path, runner, read_power_source=lambda: on_ac)
    assert backend.set_tdp(15, ac=True).ok
    lock = tmp_path / "ryzenadj.lock"
    active = lock.read_bytes()

    on_ac = False
    assert not backend.set_tdp(20, ac=False).ok
    assert not backend.release()
    on_ac = None
    assert not backend.release()
    assert len(runner.writes) == 1
    assert lock.read_bytes() == active

    on_ac = True
    assert backend.release()
    assert runner.writes[-1][2::2] == ["28000", "55000", "45000"]
    assert not lock.exists()


def _capped_backend(tmp_path, runner, *, read_power_source=lambda: True):
    return RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=runner,
        require_readback=True,
        safety_lock_path=str(tmp_path / "ryzenadj.lock"),
        hard_write_max_mw=25000,
        read_power_source=read_power_source,
    )


def test_unverified_low_battery_hold_applies_every_rail_without_readback(tmp_path):
    lock_path = str(tmp_path / "run" / "low-battery-hold.lock")
    fake = ScriptedRun(write_rcs=[0], infos=[])
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        allow_unverified_hold=True,
        unverified_hold_restore={"pl1": 15, "pl2": 15, "pl3": 20},
        safety_lock_path=lock_path,
        hold_rail_floors={"pl2": 15, "pl3": 20},
    )

    result = backend.hold_levels({"pl1": 19, "pl2": 23, "pl3": 27})

    assert result.ok is True
    assert result.applied_w is None
    assert "readback unavailable" in result.detail
    assert fake.writes == [[
        "/usr/bin/ryzenadj",
        "--stapm-limit", "19000",
        "--fast-limit", "27000",
        "--slow-limit", "23000",
    ]]
    assert backend.observe_hold().readable is False
    assert backend.diagnostics()["low_battery_hold_active"] is True
    assert os.path.exists(lock_path)
    with open(lock_path, encoding="utf-8") as lock_file:
        payload = json.load(lock_file)
    assert payload["recovery_target"] == {"pl1": 15, "pl2": 15, "pl3": 20}
    assert "baseline" not in payload


def test_unverified_low_battery_hold_release_restores_known_firmware_limits(tmp_path):
    lock_path = str(tmp_path / "run" / "low-battery-hold.lock")
    fake = ScriptedRun(
        write_rcs=[0, 0],
        infos=[_unreadable_info()],
        info_rcs=[251],
    )
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        allow_unverified_hold=True,
        unverified_hold_restore={"pl1": 15, "pl2": 15, "pl3": 20},
        safety_lock_path=lock_path,
        hold_rail_floors={"pl2": 15, "pl3": 20},
    )
    assert backend.hold_levels({"pl1": 19, "pl2": 23, "pl3": 27}).ok is True

    assert backend.release_hold() is True

    assert fake.writes[-1] == [
        "/usr/bin/ryzenadj",
        "--stapm-limit", "15000",
        "--fast-limit", "20000",
        "--slow-limit", "15000",
    ]
    assert not any("-i" in argv for argv, _kwargs in fake.calls)
    assert backend.diagnostics()["low_battery_hold_active"] is False
    assert not os.path.exists(lock_path)


def test_unverified_low_battery_hold_recovers_the_safe_target_after_restart(tmp_path):
    lock_path = str(tmp_path / "run" / "low-battery-hold.lock")
    initial = ScriptedRun(write_rcs=[0], infos=[])
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=initial,
        allow_unverified_hold=True,
        unverified_hold_restore={"pl1": 15, "pl2": 15, "pl3": 20},
        safety_lock_path=lock_path,
    )
    assert backend.hold_levels({"pl1": 19, "pl2": 23, "pl3": 27}).ok is True

    recovery = ScriptedRun(write_rcs=[0], infos=[])
    reloaded = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=recovery,
        allow_unverified_hold=True,
        unverified_hold_restore={"pl1": 15, "pl2": 15, "pl3": 20},
        safety_lock_path=lock_path,
    )

    assert reloaded.supported is False
    assert reloaded.safety_locked is True
    assert reloaded.recover_runtime_transaction()["ok"] is True
    assert recovery.writes == [[
        "/usr/bin/ryzenadj",
        "--stapm-limit", "15000",
        "--fast-limit", "20000",
        "--slow-limit", "15000",
    ]]
    assert reloaded.supported is True
    assert reloaded.safety_locked is False
    assert not os.path.exists(lock_path)


def test_unverified_restart_never_trusts_a_persisted_recovery_target(tmp_path):
    lock_path = tmp_path / "run" / "low-battery-hold.lock"
    lock_path.parent.mkdir(parents=True)
    lock_path.write_text(
        json.dumps({
            "state": "low_battery_hold_active",
            "recovery_target": {"pl1": 40, "pl2": 40, "pl3": 40},
        }),
        encoding="utf-8",
    )
    recovery = ScriptedRun(write_rcs=[0], infos=[])
    reloaded = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=recovery,
        allow_unverified_hold=True,
        unverified_hold_restore={"pl1": 15, "pl2": 15, "pl3": 20},
        safety_lock_path=str(lock_path),
    )

    assert reloaded.recover_runtime_transaction()["ok"] is True

    assert recovery.writes == [[
        "/usr/bin/ryzenadj",
        "--stapm-limit", "15000",
        "--fast-limit", "20000",
        "--slow-limit", "15000",
    ]]
    assert not lock_path.exists()


def test_unverified_low_battery_hold_keeps_lock_when_safe_restore_fails(tmp_path):
    lock_path = str(tmp_path / "run" / "low-battery-hold.lock")
    fake = ScriptedRun(write_rcs=[0, 1], infos=[])
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        allow_unverified_hold=True,
        unverified_hold_restore={"pl1": 15, "pl2": 15, "pl3": 20},
        safety_lock_path=lock_path,
    )
    assert backend.hold_levels({"pl1": 19, "pl2": 23, "pl3": 27}).ok is True

    assert backend.release_hold() is False

    assert backend.supported is False
    assert backend.safety_locked is True
    assert backend.diagnostics()["low_battery_hold_active"] is True
    assert os.path.exists(lock_path)


def test_unverified_low_battery_hold_failure_neutralises_partial_write(tmp_path):
    lock_path = str(tmp_path / "run" / "low-battery-hold.lock")
    fake = ScriptedRun(write_rcs=[1, 0, 0], infos=[])
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        allow_unverified_hold=True,
        unverified_hold_restore={"pl1": 15, "pl2": 15, "pl3": 20},
        safety_lock_path=lock_path,
        hold_rail_floors={"pl2": 15, "pl3": 20},
    )

    result = backend.hold_levels({"pl1": 19, "pl2": 23, "pl3": 27})
    writes_after_failure = len(fake.writes)
    retry = backend.hold_levels({"pl1": 19, "pl2": 23, "pl3": 27})

    assert result.ok is False
    assert retry.ok is False
    assert backend.supported is False
    assert len(fake.writes) == writes_after_failure
    assert fake.writes[1] == [
        "/usr/bin/ryzenadj",
        "--stapm-limit", "15000",
        "--fast-limit", "20000",
        "--slow-limit", "15000",
    ]
    assert backend.safety_locked is False
    assert backend.diagnostics()["low_battery_hold_active"] is False
    assert not os.path.exists(lock_path)


def test_non_gpd_preserves_nonzero_exit_semantics():
    fake = FakeRun(info=_unreadable_info(), rc=1)
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is True
    assert result.applied_w is None
    assert "readback unavailable" in result.detail
    assert sum(1 for argv, _kwargs in fake.calls if "--stapm-limit" in argv) == 2


def test_gpd_primary_success_never_uses_power_only():
    fake = ScriptedRun(write_rcs=[0], infos=[_stapm(20)])
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        power_only_retry=True,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is True and result.applied_w == 20
    assert len(fake.writes) == 1
    assert "--tctl-temp" in fake.writes[0]


def test_gpd_primary_zero_with_no_readback_keeps_historical_reassert():
    fake = ScriptedRun(
        write_rcs=[0, 0],
        infos=[_unreadable_info(), _unreadable_info()],
    )
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        power_only_retry=True,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is True and result.applied_w is None
    assert len(fake.writes) == 2
    assert all("--tctl-temp" in write for write in fake.writes)
    assert "readback unavailable" in result.detail


def test_gpd_primary_nonzero_with_confirmed_readback_succeeds_without_retry():
    fake = ScriptedRun(write_rcs=[1], infos=[_stapm(20)])
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        power_only_retry=True,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is True and result.applied_w == 20
    assert len(fake.writes) == 1
    assert "variant=primary" in result.detail
    assert "primary_exit=1" in result.detail
    assert "readback=confirmed" in result.detail


def test_gpd_retries_power_only_after_primary_failure():
    fake = ScriptedRun(
        write_rcs=[1, 0],
        infos=[_unreadable_info(), _stapm(20)],
    )
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        power_only_retry=True,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is True and result.applied_w == 20
    assert len(fake.writes) == 2
    assert "--tctl-temp" in fake.writes[0]
    assert fake.writes[1] == [
        "/usr/bin/ryzenadj",
        "--stapm-limit", "20000",
        "--fast-limit", "20000",
        "--slow-limit", "20000",
    ]
    assert "variant=power-only" in result.detail


def test_gpd_nonzero_info_exit_cannot_confirm_primary_write():
    fake = ScriptedRun(
        write_rcs=[1, 0],
        infos=[_stapm(20), _stapm(20)],
        info_rcs=[1, 0],
    )
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        power_only_retry=True,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is True and result.applied_w == 20
    assert len(fake.writes) == 2
    assert "variant=power-only" in result.detail


def test_gpd_power_only_success_without_readback_is_unverifiable():
    fake = ScriptedRun(
        write_rcs=[1, 0],
        infos=[_unreadable_info(), _unreadable_info()],
    )
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        power_only_retry=True,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is True
    assert result.applied_w is None
    assert len(fake.writes) == 2
    assert "variant=power-only" in result.detail
    assert "readback=unavailable" in result.detail


def test_gpd_power_only_nonzero_is_rejected_without_raw_output():
    fake = ScriptedRun(
        write_rcs=[1, 2],
        infos=[_unreadable_info(), _unreadable_info()],
        write_stdout="/home/private-user/device-serial",
        write_stderr="hostname=private-host",
    )
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        power_only_retry=True,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is False
    assert result.applied_w is None
    assert "primary_exit=1" in result.detail
    assert "exit=2" in result.detail
    assert "private-user" not in result.detail
    assert "device-serial" not in result.detail
    assert "private-host" not in result.detail


def test_gpd_power_only_nonzero_rejects_even_if_readback_matches():
    fake = ScriptedRun(
        write_rcs=[1, 2],
        infos=[_unreadable_info(), _stapm(20)],
    )
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        power_only_retry=True,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is False
    assert result.applied_w == 20
    assert "exit=2" in result.detail
    assert "readback=confirmed" in result.detail


def test_gpd_power_only_mismatch_reports_real_value():
    fake = ScriptedRun(
        write_rcs=[1, 0],
        infos=[_stapm(10), _stapm(12)],
    )
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        power_only_retry=True,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is False
    assert result.applied_w == 12
    assert "readback=mismatch" in result.detail


def test_strict_gpd_power_only_nonzero_restores_snapshot_and_opens_circuit():
    fake = ScriptedRun(
        write_rcs=[1, 2, 0],
        infos=[
            _snapshot_info(15),
            _snapshot_info(10),
            _snapshot_info(12),
            _snapshot_info(15),
        ],
    )
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        power_only_retry=True,
        require_readback=True,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is False
    assert "exit=2" in result.detail
    assert "baseline restore confirmed" in result.detail
    assert backend.diagnostics()["readback_state"] == "circuit_open_restored"
    assert len(fake.writes) == 3


def test_strict_gpd_power_only_exception_restores_snapshot_and_opens_circuit():
    infos = iter((_snapshot_info(15), _snapshot_info(10), _snapshot_info(15)))
    writes = []

    def run(argv, **_kwargs):
        if "-i" in argv:
            return SimpleNamespace(returncode=0, stdout=next(infos), stderr="")
        writes.append(argv)
        if len(writes) == 1:
            return SimpleNamespace(returncode=1, stdout="", stderr="")
        if len(writes) == 2:
            raise subprocess.TimeoutExpired(argv, 5)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=run,
        power_only_retry=True,
        require_readback=True,
    )

    result = backend.set_tdp(20, ac=True)

    assert result.ok is False
    assert "power-only failed (TimeoutExpired)" in result.detail
    assert "baseline restore confirmed" in result.detail
    assert backend.diagnostics()["readback_state"] == "circuit_open_restored"
    assert len(writes) == 3


def test_set_tdp_not_ok_when_write_clamped_to_other_value():
    # The write is rejected/clamped and the limit holds a real, different value. Must
    # report failure with the true held value — never fake success.
    fake = StickyRun(obey_from=99, clobber_w=10)  # never obeys, always holds 10
    b = RyzenadjBackend(FALLBACK, resolve=lambda: "/usr/bin/ryzenadj", runner=fake)
    res = b.set_tdp(20, ac=True)
    assert res.ok is False
    assert res.applied_w == 10
    assert "stick" in res.detail


def test_set_tdp_reasserts_once_and_succeeds():
    # First write is clobbered, the re-assert lands. One retry is enough.
    fake = StickyRun(obey_from=2)
    b = RyzenadjBackend(FALLBACK, resolve=lambda: "/usr/bin/ryzenadj", runner=fake)
    res = b.set_tdp(20, ac=True)
    assert res.ok is True and res.applied_w == 20
    assert fake.write_count == 2  # wrote, saw it didn't stick, re-asserted once


def test_set_tdp_single_write_when_it_sticks():
    fake = StickyRun(obey_from=1)
    b = RyzenadjBackend(FALLBACK, resolve=lambda: "/usr/bin/ryzenadj", runner=fake)
    res = b.set_tdp(20, ac=True)
    assert res.ok is True and res.applied_w == 20
    assert fake.write_count == 1


def test_set_tdp_unreadable_limit_assumed_applied_not_failed():
    # Some APUs report the STAPM LIMIT line as absent or 0 even when the write applies
    # (SMU quirk). Don't cry failure on a working device: assume applied (unconfirmed),
    # report no fabricated value, and re-assert once as best effort.
    for info in ("| Name | Value |\n| PPT FAST | 20.000 | fast-limit |\n",   # no STAPM line
                 "| STAPM LIMIT | 0.000 | stapm-limit |\n"):                  # reads zero
        fake = FakeRun(info=info)
        b = RyzenadjBackend(FALLBACK, resolve=lambda: "/usr/bin/ryzenadj", runner=fake)
        res = b.set_tdp(20, ac=True)
        assert res.ok is True
        assert res.applied_w is None
        assert "readback unavailable" in res.detail
        assert sum(1 for c in fake.calls if "--stapm-limit" in c[0]) == 2  # re-asserted


def test_readback_fallback_writes_without_confirmation_when_the_first_read_fails():
    fake = FakeRun(info=_unreadable_info())
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        require_readback=True,
        readback_fallback=True,
    )

    assert backend.probe() is True
    result = backend.set_tdp(20, ac=True)

    assert backend.supported is True
    assert backend.safety_locked is False
    assert any("--stapm-limit" in argv and "20000" in argv for argv, _kwargs in fake.calls)
    assert result.applied_w is None
    assert backend.diagnostics()["readback_state"] == "write_only"


def test_readback_fallback_keeps_strict_mode_when_the_read_works():
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=FakeRun(info=_snapshot_info(18, fast=26, slow=24)),
        require_readback=True,
        readback_fallback=True,
    )

    assert backend.probe() is True
    assert backend.diagnostics()["readback_state"] == "ready"


def test_strict_backend_without_fallback_still_opens_the_circuit():
    backend = RyzenadjBackend(
        FALLBACK,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=FakeRun(info=_unreadable_info()),
        require_readback=True,
    )

    assert backend.probe() is False
    assert backend.safety_locked is True


def test_a_rejected_extra_request_restores_without_locking_the_backend():
    limits = TdpLimits(min_w=20, default_w=20, max_w=35, max_ac_w=35)
    fake = ScriptedRun(
        write_rcs=[0, 0, 0, 0],
        infos=[_snapshot_info(35)] * 6,
    )
    backend = RyzenadjBackend(
        limits,
        resolve=lambda: "/usr/bin/ryzenadj",
        runner=fake,
        write_max_ac=40,
        require_readback=True,
    )

    rejected = backend.set_tdp(40, ac=True)

    assert rejected.ok is False
    assert backend.supported is True
    assert backend.safety_locked is False
