import asyncio
import threading

import os
import time
from pathlib import Path

import pytest

from test_tdp_guard_rpc import plugin  # noqa: F401
from test_upscalers import APPID, _service, _shortcuts_vdf, _steam_build, _write, dll_catalog, fake_catalog, proc, steam
from upscalers import games
from upscalers.service import UpscalerError


def _installed(steam, fake_catalog, proc, *, steam_updated=False, **options):
    service = _service(steam, fake_catalog, proc)
    service.mark_delay = 0
    _steam_build(steam, "99" if steam_updated else "100")
    service.install(APPID, {"build": "fsr-test", **options})
    if steam_updated:
        _steam_build(steam, "100")
    return service, steam[1] / "bin/x64_dx12"


@pytest.mark.parametrize("filename", ["dxgi.dll", "OptiScaler.ini", "D3D12_Optiscaler/D3D12Core.dll"])
def test_missing_managed_file_repairs_through_launch_checkpoint(steam, fake_catalog, proc, filename):
    service, target = _installed(steam, fake_catalog, proc, steam_updated=True)
    (target / filename).unlink()
    assert service.overview()["installs"][APPID]["auto_repair"] is True
    assert service.record_auto_repair(APPID, "pending", "100")
    checkpoint = service.begin_scaler_transition(APPID, None, "100")
    service.install(APPID, {"build": "fsr-test", "auto_repair_buildid": "100"})
    service.finish_scaler_transition(APPID, checkpoint["token"])
    assert service.record_auto_repair(APPID, "success", "100")
    assert (target / filename).is_file()
    assert service.game(APPID)["auto_repair_attempt"]["result"] == "success"


def test_missing_managed_file_requires_a_newer_steam_build_for_auto_repair(steam, fake_catalog, proc):
    service, target = _installed(steam, fake_catalog, proc)
    (target / "dxgi.dll").unlink()

    summary = service.overview()["installs"][APPID]
    assert summary["status"] == "broken"
    assert not summary["auto_repair"]

    _steam_build(steam, "100")
    assert not service.overview()["installs"][APPID]["auto_repair"]
    _steam_build(steam, "200")
    summary = service.overview()["installs"][APPID]
    assert summary["auto_repair"]
    assert summary["auto_repair_buildid"] == "200"


def test_repair_keeps_proxy_nulls_and_hides_obsolete_success(steam, fake_catalog, proc):
    service, target = _installed(steam, fake_catalog, proc, steam_updated=True, proxy="winmm.dll", quality="performance")
    (target / "winmm.dll").unlink()
    assert service.record_auto_repair(APPID, "pending", "100")
    service.install(APPID, {"build": "fsr-test", "proxy": "dxgi.dll", "sharpness": "soft", "auto_repair_buildid": "100"})
    assert service.record_auto_repair(APPID, "success", "100")
    receipt = service.game(APPID)["install"]
    assert receipt["proxy"] == "winmm.dll"
    assert receipt["options"]["quality"] == "performance"
    assert receipt["options"]["sharpness"] is None
    service.uninstall(APPID)
    assert "auto_repair_attempt" not in service.game(APPID)
    service.install(APPID, {"build": "fsr-test"})
    assert "auto_repair_attempt" not in service.game(APPID)


@pytest.mark.parametrize(("failure", "restart"), [
    ("running", False), ("running", True), ("updating", False), ("updating", True), ("copy", False),
])
def test_failure_after_removing_the_old_install_restores_it(steam, fake_catalog, proc, monkeypatch, failure, restart):
    service, target = _installed(steam, fake_catalog, proc, steam_updated=True, proxy="winmm.dll", quality="performance")
    (target / "OptiScaler.ini").unlink()
    assert service.record_auto_repair(APPID, "pending", "100")
    replace = service._replace
    original = service.state["games"][APPID]["install"]["installed_at"]
    manifest = (target / games.MANIFEST_DIR / "manifest.json").read_bytes()

    process = proc / "4242/cmdline"

    def remove_then_block(*args):
        result = replace(*args)
        if failure == "running":
            _write(process, str(target / "witcher3.exe"))
        elif failure == "updating":
            _steam_build(steam, "101", flags=260)
        return result

    monkeypatch.setattr(service, "_replace", remove_then_block)
    if failure == "copy":
        def fail_copy(*args, **kwargs):
            raise OSError("disk failure")
        monkeypatch.setattr(service, "_apply_files", fail_copy)
    with pytest.raises((OSError, UpscalerError), match="disk failure|running|update_pending"):
        service.install(APPID, {"build": "fsr-test", "auto_repair_buildid": "100"})
    if failure != "copy":
        assert not (target / "winmm.dll").exists()
        assert not (target / "OptiScaler.ini").exists()
        assert service.scaler_transitions.pending(APPID)["launch_failed"]
        if restart:
            service = _service(steam, fake_catalog, proc)
        service.overview()
        assert not (target / "winmm.dll").exists()
        assert service.scaler_transitions.pending(APPID)
        if failure == "running":
            process.unlink()
        else:
            _steam_build(steam, "101")
        status = service.overview()["installs"][APPID]
        assert status["auto_repair_attempt"]["result"] == "skipped"
        assert service.scaler_transitions.pending(APPID) is None
    assert service.state["games"][APPID]["install"]["installed_at"] == original
    assert (target / "winmm.dll").read_bytes() == b"injector"
    assert (target / games.MANIFEST_DIR / "manifest.json").read_bytes() == manifest
    assert not (target / "OptiScaler.ini").exists()


