import json

import pytest

from test_upscalers import APPID, _service, _write, proc, steam  # noqa: F401
from upscalers import catalog, games, ini
from upscalers.assets import AssetError
from upscalers.service import UpscalerError

STABLE_SHA = "77e3ed76bed04e1fb32bacb5a72799ff172f3da22ed5231c0cf3e84fe6761662"
SIGNED_SHA = "575cb4df866116093df75af607e37fd70e10f5163e0f23fd5c804142e80ef0ad"
NEWER_SHA = "a" * 64


def _cached_release(cache, sha, marker):
    unpacked = cache / sha / "unpacked"
    _write(unpacked / ".complete", sha)
    _write(unpacked / "OptiScaler.dll", marker)
    _write(unpacked / "OptiScaler.ini", "[FSR]\nFsr4ForceEnableInt8=auto\n")


def _setup(steam, tmp_path, proc, monkeypatch):
    state = tmp_path / "state"
    service = _service(steam, state, proc)
    cache = state / "cache"
    _cached_release(cache, SIGNED_SHA, b"signed compatibility archive")
    _cached_release(cache, STABLE_SHA, b"stable fallback archive")
    extra = catalog.ASSETS["amdxcffx64-4.1.1"]
    _write(cache / extra.sha256 / extra.filename, b"signed FFX helper")
    monkeypatch.setattr(service.wiki, "lookup", lambda *names: None)

    def download_unavailable(asset, *_args):
        raise AssetError("download_failed")

    monkeypatch.setattr(service.cache, "_download", download_unavailable)
    return service


def _remember(service, version, sha):
    filename = f"Optiscaler_{version}-final.7z"
    _write(service.latest.path, json.dumps({"optiscaler-0.9.4": {"release": {
        "tag": f"v{version}", "filename": filename, "sha256": sha,
        "size": 1, "url": f"https://github.com/optiscaler/OptiScaler/releases/download/v{version}/{filename}",
    }}}))


@pytest.mark.parametrize(("known_version", "known_sha", "available", "archive_sha", "injector"), [
    ("0.9.4", SIGNED_SHA, True, STABLE_SHA, b"stable fallback archive"),
    ("0.9.6", NEWER_SHA, False, STABLE_SHA, b"stable fallback archive"),
    ("0.9.6", NEWER_SHA, True, NEWER_SHA, b"latest verified archive"),
])
def test_general_install_keeps_verified_latest_with_095_as_the_fallback(
        steam, tmp_path, proc, monkeypatch, known_version, known_sha, available, archive_sha, injector):
    service = _setup(steam, tmp_path, proc, monkeypatch)
    _remember(service, known_version, known_sha)
    if known_sha == NEWER_SHA and available:
        _cached_release(service.cache.root, NEWER_SHA, injector)

    def offline(_url):
        raise OSError("offline")

    service.latest.fetch = offline
    service.install(APPID, {"build": "fsr-4.1.1"})
    receipt = service.game(APPID)["install"]
    assert receipt["archive"] == "optiscaler-0.9.5"
    assert receipt.get("configured_version") == "4.1.2"
    assert service.overview()["installs"][APPID].get("configured_version") == "4.1.2"
    assert any(item["sha256"] == archive_sha for item in receipt["components"])
    target = steam[1] / "bin/x64_dx12"
    assert (target / "dxgi.dll").read_bytes() == injector
    assert not (target / "amdxcffx64.dll").exists()
    assert all(item["id"] != "amdxcffx64-4.1.1" for item in receipt["components"])
    assert ini.read((target / "OptiScaler.ini").read_text(), "FSR.Fsr4ForceEnableInt8") == "1"


