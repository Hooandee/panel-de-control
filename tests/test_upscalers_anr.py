import hashlib
import io
import json
import os
import time
import zipfile
from pathlib import Path

import pytest
from dataclasses import replace

from upscalers import catalog, diagnostics, games, helixsr_fg, ini, logread, recipe_catalog, solution_plan
from upscalers.catalog import Asset, Build
from upscalers.service import UpscalerError, UpscalerService

APPID = "424242"
DLSSG = {"dlssg": ["nvngx_dlssg.dll"], "streamline": ["sl.interposer.dll"]}
PROVIDER = f"OptiScaler/custom/{catalog.ANR_PROVIDER}/dlssg"


def _write(path: Path, data: bytes | str = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode() if isinstance(data, str) else data)
    return path


def test_witcher_anr_report_distinguishes_provider_from_request(tmp_path):
    log = Path(__file__).parent / "fixtures/upscalers/witcher_anr_1575.txt"
    _write(tmp_path / PROVIDER / "nvngx_dlssg.dll")
    target = _write(tmp_path / PROVIDER / "nr_fg-1.log", log.read_bytes())

    report = diagnostics._anr_log(tmp_path)
    assert report["provider"] is True
    assert report["request_seen"] is False
    assert report["generated_frames_seen"] is False

    with target.open("a") as handle:
        handle.write("\n[23:24:01.100] [info] frame generation feature: 1920x1200\n"
                     "[23:24:11.100] [info] pacing: 40 real frames in 10.0 s; evaluates ours 40 NVIDIA's 0\n")
    report = diagnostics._anr_log(tmp_path)
    assert report["request_seen"] is True
    assert report["generated_frames_seen"] is True


def test_anr_is_a_route_only_for_dx12_dlss_fg_games_on_amd_handheld_gpus():
    routes = catalog.fg_routes("rdna3", DLSSG, ["d3d12"], streamline=2, generation=9)
    assert routes["anr"]["input"] == "nvngxfg" and routes["anr"]["provider"] == catalog.ANR_PROVIDER
    # Without a route of its own the game keeps the default: ANR is never picked for the user.
    assert catalog.fg_plan("rdna3", DLSSG, generation=10, apis=["d3d12"], streamline=2)["route"] == "game"
    assert "anr" not in catalog.fg_routes("rdna3", {"fsrfg": ["x"]}, ["d3d12"])
    assert "anr" not in catalog.fg_routes("rdna3", DLSSG, ["vulkan"], streamline=2)
    assert "anr" not in catalog.fg_routes("intel", DLSSG, ["d3d12"], streamline=2)
    # The offer forces D3D12; a game seen only on Vulkan must not get ANR anyway.
    vulkan = solution_plan.resolve("rdna3", {"inputs": DLSSG, "apis": ["vulkan"], "streamline": 2}, generation=10)
    assert "anr" not in ((vulkan["offered_fg_plan"] or {}).get("routes") or {})
    both = solution_plan.resolve("rdna3", {"inputs": DLSSG, "apis": ["d3d11", "d3d12"], "streamline": 2}, generation=10)
    assert "anr" in both["offered_fg_plan"]["routes"]
    # Where Winds Meet imports only d3d11 and loads D3D12 from its Agility SDK folder.
    d3d11 = solution_plan.resolve("rdna3", {"inputs": DLSSG, "apis": ["d3d11"], "streamline": 2}, generation=10)
    assert "anr" in d3d11["offered_fg_plan"]["routes"]


def test_reported_god_of_war_shortcut_has_dlss_upscaling_but_no_anr():
    fixture = json.loads((Path(__file__).parent / "fixtures/issue_1651_anr.json").read_text())
    plan = solution_plan.resolve(fixture["gpu"], fixture["game_files"], generation=10)
    offered = plan["offered_fg_plan"]["routes"]
    assert "optiscaler" in offered
    assert "anr" not in offered
    assert solution_plan.requested_fg(plan, {"fg": "on", "fg_route": "anr"}) is None


def test_overrides_hand_dlssg_back_whenever_anr_is_not_the_route():
    plan = catalog.fg_plan("rdna2", DLSSG, generation=10, apis=["d3d12"], streamline=2, route="anr")
    on = catalog.fg_overrides(plan, True)
    assert on == {"FrameGen.Enabled": "auto", "FrameGen.FGInput": "nvngxfg", "FrameGen.FGOutput": "auto",
                  "FrameGen.FGNvngxReplacement": catalog.ANR_PROVIDER, "FrameGen.DisableHudless": "false"}
    game = catalog.fg_route_plan(plan, "game")
    assert catalog.fg_overrides(game, True, anr_files=True)["FrameGen.FGNvngxReplacement"] == "auto"
    assert catalog.fg_overrides(plan, False, anr_files=True)["FrameGen.DisableHudless"] == "auto"
    # Games that never had ANR keep their INI exactly as before.
    assert "FrameGen.FGNvngxReplacement" not in catalog.fg_overrides(game, True)


