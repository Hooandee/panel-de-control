import hashlib
import json
from pathlib import Path

from test_upscalers import _write
from upscalers import diagnostics
from upscalers.service import REPORT_BUDGET_S, UpscalerService

FIXTURE = json.loads((Path(__file__).parent / "fixtures/upscalers/rdr2_1665.json").read_text())
REPORT_WAIT_S = 4


def _rdr2_on_sd(tmp_path):
    home = tmp_path / "home"
    root = home / ".local/share/Steam"
    sd = tmp_path / "sd"
    _write(root / "steamapps/libraryfolders.vdf",
           '"libraryfolders"\n{\n "0"\n {\n  "path" "%s"\n }\n "1"\n {\n  "path" "%s"\n }\n}\n' % (root, sd))
    _write(sd / "steamapps/appmanifest_1174180.acf",
           '"AppState"\n{\n "appid" "1174180"\n "name" "Red Dead Redemption 2"\n "installdir" "Red Dead Redemption 2"\n'
           ' "StateFlags" "4"\n "buildid" "13773296"\n}\n')
    game = sd / "steamapps/common/Red Dead Redemption 2"
    _write(game / "RDR2.exe", b"MZ" + b"\0" * 4096)
    _write(game / "PlayRDR2.exe", b"MZ" + b"\0" * 64)
    digests = {}
    for name in FIXTURE["files"]:
        content = name.encode()
        _write(game / name, content)
        digests[name] = hashlib.sha256(content).hexdigest()
    _write(game / ".pdc-upscaler/manifest.json", json.dumps({"files": digests, "backups": []}))
    return home, game


def _service_with_report_install(tmp_path, game):
    service = UpscalerService(str(tmp_path / "home"), str(tmp_path / "state"), "rdna2", proc=str(tmp_path))
    service.state["games"][FIXTURE["appid"]] = {
        "install": {**FIXTURE["install"], "target": str(game)}, "history": FIXTURE["history"]}
    return service


def _cold_sd(monkeypatch, game):
    now = [0.0]
    monkeypatch.setattr("upscalers.service.time.monotonic", lambda: now[0])
    real = diagnostics.sha256

    def hash_from_sd(path):
        now[0] += FIXTURE["files"][Path(path).relative_to(game).as_posix()] / FIXTURE["cold_sd_bytes_per_s"]
        return real(path)

    monkeypatch.setattr(diagnostics, "sha256", hash_from_sd)
    return now


def test_cold_sd_card_install_still_reaches_the_bundle_within_the_wait(tmp_path, monkeypatch):
    _, game = _rdr2_on_sd(tmp_path)
    service = _service_with_report_install(tmp_path, game)
    now = _cold_sd(monkeypatch, game)

    report = service.report(None, REPORT_BUDGET_S)

    assert now[0] <= REPORT_BUDGET_S + 1 < REPORT_WAIT_S
    rdr2 = report["games"][0]
    assert rdr2["appid"] == "1174180" and "scanned" not in rdr2
    assert rdr2["steam_lookup"].get("found") == 1
    manifest = rdr2["manifest"]
    assert manifest["present"] and manifest["missing"] == [] and manifest["changed"] == []
    assert manifest["unverified"], "files left unhashed must be named, not reported as verified"
    assert set(manifest["unverified"]) < set(FIXTURE["files"])


def test_rdr2_loaded_without_upscaling_distinguishes_launcher_from_game(tmp_path):
    # #1683: the injector reached swapchain creation, but reported no provider.
    _, game = _rdr2_on_sd(tmp_path)
    service = _service_with_report_install(tmp_path, game)
    service.state["games"]["1174180"]["install"].update(
        build="fsr-4.1.2-beta", proxy="winmm.dll", game_build="13773296",
        options={"model": "lite", "quality": "balanced", "fg": "off"})
    _write(game / "OptiScaler.log",
           "[22:55:28.535801] [W] OptiScaler v10.0.0-dev ([serial]) (20261124_143457) loaded\n"
           "[22:55:48.869521] [W] FGHooks::CreateSwapChainForHwnd Can't init FG Feature or invalid FGOutput setting!\n")
    folder = tmp_path / "sd/steamapps/compatdata/1174180/pfx/drive_c/users/steamuser/Documents/Rockstar Games"
    log = folder / "Launcher/launcher.log"
    prefix = "[2026-12-15 23:01:35.914] [DISPLAY] [ 2228] [gamelaunch] "
    _write(log, prefix + "Game launch thread: started\n" + prefix + "Phase Three: Find Game Window\n"
           + prefix + " Command Line: private-data\n")
    report = service.report(None, REPORT_BUDGET_S)["games"][0]
    assert report["rockstar_launcher"]["stage"] == "waiting_for_window"
    assert "private-data" not in json.dumps(report)
    with log.open("a") as stream:
        stream.write(prefix + "Phase Four: Game Window Active\n")
    assert service.report(None, REPORT_BUDGET_S)["games"][0]["rockstar_launcher"]["stage"] == "window_active"
    with log.open("a") as stream:
        stream.write(prefix + "Game launch thread: started\n")
    assert service.report(None, REPORT_BUDGET_S)["games"][0]["rockstar_launcher"]["stage"] == "starting"


def test_manifest_hashes_everything_without_a_deadline(tmp_path, monkeypatch):
    _, game = _rdr2_on_sd(tmp_path)
    _cold_sd(monkeypatch, game)
    manifest = diagnostics._manifest_check(game)
    assert manifest["missing"] == [] and manifest["changed"] == [] and "unverified" not in manifest