def test_frontend_automatic_rollback_waits_for_steam_update(steam, fake_catalog, proc, monkeypatch):
    service, target = _installed(steam, fake_catalog, proc, steam_updated=True, proxy="winmm.dll")
    (target / "OptiScaler.ini").unlink()
    assert service.record_auto_repair(APPID, "pending", "100")
    checkpoint = service.begin_scaler_transition(APPID, auto_repair_buildid="100")
    replace = service._replace

    def remove_then_update(*args):
        result = replace(*args)
        _steam_build(steam, "101", flags=260)
        return result

    monkeypatch.setattr(service, "_replace", remove_then_update)
    with pytest.raises(UpscalerError, match="update_pending"):
        service.install(APPID, {"build": "fsr-test", "auto_repair_buildid": "100"})
    with pytest.raises(UpscalerError, match="busy"):
        service.finish_scaler_transition(APPID, checkpoint["token"], rollback=True)
    assert not (target / "winmm.dll").exists()
    assert "auto_recovery" not in service.overview()["installs"].get(APPID, {})

    _steam_build(steam, "101")
    assert service.overview()["installs"][APPID]["auto_recovery"]["token"] == "100"
    service.finish_scaler_transition(APPID, checkpoint["token"], rollback=True)
    service.finish_scaler_transition(APPID, checkpoint["token"])
    assert service.record_auto_repair(APPID, "skipped", "100")
    assert (target / "winmm.dll").read_bytes() == b"injector"


def _pending_correction(service, *, state="pending", reason="short_session", trial=False):
    entry = service.state["games"][APPID]
    receipt = entry["install"]
    entry["auto_correction"] = {
        "from": {"optiscaler_release": "recommended", "vulkan_native": False},
        "to": {"optiscaler_release": "nightly", "vulkan_native": False},
        "state": state, "build": receipt["build"], "reason": reason,
        "ticket": "ticket", "source_at": receipt["installed_at"], "steam_buildid": "100",
        "shortcut": False,
    }
    service._save()
    if trial:
        assert service.record_auto_repair(APPID, "correction_pending", "ticket")
        service.install(APPID, {"build": "fsr-test", "auto_correction_ticket": "ticket"})
        assert service.record_auto_repair(APPID, "correction_success", "ticket")
        failed_trial = _session(service, outcome="short")
        service.session_outcome(failed_trial)


def _session(service, appid=APPID, *, outcome="normal", start="launch", ended_by="game_stopped"):
    service.session_started(appid)
    return {
        "appid": appid, "start": start, "ended_by": ended_by,
        "seconds": 120, "outcome": outcome, "process": [{"names": ["witcher3.exe"]}],
        "injections": service.session_injections(appid),
    }


def test_healthy_session_invalidates_previous_suggestion(steam, fake_catalog, proc):
    service, _ = _installed(steam, fake_catalog, proc)
    _pending_correction(service)
    service.session_outcome(_session(service))
    assert "auto_correction" not in service.game(APPID)
    assert not service.record_auto_repair(APPID, "correction_pending", "ticket")


def test_ambiguous_shortcut_never_attributes_outcome_to_another_game(steam, fake_catalog, proc):
    service, _ = _installed(steam, fake_catalog, proc)
    shortcuts = []
    for appid in (3000000001, 3000000002):
        folder = steam[0] / "Games" / str(appid)
        exe = _write(folder / "game.exe", b"MZ" + b"\0" * 64)
        shortcuts.append({"appid": appid, "name": "Duplicate", "exe": f'"{exe}"', "start": f'"{folder}"'})
    _write(steam[0] / ".local/share/Steam/userdata/123/config/shortcuts.vdf", _shortcuts_vdf(shortcuts))
    service.install("3000000001", {"build": "fsr-test"})
    record = _session(service, "ns:duplicate", outcome="short")
    assert "optiscaler" not in record["injections"]
    service.session_outcome(record)
    assert service.game("3000000001")["failed_builds"] == []


@pytest.mark.parametrize("written", ["none", "manual", "automatic", "confirmed"])
def test_repair_after_restart_requires_confirmation_of_launch_options(steam, fake_catalog, proc, written):
    service, target = _installed(steam, fake_catalog, proc, steam_updated=True)
    (target / "dxgi.dll").unlink()
    assert service.record_auto_repair(APPID, "pending", "100")
    if written != "none":
        choice = {"build": "fsr-test", **({"auto_repair_buildid": "100"} if written in ("automatic", "confirmed") else {})}
        service.install(APPID, choice)
    if written == "confirmed":
        assert service.record_auto_repair(APPID, "success", "100")
    restarted = _service(steam, fake_catalog, proc)
    summary = restarted.overview()["installs"][APPID]
    assert summary["auto_repair_attempt"]["result"] == ("success" if written == "confirmed" else "skipped")
    assert not summary["auto_repair"]
    assert not restarted.record_auto_repair(APPID, "pending", "100")


