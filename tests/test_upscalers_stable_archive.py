import json

import pytest

from test_upscalers import APPID, _service, _write, proc, steam  # noqa: F401
from upscalers import catalog, games, ini
from upscalers.assets import AssetError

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