def test_anr_build_is_fsr_412_on_optiscaler_10_and_only_while_that_build_is_available(monkeypatch):
    assert catalog.anr_build("rdna3") == "fsr-4.1.2-beta"
    assert catalog.anr_build("intel") is None and catalog.anr_build("rdna4") is None
    flags = {b["id"]: b["anr"] for b in catalog.describe("rdna3")}
    assert flags["fsr-4.1.2-beta"] and not flags["fsr-4.1.1"] and not flags["hlx-fsr4"]
    monkeypatch.setitem(catalog.BUILDS, "fsr-4.1.2-beta", replace(catalog.BUILDS["fsr-4.1.2-beta"], available=False))
    assert catalog.anr_build("rdna3") is None
    assert "anr" not in catalog.fg_routes("rdna3", DLSSG, ["d3d12"], streamline=2)


@pytest.fixture
def anr_setup(tmp_path, monkeypatch, request):
    appid = getattr(request, "param", APPID)
    if appid != "292030":
        monkeypatch.setattr(recipe_catalog, "bundled", lambda: recipe_catalog.Catalog(1, 0, {}, {}, {}))
    home = tmp_path / "home"
    root = home / ".local/share/Steam"
    _write(root / "steamapps/libraryfolders.vdf", '"libraryfolders"\n{\n "0"\n {\n  "path" "%s"\n }\n}\n' % root)
    _write(root / f"steamapps/appmanifest_{appid}.acf",
           '"AppState"\n{\n "appid" "%s"\n "name" "Wizard"\n "installdir" "Wizard"\n "StateFlags" "4"\n}\n' % appid)
    game = root / "steamapps/common/Wizard/Phoenix/Binaries/Win64"
    _write(game / "Wizard.exe", b"MZ" + b"\0" * 4096)
    _write(game / "nvngx_dlssg.dll")
    _write(game / "sl.interposer.dll")

    def asset(asset_id, content, generation=9):
        return Asset(asset_id, f"{asset_id}.7z", hashlib.sha256(content).hexdigest(), len(content), ("http://invalid",),
                     True, generation=generation)

    v9, v10, anr = asset(catalog.OPTISCALER_ARCHIVE, b"v9"), asset(catalog.OPTISCALER_BETA, b"v10", 10), asset(catalog.ANR_FG, b"anr", 10)
    monkeypatch.setattr(catalog, "ASSETS", {a.id: a for a in (v9, v10, anr)})
    monkeypatch.setattr(catalog, "BUILDS", {
        "old": Build("old", "fsr", "4.1.1", ("rdna3",), 3, 2),
        "new": Build("new", "fsr", "4.1.2", ("rdna3",), 3, 2, archive=catalog.OPTISCALER_BETA, extra_dir="OptiScaler"),
    })
    monkeypatch.setattr(catalog, "ANR_BUILDS", {"rdna3": "new"})
    state = tmp_path / "state"
    for archive, layout in ((v9, ""), (v10, "OptiScaler/")):
        unpacked = state / "cache" / archive.sha256 / "unpacked"
        _write(unpacked / "OptiScaler.dll", b"injector")
        _write(unpacked / "OptiScaler.ini", "[FrameGen]\nEnabled=auto\nFGInput=auto\nFGOutput=auto\n"
               "FGNvngxReplacement=auto\nDisableHudless=auto\n[Log]\nLogToFile=auto\n")
        _write(unpacked / f"{layout}D3D12Core.dll", b"core")
        _write(unpacked / ".complete", archive.sha256)
    unpacked = state / "cache" / anr.sha256 / "unpacked"
    _write(unpacked / f"{catalog.ANR_PROVIDER}/dlssg/nvngx_dlssg.dll", b"anr")
    _write(unpacked / f"{catalog.ANR_PROVIDER}/dlssg/programs/fg/pack.nrx", b"model")
    _write(unpacked / "install.sh", b"never runs")
    _write(unpacked / ".complete", anr.sha256)
    proc = tmp_path / "proc"
    proc.mkdir()
    service = UpscalerService(str(home), str(state), "rdna3", proc=str(proc), device="steam_machine")
    service.search = lambda term: []
    return service, game