@pytest.mark.parametrize("state", ["applying", "rolling_back"])
@pytest.mark.parametrize("written", [False, True])
def test_orphaned_correction_does_not_infer_launch_confirmation(steam, fake_catalog, proc, state, written):
    service, _ = _installed(steam, fake_catalog, proc)
    _pending_correction(service, state=state)
    entry = service.state["games"][APPID]
    if written:
        # Compatible on-disk records from before the receipt explicitly carried its automatic ticket.
        entry["auto_correction"]["written_at"] = entry["install"]["installed_at"]
        if state == "applying":
            entry["install"]["options"]["optiscaler_release"] = "nightly"
        service._save()
    restarted = _service(steam, fake_catalog, proc)
    expected = "rollback_pending" if state == "rolling_back" else "skipped"
    assert restarted.overview()["installs"][APPID]["auto_correction"]["state"] == expected


def test_attached_session_needs_real_game_exit_and_a_correlated_fallback(steam, fake_catalog, proc, monkeypatch):
    service, target = _installed(steam, fake_catalog, proc)
    from upscalers import catalog, logread

    # The catalog fixture has a single archive. Allow planning either selectable version.
    monkeypatch.setattr(catalog, "for_install", lambda build, *args, **kwargs: build)
    record = _session(service, start="attached", ended_by="context_change", outcome=None)
    probe = _write(proc / "4242/cmdline", str(target / "witcher3.exe"))
    started = record["injections"]["optiscaler"]["started_at"]
    monkeypatch.setattr(logread, "read", lambda *args, **kwargs: {
        "started": started - 1, "modified": started + 115, "stale": False,
    })
    monkeypatch.setattr(logread, "fallback", lambda *_: {"reason": "fsr3_active"})
    service.session_outcome(record)
    assert "auto_correction" not in service.game(APPID)
    probe.unlink()
    service.session_outcome(record)
    assert service.game(APPID)["auto_correction"]["reason"] == "fsr3_active"


def test_repair_keeps_the_steam_replacement_as_the_original_on_uninstall(steam, fake_catalog, proc):
    service, target = _installed(steam, fake_catalog, proc, steam_updated=True)
    (target / "dxgi.dll").unlink()
    original = _write(target / "amd_fidelityfx_upscaler_dx12.dll", b"new steam original")
    assert service.record_auto_repair(APPID, "pending", "100")
    checkpoint = service.begin_scaler_transition(APPID, None, "100")
    service.install(APPID, {"build": "fsr-test", "auto_repair_buildid": "100"})
    service.finish_scaler_transition(APPID, checkpoint["token"])
    service.record_auto_repair(APPID, "success", "100")
    service.uninstall(APPID)
    assert original.read_bytes() == b"new steam original"


def test_rollback_of_a_trial_keeps_manual_quality_and_proxy(steam, fake_catalog, proc, monkeypatch):
    from upscalers import catalog

    monkeypatch.setattr(catalog, "for_install", lambda build, *args, **kwargs: build)
    service, _ = _installed(steam, fake_catalog, proc, proxy="winmm.dll", quality="balanced", optiscaler_release="nightly")
    service.configure(APPID, {"quality": "performance"})
    _pending_correction(service, state="rollback_pending")
    correction = service.state["games"][APPID]["auto_correction"]
    correction["original_options"] = {"quality": "balanced"}
    correction["original_proxy"] = "dxgi.dll"
    assert service.record_auto_repair(APPID, "correction_pending", "ticket")
    service.install(APPID, {"build": "fsr-test", "auto_correction_ticket": "ticket"})
    assert service.record_auto_repair(APPID, "correction_success", "ticket")
    receipt = service.game(APPID)["install"]
    assert receipt["options"]["quality"] == "performance"
    assert receipt["options"]["optiscaler_release"] == "recommended"
    assert receipt["proxy"] == "winmm.dll"


@pytest.mark.parametrize(("state", "expected"), [("pending", False), ("rollback_pending", True)])
def test_rollback_pending_can_be_claimed_after_a_game_update_but_pending_cannot(
        steam, fake_catalog, proc, state, expected):
    service, _ = _installed(steam, fake_catalog, proc)
    if state == "rollback_pending":
        _pending_correction(service, trial=True)
    else:
        _pending_correction(service, state=state)
    _steam_build(steam, "200")

    ticket = service.state["games"][APPID]["auto_correction"]["ticket"]
    assert service.record_auto_repair(APPID, "correction_pending", ticket) is expected


