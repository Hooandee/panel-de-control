"""Private per-game MAKO renderer configuration and verified runtime installation."""

import fcntl
import contextlib
import hashlib
import html
import json
import logging
import math
import os
import platform
import re
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
from pathlib import Path

from controllers.detect import clean_env, resolve_bin
from user_session import spawn_for_home, x11_displays

from . import games, launchers, ownership
from .assets import sha256
from .catalog import Asset

DRIRC = "/usr/share/drirc.d"
VERSION = "4.6.0"
# Existing Steam launch receipts reference this slot; upgrades must preserve its path.
INSTALL_SLOT = "4.6.0"
ASSET = Asset("mako-render-4.6.0", "MAKO-Renderer-v4.6.0-linux.tar.xz",
              "66224414e2d94f7cb019226735b3b6d26b9be7103c5334250522f7260213be56", 2890224,
              ("https://github.com/eugeniosegala/MAKO/releases/download/render-v4.6.0/MAKO-Renderer-v4.6.0-linux.tar.xz",))
PAYLOAD = ("bin/mako-launch", "bin/mako-cli", "bin/mako-vrr-lease",
           "lib/libmako-render.so", "lib32/libmako-render.so",
           "share/mako-render/vulkan/implicit_layer.d/VkLayer_MAKO_render.json",
           "share/mako-render/vulkan/implicit_layer.d/VkLayer_MAKO_render.x86.json")
# MAKO 5 bundles its own frame generation model; MAKO 4 needs the user's Lossless.dll.
VERSION5 = "5.9.0"
ASSET5 = Asset("mako-render-5.9.0", "MAKO-Renderer-v5.9.0-linux.tar.xz",
               "35ed0762b3381ec438ef5e6e1366f27e6706028eb7c50e30e6537c177a470dc3", 12652552,
               ("https://github.com/eugeniosegala/MAKO/releases/download/render-v5.9.0/MAKO-Renderer-v5.9.0-linux.tar.xz",))
PREPARE_FG_MIN = (5, 5, 0)
SHADER_MIN = (5, 5, 0)
# Lossless Scaling 4: MAKO 5.9 loads the LSFG 4.0 model from the user's Lossless.dll (default Steam branch only).
LSFG4_MIN = (5, 9, 0)
LSFG4_MODEL = "lsfg-4.0"
LSFG4_NEGATIVE_S = 20
KEPT_COPIES = 3
# mako-cli takes a few seconds, far longer on a machine busy running a game.
LSFG4_INSPECT_S = 45
PAYLOAD5_LEGACY = PAYLOAD + ("lib/mako-fg/version.json", "lib/mako-fg/mako-fg-host",
                      "lib/mako-fg/model/weights.bin", "lib/mako-fg/model/ops.spv",
                      "lib/mako-fg/model/transport.spv", "lib/mako-fg/model/mixture.spv")
SHADER_EFFECT_FILES = ("Vibrance.fx", "Curves.fx", "Technicolor.fx", "Sepia.fx", "Monochrome.fx",
                       "Vignette.fx", "FakeHDR.fx", "Colourfulness.fx", "Technicolor2.fx", "DPX.fx",
                       "BleachBypass.fx", "Noir.fx", "FilmGrain.fx", "Cartoon.fx", "Nostalgia.fx",
                       "ChromaticAberration.fx", "CropStretch.fx", "Clarity.fx", "LevelsPlus.fx",
                       "ReShade.fxh", "LICENSE-SweetFX", "LICENSE-Colourfulness", "SOURCE.md")
SHADER_PAYLOAD = ("lib/vkbasalt/libvkbasalt.so", "lib32/vkbasalt/libvkbasalt.so",
                  "share/mako-render/vulkan/vkbasalt.d/vkBasalt.json",
                  "share/mako-render/vulkan/vkbasalt.d/vkBasalt.x86.json",
                  *("share/doc/mako-render/vkbasalt/" + name for name in
                    ("LICENSE", "RESHade-LICENSE.md", "SOURCE", "MAKO-PIN.json")),
                  *("share/mako-render/vkbasalt-shaders/" + name for name in SHADER_EFFECT_FILES))
PAYLOAD5 = PAYLOAD5_LEGACY + SHADER_PAYLOAD
SHADER_EFFECTS = {"vibrance": ("makoVibrance", "Vibrance.fx"),
                  "clarity": ("makoClarity", "Clarity.fx"),
                  "sepia": ("makoSepia", "Sepia.fx"),
                  "monochrome": ("makoMonochrome", "Monochrome.fx")}
FLOW = {"quality": 1.0, "balanced": 0.75, "performance": 0.5, "fastest": 0.25}
FG_MODES = ("quality", "balanced", "performance", "extra-performance")
LAUNCH_RECORDS = 4
DEFAULTS = {"enabled": True, "engine": 4, "mode": "fixed", "multiplier": 2, "target_fps": 120,
            "max_multiplier": 3, "flow": "quality", "flow_scale": 0.75, "fg_mode": "balanced", "performance": False,
            "scaling_enabled": False, "scaling_factor": 1.5, "scaling_sharpness": 0.8, "hdr": False,
            "shaders_enabled": False, "shader_effect": "vibrance", "lsfg4": False}
LOG = logging.getLogger(__name__)
MAX_JSON = 128 * 1024
MAX_PROBE = 64 * 1024
CONSOLE_TAIL = 512 * 1024
LAUNCHER_LEGACY = '# Managed by Panel de Control\n'
LAUNCHER = LAUNCHER_LEGACY + 'version=1\ndisable_hdr_exposure=1\n'
LAUNCHER_HDR = LAUNCHER_LEGACY + 'version=1\ndisable_hdr_exposure=0\n'
HDR_CACHE_S = 5
_WRAPPER_HDR = re.compile(r'^[ \t]*(?:export[ \t]+)?MAKO_DISABLE_HDR_EXPOSURE=["\']?([01])["\']?[ \t]*(?:#.*)?$', re.M)
_LAUNCHER_KEYS = ('disable_hdr_exposure', 'disable_steam_overlay', 'enable_zink', 'zink_gamescope_composition', 'force_alsa_audio')
_CONSOLE_STAMP = re.compile(r'^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\] ')
_CONSOLE_MODE = re.compile(r'MAKO Renderer: swapchain colour pipeline: .*?\bmode=([a-z0-9][a-z0-9-]{0,40})')
_CONSOLE_POLICY = re.compile(r'MAKO Renderer: presentation policy: .*?\bhdr_exposure=(allowed|enabled|disabled)\b')


def _inspect_dll(cli, dll, home, *model):
    """`mako-cli inspect-dll --lsfg` on the user's Lossless.dll: its JSON answer, or None (logged) when it gives none.
    Runs as the owner of `home`: LSFG 4.0 loads Proton's libvkd3d-shader from the user's Steam library, which root must
    not load, and as root it reports the model missing."""
    started = time.monotonic()
    try:
        owner = Path(home).stat()
        identity = {'user': owner.st_uid, 'group': owner.st_gid, 'extra_groups': []} if os.geteuid() == 0 else {}
        # Nothing of the backend's own environment: no root XDG paths, no bundled libraries of the frozen loader.
        env = {'HOME': str(home), 'PATH': clean_env().get('PATH') or '/usr/bin:/bin', 'XDG_RUNTIME_DIR': f'/run/user/{owner.st_uid}'}
        with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
            try:
                subprocess.run([str(cli), 'inspect-dll', '--dll', str(dll), '--lsfg', *model], stdout=output, stderr=errors,
                               timeout=LSFG4_INSPECT_S, check=False, cwd=str(home), env=env, **identity)
                output.seek(0)
                data = json.loads(output.read(8192))
                if isinstance(data, dict) and type(data.get('compatible')) is bool:
                    return data
                error = 'schema'
            except (OSError, ValueError, UnicodeError, subprocess.SubprocessError) as failure:
                error = type(failure).__name__
            errors.seek(max(0, errors.seek(0, os.SEEK_END) - 300))
            tail = errors.read(300).decode('utf-8', 'replace').strip().replace('\n', ' | ')
            LOG.warning('MAKO action=inspect_dll cli=%s error=%s elapsed=%.1f stderr=%s', cli.parent.parent.name, error, time.monotonic() - started, tail)
    except OSError:
        pass
    return None