@pytest.mark.parametrize("use_diablo_recipe", [True, False])
def test_signed_only_game_keeps_the_094_archive_without_resolving_latest(
        steam, tmp_path, proc, monkeypatch, use_diablo_recipe):
    service = _setup(steam, tmp_path, proc, monkeypatch)
    _remember(service, "0.9.6", NEWER_SHA)
    _cached_release(service.cache.root, NEWER_SHA, b"latest verified archive")
    home, game = steam
    appid = APPID
    if use_diablo_recipe:
        appid = "2344520"
        manifest = home / ".local/share/Steam/steamapps" / f"appmanifest_{APPID}.acf"
        _write(manifest.with_name(f"appmanifest_{appid}.acf"), manifest.read_text().replace(APPID, appid))
        assert not games.analyze(game)["anti_cheat"]
    else:
        _write(game / "BlizzardError/ReportedBugs/crash.dmp")

    service.latest.fetch = lambda _url: pytest.fail("signed installation must keep the pinned archive")
    service.install(appid, {"build": "fsr-4.1.1", "confirm_anti_cheat": True})
    receipt = service.game(appid)["install"]
    assert receipt["archive"] == "optiscaler-0.9.4"
    assert receipt.get("configured_version") == "4.1.1"
    assert service.overview()["installs"][appid].get("configured_version") == "4.1.1"
    assert "releases/download/v0.9.4/" in catalog.ASSETS[receipt["archive"]].urls[0]
    assert any(item["sha256"] == SIGNED_SHA for item in receipt["components"])
    target = game / "bin/x64_dx12"
    assert (target / "dxgi.dll").read_bytes() == b"signed compatibility archive"
    assert (target / "amdxcffx64.dll").read_bytes() == b"signed FFX helper"
    assert any(item["id"] == "amdxcffx64-4.1.1" for item in receipt["components"])
    assert ini.read((target / "OptiScaler.ini").read_text(), "FSR.Fsr4ForceEnableInt8") == "true"


@pytest.mark.parametrize(("signed_only", "archive"), [(False, "optiscaler-0.9.5"), (True, "optiscaler-0.9.4")])
def test_fsr315_keeps_its_configuration_with_both_archives(steam, tmp_path, proc, monkeypatch, signed_only, archive):
    service = _setup(steam, tmp_path, proc, monkeypatch)
    if signed_only:
        _write(steam[1] / "BlizzardError/ReportedBugs/crash.dmp")

    service.install(APPID, {"build": "fsr-3.1", "confirm_anti_cheat": signed_only})
    assert service.game(APPID)["install"]["archive"] == archive
    target = steam[1] / "bin/x64_dx12"
    config = (target / "OptiScaler.ini").read_text()
    assert ini.read(config, "FSR.UpscalerIndex") == "0"
    assert ini.read(config, "FSR.Fsr4Update") == "false"
    assert ini.read(config, "Upscalers.Dx12Upscaler") == "fsr31"


@pytest.mark.parametrize(("release", "profile"), [(None, "4.1.1"), ("v0.9.4", "4.1.1"), ("v0.9.5", "4.1.2")])
def test_configured_version_recovers_the_label_of_an_older_receipt(release, profile):
    receipt = {"build": "fsr-4.1.1", "archive": "optiscaler-0.9.4"}
    if release:
        receipt["components"] = [{"id": receipt["archive"], "version": release}]
    assert catalog.configured_version(receipt) == profile


@pytest.mark.parametrize("latest", [False, True])
def test_explicit_nightly_is_installed_and_preserved_on_reinstall(steam, tmp_path, proc, monkeypatch, latest):
    service = _setup(steam, tmp_path, proc, monkeypatch)
    nightly = catalog.ASSETS[catalog.OPTISCALER_BETA]
    sha = NEWER_SHA if latest else nightly.sha256
    _cached_release(service.cache.root, sha, b"nightly archive")
    _write(service.cache.root / sha / "unpacked/OptiScaler/helper.dll", b"nightly layout")
    filename = "OptiScaler_v10.0.0-pre1_test.7z"
    service.latest.fetch = lambda url: json.dumps([{"tag_name": "nightly-test", "prerelease": True, "assets": [{
        "name": filename, "digest": f"sha256:{sha}", "size": 1,
        "browser_download_url": f"https://github.com/optiscaler/OptiScaler-nightly/releases/download/nightly-test/{filename}",
    }]}]) if latest and url.endswith("/OptiScaler-nightly/releases?per_page=10") else "[]"

    service.install(APPID, {"build": "fsr-3.1", "optiscaler_release": "nightly"})
    target = steam[1] / "bin/x64_dx12"
    assert (target / "dxgi.dll").read_bytes() == b"nightly archive"
    assert (target / "OptiScaler/helper.dll").read_bytes() == b"nightly layout"
    text = (target / "OptiScaler.ini").read_text()
    assert ini.read(text, "Upscalers.Dx12Upscaler") == "ffx"
    assert ini.read(text, "Upscalers.Dx11Upscaler") == "fsr31"
    assert ini.read(text, "Upscalers.VulkanUpscaler") == "ffx"
    assert ini.read(text, "FSR.UpscalerIndex") == "1"
    assert ini.read(text, "FSR.Fsr4Update") is None
    receipt = service.game(APPID)["install"]
    component = next(item for item in receipt["components"] if item["id"] == nightly.id)
    assert component["sha256"] == sha
    assert component["source"] == ("latest" if latest else "pinned")
    assert receipt["options"]["optiscaler_release"] == "nightly"

    service.configure(APPID, {"quality": "performance"})
    service.install(APPID, {"build": "fsr-3.1"})
    receipt = service.game(APPID)["install"]
    assert receipt["archive"] == nightly.id
    assert receipt["options"]["optiscaler_release"] == "nightly"

    service.install(APPID, {"build": "xess"})
    receipt = service.game(APPID)["install"]
    assert receipt["archive"] == catalog.OPTISCALER_ARCHIVE
    assert receipt["options"]["optiscaler_release"] == "recommended"