@pytest.mark.parametrize(("failed_attempts", "manual_change"), [(1, False), (4, False), (4, True)])
def test_rollback_retries_restore_original_install(
        steam, fake_catalog, proc, monkeypatch, failed_attempts, manual_change):
    from upscalers import catalog, ini

    service, target = _installed(steam, fake_catalog, proc, proxy="dxgi.dll", quality="balanced")
    original_receipt = dict(service.game(APPID)["install"])
    original_files = {name: (target / name).read_bytes() for name in ("dxgi.dll", "OptiScaler.ini")}

    _pending_correction(service, trial=True)
    correction = service.state["games"][APPID]["auto_correction"]
    assert correction["state"] == "rollback_pending"
    _steam_build(steam, "200")
    trial_receipt = dict(service.game(APPID)["install"])
    trial_files = {name: (target / name).read_bytes() for name in original_files}
    assert trial_receipt["archive"] == catalog.OPTISCALER_BETA
    assert trial_receipt["archive"] != original_receipt["archive"]
    assert trial_receipt["options"]["optiscaler_release"] == "nightly"
    assert trial_files["dxgi.dll"] != original_files["dxgi.dll"]
    if manual_change:
        service.configure(APPID, {**trial_receipt["options"], "quality": "performance"})
        trial_receipt = dict(service.game(APPID)["install"])
        trial_files = {name: (target / name).read_bytes() for name in original_files}
    apply_files = service._apply_files

    for attempt in range(failed_attempts):
        correction = service.state["games"][APPID]["auto_correction"]
        ticket = correction["ticket"]
        assert service.record_auto_repair(APPID, "correction_pending", ticket)

        def fail_write(*args, **kwargs):
            raise OSError("temporary write failure")

        monkeypatch.setattr(service, "_apply_files", fail_write)
        with pytest.raises(OSError, match="temporary write failure"):
            service.install(APPID, {"build": "fsr-test", "auto_correction_ticket": ticket})
        monkeypatch.setattr(service, "_apply_files", apply_files)
        assert service.record_auto_repair(APPID, "correction_skipped", ticket)
        correction = service.state["games"][APPID]["auto_correction"]
        if attempt + 1 < failed_attempts:
            assert correction["state"] == "rollback_pending"
            assert correction["ticket"] != ticket

    correction = service.state["games"][APPID]["auto_correction"]
    if failed_attempts == 1:
        assert correction["state"] == "rollback_pending"
        ticket = correction["ticket"]
        assert service.record_auto_repair(APPID, "correction_pending", ticket)
        service.install(APPID, {"build": "fsr-test", "auto_correction_ticket": ticket})
        assert service.record_auto_repair(APPID, "correction_success", ticket)
        receipt = service.game(APPID)["install"]
        assert receipt["archive"] == original_receipt["archive"]
        original_release = original_receipt["options"].get("optiscaler_release", "recommended")
        assert receipt["options"].get("optiscaler_release", "recommended") == original_release
        assert receipt["options"]["quality"] == original_receipt["options"]["quality"]
        assert receipt["proxy"] == original_receipt["proxy"]
        assert {name: (target / name).read_bytes() for name in original_files} == original_files
    else:
        assert correction["state"] == "exhausted"
        assert correction["result"] == "exhausted"
        receipt = service.game(APPID)["install"]
        if manual_change:
            assert receipt["archive"] == original_receipt["archive"]
            original_release = original_receipt["options"].get("optiscaler_release", "recommended")
            assert receipt["options"].get("optiscaler_release", "recommended") == original_release
            assert receipt["options"]["quality"] == "performance"
            assert ini.read((target / "OptiScaler.ini").read_text(), "QualityOverrides.QualityRatioPerformance") == "2.00"
            assert receipt["proxy"] == original_receipt["proxy"]
            assert (target / "dxgi.dll").read_bytes() == original_files["dxgi.dll"]
        else:
            assert receipt["archive"] == original_receipt["archive"]
            original_release = original_receipt["options"].get("optiscaler_release", "recommended")
            assert receipt["options"].get("optiscaler_release", "recommended") == original_release
            assert receipt["options"]["quality"] == original_receipt["options"]["quality"]
            assert receipt["proxy"] == original_receipt["proxy"]
            assert {name: (target / name).read_bytes() for name in original_files} == original_files


def test_interrupted_removal_recovers_the_previous_install_on_restart(steam, fake_catalog, proc, monkeypatch):
    service, target = _installed(steam, fake_catalog, proc, steam_updated=True, proxy="winmm.dll")
    (target / "OptiScaler.ini").unlink()
    assert service.record_auto_repair(APPID, "pending", "100")
    manifest = (target / games.MANIFEST_DIR / "manifest.json").read_bytes()
    save = service.scaler_transitions._save

    class Interrupted(BaseException):
        pass

    def stop_after_removal(data):
        if not (target / "winmm.dll").exists():
            raise Interrupted()
        save(data)

    monkeypatch.setattr(service.scaler_transitions, "_save", stop_after_removal)
    with pytest.raises(Interrupted):
        service.install(APPID, {"build": "fsr-test", "auto_repair_buildid": "100"})
    assert not (target / "winmm.dll").exists()

    restarted = _service(steam, fake_catalog, proc)
    summary = restarted.overview()["installs"][APPID]
    assert summary["auto_repair_attempt"]["result"] == "skipped"
    assert (target / "winmm.dll").read_bytes() == b"injector"
    assert (target / games.MANIFEST_DIR / "manifest.json").read_bytes() == manifest
    assert not (target / "OptiScaler.ini").exists()



@pytest.mark.parametrize("kind", ["repair", "correction"])
def test_explicit_launch_failure_cannot_be_promoted_by_a_file_receipt(steam, fake_catalog, proc, monkeypatch, kind):
    from upscalers import catalog

    monkeypatch.setattr(catalog, "for_install", lambda build, *args, **kwargs: build)
    service, target = _installed(steam, fake_catalog, proc)
    choice = {"build": "fsr-test"}
    if kind == "repair":
        _steam_build(steam, "200")
        (target / "dxgi.dll").unlink()
        assert service.record_auto_repair(APPID, "pending", "200")
        choice["auto_repair_buildid"] = "200"
    else:
        _pending_correction(service)
        assert service.record_auto_repair(APPID, "correction_pending", "ticket")
        choice["auto_correction_ticket"] = "ticket"
    service.install(APPID, choice)
    summary = service.overview()["installs"][APPID]
    if kind == "repair":
        assert summary["auto_repair_attempt"]["result"] == "pending"
        assert service.record_auto_repair(APPID, "skipped", "200")
        assert service.overview()["installs"][APPID]["auto_repair_attempt"]["result"] == "skipped"
    else:
        assert summary["auto_correction"]["state"] == "applying"
        assert service.record_auto_repair(APPID, "correction_skipped", "ticket")
        assert service.overview()["installs"][APPID]["auto_correction"]["state"] == "skipped"


