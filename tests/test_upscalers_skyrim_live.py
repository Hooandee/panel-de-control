import os
from datetime import datetime
from pathlib import Path

import pytest

from upscalers.service import UpscalerService

APPID = "489830"
STARTED = 1_800_000_000


def write(path: Path, data: bytes, *, at: float = STARTED + 10):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    os.utime(path, (at, at))


ATTEMPT = "[I] [Frame Generation] Frame Generation enabled, using D3D12 proxy"
FORMAT = "[I] [DX12SwapChain] Swap chain format negotiation: attempted=24, negotiated=24, fallback=false"
PROXY_READY = "[I] [DX12SwapChain] Set color space to SDR (sRGB)"


@pytest.mark.parametrize(("mode", "shader_start", "running", "events", "want"), [
    pytest.param("on", STARTED + 1, True, (ATTEMPT, FORMAT, PROXY_READY), True, id="proxy-ready"),
    pytest.param("on", STARTED + 1, True, (), None, id="no-proxy"),
    pytest.param("on", STARTED + 1, True, (ATTEMPT, FORMAT), None, id="still-starting"),
    pytest.param("on", STARTED + 1, True, (ATTEMPT, "[W] [Frame Generation] FidelityFX DLLs are not loaded, skipping proxy"),
                 None, id="missing-dlls"),
    pytest.param("on", STARTED + 1, True, (ATTEMPT, FORMAT, "[C] [FidelityFX] Failed to create swap chain context!", PROXY_READY),
                 None, id="swap-chain-failed"),
    pytest.param("on", STARTED + 1, True, (ATTEMPT, FORMAT, PROXY_READY, "[C] [FidelityFX] Failed to dispatch frame generation!"),
                 None, id="dispatch-failed"),
    pytest.param("on", STARTED - 60, True, (ATTEMPT, FORMAT, PROXY_READY), None, id="stale-log"),
    pytest.param("on", STARTED + 1, False, (ATTEMPT, FORMAT, PROXY_READY), None, id="game-stopped"),
    pytest.param("off", STARTED + 1, True, (ATTEMPT, FORMAT, PROXY_READY), False, id="disabled-in-panel"),
])
def test_skyrim_live_fg_tracks_the_mod_in_the_current_game_process(tmp_path, monkeypatch, mode, shader_start, running, events, want):
    apps = tmp_path / ".local/share/Steam/steamapps"
    write(apps / f"appmanifest_{APPID}.acf", b'"AppState" {"appid" "489830" "name" "Skyrim" "installdir" "Skyrim" "StateFlags" "4"}')
    game = apps / "common/Skyrim"
    write(game / "SkyrimSE.exe", b"MZ" + b"\0" * 64)
    write(game / "OptiScaler.log", b"[I] NVSDK_NGX_D3D11_CreateFeature Creating new FSR 3.X/4 w/Dx12 feature\n"
          b"[I] D3D12_Configure Enabled: false, result: 0\n")
    prefix = apps / f"compatdata/{APPID}/pfx"
    logs = prefix / "drive_c/users/steamuser/Documents/My Games/Skyrim Special Edition/SKSE"
    timestamp = datetime.fromtimestamp(shader_start).strftime("%H:%M:%S")
    header = f"[{timestamp}.001] [ 372 ] [I] CommunityShaders v2-0-3-0\n"
    body = "".join(f"[{timestamp}.{index:03d}] [ 372 ] {event}\n" for index, event in enumerate(events, 2))
    write(logs / "CommunityShaders.log", (header + body).encode())
    proc = tmp_path / "proc"
    write(proc / "stat", f"btime {STARTED - 1}\n".encode())
    if running:
        monkeypatch.setattr(os, "sysconf", lambda name: 100)
        process = proc / "282"
        write(process / "cmdline", rb"C:\Skyrim\SkyrimSE.exe" + b"\0")
        write(process / "stat", ("282 (SkyrimSE.exe) S " + "0 " * 18 + "100\n").encode())
        write(process / "environ", os.fsencode(f"WINEPREFIX={prefix}/") + b"\0")
        write(process / "maps", os.fsencode(f"100-200 r-xp 0 00:01 1 {game / 'SkyrimSE.exe'}\n"))
    service = UpscalerService(str(tmp_path), str(tmp_path / "state"), "rdna3", proc=str(proc))
    service._game_state(APPID)["install"] = {
        "build": "fsr-4.1.2-beta", "engine": "optiscaler", "target": str(game),
        "options": {"fg": mode, "fg_route": "skyrim" if mode == "on" else None},
    }
    actual = service.live(APPID)
    assert actual["fg"] is want
    assert actual["fg_toggle"] is (mode != "on")
    assert actual["provider_name"] == "FSR"
    assert actual["provider_version"] is None
