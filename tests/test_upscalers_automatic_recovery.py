import os
import time
from pathlib import Path

import pytest

from test_upscalers import APPID, _service, _shortcuts_vdf, _steam_build, _write, fake_catalog, proc, steam
from upscalers import games
from upscalers.service import UpscalerError


def _installed(steam, fake_catalog, proc, **options):
    service = _service(steam, fake_catalog, proc)
    service.mark_delay = 0
    _steam_build(steam, "100")
    service.install(APPID, {"build": "fsr-test", **options})
    return service, steam[1] / "bin/x64_dx12"


@pytest.mark.parametrize("filename", ["dxgi.dll", "OptiScaler.ini", "D3D12_Optiscaler/D3D12Core.dll"])
def test_missing_managed_file_repairs_through_launch_checkpoint(steam, fake_catalog, proc, filename):
    service, target = _installed(steam, fake_catalog, proc)
    (target / filename).unlink()
    assert service.overview()["installs"][APPID]["auto_repair"] is True
    assert service.record_auto_repair(APPID, "pending", "100")
    checkpoint = service.begin_scaler_transition(APPID, None, "100")
    service.install(APPID, {"build": "fsr-test", "auto_repair_buildid": "100"})
    service.finish_scaler_transition(APPID, checkpoint["token"])
    assert service.record_auto_repair(APPID, "success", "100")
    assert (target / filename).is_file()
    assert service.game(APPID)["auto_repair_attempt"]["result"] == "success"


def test_repair_keeps_proxy_nulls_and_hides_obsolete_success(steam, fake_catalog, proc):
    service, target = _installed(steam, fake_catalog, proc, proxy="winmm.dll", quality="performance")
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


@pytest.mark.parametrize("failure", ["running", "copy"])
def test_failure_after_removing_the_old_install_restores_it(steam, fake_catalog, proc, monkeypatch, failure):
    service, target = _installed(steam, fake_catalog, proc, proxy="winmm.dll", quality="performance")
    (target / "OptiScaler.ini").unlink()
    assert service.record_auto_repair(APPID, "pending", "100")
    replace = service._replace
    original = service.state["games"][APPID]["install"]["installed_at"]
    manifest = (target / games.MANIFEST_DIR / "manifest.json").read_bytes()

    def remove_then_start(*args):
        result = replace(*args)
        if failure == "running":
            _write(proc / "4242/cmdline", str(target / "witcher3.exe"))
        return result

    monkeypatch.setattr(service, "_replace", remove_then_start)
    if failure == "copy":
        def fail_copy(*args, **kwargs):
            raise OSError("disk failure")
        monkeypatch.setattr(service, "_apply_files", fail_copy)
    with pytest.raises((OSError, UpscalerError), match="disk failure|running"):
        service.install(APPID, {"build": "fsr-test", "auto_repair_buildid": "100"})
    assert service.state["games"][APPID]["install"]["installed_at"] == original
    assert (target / "winmm.dll").read_bytes() == b"injector"
    assert (target / games.MANIFEST_DIR / "manifest.json").read_bytes() == manifest
    assert not (target / "OptiScaler.ini").exists()


def _pending_correction(service, *, state="pending", reason="short_session"):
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


@pytest.mark.parametrize("written", ["none", "manual", "automatic"])
def test_repair_recovers_a_lost_finish_using_its_actual_receipt(steam, fake_catalog, proc, written):
    service, target = _installed(steam, fake_catalog, proc)
    (target / "dxgi.dll").unlink()
    assert service.record_auto_repair(APPID, "pending", "100")
    if written != "none":
        choice = {"build": "fsr-test", **({"auto_repair_buildid": "100"} if written == "automatic" else {})}
        service.install(APPID, choice)
    restarted = _service(steam, fake_catalog, proc)
    summary = restarted.overview()["installs"][APPID]
    assert summary["auto_repair_attempt"]["result"] == ("success" if written == "automatic" else "skipped")
    assert not summary["auto_repair"]
    assert not restarted.record_auto_repair(APPID, "pending", "100")


@pytest.mark.parametrize("state", ["applying", "rolling_back"])
@pytest.mark.parametrize("written", [False, True])
def test_orphaned_correction_settles_from_the_actual_receipt(steam, fake_catalog, proc, state, written):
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
    expected = ("testing" if state == "applying" else "exhausted") if written else "skipped"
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
    service, target = _installed(steam, fake_catalog, proc)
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


def test_interrupted_removal_recovers_the_previous_install_on_restart(steam, fake_catalog, proc, monkeypatch):
    service, target = _installed(steam, fake_catalog, proc, proxy="winmm.dll")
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