def test_finishing_a_long_job_leaves_time_for_the_frontend_confirmation(steam, fake_catalog, proc, monkeypatch):
    from upscalers import service as service_module

    elapsed = 100
    monkeypatch.setattr(service_module.time, "monotonic", lambda: elapsed)
    service, target = _installed(steam, fake_catalog, proc, steam_updated=True)
    (target / "dxgi.dll").unlink()
    assert service.record_auto_repair(APPID, "pending", "100")
    choice = {"build": "fsr-test", "auto_repair_buildid": "100"}
    service.begin("install", APPID, choice)
    elapsed += service_module.AUTO_CLAIM_TIMEOUT_S + 1
    service.run(service.install, APPID, choice)
    assert service.job()["state"] == "done"
    assert service.overview()["installs"][APPID]["auto_repair_attempt"]["result"] == "pending"
    assert service.record_auto_repair(APPID, "success", "100")


@pytest.mark.parametrize("kind", ["repair", "correction"])
@pytest.mark.parametrize("manual_first", [False, True])
def test_an_automatic_claim_never_consumes_or_rolls_back_a_manual_checkpoint(steam, fake_catalog, proc, kind, manual_first):
    service, target = _installed(steam, fake_catalog, proc)
    if kind == "repair":
        _steam_build(steam, "200")
        (target / "dxgi.dll").unlink()
        claim = ("pending", "200")
        request = {"auto_repair_buildid": "200"}
    else:
        _pending_correction(service)
        claim = ("correction_pending", "ticket")
        request = {"auto_correction_ticket": "ticket"}
    if manual_first:
        # Keep the repair checkpoint valid until after creation: a manual transition requires intact files.
        if kind == "repair":
            _write(target / "dxgi.dll", b"injector")
        checkpoint = service.begin_scaler_transition(APPID)
        if kind == "repair":
            (target / "dxgi.dll").unlink()
        assert not service.record_auto_repair(APPID, *claim)
    else:
        assert service.record_auto_repair(APPID, *claim)
        if kind == "repair":
            _write(target / "dxgi.dll", b"injector")
        checkpoint = service.begin_scaler_transition(APPID)
        if kind == "repair":
            (target / "dxgi.dll").unlink()
    with pytest.raises(UpscalerError, match="busy"):
        service.begin_scaler_transition(APPID, **request)
    assert service.scaler_transitions.pending(APPID)["token"] == checkpoint["token"]
    service.finish_scaler_transition(APPID, checkpoint["token"])
    assert service.record_auto_repair(APPID, *claim)


def test_backend_install_never_adopts_a_manual_checkpoint(steam, fake_catalog, proc):
    service, target = _installed(steam, fake_catalog, proc, steam_updated=True)
    (target / "dxgi.dll").unlink()
    assert service.record_auto_repair(APPID, "pending", "100")
    _write(target / "dxgi.dll", b"injector")
    checkpoint = service.begin_scaler_transition(APPID)
    (target / "dxgi.dll").unlink()
    with pytest.raises(UpscalerError, match="busy"):
        service.install(APPID, {"build": "fsr-test", "auto_repair_buildid": "100"})
    assert service.scaler_transitions.pending(APPID)["token"] == checkpoint["token"]
    assert not (target / "dxgi.dll").exists()
    assert "auto_repair_attempt" not in service.game(APPID)


def test_steam_dll_overwrite_is_detected_once_until_the_file_changes(steam, fake_catalog, proc, monkeypatch):
    from upscalers import service as service_module

    service, target = _installed(steam, fake_catalog, proc)
    original = target / "amd_fidelityfx_upscaler_dx12.dll"
    sha256 = service_module.sha256
    checks = []

    def counted(path):
        checks.append(path)
        return sha256(path)

    monkeypatch.setattr(service_module, "sha256", counted)
    assert not service.overview()["installs"][APPID]["auto_repair"]
    assert not checks
    _steam_build(steam, "200")
    running = _write(proc / "4242/cmdline", str(target / "witcher3.exe"))
    assert not service.overview()["installs"][APPID]["auto_repair"]
    assert not checks
    running.unlink()
    assert not service.overview()["installs"][APPID]["auto_repair"]
    assert checks == [original]
    original.write_bytes(b"new steam provider")
    for _ in range(2):
        summary = service.overview()["installs"][APPID]
        assert summary["status"] == "broken"
        assert summary["auto_repair"]
    assert checks == [original, original]
    assert service.record_auto_repair(APPID, "pending", "200")
    checkpoint = service.begin_scaler_transition(APPID, None, "200")
    service.install(APPID, {"build": "fsr-test", "auto_repair_buildid": "200"})
    service.finish_scaler_transition(APPID, checkpoint["token"])
    assert service.record_auto_repair(APPID, "success", "200")
    service.uninstall(APPID)
    assert original.read_bytes() == b"new steam provider"