@pytest.mark.parametrize(("build", "options", "gpu"), [
    ("fsr-4.1.2-beta", {}, "rdna3"),
    ("fsr-4.1.1-rdna2", {}, "rdna2"),
    ("fsr-4.1.1", {"fg": "on", "fg_route": "anr"}, "rdna3"),
    ("fsr-4.1.1", {"fg": "on", "fg_route": "helixsr-fg"}, "rdna3"),
    ("xess", {"fg": "on", "fg_route": "game"}, "intel"),
    ("xess", {"fg": "on", "fg_route": "optiscaler", "fg_multiplier": 3}, "intel"),
])
def test_stable_rejects_builds_and_routes_that_need_v10_without_taking_out_the_install(
        steam, tmp_path, proc, monkeypatch, build, options, gpu):
    service = _setup(steam, tmp_path, proc, monkeypatch)
    service.latest.fetch = lambda _url: "[]"
    service.install(APPID, {"build": "fsr-3.1"})
    receipt = service.game(APPID)["install"]
    target = steam[1] / "bin/x64_dx12"
    before = {path: path.read_bytes() for path in target.rglob("*") if path.is_file()}
    service.gpu = gpu
    if gpu == "intel":
        service.arc_mfg = True
        _write(target / "libxess_fg.dll", b"game XeFG")
        before[target / "libxess_fg.dll"] = b"game XeFG"
        monkeypatch.setattr(games.pe, "graphics_apis", lambda _path: ["d3d12"])
        monkeypatch.setattr(games.pe, "exported_names", lambda _path: {"xefgswapchaind3d12createcontext"})
    with pytest.raises(UpscalerError) as refused:
        service.install(APPID, {"build": build, "optiscaler_release": "stable", **options})
    assert refused.value.code == "optiscaler_release_unsupported"
    assert {path: path.read_bytes() for path in target.rglob("*") if path.is_file()} == before
    assert service.state["games"][APPID]["install"]["archive"] == receipt["archive"]


def test_signed_only_ignores_nightly_and_has_no_unsigned_fallback(steam, tmp_path, proc, monkeypatch):
    service = _setup(steam, tmp_path, proc, monkeypatch)
    _write(steam[1] / "BlizzardError/ReportedBugs/crash.dmp")
    service.latest.fetch = lambda _url: pytest.fail("signed installation must keep the pinned archive")
    service.install(APPID, {"build": "fsr-4.1.1", "optiscaler_release": "nightly", "confirm_anti_cheat": True})
    receipt = service.game(APPID)["install"]
    assert receipt["archive"] == catalog.OPTISCALER_SIGNED
    assert receipt["options"]["optiscaler_release"] == "nightly"

    with pytest.raises(UpscalerError) as refused:
        service.install(APPID, {"build": "fsr-4.1.2-beta", "confirm_anti_cheat": True})
    assert refused.value.code == "optiscaler_release_unsupported"
    assert service.game(APPID)["install"]["archive"] == catalog.OPTISCALER_SIGNED