@pytest.fixture
def witcher_profile(anr_setup, monkeypatch):
    service, _ = anr_setup
    monkeypatch.setattr(recipe_catalog.host_platform, "system", lambda: "Linux")
    monkeypatch.setattr(recipe_catalog.host_platform, "machine", lambda: "x86_64")
    prefix = Path(service.home) / ".local/share/Steam/steamapps/compatdata/292030/pfx/drive_c/users/steamuser"
    settings = prefix / "Documents/The Witcher 3/dx12user.settings"
    original = b"[Rendering]\r\nAllowDLSS=true\r\n[PostProcess]\r\nAAMode=4\r\nFSR2Quality=3\r\nDLSSQuality=1\r\n"
    return service, settings, original


@pytest.mark.parametrize("anr_setup", ["292030"], indirect=True)
def test_witcher_keeps_game_quality_when_changing_build(witcher_profile):
    service, path, original = witcher_profile
    _write(path, original)
    service.install("292030", {"build": "new"})
    assert b"FSR2Quality=3" in path.read_bytes()

    changed = path.read_bytes().replace(b"FSR2Quality=3", b"FSR2Quality=4")
    path.write_bytes(changed)
    assert service.game("292030")["recipe_info"]["game_config_matches"] is True
    service.install("292030", {"build": "old"})
    assert path.read_bytes() == changed
    service.uninstall("292030")
    assert path.read_bytes() == original.replace(b"FSR2Quality=3", b"FSR2Quality=4")


@pytest.mark.parametrize("anr_setup", ["292030"], indirect=True)
@pytest.mark.parametrize("change", ["gpu", "catalog", "game_missing", "prefix_missing"])
def test_witcher_removal_uses_the_saved_profile(witcher_profile, monkeypatch, change):
    service, path, original = witcher_profile
    _write(path, original)
    service.install("292030", {"build": "new"})
    assert path.read_bytes() != original
    if change == "gpu":
        service.gpu = "intel"
    elif change == "catalog":
        monkeypatch.setattr(recipe_catalog, "bundled", lambda: recipe_catalog.Catalog(1, 0, {}, {}, {}))
    elif change == "game_missing":
        (Path(service.home) / ".local/share/Steam/steamapps/appmanifest_292030.acf").unlink()
    else:
        offline = path.rename(path.with_suffix(".offline"))

    service.uninstall("292030")

    if change == "prefix_missing":
        removal = service.state["games"]["292030"]["last_removal"]["game_config_profile"]
        assert removal["state"] == "missing"
        assert "pending_receipt" in removal
        assert service.diagnose("292030")["last_removal"]["game_config_profile"] == {"state": "missing", "pending": True}
        offline.rename(path)
        reloaded = UpscalerService(service.home, str(service.state_path.parent), "intel", proc=service.proc)
        reloaded.session_launch_config("292030")
        assert "pending_receipt" not in reloaded.state["games"]["292030"]["last_removal"]["game_config_profile"]
    assert path.read_bytes() == original


@pytest.mark.parametrize("anr_setup", ["292030"], indirect=True)
def test_witcher_applies_the_profile_after_the_game_creates_its_settings(witcher_profile):
    service, path, original = witcher_profile
    service.install("292030", {"build": "new"})
    _write(path, original)

    service.session_launch_config("292030")

    assert b"AAMode=5" in path.read_bytes()
    service.uninstall("292030")
    assert path.read_bytes() == original


@pytest.mark.parametrize("anr_setup", ["292030"], indirect=True)
@pytest.mark.parametrize("device,gpu,enabled", [
    ("steam_deck_lcd", "rdna2", True),
    ("legion_go_s", "rdna3", True),
    ("", "rdna35", True),
    ("", "rdna4", True),
    ("msi_claw_8_ai_plus", "intel", False),
])
def test_witcher_offers_the_game_profile_on_amd_proton(witcher_profile, device, gpu, enabled):
    service, _, _ = witcher_profile
    service.device, service.gpu = device, gpu
    info = service.game("292030")["recipe_info"]
    assert info["game_fsr_mako"] is enabled
    assert info["game_config"] is enabled