def test_corrupt_manifest_cannot_authorize_an_automatic_claim_or_touch_foreign_files(steam, fake_catalog, proc):
    import json

    service, target = _installed(steam, fake_catalog, proc)
    (target / "dxgi.dll").unlink()
    foreign = _write(target / "foreign.dll", b"leave it")
    path = target / games.MANIFEST_DIR / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest["files"]["foreign.dll"] = None
    path.write_text(json.dumps(manifest))
    _steam_build(steam, "200")
    assert not service.overview()["installs"][APPID]["auto_repair"]
    assert not service.record_auto_repair(APPID, "pending", "200")
    assert foreign.read_bytes() == b"leave it"
    assert service.scaler_transitions.pending(APPID) is None



def test_repair_detection_accepts_a_library_alias_but_not_a_link_inside_the_game(steam, fake_catalog, proc, monkeypatch):
    from dataclasses import replace

    service, target = _installed(steam, fake_catalog, proc)
    alias = steam[0] / "library-alias"
    alias.symlink_to(steam[1], target_is_directory=True)
    entry = service.state["games"][APPID]
    install = entry["install"]
    install["target"] = str(alias / target.relative_to(steam[1]))
    lookup = service._find
    monkeypatch.setattr(service, "_find", lambda appid: replace(lookup(appid), root=alias))
    _steam_build(steam, "200")
    provider = target / "amd_fidelityfx_upscaler_dx12.dll"
    provider.write_bytes(b"steam version")
    assert service.overview()["installs"][APPID]["auto_repair"]

    foreign = _write(steam[0] / "foreign.dll", b"unrelated user file")
    provider.unlink()
    provider.symlink_to(foreign)
    assert not service.overview()["installs"][APPID]["auto_repair"]
    assert foreign.read_bytes() == b"unrelated user file"


@pytest.mark.parametrize("known_build", [False, True])
def test_legacy_direct_dll_install_detects_a_verified_steam_replacement(steam, dll_catalog, proc, known_build):
    service = _service(steam, dll_catalog, proc)
    if known_build:
        _steam_build(steam, "100")
    service.install(APPID, {"build": "dll-test"})
    install = service.state["games"][APPID]["install"]
    if not known_build:
        install.pop("game_build", None)
    replaced = _write(steam[1] / "bin/x64_dx12/amd_fidelityfx_upscaler_dx12.dll", b"new original")
    _steam_build(steam, "200")
    summary = service.overview()["installs"][APPID]
    assert summary["status"] == "broken"
    if known_build:
        assert summary["auto_repair"]
        assert service.record_auto_repair(APPID, "pending", "200")
        service.install(APPID, {"build": "dll-test", "auto_repair_buildid": "200"})
        assert service.record_auto_repair(APPID, "success", "200")
        service.uninstall(APPID)
        assert replaced.read_bytes() == b"new original"
    else:
        assert not summary["auto_repair"]
        assert not service.record_auto_repair(APPID, "pending", "200")
        assert replaced.read_bytes() == b"new original"


def test_direct_dll_replacement_on_the_same_steam_build_is_broken_and_stays_manual(steam, dll_catalog, proc, monkeypatch):
    from upscalers import service as service_module

    service = _service(steam, dll_catalog, proc)
    _steam_build(steam, "100")
    service.install(APPID, {"build": "dll-test"})
    path = steam[1] / "bin/x64_dx12/amd_fidelityfx_upscaler_dx12.dll"
    original = path.read_bytes()
    path.write_bytes(b"DLL replaced without a new Steam build")
    sha256 = service_module.sha256
    hashed = []

    def track_hash(candidate):
        if candidate == path:
            hashed.append(candidate)
        return sha256(candidate)

    monkeypatch.setattr(service_module, "sha256", track_hash)
    assert service.game(APPID)["install"]["status"] == "broken"
    summary = service.overview()["installs"][APPID]
    assert summary["status"] == "broken"
    assert not summary["auto_repair"]
    assert not service.record_auto_repair(APPID, "pending", "100")
    assert len(hashed) == 1

    process = _write(proc / "4242/cmdline", str(path.with_name("witcher3.exe")))
    path.write_bytes(original)
    service.overview()
    service.game(APPID)
    assert len(hashed) == 1
    process.unlink()
    assert service.overview()["installs"][APPID]["status"] == "not_run"
    assert len(hashed) == 2


def test_automatic_begin_never_uses_another_operation_ticket(steam, fake_catalog, proc):
    service, target = _installed(steam, fake_catalog, proc, steam_updated=True)
    (target / "dxgi.dll").unlink()
    assert service.record_auto_repair(APPID, "pending", "100")
    entry = service.state["games"][APPID]
    manual = {"kind": "repair", "token": "99"}
    checkpoint = service.scaler_transitions.begin(APPID, steam[1], entry, None, target, automatic=manual)
    with pytest.raises(UpscalerError, match="transition_token"):
        service.begin_scaler_transition(APPID, recovery_token="100")
    with pytest.raises(UpscalerError, match="busy"):
        service.begin_scaler_transition(APPID, auto_repair_buildid="100")
    assert service.scaler_transitions.pending(APPID)["token"] == checkpoint["token"]
    assert service.scaler_transitions.pending(APPID)["automatic"] == manual


