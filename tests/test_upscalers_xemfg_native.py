import struct

import pytest

from py_modules.upscalers import games, pe, solution_plan


def test_pe_export_reader_identifies_legacy_xefg_symbols(tmp_path):
    raw = bytearray(0x400)
    raw[:2] = b"MZ"
    struct.pack_into("<I", raw, 0x3C, 0x40)
    raw[0x40:0x44] = b"PE\0\0"
    struct.pack_into("<HHIIIHH", raw, 0x44, 0x8664, 1, 0, 0, 0, 240, 0x22)
    struct.pack_into("<H", raw, 0x58, 0x20B)
    struct.pack_into("<II", raw, 0x58 + 112, 0x1000, 0x100)
    struct.pack_into("<8sIIII", raw, 0x148, b".edata", 0x100, 0x1000, 0x200, 0x200)
    struct.pack_into("<I", raw, 0x200 + 24, 2)
    struct.pack_into("<I", raw, 0x200 + 32, 0x1040)
    struct.pack_into("<II", raw, 0x240, 0x1050, 0x1090)
    old = b"xefgD3D12CreateContext\0"
    new = b"xefgSwapChainSetEnabled\0"
    raw[0x250:0x250 + len(old)] = old
    raw[0x290:0x290 + len(new)] = new
    path = tmp_path / "libxess_fg.dll"
    path.write_bytes(raw)

    assert pe.exported_names(str(path)) == {"xefgd3d12createcontext", "xefgswapchainsetenabled"}


@pytest.mark.parametrize("dll_name", ["libxess_fg.dll", "LibXeSS_FG.DLL"])
def test_legacy_xefg_game_offers_optifg_instead_of_broken_native_route(tmp_path, monkeypatch, dll_name):
    root = tmp_path / "Witcher 3"
    target = root / "bin" / "x64_dx12"
    target.mkdir(parents=True)
    (target / "witcher3.exe").write_bytes(b"MZ")
    (target / dll_name).write_bytes(b"MZ")
    monkeypatch.setattr(games.pe, "graphics_apis", lambda path: ["d3d12"])
    monkeypatch.setattr(games.pe, "exported_names", lambda path: {
        "xefgd3d12createcontext", "xefgd3d12init", "xefgswapchaind3d12createcontext"})

    analysis = games.analyze(root, recipe_exe="bin/x64_dx12/witcher3.exe")
    plan = solution_plan.resolve("intel", analysis, generation=10)

    assert analysis["xefg_native_legacy"] is True
    assert set(plan["fg_plan"]["routes"]) == {"optiscaler"}
    assert plan["fg_plan"]["route"] == "optiscaler"
    assert set(plan["offered_fg_plan"]["routes"]) == {"optiscaler"}
    assert solution_plan.requested_fg(plan, {"fg": "on", "fg_route": "game"}) is None


def test_current_xefg_game_keeps_native_route(tmp_path, monkeypatch):
    root = tmp_path / "modern"
    root.mkdir()
    (root / "game.exe").write_bytes(b"MZ")
    (root / "libxess_fg.dll").write_bytes(b"MZ")
    monkeypatch.setattr(games.pe, "graphics_apis", lambda path: ["d3d12"])
    monkeypatch.setattr(games.pe, "exported_names", lambda path: {"xefgswapchaind3d12createcontext"})

    analysis = games.analyze(root, recipe_exe="game.exe")
    plan = solution_plan.resolve("intel", analysis, generation=10)

    assert "xefg_native_legacy" not in analysis
    assert "game" in plan["fg_plan"]["routes"]


def test_legacy_xefg_keeps_compatible_native_frame_generation():
    analysis = {"apis": ["d3d12"], "inputs": {"xefg": ["libxess_fg.dll"], "fsrfg": ["game-fg.dll"]},
                "xefg_native_legacy": True}
    plan = solution_plan.resolve("intel", analysis, generation=10)
    assert solution_plan.requested_fg(plan, {"fg": "on", "fg_route": "game"})["input"] == "fsrfg"