@pytest.mark.parametrize(('gpu', 'gpu_support'), [('rdna3', '2'), ('rdna4', None)])
def test_fsr4_profile_sets_its_own_ini_and_layout_when_switching_back_to_stable(
        steam, tmp_path, proc, monkeypatch, gpu, gpu_support):
    service = _setup(steam, tmp_path, proc, monkeypatch)
    service.gpu = gpu
    service.latest.fetch = lambda _url: "[]"
    nightly = catalog.ASSETS[catalog.OPTISCALER_BETA]
    _cached_release(service.cache.root, nightly.sha256, b"nightly archive")
    _write(service.cache.root / nightly.sha256 / "unpacked/OptiScaler/helper.dll", b"nightly layout")
    target = steam[1] / "bin/x64_dx12"

    service.install(APPID, {"build": "fsr-4.1.1", "optiscaler_release": "nightly"})
    text = (target / "OptiScaler.ini").read_text()
    assert ini.read(text, "Upscalers.Dx12Upscaler") == "ffx"
    assert ini.read(text, "Upscalers.Dx11Upscaler") == "ffx_12"
    assert ini.read(text, "FSR.Fsr4GpuSupport") == gpu_support
    assert ini.read(text, "FSR.UpscalerIndex") == "0"
    assert ini.read(text, "FSR.Fsr4Update") is None
    assert service.game(APPID)["install"]["configured_version"] == "4.1.2"

    service.install(APPID, {"build": "fsr-4.1.1", "optiscaler_release": "stable"})
    text = (target / "OptiScaler.ini").read_text()
    assert ini.read(text, "Upscalers.Dx12Upscaler") == "fsr31"
    assert ini.read(text, "Upscalers.Dx11Upscaler") == "fsr31_12"
    assert ini.read(text, "FSR.Fsr4GpuSupport") is None
    assert ini.read(text, "FSR.Fsr4Update") == "true"
    assert not (target / "OptiScaler/helper.dll").exists()
    assert service.game(APPID)["install"]["options"]["optiscaler_release"] == "stable"


def test_nightly_receipt_and_diagnose_report_the_installed_xefg_route(steam, tmp_path, proc, monkeypatch):
    service = _setup(steam, tmp_path, proc, monkeypatch)
    service.latest.fetch = lambda _url: "[]"
    service.gpu = "intel"
    nightly = catalog.ASSETS[catalog.OPTISCALER_BETA]
    _cached_release(service.cache.root, nightly.sha256, b"nightly archive")
    _write(steam[1] / "bin/x64_dx12/libxess_fg.dll", b"game XeFG")
    monkeypatch.setattr(games.pe, "graphics_apis", lambda _path: ["d3d12"])
    monkeypatch.setattr(games.pe, "exported_names", lambda _path: {"xefgswapchaind3d12createcontext"})

    service.install(APPID, {"build": "xess", "optiscaler_release": "nightly", "fg": "on", "fg_route": "game"})

    applied = service.game(APPID)["install"]["solution"]
    assert applied["offered_fg_plan"]["routes"]["game"]["input"] == "xefg"
    report = service.diagnose(APPID)
    assert report["solution"]["offered_fg_plan"]["routes"]["game"]["input"] == "xefg"


def test_xefg_choice_after_stable_install_uses_v10_without_explicit_channel(steam, tmp_path, proc, monkeypatch):
    service = _setup(steam, tmp_path, proc, monkeypatch)
    service.latest.fetch = lambda _url: "[]"
    service.gpu = "intel"
    nightly = catalog.ASSETS[catalog.OPTISCALER_BETA]
    _cached_release(service.cache.root, nightly.sha256, b"nightly archive")
    game_xefg = _write(steam[1] / "bin/x64_dx12/libxess_fg.dll", b"game XeFG")
    monkeypatch.setattr(games.pe, "graphics_apis", lambda _path: ["d3d12"])
    monkeypatch.setattr(games.pe, "exported_names", lambda _path: {"xefgswapchaind3d12createcontext"})

    service.install(APPID, {"build": "xess", "optiscaler_release": "stable"})
    assert game_xefg.read_bytes() == b"game XeFG"
    service.install(APPID, {"build": "xess", "fg": "on", "fg_route": "game"})

    receipt = service.game(APPID)["install"]
    assert receipt["options"]["optiscaler_release"] == "recommended"
    assert receipt["archive"] == nightly.id
    assert receipt["solution"]["offered_fg_plan"]["routes"]["game"]["input"] == "xefg"
