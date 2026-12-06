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


@pytest.mark.parametrize(("mode", "shader_start", "running", "enabled", "want"), [
    ("on", STARTED + 1, True, True, True),
    ("on", STARTED + 1, True, False, None),
    ("on", STARTED - 60, True, True, None),
    ("on", STARTED + 1, False, True, None),
    ("off", STARTED + 1, True, True, False),
])
def test_skyrim_live_fg_tracks_the_mod_in_the_current_game_process(tmp_path, monkeypatch, mode, shader_start, running, enabled, want):
    apps = tmp_path / ".local/share/Steam/steamapps"
    write(apps / f"appmanifest_{APPID}.acf", b'"AppState" {"appid" "489830" "name" "Skyrim" "installdir" "Skyrim" "StateFlags" "4"}')
    game = apps / "common/Skyrim"
    write(game / "SkyrimSE.exe", b"MZ" + b"\0" * 64)
    write(game / "OptiScaler.log", b"[I] NVSDK_NGX_D3D11_CreateFeature Creating new FSR 3.X/4 w/Dx12 feature\n"
          b"[I] D3D12_Configure Enabled: false, result: 0\n")
    prefix = apps / f"compatdata/{APPID}/pfx"
    logs = prefix / "drive_c/users/steamuser/Documents/My Games/Skyrim Special Edition/SKSE"
    timestamp = datetime.fromtimestamp(shader_start).strftime("%H:%M:%S")
    event = "Frame Generation enabled, using D3D12 proxy" if enabled else "Frame Generation disabled"
    write(logs / "CommunityShaders.log", (
        f"[{timestamp}.001] [ 372 ] [I] CommunityShaders v2-0-3-0\n"
        f"[{timestamp}.002] [ 372 ] [I] [Frame Generation] {event}\n"
    ).encode())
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
