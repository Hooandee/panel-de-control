import pytest

from test_upscalers import APPID, proc, steam  # noqa: F401
from test_upscalers_stable_archive import _cached_release, _setup
from upscalers import catalog, ini, recipes
from upscalers.service import UpscalerError

VULKAN_KEY = "Upscalers.VulkanUpscaler"


@pytest.mark.parametrize(("build_id", "interop", "native"), [
    ("fsr-4.1.1", "fsr31_12", "fsr31"),
    ("fsr-4.1.2-beta", "fsr31_12", "ffx"),
])
def test_vulkan_plan_installs_native_only_when_requested_and_can_go_back(
        steam, tmp_path, proc, monkeypatch, build_id, interop, native):
    service = _setup(steam, tmp_path, proc, monkeypatch)
    service.gpu = "rdna3"
    _cached_release(service.cache.root, catalog.ASSETS[catalog.OPTISCALER_BETA].sha256, b"nightly")
    recipe = recipes.Recipe(APPID, effective_api="vulkan")
    monkeypatch.setattr(service, "_recipe", lambda *_args: recipe)
    target = steam[1] / "bin/x64_dx12"
    choice = {"build": build_id}

    def selector():
        return ini.read((target / "OptiScaler.ini").read_text(), VULKAN_KEY)

    service.install(APPID, choice)
    assert selector() == interop
    assert service.game(APPID)["solutions"][build_id].get("vulkan_native_available") is True
    service.install(APPID, {**choice, "vulkan_native": True})
    assert selector() == native
    assert service.game(APPID)["install"]["options"]["vulkan_native"] is True
    service.install(APPID, {**choice, "vulkan_native": False})
    assert selector() == interop
    assert not service.game(APPID)["install"]["options"].get("vulkan_native")
    assert not (target / "amdvkffx64.dll").exists()


@pytest.mark.parametrize(("api", "args", "signed_only", "gpu"), [
    ("d3d11", ("-force-d3d11",), False, "rdna3"),
    ("vulkan", ("-dx12",), False, "rdna3"),
    ("vulkan", (), True, "rdna3"),
    ("vulkan", (), False, "nvidia"),
])
def test_vulkan_route_rejects_an_incompatible_plan_before_touching_the_game(
        steam, tmp_path, proc, monkeypatch, api, args, signed_only, gpu):
    service = _setup(steam, tmp_path, proc, monkeypatch)
    service.gpu = gpu
    recipe = recipes.Recipe(APPID, effective_api=api, args=args, signed_only=signed_only)
    monkeypatch.setattr(service, "_recipe", lambda *_args: recipe)
    with pytest.raises(UpscalerError, match="native_vulkan_unavailable"):
        service.install(APPID, {"build": "fsr-4.1.1", "vulkan_native": True, "confirm_anti_cheat": True})
    assert not (steam[1] / "bin/x64_dx12/OptiScaler.ini").exists()