@pytest.mark.parametrize("anr_setup", ["292030"], indirect=True)
def test_witcher_uses_fsr_instead_of_anr_and_removal_restores_the_original_settings(anr_setup, monkeypatch):
    service, _ = anr_setup
    monkeypatch.setattr(recipe_catalog.host_platform, "system", lambda: "Linux")
    monkeypatch.setattr(recipe_catalog.host_platform, "machine", lambda: "x86_64")
    appid = "292030"
    report = json.loads((Path(__file__).parent / "fixtures/upscalers/witcher_removal_1586.json").read_text())
    settings = report["dx12_settings"]["stock"]
    path = (Path(service.home) / ".local/share/Steam/steamapps/compatdata/292030/pfx/drive_c/users/steamuser"
            / "Documents/The Witcher 3/dx12user.settings")
    original = "[Rendering]\r\nAllowDLSS = true \r\nAllowDLSSG=true\r\n[PostProcess]\r\n"
    original += "\r\n".join(f"{key}={value}" for key, value in settings.items())
    _write(path, original)
    assert service.game(appid)["fg_plan"] is None
    assert service.game(appid)["recipe_info"]["game_fsr_mako"]
    with pytest.raises(UpscalerError, match="fg_route_unavailable"):
        service.install(appid, {"build": "new", "fg": "on", "fg_route": "anr"})
    assert path.read_bytes() == original.encode()
    choice = {"build": "new", "fg": "off"}
    checkpoint = service.begin_scaler_transition(appid)
    service.install(appid, choice)
    assert b"AllowDLSS = false \r\n" in path.read_bytes()
    service.finish_scaler_transition(appid, checkpoint["token"], rollback=True)
    assert path.read_bytes() == original.encode()

    service.install(appid, choice)
    service.install(appid, choice)
    applied = path.read_bytes()
    assert applied == original.replace("AllowDLSS = true", "AllowDLSS = false").encode()

    changed = applied.replace(b"AAMode=5", b"AAMode=6")
    changed += b"\r\n[Viewport]\r\nAMDAntiLag=1\r\n"
    path.write_bytes(changed)
    service.uninstall(appid)
    assert path.read_bytes() == original.encode() + b"\r\n[Viewport]\r\nAMDAntiLag=1\r\n"


def test_installing_anr_puts_its_provider_in_optiscalers_custom_folder_and_takes_it_out(anr_setup):
    service, game = anr_setup
    service.begin("install", APPID)
    service.install(APPID, {"build": "new", "fg": "on", "fg_route": "anr"})

    assert (game / PROVIDER / "nvngx_dlssg.dll").read_bytes() == b"anr"
    assert (game / PROVIDER / "programs/fg/pack.nrx").is_file()
    assert not (game / "install.sh").exists() and not (game / "OptiScaler/install.sh").exists()
    text = (game / "OptiScaler.ini").read_text()
    assert ini.read(text, "FrameGen.FGInput") == "nvngxfg"
    assert ini.read(text, "FrameGen.FGNvngxReplacement") == catalog.ANR_PROVIDER
    assert ini.read(text, "FrameGen.DisableHudless") == "false"
    install = service.state["games"][APPID]["install"]
    assert install["anr"] and install["options"]["fg_route"] == "anr"
    _write(game / PROVIDER / "nr_fg-1.log", "path=portable\nfeature created\n")
    report = diagnostics.game_report(service.home, APPID, service.state["games"][APPID])
    assert report["anr_log"]["provider"] and report["anr_log"]["tail"] == ["path=portable", "feature created"]
    assert report["ini"]["FrameGen.FGNvngxReplacement"] == catalog.ANR_PROVIDER

    service.configure(APPID, {"fg": "on", "fg_route": "game"})
    text = (game / "OptiScaler.ini").read_text()
    assert ini.read(text, "FrameGen.FGNvngxReplacement") == "auto" and ini.read(text, "FrameGen.FGInput") == "dlssg"
    service.configure(APPID, {"fg": "on", "fg_route": "anr"})
    service.configure(APPID, {"fg": "off", "fg_route": "anr"})
    assert ini.read((game / "OptiScaler.ini").read_text(), "FrameGen.FGNvngxReplacement") == "auto"

    service.uninstall(APPID)
    assert not (game / "OptiScaler").exists()


def test_anr_never_goes_in_on_optiscaler_09_or_by_configure_alone(anr_setup):
    service, game = anr_setup
    service.begin("install", APPID)
    with pytest.raises(UpscalerError) as refused:
        service.install(APPID, {"build": "old", "fg": "on", "fg_route": "anr"})
    assert refused.value.code == "anr_build"
    service.install(APPID, {"build": "new", "fg": "on", "fg_route": "game"})
    with pytest.raises(UpscalerError) as refused:
        service.configure(APPID, {"fg": "on", "fg_route": "anr"})
    assert refused.value.code == "anr_reinstall"
    assert not (game / PROVIDER).exists()