def _renderer_version(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{1,6}\.\d{1,6}\.\d{1,6}', value):
        return 0, 0, 0
    return tuple(map(int, value.split('.')))


def line_version(status, line):
    return (status.get('v5') or {}).get('version') if line == 5 else status.get('version')


def _bridge(prefix, profile, lossless):
    """The launcher of a game mako-launch can't start by itself.

    A Flatpak (Heroic, Lutris) doesn't see Panel's engine nor the game's profile: only this launch gets access to them,
    never a global override. `lossless`: Mako only scales and lsfg-vk generates frames when the launch options carry its
    profile. mako-launch leaves its own as the only implicit layer directory, so this script runs again after it to list
    lsfg-vk's first. Any missing piece launches with Mako alone.
    """
    return f'''#!/bin/bash
engine={shlex.quote(str(prefix))}
profile={shlex.quote(str(profile))}
if [[ $1 == --pdc-lossless ]]; then
    export VK_IMPLICIT_LAYER_PATH="$2${{VK_IMPLICIT_LAYER_PATH:+:$VK_IMPLICIT_LAYER_PATH}}"
    exec "${{@:3}}"
fi
shim=
[[ ${{0##*/}} == flatpak ]] && shim=1
app=
command=("$@")
[[ -n $shim ]] && command=(/usr/bin/flatpak "$@")
# Steam puts its own launchers first, so the Flatpak is somewhere after them.
for ((at = 0; at < ${{#command[@]}}; at++)); do
    case "${{command[at]}}" in
        */flatpak/exports/bin/*)
            command=("${{command[@]:0:at}}" /usr/bin/flatpak run "${{command[at]##*/}}" "${{command[@]:at+1}}") ;;
        flatpak|*/flatpak) ;;
        *) continue ;;
    esac
    run=$((at + 1))
    while [[ ${{command[run]:-}} == -* ]]; do ((run++)); done
    [[ ${{command[run]:-}} == run ]] || continue
    value=0
    for arg in "${{command[@]:run+1}}"; do
        if ((value)); then value=0; continue; fi
        case "$arg" in
            {'|'.join(launchers.FLATPAK_VALUE_OPTIONS)}) value=1 ;;
            -*) ;;
            *) app="$arg"; break ;;
        esac
    done
    [[ -n $app ]] && set -- "${{command[@]:0:run+1}}" "--filesystem=$engine:ro" "--filesystem=$profile:ro" \
        "--filesystem=$profile/runtime-state:create" "${{command[@]:run+1}}"
    break
done
if [[ -n $shim ]]; then
    export BASH_ENV="${{PDC_BASH_ENV:-}}"
    unset PDC_BASH_ENV
    layers="$HOME/.var/app/$app/data/vulkan/implicit_layer.d"
    if [[ -n $app && -n ${{PDC_LOSSLESS:-}} && -n ${{VK_IMPLICIT_LAYER_PATH:-}} && -f $layers/VkLayer_PDC_lossless.json ]]; then
        export VK_IMPLICIT_LAYER_PATH="$layers:$VK_IMPLICIT_LAYER_PATH"
    fi
    [[ -n $app ]] && exec "$@"
    exec "${{command[@]}}"
fi
# A shortcut can be a script that starts the Flatpak itself: it finds this one first.
if [[ -z $app && -n ${{XDG_RUNTIME_DIR:-}} ]]; then
    shims="$XDG_RUNTIME_DIR/pdc-flatpak/${{profile##*/}}"
    if mkdir -p "$shims" && ln -sfn "$(realpath "$0")" "$shims/flatpak"; then
        export PATH="$shims:$PATH"
        # And when it writes the whole path, bash runs a function of that name before the program.
        printf '/usr/bin/flatpak() {{ %q "$@"; }}\\n/bin/flatpak() {{ %q "$@"; }}\\n[[ ! -f ${{PDC_BASH_ENV:-}} ]] || . "$PDC_BASH_ENV"\\n' \
            "$shims/flatpak" "$shims/flatpak" > "$shims/env" && export PDC_BASH_ENV="${{BASH_ENV:-}}" BASH_ENV="$shims/env"
    fi
fi
lossless={int(lossless)}
layers="${{XDG_RUNTIME_DIR:-}}/pdc-lossless-layer"
if ((lossless)) && [[ -n $app && -n ${{PDC_LOSSLESS:-}} ]]; then
    layers="$HOME/.var/app/$app/data/vulkan/implicit_layer.d"
    if [[ -f $layers/VkLayer_PDC_lossless.json ]]; then
        export MAKO_ALLOW_COMPETING_LAYERS=1
        exec "$engine/bin/mako-launch" "$0" --pdc-lossless "$layers" "$@"
    fi
elif ((lossless)) && [[ -n ${{LSFGVK_PROFILE:-}} && -n ${{XDG_RUNTIME_DIR:-}} ]] && mkdir -p "$layers"; then
    manifests="$HOME/.local/share/vulkan/implicit_layer.d"
    ready=1
    name=VkLayer_LSFGVK_frame_generation
    [[ -n ${{PDC_LOSSLESS:-}} ]] && name=VkLayer_PDC_lossless
    for name in "$name.json" "$name.x86.json"; do
        sed "s|\\"\\.\\./\\.\\./\\.\\./lib/|\\"$HOME/.local/lib/|" "$manifests/$name" > "$layers/$name" || ready=0
    done
    if ((ready)); then
        export MAKO_ALLOW_COMPETING_LAYERS=1
        exec "$engine/bin/mako-launch" "$0" --pdc-lossless "$layers" "$@"
    fi
fi
exec "$engine/bin/mako-launch" "$@"
'''


class MakoError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _json(path):
    try:
        if path.is_symlink() or path.stat().st_size > MAX_JSON:
            return {}
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def _bounded(path, limit=MAX_PROBE, tail=False):
    """Text of a regular file, never through a symlink, or None."""
    try:
        return games._regular_bytes(path, limit, nofollow=True, tail=tail)[:limit].decode('utf-8', 'replace')
    except OSError:
        return None


def launcher_kind(content):
    if content in (LAUNCHER, LAUNCHER_HDR):
        return 'valid'
    return 'legacy' if content == LAUNCHER_LEGACY else 'edited'


def _launcher_exposes_hdr(content):
    """Whether mako-launch would read this launcher.conf as asking for HDR exposure."""
    version = False
    hdr = None
    seen = set()
    for raw in content.split('\n'):
        line = raw.strip(' \t\r\n')
        if not line or line.startswith('#'):
            continue
        key, separator, value = line.partition('=')
        key, value = key.strip(' \t\r\n'), value.strip(' \t\r\n')
        if not separator or '=' in value or key in seen:
            return False
        seen.add(key)
        if key == 'version':
            if value != '1':
                return False
            version = True
        elif key in _LAUNCHER_KEYS and value in ('0', '1'):
            hdr = value if key == 'disable_hdr_exposure' else hdr
        else:
            return False
    return version and hdr == '0'


def _screen_hdr(home):
    """(supports HDR, has it turned on) for the screen in use, read from gamescope's X root as the Steam user; None when it cannot be read."""
    for display in x11_displays():
        try:
            spawned = spawn_for_home(home, [resolve_bin('xprop'), '-display', display, '-root', 'GAMESCOPE_DISPLAY_SUPPORTS_HDR', 'GAMESCOPE_DISPLAY_HDR_ENABLED'])
            if spawned is None:
                return None
            out = subprocess.run(spawned[0], capture_output=True, text=True, timeout=2, **spawned[1]).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        values = dict(re.findall(r'^(GAMESCOPE_DISPLAY_[A-Z_]+)\(CARDINAL\) = (\d+)$', out, re.M))
        if 'GAMESCOPE_DISPLAY_SUPPORTS_HDR' in values:
            return values['GAMESCOPE_DISPLAY_SUPPORTS_HDR'] == '1', values.get('GAMESCOPE_DISPLAY_HDR_ENABLED') == '1'
    return None


def display_hdr(home):
    """Whether the screen in use is an HDR one with HDR turned on; False when it cannot be read."""
    return _screen_hdr(home) == (True, True)


def screen_supports_hdr(home):
    """Whether the screen in use can show HDR, turned on or not: Panel turns it on for one game once it runs. None when it cannot be read."""
    screen = _screen_hdr(home)
    return screen and screen[0]


def masked_games():
    """The executables Mesa hides an Intel GPU's vendor from. Mako 5 generates in a process of its own, which Mesa doesn't
    recognize as the game: it sees the real vendor, finds "no matching GPU" and gives up."""
    def attribute(tag, name):
        found = re.search(rf'\b{name}\s*=\s*"([^"]*)"', tag)
        return html.unescape(found[1]) if found else ''

    names = set()
    for path in Path(DRIRC).glob('*.conf'):
        try:
            content = re.sub(r'<!--.*?-->', '', path.read_text(encoding='utf-8', errors='replace'), flags=re.S)
        except OSError:
            continue
        driver = exe = ''
        for tag in re.findall(r'<(?:device|application|option)\b[^>]*>', content):
            if tag.startswith('<device'):
                driver, exe = attribute(tag, 'driver'), ''
            elif tag.startswith('<application'):
                exe = attribute(tag, 'executable').casefold()
            elif driver == 'anv' and attribute(tag, 'name') == 'force_vk_vendor' and attribute(tag, 'value') == '-1':
                names.add(exe)
    return frozenset(names - {''})


def _appid(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,20}", value):
        raise MakoError("mako_appid")
    return value


def _options(config):
    if not isinstance(config, dict) or set(config) - DEFAULTS.keys():
        raise MakoError("mako_options")
    result = DEFAULTS | config
    for key, lo, hi in (("multiplier", 2, 5), ("target_fps", 30, 240), ("max_multiplier", 2, 5)):
        if type(result[key]) is not int or not lo <= result[key] <= hi:
            raise MakoError("mako_options")
    if (not isinstance(result['mode'], str) or not isinstance(result['flow'], str)
            or type(result['enabled']) is not bool or type(result['performance']) is not bool
            or result['mode'] not in ('fixed', 'adaptive') or result['flow'] not in (*FLOW, 'manual')):
        raise MakoError("mako_options")
    if result['engine'] not in (4, 5) or type(result['engine']) is not int or result['fg_mode'] not in FG_MODES:
        raise MakoError("mako_options")
    if type(result['scaling_enabled']) is not bool or type(result['hdr']) is not bool or type(result['shaders_enabled']) is not bool:
        raise MakoError("mako_options")
    if type(result['lsfg4']) is not bool or (result['lsfg4'] and result['engine'] != 5):
        raise MakoError("mako_options")
    if not isinstance(result['shader_effect'], str) or result['shader_effect'] not in SHADER_EFFECTS:
        raise MakoError("mako_options")
    if result['shaders_enabled'] and result['engine'] != 5:
        raise MakoError("mako_options")
    for key, lo, hi in (("scaling_factor", 1, 2), ("scaling_sharpness", 0, 1), ("flow_scale", 0.25, 1)):
        if type(result[key]) not in (int, float) or not math.isfinite(result[key]) or not lo <= result[key] <= hi:
            raise MakoError("mako_options")
    return result


class Mako:
    def __init__(self, home: str, state_dir: Path):
        self.home = Path(home)
        self.prefix = self.home / '.local/share/panel-de-control/mako' / INSTALL_SLOT
        self.prefix5 = self.home / '.local/share/panel-de-control/mako' / '5'
        self.config_root = self.home / '.config/panel-de-control/mako'
        self.manifest_path = Path(state_dir) / 'mako.json'
        self._lock = threading.RLock()
        self._launch_locks = {}
        self._namespace_candidates = {}
        self._namespace_scan_at = float("-inf")
        self._hdr_seen = (float('-inf'), False)
        self._lsfg4_seen = (None, None, 0.0)
        # One mako-cli inspection at a time: a poll that arrives meanwhile waits for its answer instead of starting another.
        self._inspecting = threading.Lock()
        self._mako4_seen = (None, None, 0.0)

    def _display_hdr(self, fresh=False):
        at, value = self._hdr_seen
        if fresh or time.monotonic() - at > HDR_CACHE_S:
            value = display_hdr(self.home)
            self._hdr_seen = (time.monotonic(), value)
        return value

    def _state(self):
        state = _json(self.manifest_path)
        return {**state, 'profiles': state.get('profiles', {}) if isinstance(state.get('profiles'), dict) else {}}

    def _safe(self, path):
        for parent in (path, *path.parents):
            if parent.is_symlink():
                LOG.warning('MAKO action=conflict file=%s reason=symlink', path.name)
                raise MakoError('mako_conflict')
            if parent == self.home or parent == self.manifest_path.parent:
                break

    def _write(self, path, content):
        self._safe(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(prefix='.mako-', dir=path.parent)
        try:
            with os.fdopen(fd, 'w') as handle:
                handle.write(content)
                if path.name == 'mako-launch':
                    os.fchmod(handle.fileno(), 0o700)
            os.replace(temp, path)
            if self.home in path.parents:
                ownership.own_with_parents(self.home, path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)

    def _profile_dir(self, appid, entry=None):
        return self.config_root / (appid + '-panel' if isinstance(entry, dict) and entry.get('slot') == 'panel' else appid)

    @staticmethod
    def _set_aside(path):
        """Moves what someone else left where Panel writes to a copy beside it; a link is moved, never followed."""
        copy = path.with_name(path.name + '.before-panel')
        if os.path.lexists(copy):
            copy = path.with_name(f'{path.name}.before-panel-{time.time_ns()}')
        os.replace(path, copy)
        for old in sorted(path.parent.glob(f'{path.name}.before-panel-*'))[:-KEPT_COPIES]:
            with contextlib.suppress(OSError):
                shutil.rmtree(old) if old.is_dir() and not old.is_symlink() else old.unlink()
        return copy

    def _in_the_way(self, appid, folder, files):
        """What has to be set aside before Panel writes its profile again: anything that is not the file it wrote."""
        if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
            found = [(folder, 'symlink' if folder.is_symlink() else 'not_a_folder')]
        else:
            found = []
            for path, digest in files:
                if path.is_symlink():
                    found.append((path, 'symlink'))
                elif path.exists() and (not path.is_file() or path.stat().st_size > MAX_JSON or not digest or sha256(path) != digest):
                    found.append((path, 'modified' if digest else 'unowned'))
        for path, reason in found:
            LOG.warning('MAKO action=set_aside appid=%s file=%s reason=%s', appid, path.name, reason)
        return [path for path, _ in found]

    def _save(self, state):
        self._write(self.manifest_path, json.dumps(state, separators=(',', ':')))

    def _persist_files(self, changes, state, aside=()):
        moved = []
        try:
            for path in aside:
                moved.append((path, self._set_aside(path)))
            self._replace_files(changes, state)
        except (OSError, MakoError) as error:
            for path, copy in reversed(moved):
                try:
                    if path.is_dir() and not path.is_symlink():
                        path.rmdir()  # the folder made in its place, already emptied
                    os.replace(copy, path)
                except OSError:
                    raise MakoError('mako_restore_failed') from error
            raise

    def _replace_files(self, changes, state):
        previous = {}
        for path in (*changes, self.manifest_path):
            self._safe(path)
            try:
                previous[path] = path.read_text() if path.exists() else None
            except UnicodeDecodeError:
                previous[path] = None
        try:
            for path, content in changes.items():
                if content is None:
                    path.unlink(missing_ok=True)
                else:
                    self._write(path, content)
            self._save(state)
        except (OSError, MakoError) as error:
            failed = False
            for path, content in previous.items():
                try:
                    if content is None:
                        path.unlink(missing_ok=True)
                    elif not path.exists() or path.read_text() != content:
                        Mako._write(self, path, content)
                except (OSError, MakoError):
                    failed = True
            raise MakoError('mako_restore_failed' if failed else 'mako_write_failed') from error

    def _event(self, state, action, appid=None, code=None):
        events = state.get('events', [])
        state['events'] = (events[-31:] if isinstance(events, list) else []) + [
            {'at': int(time.time()), 'action': action, 'appid': appid, 'code': code}]
        LOG.info('MAKO action=%s appid=%s code=%s', action, appid, code)

    def _dll(self):
        for library in games.library_paths(str(self.home)):
            path = library / 'steamapps/common/Lossless Scaling/Lossless.dll'
            if path.is_file():
                return path
        return None

    @staticmethod
    def _signature(path):
        if path is None:
            return None
        try:
            stat = path.stat()
            return {'size': stat.st_size, 'mtime': stat.st_mtime_ns, 'inode': stat.st_ino}
        except OSError:
            return None

    def _line(self, state, line):
        """MAKO 4 keeps its install record at the top of the manifest; MAKO 5 has its own beside it."""
        if line == 4:
            return state, self.prefix, PAYLOAD, VERSION
        if not isinstance(state.get('v5'), dict):
            state['v5'] = {}
        return state['v5'], self.prefix5, PAYLOAD5, VERSION5

    def _engine_of(self, appid, profile):
        if profile.get('engine') in (4, 5):
            return profile['engine']
        # Paused profiles written before they recorded their engine: MAKO 5 configs name their model.
        try:
            content = (self._profile_dir(appid, profile) / 'conf.toml').read_text()
            return 5 if 'frame_generation_model = "mako-fg"' in content or f'lsfg_model = "{LSFG4_MODEL}"' in content else 4
        except (OSError, UnicodeError):
            return 4

    def _installed(self, state, line=4, *, allow_missing_shaders=False):
        record, prefix, payload, _ = self._line(state, line)
        files = record.get('files', {})
        if line == 5 and isinstance(files, dict) and set(files) == set(PAYLOAD5_LEGACY):
            payload = PAYLOAD5_LEGACY
        return isinstance(files, dict) and bool(files) and all(
            not (prefix / name).is_symlink() and ((prefix / name).is_file() or
                (allow_missing_shaders and line == 5 and name in SHADER_PAYLOAD and not (prefix / name).exists()))
            for name in payload) and set(files) == set(payload)

    def _shaders_installed(self, state):
        files = state.get('v5', {}).get('files', {})
        return (isinstance(files, dict) and set(SHADER_PAYLOAD) <= set(files)
                and all((self.prefix5 / name).is_file() and not (self.prefix5 / name).is_symlink()
                        for name in SHADER_PAYLOAD))

    def has_profile(self, live):
        """Whether any active profile belongs to this Steam or shortcut id; cheap enough for the HUD's polling."""
        profiles = self._state()['profiles']
        return live in profiles or any(isinstance(entry, dict) and entry.get('live') == live for entry in profiles.values())

    def record_games(self, owners):
        """Fills in `live` on profiles saved before Panel recorded which game they belong to. A Steam game, or a shortcut
        sharing an emulator's identity, is keyed by its own 32-bit id; any other shortcut by its 64-bit launch identity,
        which `owners` maps back to the shortcut. Run once: afterwards every profile names its game."""
        with self._lock:
            state = self._state()
            paused = state.get('paused') if isinstance(state.get('paused'), dict) else {}
            changed = False
            for key, entry in [*state['profiles'].items(), *paused.items()]:
                if not isinstance(entry, dict) or entry.get('live') is not None:
                    continue
                live = owners.get(key) or (key if re.fullmatch(r'[0-9]{1,10}', key) and int(key) <= 0xFFFFFFFF else None)
                if live:
                    entry['live'] = live
                    changed = True
            if changed:
                self._save(state)

    def status(self, check_lsfg4=False, check_mako4=False):
        screen_hdr = self._display_hdr()
        with self._lock:
            state = self._state()
            installed = self._installed(state)
            dll = self._dll()
            checked = state.get('inspection', {})
            if not isinstance(checked, dict):
                checked = {}
            compatible = bool(checked.get('compatible') and checked.get('signature') == self._signature(dll))
            supported = platform.machine().lower() in ('x86_64', 'amd64')
            reason = ('mako_arch' if not supported else 'mako_not_installed' if not installed else
                      'mako_dll_missing' if not dll else None if compatible else 'mako_unchecked')
            profiles = {}
            for key, value in list(state['profiles'].items())[:256]:
                if not isinstance(value, dict) or not re.fullmatch(r'[0-9]{1,20}', key):
                    continue
                try:
                    profiles[key] = _options({field: value[field] for field in DEFAULTS if field in value})
                except MakoError:
                    continue
            installed5 = self._installed(state, 5)
            v5 = {'installed': installed5, 'ready': supported and installed5,
                  'shaders_ready': installed5 and self._shaders_installed(state),
                  'reason': 'mako_arch' if not supported else None if installed5 else 'mako_not_installed',
                  'version': state['v5'].get('version', VERSION5) if installed5 else None}
            hdr_source = self._foreign_hdr()
            def live_games(match):
                games = []
                for key, entry in state['profiles'].items():
                    if not isinstance(entry, dict) or not entry.get('enabled', True) or not match(key, entry):
                        continue
                    live = entry.get('live')
                    if isinstance(live, str) and re.fullmatch(r'[0-9]{1,20}', live):
                        games.append(live)
                return games[:256]
            # A shortcut's profile is keyed by its launch identity; anything shown per game needs the shortcut's own id.
            profile_games = {key: state['profiles'][key]['live'] for key in profiles
                             if isinstance(state['profiles'][key].get('live'), str)
                             and re.fullmatch(r'[0-9]{1,20}', state['profiles'][key]['live'])}
            lsfg4_games = live_games(lambda key, entry: entry.get('lsfg4') is True)
            # Mako 4.6 Lossless reads LSFG 3.1, which only the lsfg-vk branch carries: these move with the branch.
            mako4_games = live_games(lambda key, entry: self._engine_of(key, entry) == 4)
            # Scaling-only games saved by an earlier Panel, whose launch options shut lsfg-vk out until saved again.
            lossless_blocked = [key for key, value in profiles.items() if value['scaling_enabled'] and not value['enabled']
                                and 'lossless' not in state['profiles'][key]]
            broken = [key for key in profiles if not self._launchable(state, key, state['profiles'][key])]
            result = {'broken': broken, 'installed': installed, 'ready': reason is None, 'reason': reason, 'v5': v5,
                      'foreign_hdr': hdr_source is not None, 'foreign_hdr_source': hdr_source, 'display_hdr': screen_hdr,
                      'supported': supported, 'spatial_ready': supported and (installed or installed5), 'dll': bool(dll), 'version': state.get('version', VERSION) if installed else None,
                      'foreign': (self.home / '.local/bin/mako-run').exists() or (self.home / '.local/bin/mako-launch').exists(),
                      'profiles': profiles, 'profile_games': profile_games, 'lsfg4_games': lsfg4_games, 'mako4_games': mako4_games,
                      'lossless_blocked': lossless_blocked}
        # Inspecting the DLL runs mako-cli: only on request, outside the lock, cached per DLL and renderer build. Each
        # flow asks only for the line it activates, so a poll never pays for both inspections.
        if check_lsfg4:
            v5['lsfg4'] = self._lsfg4_status(supported, v5['version'], dll)
        if check_mako4:
            result['dll_compatible'] = self._mako4_dll_status(supported and installed, dll)
        return result

    def _mako4_dll_status(self, usable, dll):
        """Whether Mako 4.6 still reads LSFG 3.1 from this Lossless.dll: Lossless Scaling 3.3 (default branch) moved its
        resources and Mako 4.6 then runs games without frame generation, silently. None when unknown."""
        if not usable or dll is None:
            return None
        cli = self.prefix / 'bin/mako-cli'
        key = (str(dll), json.dumps(self._signature(dll), sort_keys=True), json.dumps(self._signature(cli), sort_keys=True))
        with self._inspecting:
            seen_key, seen, at = self._mako4_seen
            # No answer is kept briefly too: a poll must not start another inspection while one is timing out.
            if seen_key == key and (seen is not None or time.monotonic() - at < LSFG4_NEGATIVE_S):
                return seen
            data = _inspect_dll(cli, dll, self.home)
            compatible = data['compatible'] if data else None
            self._mako4_seen = (key, compatible, time.monotonic())
            return compatible

    def _lsfg4_status(self, supported, version, dll):
        """Whether this Lossless.dll carries LSFG 4.0 for the installed MAKO 5 line (5.9+)."""
        def status(ready, reason, advice=None):
            return {'ready': ready, 'reason': reason, 'branch_advice': advice}
        if not supported:
            return status(False, 'mako_arch')
        if version is None:
            return status(False, 'mako_not_installed')
        if _renderer_version(version) < LSFG4_MIN:
            return status(False, 'mako_update')
        if dll is None:
            return status(False, 'mako_dll_missing')
        cli = self.prefix5 / 'bin/mako-cli'
        key = (str(dll), json.dumps(self._signature(dll), sort_keys=True), json.dumps(self._signature(cli), sort_keys=True), version)
        with self._inspecting:
            seen_key, seen, at = self._lsfg4_seen
            # A negative answer is kept briefly: Steam rewrites the DLL in place while downloading Lossless Scaling 3.3,
            # and an inspection of the half-written file must not outlive it.
            if seen_key == key and seen is not None and (seen['ready'] or time.monotonic() - at < LSFG4_NEGATIVE_S):
                return dict(seen)
            data = _inspect_dll(cli, dll, self.home, '--lsfg-model', LSFG4_MODEL)
            if data is None:
                result = status(False, 'mako_unchecked')
            elif data['compatible']:
                result = status(True, None)
            else:
                advice = data.get('branch_advice')
                result = status(False, 'mako_lsfg4_unavailable', advice if isinstance(advice, str) and re.fullmatch(r'[a-z0-9._-]{1,32}', advice) else None)
            self._lsfg4_seen = (key, dict(result), time.monotonic())
            return result

    def _foreign_hdr(self):
        """Where another Mako setup turns HDR exposure on (its wrapper or the user-level launcher.conf), if anywhere."""
        wrapper = _bounded(self.home / '.local/bin/mako-run')
        if wrapper is not None:
            values = _WRAPPER_HDR.findall(wrapper)
            if '0' in values:
                return 'wrapper'
        content = _bounded(self.home / '.config/mako-render/launcher.conf')
        return 'launcher_conf' if content is not None and _launcher_exposes_hdr(content) else None

    def _launchable(self, state, appid, entry):
        """Whether everything the game's launch options point to is there: without its launcher the game doesn't start."""
        folder = self._profile_dir(appid, entry)
        names = ['conf.toml', 'launcher.conf', *(['mako-launch'] if entry.get('heroic') or entry.get('lossless') else [])]
        return self._installed(state, self._engine_of(appid, entry), allow_missing_shaders=True) and all((folder / name).is_file() for name in names)

    def saved_for(self):
        """Whether each game was saved as started by a Flatpak, and whether Mako 5 generates its frames."""
        return {key: (bool(entry.get('heroic')), entry.get('engine') == 5 and entry.get('enabled', True))
                for key, entry in self._state()['profiles'].items() if isinstance(entry, dict)}

    def recover_engine(self):
        """An update cut short between its two moves leaves the engine only in its backup."""
        with self._lock:
            state = self._state()
            for line in (4, 5):
                record, prefix, payload, _ = self._line(state, line)
                files = record.get('files')
                if os.path.lexists(prefix) or not isinstance(files, dict) or not files or not prefix.parent.is_dir():
                    continue
                for backup in prefix.parent.glob('.mako-*-previous'):
                    try:
                        if not backup.is_symlink() and all(sha256(backup / name) == digest for name, digest in files.items()):
                            backup.rename(prefix)
                            LOG.warning('MAKO action=recover_engine line=%s', line)
                            break
                    except OSError:
                        continue

    def _launcher_paths(self, state):
        owned = {**(state.get('paused') if isinstance(state.get('paused'), dict) else {}), **state['profiles']}
        return [(appid, entry) for appid, entry in list(owned.items())[:256]
                if re.fullmatch(r'[0-9]{1,20}', str(appid)) and isinstance(entry, dict)]

    def launcher_summary(self):
        counts = {'valid': 0, 'legacy': 0, 'edited': 0, 'missing': 0}
        for appid, entry in self._launcher_paths(self._state()):
            content = _bounded(self._profile_dir(appid, entry) / 'launcher.conf', 4096)
            counts['missing' if content is None else launcher_kind(content)] += 1
        return counts

    def hdr_summary(self):
        """How many profiles have the HDR option on, and how many of all profiles were configured on an HDR screen."""
        profiles = [entry for _, entry in self._launcher_paths(self._state())]
        return {'profiles_hdr': sum(entry.get('hdr') is True for entry in profiles),
                'configured_on_hdr_screen': sum(entry.get('screen_hdr') is True for entry in profiles)}

    def migrate_launchers(self):
        """Rewrites the launcher files an earlier Panel wrote and nobody touched; a hand-edited one stays as it is."""
        with self._lock:
            state = self._state()
            legacy = hashlib.sha256(LAUNCHER_LEGACY.encode()).hexdigest()
            current = hashlib.sha256(LAUNCHER.encode()).hexdigest()
            changes = {}
            updated = False
            for appid, entry in self._launcher_paths(state):
                bridge = self._profile_dir(appid, entry) / 'mako-launch'
                if (entry.get('lossless') or entry.get('heroic')) and entry.get('bridge_hash'):
                    script = _bridge(self.prefix5 if self._engine_of(appid, entry) == 5 else self.prefix, bridge.parent, bool(entry.get('lossless')))
                    digest = hashlib.sha256(script.encode()).hexdigest()
                    try:
                        self._safe(bridge)
                        if digest != entry['bridge_hash'] and bridge.is_file() and sha256(bridge) == entry['bridge_hash']:
                            changes[bridge] = script
                            entry['bridge_hash'] = digest
                            updated = True
                    except (OSError, MakoError):
                        pass
                path = self._profile_dir(appid, entry) / 'launcher.conf'
                try:
                    self._safe(path)
                except MakoError:
                    continue
                if entry.get('launcher_hash') != legacy:
                    continue
                content = _bounded(path, 4096)
                if content == LAUNCHER_LEGACY:
                    changes[path] = LAUNCHER
                elif content != LAUNCHER:
                    continue
                entry['launcher_hash'] = current
                updated = True
            if not updated:
                return 0
            self._persist_files(changes, state)
            LOG.info('MAKO action=migrate_launchers count=%s', len(changes))
            return len(changes)

    def console_state(self, since):
        """Swapchain mode and HDR exposure MAKO logged to Steam's console log since `since` (epoch seconds)."""
        path = self.home / '.local/share/Steam/logs/console-linux.txt'
        text = _bounded(path, CONSOLE_TAIL, tail=True)
        if text is None:
            return {}
        lines = text.splitlines()
        def stamp(line):
            match = _CONSOLE_STAMP.match(line)
            try:
                return time.mktime(time.strptime(match.group(1), '%Y-%m-%d %H:%M:%S')) if match else None
            except (ValueError, OverflowError):
                return None
        newest = next((value for value in map(stamp, reversed(lines)) if value is not None), None)
        try:
            skew = round((path.stat().st_mtime - newest) / 900) * 900 if newest is not None else 0
        except OSError:
            return {}
        result = {}
        for line in lines:
            at = stamp(line)
            if at is None or at + skew < since - 5:
                continue
            mode, policy = _CONSOLE_MODE.search(line), _CONSOLE_POLICY.search(line)
            if mode:
                result['swapchain_mode'] = mode.group(1)
            if policy:
                result['hdr_exposure'] = policy.group(1)
            if 'mako-launch: ignoring invalid launcher configuration' in line:
                result['launcher_conf_ignored'] = True
        return result

    # Lock-free reads for the overlay poll: the manifest is replaced atomically and install holds the lock for seconds.
    def profile_line(self, appid):
        profile = self._state()['profiles'].get(appid)
        return (5 if profile.get('engine') == 5 else 4) if isinstance(profile, dict) else None

    def line_version(self, line):
        state = self._state()
        if not self._installed(state, line):
            return None
        return state['v5'].get('version', VERSION5) if line == 5 else state.get('version', VERSION)

    def install(self, cache, progress=None, cancelled=None, *, asset=None, version=None, before_commit=None, line=4, require_installed=False):
        asset = asset or (ASSET if line == 4 else ASSET5)
        progress = progress or (lambda size: None)
        cancelled = cancelled or (lambda: False)
        if platform.machine().lower() not in ('x86_64', 'amd64'):
            raise MakoError('mako_arch')

        def satisfied(state, record, default_version):
            current = record.get('version', default_version)
            if line == 5 and not self._shaders_installed(state):
                # Repair an old payload only with the same or a newer release.
                requested = _renderer_version(version or default_version)
                if _renderer_version(current) > requested:
                    raise MakoError('mako_shaders_unavailable')
                return requested < SHADER_MIN and version == current
            return version is None or current == version

        with self._lock:
            state = self._state()
            record, _, _, default_version = self._line(state, line)
            if self._installed(state, line) and not self._damaged(state, line) and satisfied(state, record, default_version):
                return self.status()
        # Downloading outside the lock keeps status reads (the UI, support snapshots) answering meanwhile.
        archive = cache.ensure(asset, progress, cancelled)
        if sha256(archive) != asset.sha256:
            raise MakoError('mako_checksum')
        with self._lock:
            state = self._state()
            record, prefix, payload, default_version = self._line(state, line)
            upgrading = self._installed(state, line, allow_missing_shaders=True)
            if require_installed and not upgrading:
                raise MakoError('mako_not_installed')
            if upgrading and self._damaged(state, line):
                upgrading = False
            if upgrading:
                # Only a named version replaces an installed line: a plain install racing an update never downgrades it.
                if satisfied(state, record, default_version):
                    return self.status()
            version = version or default_version
            if line == 5 and _renderer_version(version) < SHADER_MIN:
                payload = PAYLOAD5_LEGACY
            self._safe(prefix.parent)
            # Whatever is there without being a whole install (interrupted, damaged, files missing) lives in Panel's own
            # namespace, so it is replaced instead of refusing every later install.
            orphan = os.path.lexists(prefix) and not upgrading
            if orphan:
                LOG.warning('MAKO action=install code=orphan_prefix line=%s', line)
            prefix.parent.mkdir(parents=True, exist_ok=True)
            staging = Path(tempfile.mkdtemp(prefix='.mako-', dir=prefix.parent))
            published = False
            committed = False
            backup = staging.with_name(staging.name + "-previous")
            try:
                found = set()
                with tarfile.open(archive, 'r:xz') as handle:
                    for member in handle:
                        name = str(Path(member.name))
                        if Path(name).is_absolute() or '..' in Path(name).parts or member.issym() or member.islnk():
                            raise MakoError('mako_archive')
                        if name not in payload:
                            continue
                        if name in found or not member.isfile() or not 0 < member.size <= 64 * 1024 * 1024:
                            raise MakoError('mako_archive')
                        if cancelled():
                            raise MakoError('cancelled')
                        target = staging / name
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with handle.extractfile(member) as source, target.open('wb') as dest:
                            shutil.copyfileobj(source, dest)
                        target.chmod(0o755 if name.startswith('bin/') or name.endswith('mako-fg-host') else 0o644)
                        found.add(name)
                if found != set(payload):
                    raise MakoError('mako_archive')
                files = {name: sha256(staging / name) for name in payload}
                if upgrading:
                    mine = {appid: profile for appid, profile in {**state.get('paused', {}), **state['profiles']}.items()
                            if not isinstance(profile, dict) or self._engine_of(appid, profile) == line}
                    if line == 4:
                        state.pop('inspection', None)
                        if any(profile.get('enabled', True) for profile in state['profiles'].values() if profile.get('engine', 4) == 4):
                            self._inspect(state, self._dll(), prefix=staging)
                    for appid, profile in mine.items():
                        if not isinstance(profile, dict) or not re.fullmatch(r'[0-9]{1,20}', appid):
                            continue
                        config = self._profile_dir(appid, profile) / 'conf.toml'
                        # Only what Panel wrote says whether the new version reads it: anything else is written again
                        # the next time the game is saved.
                        if config.is_symlink() or not config.is_file() or sha256(config) != profile.get('hash'):
                            LOG.warning('MAKO action=update code=config_%s appid=%s', 'modified' if config.exists() else 'missing', appid)
                            continue
                        self._validate(config.read_text(), prefix=staging)
                for name in payload:
                    ownership.own_with_parents(self.home, staging / name)
                if before_commit:
                    before_commit()
                if upgrading or orphan:
                    prefix.rename(backup)
                staging.rename(prefix)
                published = True
                record.update(files=files, version=version, asset_sha256=asset.sha256)
                self._event(state, 'update' if upgrading else 'install')
                self._persist_files({}, state)
                committed = True
            except (tarfile.TarError, EOFError, OSError, MakoError) as error:
                try:
                    if published:
                        prefix.rename(staging)
                    if os.path.lexists(backup):
                        backup.rename(prefix)
                except OSError as restore_error:
                    LOG.error('MAKO action=install code=mako_restore_failed')
                    raise MakoError('mako_restore_failed') from restore_error
                code = error.code if isinstance(error, MakoError) else 'mako_write_failed' if isinstance(error, OSError) else 'mako_archive'
                LOG.error('MAKO action=install code=%s', code)
                raise MakoError(code) from error
            finally:
                if staging.exists():
                    try:
                        shutil.rmtree(staging)
                    except OSError:
                        LOG.warning("MAKO action=install code=staging_cleanup_failed")
                if os.path.lexists(backup) and committed:
                    try:
                        shutil.rmtree(backup) if backup.is_dir() and not backup.is_symlink() else backup.unlink()
                    except OSError:
                        LOG.warning("MAKO action=update code=backup_cleanup_failed")
            if line == 5:
                self._prepare_fg(prefix, version)
            return self.status()

    def _prepare_fg(self, prefix, version):
        """Warm MAKO FG's shader cache in the background as the user, so it lands in their ~/.cache (5.5+ only)."""
        match = re.fullmatch(r'(\d+)\.(\d+)\.(\d+)', str(version))
        cli = prefix / 'bin/mako-cli'
        if not match or tuple(map(int, match.groups())) < PREPARE_FG_MIN or not cli.is_file():
            return
        try:
            spawned = spawn_for_home(self.home, [str(cli), 'prepare-mako-fg', '--background'])
            if spawned is None:
                LOG.info('MAKO action=prepare_fg code=no_user_session')
                return
            subprocess.Popen(spawned[0], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True, close_fds=True, **spawned[1])
        except OSError:
            LOG.warning('MAKO action=prepare_fg code=spawn_failed')

    def _damaged(self, state, line):
        try:
            self._verify_install(state, line, allow_missing_shaders=True)
            return False
        except (OSError, MakoError):
            return True

    def _verify_install(self, state, line=4, *, allow_missing_shaders=False):
        if not self._installed(state, line, allow_missing_shaders=allow_missing_shaders):
            raise MakoError('mako_not_installed')
        record, prefix, payload, _ = self._line(state, line)
        if line == 5 and set(record['files']) == set(PAYLOAD5_LEGACY):
            payload = PAYLOAD5_LEGACY
        for name in payload:
            self._safe(prefix / name)
            if allow_missing_shaders and line == 5 and name in SHADER_PAYLOAD and not (prefix / name).exists():
                continue
            if sha256(prefix / name) != record['files'][name]:
                raise MakoError('mako_damaged')

    def _inspect(self, state, dll, *, prefix=None):
        if dll is None:
            raise MakoError('mako_dll_missing')
        with tempfile.TemporaryFile() as output:
            try:
                result = subprocess.run([str((prefix or self.prefix) / 'bin/mako-cli'), 'inspect-dll', '--dll', str(dll), '--lsfg'],
                                        stdout=output, stderr=subprocess.DEVNULL, timeout=15, check=False)
            except subprocess.TimeoutExpired as error:
                raise MakoError('mako_inspection_timeout') from error
            except OSError as error:
                raise MakoError('mako_inspection_failed') from error
            output.seek(0)
            try:
                data = json.loads(output.read(8192))
            except (ValueError, UnicodeError):
                data = {}
            if result.returncode != 0 or not isinstance(data, dict) or data.get('compatible') is not True:
                raise MakoError('mako_dll_incompatible')
        state['inspection'] = {'compatible': True, 'signature': self._signature(dll), 'sha256': sha256(dll)}

    def _validate(self, content, *, prefix=None):
        with tempfile.NamedTemporaryFile(mode='w', suffix='.toml') as config, tempfile.TemporaryFile() as output:
            config.write(content)
            config.flush()
            try:
                result = subprocess.run([str((prefix or self.prefix) / 'bin/mako-cli'), 'validate', '--config', config.name],
                                        stdout=output, stderr=subprocess.DEVNULL, timeout=15, check=False)
            except subprocess.TimeoutExpired as error:
                raise MakoError('mako_validation_timeout') from error
            except OSError as error:
                raise MakoError('mako_validation_failed') from error
            if result.returncode != 0:
                raise MakoError('mako_config_invalid')

    def _launch_overlay(self, appid, path, engine, shaders, bridged=False, masked=False):
        prefix = self.prefix5 if engine == 5 else self.prefix
        env = {'MAKO_CONFIG': str(path), 'MAKO_PROFILE': 'pdc-' + appid,
               'MAKO_LAUNCH_CONFIG': str(path.with_name('launcher.conf'))}
        if shaders:
            env.update(ENABLE_VKBASALT='1', VKBASALT_CONFIG_FILE=str(path.with_name('vkBasalt.conf')), VKBASALT_CONFIG_RELOAD='1')
        if masked:
            env['force_vk_vendor'] = '-1'  # what the game already gets, for Mako's process too
        wrapper = path.with_name('mako-launch') if bridged else prefix / 'bin/mako-launch'
        return {'env': env, 'wrappers': [str(wrapper)]}

    def set_game(self, appid, name, config, exe=None, *, flatpak=False, live=None, masked=False):
        """`live` is the Steam or shortcut id the profile belongs to, when `appid` is a shared launch identity."""
        appid = _appid(appid)
        live = _appid(live) if live is not None else appid
        self.runtime(appid)  # records what the running process launched with before this edit changes conf.toml
        lsfg4_readiness = self._lsfg4_activation(appid, config)
        screen_hdr = self._display_hdr(fresh=True) if config is not None else False
        with self._lock:
            state = self._state()
            path = self.config_root / appid / 'conf.toml'
            launcher_config = path.parent / 'launcher.conf'
            shader_config = path.parent / 'vkBasalt.conf'
            try:
                self._safe(self.config_root)
                paused = state.get('paused', {})
                if not isinstance(paused, dict):
                    paused = {}
                previous = state['profiles'].get(appid, paused.get(appid, {}))
                previous = previous if isinstance(previous, dict) else {}
                current = state['profiles'].get(appid, {})
                current = current if isinstance(current, dict) else {}
                if config is not None and not isinstance(config, dict):
                    raise MakoError('mako_options')
                if not previous and config is None:
                    return {'env': {}, 'wrappers': [], 'profile': None}
                occupied = (path.parent if path.parent.is_symlink() else
                            next((f for f in (path, launcher_config, shader_config) if f.is_symlink() or f.exists()), None))
                if not previous and occupied is not None:
                    LOG.warning('MAKO action=isolate appid=%s file=%s reason=%s', appid, occupied.name,
                                'unowned_symlink' if occupied.is_symlink() else 'unowned')
                    previous = {'slot': 'panel'}
                path = self._profile_dir(appid, previous) / 'conf.toml'
                launcher_config = path.parent / 'launcher.conf'
                shader_config = path.parent / 'vkBasalt.conf'
                kept = {key: current[key] for key in DEFAULTS if key in current}
                if 'hdr' not in kept and isinstance(paused.get(appid), dict) and 'hdr' in paused[appid]:
                    kept['hdr'] = paused[appid]['hdr']
                # The page sends back every value it shows: only a different one is somebody's choice.
                hdr_set = previous.get('hdr_set', False) or (screen_hdr and config is not None and 'hdr' in config and (
                    not current or bool(config['hdr']) != bool(kept.get('hdr', False))))
                if config is not None and screen_hdr and not (kept.get('hdr') or previous.get('screen_hdr') or hdr_set):
                    kept['hdr'] = True  # nobody turned it off: the choice shows only on an HDR screen
                    config = {key: value for key, value in config.items() if key != 'hdr'}
                options = _options(kept | config) if config is not None else None
                if options and not options['enabled'] and not options['scaling_enabled'] and not options['shaders_enabled']:
                    options = None
                managed_files = [(path, 'hash'), (launcher_config, 'launcher_hash')]
                bridge = path.with_name('mako-launch')
                use_flatpak = bool(flatpak and options)
                use_lossless = bool(options and options['scaling_enabled'] and not options['enabled'])
                use_bridge = use_flatpak or use_lossless
                # Steam can still reference the paused wrapper while its launch options
                # are being restored. Keep it, like launcher.conf, and verify ownership.
                if use_bridge:
                    managed_files.append((bridge, 'bridge_hash'))
                if options and options['shaders_enabled']:
                    managed_files.append((shader_config, 'shader_hash'))
                aside = self._in_the_way(appid, path.parent, [(owned, previous.get(key)) for owned, key in managed_files]) if options else []
                if use_bridge and (path.parent / 'runtime-state').is_symlink() and path.parent not in aside:
                    aside.append(path.parent / 'runtime-state')
                result = {}
                if previous.get('hash') or previous.get('launcher_hash'):
                    result['previous_launch'] = self._launch_overlay(appid, path, self._engine_of(appid, previous),
                                                                     previous.get('shaders_enabled', False),
                                                                     previous.get('heroic', False) or previous.get('lossless', False))
                if options is None:
                    changes = {}
                    # Turning a game off never depends on what is in its folder: an edited profile keeps the edits.
                    if not path.parent.is_symlink() and path.is_file() and path.stat().st_size <= MAX_JSON and (text := _bounded(path, MAX_JSON)) is not None and '\ufffd' not in text:
                        content = text.replace('frame_generation_enabled = true', 'frame_generation_enabled = false').replace('scaling_enabled = true', 'scaling_enabled = false')
                        changes[path] = content
                    # An edited profile keeps Panel's last hash, so turning the game on again sets the edit aside.
                    edited = bool(changes) and sha256(path) != previous.get('hash')
                    if changes or launcher_config.exists() or previous.get('shader_hash'):
                        paused[appid] = {
                            'shader_hash': previous.get('shader_hash'),
                            'bridge_hash': previous.get('bridge_hash'),
                            'heroic': previous.get('heroic', False),
                            'lossless': previous.get('lossless', False),
                            'hash': hashlib.sha256(changes[path].encode()).hexdigest() if changes and not edited else previous.get('hash'),
                            'launcher_hash': previous.get('launcher_hash'),
                            'slot': previous.get('slot'),
                            'engine': previous.get('engine', 4),
                            'hdr': previous.get('hdr', False),
                            'screen_hdr': previous.get('screen_hdr', False),
                            'hdr_set': previous.get('hdr_set', False),
                            'lsfg4': previous.get('lsfg4', False),
                        }
                    state['paused'] = paused
                    state['profiles'].pop(appid, None)
                    self._event(state, 'remove', appid)
                    self._persist_files(changes, state)
                    return {**result, 'env': {}, 'wrappers': [], 'profile': None}
                if platform.machine().lower() not in ('x86_64', 'amd64'):
                    raise MakoError('mako_arch')
                if appid not in state['profiles'] and len(state['profiles']) + len(paused) >= 256 and appid not in paused:
                    raise MakoError('mako_profile_limit')
                line = options['engine']
                self._verify_install(state, line)
                _, prefix, _, _ = self._line(state, line)
                if options['shaders_enabled'] and not self._shaders_installed(state):
                    raise MakoError('mako_shaders_unavailable')
                dll = self._dll() if options['enabled'] else None
                if options['enabled'] and line == 4:
                    self._inspect(state, dll)
                lsfg4 = options['enabled'] and options['lsfg4']
                if lsfg4 and lsfg4_readiness is not None:
                    readiness = lsfg4_readiness
                    # An inspection that gave no answer (busy machine, cli crash) proves nothing: only MAKO's own "not
                    # compatible" blocks. If the model cannot load in the game, the runtime reports its fallback.
                    if readiness['reason'] == 'mako_unchecked':
                        LOG.warning('MAKO action=lsfg4 appid=%s reason=mako_unchecked result=allowed', appid)
                    elif not readiness['ready']:
                        LOG.warning('MAKO action=lsfg4 appid=%s reason=%s advice=%s', appid, readiness['reason'], readiness['branch_advice'])
                        raise MakoError(readiness['reason'] if readiness['reason'] in ('mako_update', 'mako_dll_missing', 'mako_arch', 'mako_not_installed') else 'mako_lsfg4_unavailable')
                def boolean(value):
                    return str(value).lower()
                flow = round(options['flow_scale'], 2) if options['flow'] == 'manual' else FLOW[options['flow']]
                content = ('version = 2\n[global]\ndll = ' + json.dumps(str(dll) if dll else '') + '\nallow_fp16 = true\n'
                           '[[profile]]\nname = "pdc-' + appid + '"\nactive_in = []\n'
                           f'frame_generation_provisioned = {boolean(options["enabled"])}\n'
                           f'scaling_enabled = {boolean(options["scaling_enabled"])}\n'
                           f'frame_generation_enabled = {boolean(options["enabled"])}\n'
                           f'multiplier = {options["multiplier"]}\nadaptive = {boolean(options["mode"] == "adaptive")}\n'
                           f'target_fps = {options["target_fps"]}\nadaptive_max_multiplier = {options["max_multiplier"]}\n'
                           f'flow_scale = {flow}\nperformance_mode = {boolean(options["performance"] and line == 4)}\n')
                if lsfg4:
                    content += f'frame_generation_model = "lossless-scaling"\nlsfg_model = "{LSFG4_MODEL}"\n'
                elif line == 5:
                    content += f'frame_generation_model = "mako-fg"\nmako_fg_mode = "{options["fg_mode"]}"\n'
                if options['scaling_enabled']:
                    content += ('scaling_method = "mako"\nscaling_supersampling = false\n'
                                f'scaling_factor = {options["scaling_factor"]}\n'
                                f'scaling_sharpness = {options["scaling_sharpness"]}\n')
                self._validate(content, prefix=prefix)
                launcher_content = LAUNCHER_HDR if options['hdr'] else LAUNCHER
                changes = {path: content, launcher_config: launcher_content}
                bridge_hash = previous.get('bridge_hash')
                if use_bridge:
                    changes[bridge] = _bridge(prefix, path.parent, use_lossless)
                    bridge_hash = hashlib.sha256(changes[bridge].encode()).hexdigest()
                shader_hash = previous.get('shader_hash')
                if options['shaders_enabled']:
                    shader_name, shader_file = SHADER_EFFECTS[options['shader_effect']]
                    effect_path = str(prefix / 'share/mako-render/vkbasalt-shaders' / shader_file)
                    if any(c in effect_path for c in '"\\#\r\n'):
                        raise MakoError('mako_shaders_unavailable')
                    shader_content = f'effects = {shader_name}\nenableOnLaunch = True\n{shader_name} = "{effect_path}"\n'
                    changes[shader_config] = shader_content
                    shader_hash = hashlib.sha256(shader_content.encode()).hexdigest()
                state['profiles'][appid] = options | {'screen_hdr': screen_hdr or previous.get('screen_hdr', False), 'hdr_set': hdr_set, 'hash': hashlib.sha256(content.encode()).hexdigest(),
                                                     'heroic': use_flatpak, 'lossless': use_lossless, 'bridge_hash': bridge_hash,
                                                     'launcher_hash': hashlib.sha256(launcher_content.encode()).hexdigest(),
                                                     'slot': previous.get('slot'), 'shader_hash': shader_hash, 'live': live}
                paused.pop(appid, None)
                state['paused'] = paused
                self._event(state, 'configure', appid)
                self._persist_files(changes, state, aside)
                return {**result, **self._launch_overlay(appid, path, line, options['shaders_enabled'], use_bridge, masked and line == 5 and options['enabled']), 'profile': options}
            except (OSError, MakoError) as error:
                code = error.code if isinstance(error, MakoError) else 'mako_write_failed'
                state = self._state()
                self._event(state, 'error', appid, code)
                try:
                    self._save(state)
                except (OSError, MakoError):
                    LOG.error('MAKO action=record_error code=mako_write_failed')
                raise MakoError(code) from error

    def _lsfg4_activation(self, appid, config):
        """Readiness to check when this save turns Lossless Scaling 4 on, None otherwise. Edits to a profile already on it
        (multiplier, HDR, a scaler transition, a rollback) must keep working when Steam reverted the branch: MAKO then
        falls back to MAKO FG and says so. Runs mako-cli, so it is read before taking the manifest lock."""
        if not isinstance(config, dict) or config.get('lsfg4') is not True or config.get('enabled') is False:
            return None
        state = self._state()
        paused = state.get('paused') if isinstance(state.get('paused'), dict) else {}
        prior = state['profiles'].get(appid) or paused.get(appid)
        if isinstance(prior, dict) and prior.get('lsfg4') is True:
            return None
        v5 = state.get('v5') if isinstance(state.get('v5'), dict) else {}
        version = v5.get('version', VERSION5) if self._installed(state, 5) else None
        supported = platform.machine().lower() in ('x86_64', 'amd64')
        return self._lsfg4_status(supported, version, self._dll())

    @staticmethod
    def _process_started(pid, ticks):
        try:
            fields = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
            return int(fields[19]) == ticks
        except (OSError, ValueError, IndexError):
            return False

    @staticmethod
    def _namespace_pids(pid):
        try:
            for line in Path(f'/proc/{pid}/status').read_text().splitlines():
                if line.startswith('NSpid:'):
                    values = [int(value) for value in line.split()[1:]]
                    return values[1:] if values and values[0] == pid else []
        except (OSError, ValueError):
            pass
        return []

    def _process_matches(self, pid, ticks):
        if type(pid) is not int or type(ticks) is not int or pid <= 0 or ticks < 0:
            return False
        if self._process_started(pid, ticks):
            return True
        with self._lock:
            now = time.monotonic()
            if now - self._namespace_scan_at >= 2:
                candidates = {}
                try:
                    with os.scandir('/proc') as entries:
                        for index, entry in enumerate(entries):
                            if index >= 4096:
                                candidates.clear()
                                break
                            if entry.name.isdecimal():
                                host_pid = int(entry.name)
                                for namespace_pid in self._namespace_pids(host_pid):
                                    candidates.setdefault(namespace_pid, set()).add(host_pid)
                except OSError:
                    candidates.clear()
                self._namespace_candidates = candidates
                self._namespace_scan_at = now
            matches = [host_pid for host_pid in self._namespace_candidates.get(pid, ())
                       if pid in self._namespace_pids(host_pid) and self._process_started(host_pid, ticks)]
            return len(matches) == 1

    @staticmethod
    def _runtime_locked(path):
        lock = Path(str(path) + '.lock')
        try:
            descriptor = os.open(lock, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return False
            except BlockingIOError:
                return True
            finally:
                os.close(descriptor)
        except OSError:
            return False

    @staticmethod
    def _boot_time():
        try:
            return next(int(line.split()[1]) for line in Path('/proc/stat').read_text().splitlines() if line.startswith('btime '))
        except (OSError, ValueError, StopIteration, IndexError):
            return None

    @classmethod
    def _process_start_unix(cls, ticks):
        boot = cls._boot_time()
        return None if boot is None else boot + ticks / os.sysconf('SC_CLK_TCK')

    @staticmethod
    def _launch_matches_runtime(launched, applied):
        """What the process reports it applies must agree with the snapshot; a profile edited before it was first seen does not."""
        if not isinstance(applied, dict):
            return True
        model = applied.get('frame_generation_model')
        if launched.get('lsfg4'):
            # MAKO falls back to its own model when the DLL lacks LSFG 4.0: either model belongs to this launch.
            return model in (None, 'lossless-scaling', 'mako-fg')
        if model is not None and (model == 'mako-fg') != (launched['engine'] == 5):
            return False
        mode = applied.get('mako_fg_mode')
        return not (launched['engine'] == 5 and mode is not None and mode != launched['fg_mode'])

    def _launched(self, appid, pid, ticks, applied=None):
        """The launch-only settings read by the process, when the launch profile can be determined."""
        with self._launch_locks.setdefault(appid, threading.Lock()):
            return self._launched_locked(appid, pid, ticks, applied)

    def _launched_locked(self, appid, pid, ticks, applied):
        profile = self._state()['profiles'].get(appid)
        if not isinstance(profile, dict):
            return None
        directory = self._profile_dir(appid, profile)
        record_path = directory / 'launched.json'
        try:
            self._safe(record_path)
        except MakoError:
            return None
        boot = self._boot_time()
        stored = _json(record_path)
        records = stored.get('processes') if stored.get('boot') == boot and isinstance(stored.get('processes'), dict) else {}
        key = f'{pid}:{ticks}'
        record = records.get(key)
        if isinstance(record, dict) and record.get('engine') in (4, 5):
            launched = {'engine': record['engine'], 'fg_mode': record.get('fg_mode')}
            if isinstance(record.get('hdr'), bool):
                launched['hdr'] = record['hdr']
            if record.get('lsfg4') is True:
                launched['lsfg4'] = True
            return launched if self._launch_matches_runtime(launched, applied) else None
        conf = directory / 'conf.toml'
        started = self._process_start_unix(ticks)
        try:
            if started is None or conf.stat().st_mtime > started + 1:
                return None
            engine = 5 if profile.get('engine') == 5 else 4
            lsfg4 = engine == 5 and profile.get('lsfg4') is True
            launched = {'engine': engine, 'fg_mode': profile.get('fg_mode') if engine == 5 and not lsfg4 else None,
                        'hdr': profile.get('hdr') is True, **({'lsfg4': True} if lsfg4 else {})}
            if not self._launch_matches_runtime(launched, applied):
                return None
            records[key] = launched
            kept = dict(list(records.items())[-LAUNCH_RECORDS:])
            self._write(record_path, json.dumps({'boot': boot, 'processes': kept}))
        except (OSError, MakoError):
            return None
        return launched

    def runtime(self, appid):
        appid = _appid(appid)
        empty = {'observed': False, 'active': None, 'rejections': {}}
        entry = self._state()['profiles'].get(appid)
        directory = self._profile_dir(appid, entry) / 'runtime-state'
        try:
            self._safe(directory)
            paths = []
            with os.scandir(directory) as entries:
                for index, entry in enumerate(entries):
                    if index >= 64:
                        break
                    if entry.name.endswith('.json') and entry.is_file(follow_symlinks=False):
                        paths.append(Path(entry.path))
        except (OSError, MakoError):
            empty['rejections']['state_unavailable'] = 1
            return empty
        states = []
        ended = []
        for path in paths:
            data = _json(path)
            updated = data.get('updated_unix_ms')
            reason = None
            if data.get('schema_version') != 5 or data.get('role') not in ('frame-generation', 'spatial-scaling'):
                reason = 'schema_or_role'
            elif type(updated) not in (int, float) or not 0 < updated <= (time.time() + 5) * 1000:
                reason = 'timestamp'
            elif not isinstance(data.get('requested'), dict) or data['requested'].get('name') != 'pdc-' + appid:
                reason = 'profile'
            elif not self._runtime_locked(path):
                reason = 'writer_unlocked'
            elif not self._process_matches(data.get('pid'), data.get('process_start_ticks')):
                reason = 'process_identity'
            if reason:
                empty['rejections'][reason] = empty['rejections'].get(reason, 0) + 1
                if reason in ('writer_unlocked', 'process_identity'):
                    ended.append((reason, data))
                continue
            states.append(data)
        if not states:
            if ended:
                reason, last = max(ended, key=lambda item: item[1]['updated_unix_ms'])
                active = last.get('frame_generation_active')
                age = max(0, int(time.time() - last['updated_unix_ms'] / 1000))
                fact = {'role': last['role'], 'active': active if type(active) is bool else None,
                        'error': bool(last.get('error'))}
                if reason == 'writer_unlocked':
                    empty['last_run'] = fact | {'writer_lock': 'released', 'ended_s_ago': age,
                                                'updated_unix_ms': last['updated_unix_ms']}
                else:
                    empty['last_seen'] = fact | {'writer_lock': 'held', 'process_identity': 'unmatched',
                                                 'state_age_s': age}
            return empty
        data = max(states, key=lambda value: value['updated_unix_ms'])
        fields = {'multiplier', 'target_fps', 'adaptive_max_multiplier', 'flow_scale', 'performance_mode',
                  'adaptive', 'frame_generation_enabled', 'frame_generation_provisioned', 'scaling_enabled',
                  'scaling_factor', 'scaling_sharpness', 'scaling_supersampling'}
        def projection(value):
            if not isinstance(value, dict):
                return {}
            projected = {key: item for key, item in value.items() if key in fields and type(item) in (int, float, bool)
                         or key in ('frame_generation_model', 'mako_fg_mode') and item in ('mako-fg', 'lossless-scaling', *FG_MODES)}
            # Tester builds before 5.9.0 named LSFG 4.0 "lsfg-4".
            model = {'lsfg-4': LSFG4_MODEL}.get(value.get('lsfg_model'), value.get('lsfg_model'))
            if model in ('lsfg-3.1', LSFG4_MODEL):
                projected['lsfg_model'] = model
            return projected
        requested, applied = projection(data.get('requested')), projection(data.get('applied'))
        # Lossless Scaling 4 saved, MAKO FG running: the DLL lacks LSFG 4.0 or it failed to load. MAKO 5.9 then
        # reports mako-fg as both requested and applied, keeping lsfg_model = lsfg-4.0.
        launched = self._launched(appid, data.get('pid'), data.get('process_start_ticks'), data.get('applied'))
        profile = self._state()['profiles'].get(appid)
        # What the running process launched with, when known: a profile edited since says nothing about it.
        asked_lsfg4 = launched.get('lsfg4') is True if launched else isinstance(profile, dict) and profile.get('lsfg4') is True
        lsfg4_fallback = asked_lsfg4 and applied.get('frame_generation_model') == 'mako-fg'
        pending = data.get('pending', {})
        spatial = data.get('spatial_scaling', {})
        scaling_active = spatial.get('active') if isinstance(spatial, dict) else None
        dimensions = [spatial.get(key) for key in ('source_width', 'source_height',
                      'presentation_width', 'presentation_height')] if isinstance(spatial, dict) else []
        resolution = ({'render': dimensions[:2], 'output': dimensions[2:]}
                      if len(dimensions) == 4 and all(type(value) is int and 0 < value <= 32768
                                                     for value in dimensions) else None)
        return {'observed': True, 'rejections': empty['rejections'], 'active': data.get('frame_generation_active') if type(data.get('frame_generation_active')) is bool else None,
                'spatial_resolution': resolution,
                'role': data['role'], 'scaling_active': scaling_active if type(scaling_active) is bool else None,
                'scaling_inactive_reason': ('gamescope-presentation-target-no-headroom'
                    if isinstance(spatial, dict) and spatial.get('inactive_reason') == 'gamescope-presentation-target-no-headroom'
                    else None),
                'spatial_methods': {key: spatial[key] for key in ('requested_method', 'active_method')
                                    if isinstance(spatial, dict) and spatial.get(key) in ('native', 'mako', 'ls1', 'ls1-performance')},
                'requested': requested, 'applied': applied, 'lsfg4_fallback': lsfg4_fallback,
                'pending': {key: pending[key] for key in ('frame_generation_private', 'spatial_private', 'swapchain_recreation', 'process_restart')
                            if isinstance(pending, dict) and type(pending.get(key)) is bool},
                'launched': launched,
                'error': 'mako_runtime_error' if data.get('error') else None}

    def report(self):
        status = self.status()
        state = self._state()
        digest = state.get('asset_sha256')
        component = {'id': 'mako-render-' + str(state.get('version', VERSION)), 'sha256': '-'.join(digest[index:index + 4] for index in range(0, 64, 4))} if isinstance(digest, str) and re.fullmatch(r'[a-f0-9]{64}', digest) else None
        return {**status, 'launcher_conf': self.launcher_summary(), 'component': component, 'runtime': {appid: self.runtime(appid) for appid in list(status['profiles'])[:32]
                                     if re.fullmatch(r'[0-9]{1,20}', appid)},
                'events': self._report_events(state)}

    @staticmethod
    def _report_events(state):
        events = state.get('events', [])
        if not isinstance(events, list):
            return []
        return [{
            'at': event.get('at') if type(event.get('at')) is int else None,
            'action': event.get('action') if event.get('action') in ('install', 'configure', 'remove', 'error') else 'unknown',
            'appid': event.get('appid') if isinstance(event.get('appid'), str) and re.fullmatch(r'[0-9]{1,20}', event['appid']) else None,
            'code': event.get('code') if isinstance(event.get('code'), str) and re.fullmatch(r'mako_[a-z_]{1,40}', event['code']) else None,
        } for event in events[-32:] if isinstance(event, dict)]