def test_failed_launch_waits_for_game_exit_before_restoring_without_expiring_the_claim(steam, fake_catalog, proc):
    service, target = _installed(steam, fake_catalog, proc, steam_updated=True)
    (target / "dxgi.dll").unlink()
    assert service.record_auto_repair(APPID, "pending", "100")
    service.install(APPID, {"build": "fsr-test", "auto_repair_buildid": "100"})
    probe = _write(proc / "4242/cmdline", str(target / "witcher3.exe"))

    assert not service.record_auto_repair(APPID, "skipped", "100")
    assert service.overview()["installs"][APPID]["auto_repair_attempt"]["result"] == "pending"
    assert (target / "dxgi.dll").exists()

    probe.unlink()
    assert service.overview()["installs"][APPID]["auto_repair_attempt"]["result"] == "skipped"
    assert not (target / "dxgi.dll").exists()
    assert service.scaler_transitions.pending(APPID) is None


def _repair_waiting_for_launch_ack(service, target, steam):
    _steam_build(steam, "200")
    (target / "D3D12_Optiscaler/D3D12Core.dll").unlink()
    assert service.record_auto_repair(APPID, "pending", "200")
    request = {"build": "fsr-test", "auto_repair_buildid": "200"}
    service.begin("install", APPID, request)
    service.run(service.install, APPID, request)
    assert service.job()["state"] == "done"


def test_bulk_uninstall_waits_for_rollback_after_lost_ack_and_stays_uninstalled_after_restart(steam, fake_catalog, proc):
    service, target = _installed(steam, fake_catalog, proc, proxy="winmm.dll")
    _repair_waiting_for_launch_ack(service, target, steam)
    with pytest.raises(UpscalerError, match="busy"):
        service.begin("uninstall", APPID)

    restarted = _service(steam, fake_catalog, proc)
    assert restarted.overview()["installs"][APPID]["auto_repair_attempt"]["result"] == "skipped"
    assert restarted.scaler_transitions.pending(APPID) is None
    restarted.begin("uninstall", APPID)
    restarted.run(restarted.uninstall, APPID)
    assert restarted.job()["state"] == "done"

    restarted = _service(steam, fake_catalog, proc)
    assert APPID not in restarted.overview()["installs"]
    assert not (target / "winmm.dll").exists()


@pytest.mark.parametrize(("method", "args"), [
    ("configure", ({"quality": "performance"},)),
    ("set_ini", ("Spoofing.Dxgi", "false")),
    ("set_image_settings", ({"sharpness": {"enabled": True, "value": 0.4}},)),
    ("restore_image_settings", ()),
    ("set_exe", ("bin/x64_dx12/witcher3.exe",)),
    ("set_identity", (None, None)),
    ("uninstall", ()),
    ("install", ({"build": "fsr-test", "quality": "performance"},)),
])
def test_manual_mutators_cannot_report_success_while_a_checkpoint_can_restore(steam, fake_catalog, proc, method, args):
    service, target = _installed(steam, fake_catalog, proc, quality="balanced")
    _repair_waiting_for_launch_ack(service, target, steam)
    text = (target / "OptiScaler.ini").read_bytes()
    with pytest.raises(UpscalerError, match="busy"):
        getattr(service, method)(APPID, *args)
    assert (target / "OptiScaler.ini").read_bytes() == text
    assert service.game(APPID)["install"]["options"]["quality"] == "balanced"
    assert service.record_auto_repair(APPID, "success", "200")
    assert service.configure(APPID, {"quality": "performance"})["options"]["quality"] == "performance"
    restarted = _service(steam, fake_catalog, proc)
    assert restarted.overview()["installs"][APPID]["options"]["quality"] == "performance"


def test_rpc_job_reservation_runs_off_the_event_loop_and_checks_busy_after_lock(plugin, steam, fake_catalog, proc, monkeypatch):
    service, _ = _installed(steam, fake_catalog, proc)
    service.begin("install", APPID)
    monkeypatch.setattr(plugin, "_upscaler_service", service, raising=False)
    begin = service.begin
    threads = []

    def reserve(*args):
        threads.append(threading.get_ident())
        return begin(*args)

    monkeypatch.setattr(service, "begin", reserve)

    async def request():
        pending = asyncio.create_task(plugin.uninstall_upscaler(APPID))
        pulse = asyncio.create_task(asyncio.sleep(0.02))
        await pulse
        assert not pending.done()
        release.set()
        with pytest.raises(RuntimeError, match="busy"):
            await asyncio.wait_for(pending, timeout=2)
        assert (await plugin.get_upscalers_job())["state"] == "running"

    event_loop_thread = threading.get_ident()
    ready = threading.Event()
    release = threading.Event()

    def hold_image_lock():
        with service._image_lock:
            ready.set()
            release.wait(timeout=3)

    worker = threading.Thread(target=hold_image_lock)
    worker.start()
    try:
        assert ready.wait(timeout=1)
        asyncio.run(asyncio.wait_for(request(), timeout=2))
        assert threads and threads[0] != event_loop_thread
    finally:
        release.set()
        worker.join(timeout=3)