def test_anr_counts_as_generating_only_while_its_pacing_summaries_keep_coming(tmp_path):
    folder = tmp_path / "dlssg"
    assert logread.anr_generating(folder, 0) is None
    log = _write(folder / "nr_fg-1.log", "[16:38:04.831] [info] frame generation feature: 3840x2160\n")
    assert logread.anr_generating(folder, log.stat().st_mtime) is None
    with open(log, "a") as handle:
        handle.write("[16:40:57.540] [info] pacing: 274 real frames in 10.0 s, interval median 36.45 ms; "
                     "evaluates ours 274 NVIDIA's 0; our evaluate CPU p99 0.390\n")
    modified = log.stat().st_mtime
    assert logread.anr_generating(folder, modified + 5) is True
    # End stops the evaluations: no newer summary arrives.
    assert logread.anr_generating(folder, modified + logread.ANR_FRESH_S + 1) is False
    with open(log, "a") as handle:
        handle.write("[16:41:40.000] [info] pacing spike: real frame interval 353.63 ms\n")
    assert logread.anr_generating(folder, log.stat().st_mtime) is False


def test_a_newer_anr_release_in_another_layout_falls_back_before_the_game_is_touched(anr_setup, monkeypatch):
    service, game = anr_setup
    pinned = catalog.ASSETS[catalog.ANR_FG]
    content = b"anr-next"
    newer = Asset(pinned.id, "next.zip", hashlib.sha256(content).hexdigest(), len(content), ("http://invalid",), True, generation=10)
    unpacked = service.cache.root / newer.sha256 / "unpacked"
    _write(unpacked / "Renamed/dlssg/nvngx_dlssg.dll", b"anr")
    _write(unpacked / ".complete", newer.sha256)
    monkeypatch.setattr(service.latest, "tracked", lambda asset: asset.id == catalog.ANR_FG)
    monkeypatch.setattr(service.latest, "resolve", lambda asset: newer if asset.id == catalog.ANR_FG else asset)
    service.begin("install", APPID)
    service.install(APPID, {"build": "new", "fg": "on", "fg_route": "anr"})
    assert (game / PROVIDER / "nvngx_dlssg.dll").read_bytes() == b"anr"


def test_nixxes_crash_reporter_is_never_taken_for_the_game(tmp_path):
    from upscalers import games
    _write(tmp_path / "Spider-Man2.exe", b"MZ" + b"\0" * (64 * 1024 * 1024))
    _write(tmp_path / "crs-video.exe", b"MZ" + b"\0" * 4096)
    _write(tmp_path / "crs-handler.exe", b"MZ" + b"\0" * 4096)
    assert games.analyze(tmp_path)["exe"] == "Spider-Man2.exe"
    # The real crs-video.exe imports d3d11 and would win over a packed game exe that imports none.
    assert all(games._SKIP_EXE.search(name) for name in ("crs-video.exe", "crs-handler.exe", "crs-uploader.exe"))
    assert not games._SKIP_EXE.search("cyberpunk2077.exe")


def test_a_recipe_that_forces_d3d11_the_unity_way_rules_anr_out():
    from upscalers.recipes import Recipe
    endfield = Recipe("4732690", args=("-force-d3d11",))
    plan = solution_plan.resolve("rdna3", {"inputs": DLSSG, "apis": [], "streamline": 2}, endfield, generation=10)
    assert plan["effective_api"] == "d3d11"
    assert "anr" not in ((plan["offered_fg_plan"] or {}).get("routes") or {})


ANR_HEAD = [
    "[00:18:32.033] [info] capabilities: ours, MultiFrameCountMax 5",
    "[00:18:32.191] [info] NVIDIA DLSS-G not used (user build): NVIDIA's NGX is left to the game",
    "[00:22:08.461] [info] frame generation feature: 3840x2160, backbuffer format 24, render 0x0, dynamic resolution 0",
    "[00:22:08.461] [info] model size large: model_size = large",
    "[00:22:08.462] [info] GPU: AMD Radeon Graphics (RADV NAVI33), Vulkan 1.4",
    "[00:22:08.463] [info] GPU path table: rdna3 (amd), coopmat offered, order portable, dp4a, packed",
]


def test_report_keeps_the_anr_header_the_pacing_tail_pushes_out(anr_setup):
    # PDC-HF3B (#1425): the tail was all pacing lines, without the feature's output size.
    service, game = anr_setup
    service.begin("install", APPID)
    service.install(APPID, {"build": "new", "fg": "on", "fg_route": "anr"})
    steps = [f"[00:22:08.5{i:02d}] [info] step: the portable program's kernel k{i:04x} compute pipeline" for i in range(40)]
    pacing = [f"[00:23:{i % 60:02d}.000] [info] pacing: 30 real frames, evaluates ours 60" for i in range(200)]
    _write(game / PROVIDER / "nr_fg-2.log", "\n".join(ANR_HEAD[:3] + steps + ANR_HEAD[3:] + pacing) + "\n")
    log = diagnostics.game_report(service.home, APPID, service.state["games"][APPID])["anr_log"]
    assert log["head"] == ANR_HEAD
    assert all("pacing" in line for line in log["tail"])


