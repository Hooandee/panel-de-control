"""Zenless Zone Zero's Steam launcher and DX12 profile."""

import os
import shlex
from pathlib import Path
from uuid import uuid4

from . import catalog, ownership, recipe_catalog
from .safe_files import open_parent

APPID = "4162040"
PROVIDER = "amd_fidelityfx_upscaler_dx12.dll"

# Van Gogh exposes only TAA and SMAA. The Radeon profile exposes Super Resolution.
_DXVK = 'dxgi.customDeviceId = 7550\ndxgi.customDeviceDesc = "AMD Radeon RX 9070 XT"\n'
_LAUNCH = """#!/usr/bin/env bash
command=("$@")
launcher=
for i in "${!command[@]}"; do
    arg="${command[i]}"
    [[ $i != 0 && ( "$arg" == HYP.exe || "$arg" == */HYP.exe ) && -f "$arg" ]] || continue
    if [[ -n "$launcher" ]]; then exec "$@"; fi
    launcher=$i
done
if [[ -z "$launcher" ]]; then exec "$@"; fi
game="${command[launcher]%HYP.exe}"$PDC_ZZZ_EXE
if [[ ! -f "$game" ]]; then exec "$@"; fi
command[launcher]="$game"
exec "${command[@]}"
"""


def profile(installed, chosen_exe, gpu, device):
    if (installed.appid != APPID or installed.native or installed.shortcut or installed.launcher
            or installed.manual_location or device not in ("steam_deck_lcd", "steam_deck_oled")):
        return None
    recipe = recipe_catalog.bundled().match(APPID, "dll", game_build=installed.build_id)
    if not recipe or not recipe.exe or (chosen_exe and chosen_exe != recipe.exe):
        return None
    build = catalog.BUILDS.get(recipe.recommended_build)
    if not build or not build.available or not catalog.build_supported(build, gpu, device):
        return None
    root = installed.root
    try:
        for rel in (Path("HYP.exe"), Path(recipe.exe), Path(recipe.exe).with_name(PROVIDER)):
            path = root / rel
            if not path.is_file() or path.resolve() != root.resolve() / rel:
                return None
    except (OSError, RuntimeError):
        return None
    return recipe


def launch(home: Path, recipe) -> dict:
    directory = Path(".local/share/panel-de-control/bin")
    wrapper = directory / "pdc-zenless"
    config = directory / "zenless.conf"
    parent = open_parent(home, wrapper, create=True)
    try:
        for path, content, mode in ((wrapper, _LAUNCH, 0o755), (config, _DXVK, 0o644)):
            tmp = f".{path.name}-{uuid4().hex}"
            fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode, dir_fd=parent)
            try:
                with os.fdopen(fd, "w") as stream:
                    stream.write(content)
                    os.fchmod(fd, mode)
                os.replace(tmp, path.name, src_dir_fd=parent, dst_dir_fd=parent)
            except BaseException:
                os.unlink(tmp, dir_fd=parent)
                raise
            ownership.own_with_parents(home, home / path)
    finally:
        os.close(parent)
    return {"env": {"PDC_ZZZ_EXE": shlex.quote(recipe.exe), "DXVK_CONFIG_FILE": shlex.quote(str(home / config))},
            "wrappers": [shlex.quote(str(home / wrapper))]}