def test_manual_begin_waits_for_an_unbusy_image_lock_without_blocking_asyncio(steam, fake_catalog, proc):
    service, _ = _installed(steam, fake_catalog, proc)
    ready = threading.Event()
    release = threading.Event()

    def hold_image_lock():
        with service._image_lock:
            ready.set()
            release.wait(timeout=3)

    worker = threading.Thread(target=hold_image_lock)
    worker.start()
    try:
        assert ready.wait(timeout=1)

        async def request():
            pending = asyncio.create_task(asyncio.to_thread(service.begin, "install", APPID))
            pulse = asyncio.create_task(asyncio.sleep(0.02))
            await pulse
            assert not pending.done()
            release.set()
            return await asyncio.wait_for(pending, timeout=2)

        job_id = asyncio.run(asyncio.wait_for(request(), timeout=3))
        assert service.job()["id"] == job_id
        assert service.job()["state"] == "running"
    finally:
        release.set()
        worker.join(timeout=3)


@pytest.mark.parametrize("method", ["configure", "uninstall"])
def test_manual_mutators_wait_for_an_unbusy_image_lock(steam, fake_catalog, proc, method):
    service, _ = _installed(steam, fake_catalog, proc, quality="balanced")
    ready = threading.Event()
    release = threading.Event()
    finished = threading.Event()
    outcome = {}

    def hold_image_lock():
        with service._image_lock:
            ready.set()
            release.wait(timeout=3)

    def mutate():
        try:
            if method == "configure":
                outcome["value"] = service.configure(APPID, {"quality": "performance"})
            else:
                outcome["value"] = service.uninstall(APPID)
        except Exception as error:
            outcome["error"] = error
        finally:
            finished.set()

    holder = threading.Thread(target=hold_image_lock)
    holder.start()
    try:
        assert ready.wait(timeout=1)
        operation = threading.Thread(target=mutate)
        operation.start()
        time.sleep(0.05)
        assert not finished.is_set()
        release.set()
        operation.join(timeout=3)
        assert finished.is_set()
        assert "error" not in outcome
        if method == "configure":
            assert outcome["value"]["options"]["quality"] == "performance"
        else:
            assert service.game(APPID)["install"] is None
    finally:
        release.set()
        holder.join(timeout=3)


def test_automatic_begin_does_not_wait_for_an_image_lock(steam, fake_catalog, proc):
    service, target = _installed(steam, fake_catalog, proc, steam_updated=True)
    (target / "dxgi.dll").unlink()
    assert service.record_auto_repair(APPID, "pending", "100")
    ready = threading.Event()
    release = threading.Event()

    def hold_image_lock():
        with service._image_lock:
            ready.set()
            release.wait(timeout=3)

    worker = threading.Thread(target=hold_image_lock)
    worker.start()
    try:
        assert ready.wait(timeout=1)

        async def request():
            pending = asyncio.create_task(asyncio.to_thread(
                service.begin, "install", APPID, {"build": "fsr-test", "auto_repair_buildid": "100"},
            ))
            with pytest.raises(UpscalerError, match="busy"):
                await asyncio.wait_for(pending, timeout=1)

        asyncio.run(asyncio.wait_for(request(), timeout=1))
    finally:
        release.set()
        worker.join(timeout=3)


@pytest.mark.parametrize("contents", ["{", "null", "[]", "{}"])
def test_configure_ignores_a_corrupt_or_non_checkpoint_json(steam, fake_catalog, proc, contents):
    service, _ = _installed(steam, fake_catalog, proc, quality="balanced")
    _write(service.scaler_transitions._folder(APPID) / "checkpoint.json", contents)
    result = service.configure(APPID, {"quality": "performance"})
    assert result["options"]["quality"] == "performance"


def test_uninstall_ignores_an_invalid_checkpoint_json(steam, fake_catalog, proc):
    service, _ = _installed(steam, fake_catalog, proc)
    _write(service.scaler_transitions._folder(APPID) / "checkpoint.json", "{")
    service.uninstall(APPID)
    assert service.game(APPID)["install"] is None


@pytest.mark.parametrize("contents", ["{", "null", "[]", "{}"])
def test_manual_begin_uninstall_ignores_a_corrupt_or_non_checkpoint_json(steam, fake_catalog, proc, contents):
    service, _ = _installed(steam, fake_catalog, proc)
    _write(service.scaler_transitions._folder(APPID) / "checkpoint.json", contents)
    job = service.begin("uninstall", APPID)
    assert service.job()["id"] == job


def test_rpc_uninstall_begin_and_run_ignore_invalid_checkpoint_json(plugin, steam, fake_catalog, proc, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    service, _ = _installed(steam, fake_catalog, proc)
    _write(service.scaler_transitions._folder(APPID) / "checkpoint.json", "{")
    monkeypatch.setattr(plugin, "_upscaler_service", service, raising=False)
    executor = ThreadPoolExecutor(max_workers=1)
    monkeypatch.setattr(plugin, "_upscaler_executor", executor, raising=False)

    async def uninstall():
        job = await plugin.uninstall_upscaler(APPID)
        assert job["appid"] == APPID
        for _ in range(300):
            current = service.job()
            if current["state"] != "running":
                return current
            await asyncio.sleep(0.01)
        raise AssertionError("uninstall job did not finish")

    try:
        job = asyncio.run(asyncio.wait_for(uninstall(), timeout=4))
        assert job["state"] == "done", job
        assert service.game(APPID)["install"] is None
    finally:
        executor.shutdown(wait=True)