HELIX_FG = "OptiScaler/custom/HelixSR-FG/dlssg"


@pytest.fixture
def helix_fg_setup(anr_setup, monkeypatch):
    service, game = anr_setup
    content = io.BytesIO()
    filename = "HelixSR-3.4.1.zip"
    member_root = f"{Path(filename).stem}/helixsr-scaler"
    with zipfile.ZipFile(content, "w") as archive:
        archive.writestr(f"{member_root}/{HELIX_FG}/nvngx_dlssg.dll", b"helix")
        archive.writestr(f"{member_root}/{HELIX_FG}/helixsr.ini", "[DlssFrameGeneration]\nMaxGeneratedFrames = 5\n")
        archive.writestr(f"{member_root}/setup.sh", "must never run")
    data = content.getvalue()
    asset = Asset(catalog.HELIXSR_ARCHIVE, filename, hashlib.sha256(data).hexdigest(), len(data), ("http://invalid",))
    monkeypatch.setitem(catalog.ASSETS, asset.id, asset)
    _write(service.cache.file(asset), data)
    return service, game


def test_helix_fg_has_the_same_offer_as_anr_and_is_never_the_default():
    for gpu, apis, inputs in (("rdna3", ["d3d12"], DLSSG), ("rdna3", ["vulkan"], DLSSG),
                              ("intel", ["d3d12"], DLSSG), ("rdna3", ["d3d12"], {})):
        solution = solution_plan.resolve(gpu, {"inputs": inputs, "apis": apis, "streamline": 2}, generation=10)
        offered = solution["offered_fg_plan"] or {}
        routes = offered.get("routes", {})
        assert ("helixsr-fg" in routes) == ("anr" in routes)
        assert offered.get("route") != "helixsr-fg"
    solution = solution_plan.resolve("rdna3", {"inputs": DLSSG, "apis": ["d3d12"], "streamline": 2}, generation=10)
    selected = solution_plan.requested_fg(solution, {"fg": "on", "fg_route": "helixsr-fg"})
    assert selected["provider"] == "HelixSR-FG" and selected["input"] == "nvngxfg"


def test_helix_fg_uses_only_the_official_addon_and_its_receipt(helix_fg_setup):
    service, game = helix_fg_setup
    service.begin("install", APPID)
    service.install(APPID, {"build": "new", "fg": "on", "fg_route": "helixsr-fg"})

    folder = game / HELIX_FG
    assert (folder / "nvngx_dlssg.dll").read_bytes() == b"helix"
    assert ini.read((folder / "helixsr.ini").read_text(), "DlssFrameGeneration.MaxGeneratedFrames") == "1"
    assert not (game / PROVIDER).exists()
    assert not list(game.rglob("setup.sh"))
    assert ini.read((game / "OptiScaler.ini").read_text(), "FrameGen.FGNvngxReplacement") == "HelixSR-FG"
    assert service.state["games"][APPID]["install"]["fg_provider"] == "helixsr-fg"
    assert service.live(APPID)["fg_provider_state"] == "prepared"
    assert service.live(APPID)["fg"] is None
    assert diagnostics.game_report(service.home, APPID, service.state["games"][APPID])["helixsr_fg"]["prepared"]
    service.session_started("ns:wizard")
    log = _write(folder / "helixsr_fg.log", "fg: HelixSR frame generation runs on this GPU\n")
    assert service.live(APPID)["fg_provider_state"] == "prepared"
    service.session_started(APPID)
    assert service.live(APPID)["fg_provider_state"] == "prepared"
    with log.open("a") as out:
        out.write("fg: waiting for the game\n")
    assert service.live(APPID)["fg_provider_state"] == "prepared"
    with log.open("a") as out:
        out.write("fg: HelixSR frame generation runs on this GPU\n")
    assert service.live(APPID)["fg_provider_state"] == "loaded"
    assert service.live(APPID)["fg"] is None
    service.session_started(APPID)
    assert service.live(APPID)["fg_provider_state"] == "prepared"

    (folder / "nvngx_dlssg.dll").unlink()
    assert service.game(APPID)["install"]["status"] == "broken"
    with pytest.raises(UpscalerError) as refused:
        service.configure(APPID, {"fg": "on", "fg_route": "helixsr-fg"})
    assert refused.value.code == "helixsr_fg_reinstall"
    service.install(APPID, {"build": "new", "fg": "on", "fg_route": "helixsr-fg"})
    assert service.game(APPID)["install"]["status"] != "broken"

    service.configure(APPID, {"fg": "off"})
    assert ini.read((game / "OptiScaler.ini").read_text(), "FrameGen.FGNvngxReplacement") == "auto"
    service.configure(APPID, {"fg": "on", "fg_route": "helixsr-fg"})
    assert ini.read((game / "OptiScaler.ini").read_text(), "FrameGen.FGNvngxReplacement") == "HelixSR-FG"

    service.uninstall(APPID)
    assert not folder.exists()



@pytest.mark.parametrize(("appid", "route", "expected"), [
    ("548430", "helixsr-fg", "true"),
    (APPID, "helixsr-fg", "auto"),
    ("548430", "anr", "false"),
])
def test_helix_drg_final_image_follows_the_recipe(helix_fg_setup, monkeypatch, appid, route, expected):
    service, game = helix_fg_setup
    monkeypatch.setattr(recipe_catalog, "bundled", recipe_catalog.load)
    monkeypatch.setattr(recipe_catalog.host_platform, "system", lambda: "Linux")
    if appid != APPID:
        manifest = Path(service.home) / ".local/share/Steam/steamapps" / f"appmanifest_{APPID}.acf"
        _write(manifest.with_name(f"appmanifest_{appid}.acf"), manifest.read_text().replace(APPID, appid))
        manifest.unlink()
        patcher = Asset(catalog.OPTIPATCHER, "OptiPatcher.asi", hashlib.sha256(b"patcher").hexdigest(), 7, ("http://invalid",))
        monkeypatch.setitem(catalog.ASSETS, patcher.id, patcher)
        _write(service.cache.file(patcher), b"patcher")

    choice = {"build": "new", "fg": "on", "fg_route": route}
    service.install(appid, choice)
    path = game / "OptiScaler.ini"
    key = "FrameGen.DisableHudless"
    assert ini.read(path.read_text(), key) == expected

    if expected == "true":
        service.configure(appid, {"fg": "off"})
        assert ini.read(path.read_text(), key) == "auto"
        _write(path, ini.apply(path.read_text(), {key: "false"}))
        service.configure(appid, choice)
        assert ini.read(path.read_text(), key) == "true"
        service.install(appid, choice)
        assert ini.read(path.read_text(), key) == "true"
        _write(path, ini.apply(path.read_text(), {"Custom.Value": "preserve"}))
        service.configure(appid, {"fg": "on", "fg_route": "game"})
        assert ini.read(path.read_text(), key) == "false"
        assert ini.read(path.read_text(), "Custom.Value") == "preserve"
        service.configure(appid, choice)
        _write(path, ini.apply(path.read_text(), {key: "auto"}))
        service.configure(appid, choice)
        assert ini.read(path.read_text(), key) == "auto"
        service.configure(appid, {"fg": "off"})
        assert ini.read(path.read_text(), key) == "auto"


def test_helix_fg_never_replaces_an_external_provider(helix_fg_setup):
    service, game = helix_fg_setup
    service.begin("install", APPID)
    service.install(APPID, {"build": "new", "fg": "on", "fg_route": "anr"})
    foreign = _write(game / HELIX_FG / "nvngx_dlssg.dll", b"external")
    with pytest.raises(UpscalerError) as refused:
        service.install(APPID, {"build": "new", "fg": "on", "fg_route": "helixsr-fg"})
    assert refused.value.code == "helixsr_fg_conflict"
    assert foreign.read_bytes() == b"external"
    assert (game / PROVIDER / "nvngx_dlssg.dll").read_bytes() == b"anr"


def test_helix_fg_recognizes_new_logs_before_poll_and_after_rotation(helix_fg_setup):
    service, game = helix_fg_setup
    service.begin("install", APPID)
    service.install(APPID, {"build": "new", "fg": "on", "fg_route": "helixsr-fg"})
    service.session_started(APPID)
    marker = "fg: HelixSR frame generation runs on this GPU\n"
    log = _write(game / HELIX_FG / "helixsr_fg.log", marker)
    assert service.live(APPID)["fg_provider_state"] == "loaded"

    log.rename(log.with_suffix(".old"))
    _write(log, "fg: waiting for the game\n")
    assert service.live(APPID)["fg_provider_state"] == "prepared"
    log.rename(log.with_suffix(".waiting"))
    _write(log, marker)
    assert service.live(APPID)["fg_provider_state"] == "loaded"

    service.session_started(APPID)
    with log.open("a") as out:
        out.write("fg: waiting for the game\n")
    assert service.live(APPID)["fg_provider_state"] == "prepared"


def test_helix_fg_ignores_a_stale_external_log_renamed_after_session_start(helix_fg_setup):
    service, game = helix_fg_setup
    service.begin("install", APPID)
    service.install(APPID, {"build": "new", "fg": "on", "fg_route": "helixsr-fg"})
    marker = "fg: HelixSR frame generation runs on this GPU\n"
    stale = _write(game / "old-helixsr_fg.log", marker)
    log = game / HELIX_FG / "helixsr_fg.log"
    assert not log.exists()

    service.session_started(APPID)
    stale.rename(log)
    assert service.live(APPID)["fg_provider_state"] == "prepared"

    with log.open("a") as out:
        out.write(marker)
    assert service.live(APPID)["fg_provider_state"] == "loaded"


def test_helix_fg_uses_only_an_unambiguous_shortcut_session(helix_fg_setup, monkeypatch):
    service, game = helix_fg_setup
    service.begin("install", APPID)
    service.install(APPID, {"build": "new", "fg": "on", "fg_route": "helixsr-fg"})
    first, second = "3207429200", "3207429201"
    for appid in first, second:
        service.state["games"][appid] = service.state["games"][APPID]
    steam = Path(service.home) / ".local/share/Steam/userdata/1000/config"
    shortcuts = _write(steam / "shortcuts.vdf")
    entries = {"0": {"appid": int(first), "appname": "Wizard"}, "1": {"appid": int(second), "appname": " wizard "}}
    monkeypatch.setattr(games.vdf, "read_shortcuts", lambda path, **_kwargs: entries if path == shortcuts else {})
    marker = "fg: HelixSR frame generation runs on this GPU\n"

    service.session_started("ns:wizard")
    log = _write(game / HELIX_FG / "helixsr_fg.log", marker)
    assert service.live(first)["fg_provider_state"] == "prepared"
    assert service.live(second)["fg_provider_state"] == "prepared"

    entries.pop("1")
    service.session_started("ns:wizard")
    log.rename(log.with_suffix(".old"))
    _write(log, marker)
    assert service.live(first)["fg_provider_state"] == "loaded"
    assert service.live(second)["fg_provider_state"] == "prepared"


def test_helix_fg_recognizes_a_new_log_whose_file_clock_is_behind_the_session(helix_fg_setup, monkeypatch):
    from types import SimpleNamespace

    service, game = helix_fg_setup
    service.begin("install", APPID)
    service.install(APPID, {"build": "new", "fg": "on", "fg_route": "helixsr-fg"})
    service.session_started(APPID)
    log = _write(game / HELIX_FG / "helixsr_fg.log", "fg: HelixSR frame generation runs on this GPU\n")
    past = time.time() - 60
    created = log.stat()
    if os.uname().sysname == "Darwin":
        real_fstat = helixsr_fg.os.fstat

        def fstat(fd):
            info = real_fstat(fd)
            if (info.st_dev, info.st_ino) != (created.st_dev, created.st_ino):
                return info
            return SimpleNamespace(st_mode=info.st_mode, st_dev=info.st_dev, st_ino=info.st_ino,
                                   st_nlink=info.st_nlink, st_size=info.st_size, st_mtime_ns=info.st_mtime_ns,
                                   st_birthtime=created.st_birthtime)

        monkeypatch.setattr(helixsr_fg.os, "fstat", fstat)
    os.utime(log, (past, past))
    assert service.live(APPID)["fg_provider_state"] == "loaded"


def test_helix_fg_uses_only_new_appends_without_creation_time(helix_fg_setup, monkeypatch):
    service, game = helix_fg_setup
    service.begin("install", APPID)
    service.install(APPID, {"build": "new", "fg": "on", "fg_route": "helixsr-fg"})
    service.session_started(APPID)
    service._helix_fg_session = (*service._helix_fg_session[:2], None)
    marker = "fg: HelixSR frame generation runs on this GPU\n"
    log = _write(game / HELIX_FG / "helixsr_fg.log", marker)
    assert service.live(APPID)["fg_provider_state"] == "prepared"
    with log.open("a") as out:
        out.write(marker)
    assert service.live(APPID)["fg_provider_state"] == "loaded"


def test_session_start_does_not_create_state_for_games_without_upscalers(helix_fg_setup):
    service, _game = helix_fg_setup
    service.session_started("4242")
    assert "4242" not in service.state["games"]
