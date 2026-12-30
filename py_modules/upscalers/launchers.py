"""Heroic and Lutris games added to Steam: the shortcut points at the launcher, not at the game.
PortProton does the same with a script and clears WINEDLLOVERRIDES on start (start.sh), reading it back from the
`<exe>.ppdb` beside the game: its overrides go in that file. Unifideck and hand-written wrapper scripts keep the
environment Steam gives them; `wrapped_exe` follows those to the game.

The real install folder, executable and the place where the launcher keeps per-game environment
come from each launcher's own files (paths as in Heroic's and Lutris' sources). Overrides go there,
because Steam's launch options stop at the launcher process (and at the Flatpak sandbox).
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from . import ownership

HEROIC_DIRS = (".config/heroic", ".var/app/com.heroicgameslauncher.hgl/config/heroic")
LUTRIS_DIRS = (  # (config dir, data dir); Lutris falls back to the data dir when ~/.config/lutris is missing
    (".config/lutris", ".local/share/lutris"),
    (".var/app/net.lutris.Lutris/config/lutris", ".var/app/net.lutris.Lutris/data/lutris"),
)
_HEROIC_URL = re.compile(r"heroic://launch(?:\?appName=([^&\"'\s]+)&runner=([\w-]+)|/(?:([\w-]+)/)?([^\"'\s/]+))")
_HEROIC_WRAPPER = re.compile(r"([\w-]+?)-(.+)\.desktop$")
_LUTRIS_ID = re.compile(r"lutris:rungameid/(\d+)")
_LUTRIS_SCRIPT = re.compile(r"lutris-(.+)\.sh$")
ENV_KEY = "WINEDLLOVERRIDES"


@dataclass(frozen=True)
class LauncherGame:
    launcher: str  # "heroic" | "lutris" | "portproton"
    key: str  # Heroic appName, Lutris game id or PortProton's script for the game
    name: str
    root: Path
    exe: str | None  # relative to root
    native: bool
    config: Path  # file Panel edits to add the overrides


def identify(exe: str, launch_options: str) -> tuple[str, str, str | None] | None:
    """(launcher, game key, runner) from a Steam shortcut, or None for anything else."""
    text = f"{exe} {launch_options}"
    match = _HEROIC_URL.search(text)
    if match:
        if match.group(1):
            return "heroic", match.group(1), match.group(2)
        return "heroic", match.group(4), match.group(3)
    wrapper = _HEROIC_WRAPPER.search(exe.strip().strip('"'))
    if wrapper and "heroic" in exe.lower():
        return "heroic", wrapper.group(2), wrapper.group(1)
    match = _LUTRIS_ID.search(text)
    if match:
        return "lutris", match.group(1), None
    script = _LUTRIS_SCRIPT.search(exe.strip().strip('"'))
    if script:
        return "lutris", "slug:" + script.group(1), None
    if _portproton_target(Path(exe.strip().strip('"'))):
        return "portproton", exe.strip().strip('"'), None
    return None


# `flatpak run` options whose value is the next word.
FLATPAK_VALUE_OPTIONS = (
    "--branch", "--arch", "--command", "--cwd", "--commit", "--runtime", "--runtime-version", "--env", "--unset-env",
    "--filesystem", "--nofilesystem", "--installation", "--share", "--unshare", "--socket", "--nosocket", "--device", "--nodevice",
    "--allow", "--disallow", "--persist", "--talk-name", "--own-name", "--no-talk-name", "--system-talk-name", "--system-own-name",
    "--system-no-talk-name",
)
_FLATPAK_RUN = re.compile(r"""\bflatpak["']?\s+(?:-\S+\s+)*run\s+(?:["']?(?:(?:""" + "|".join(FLATPAK_VALUE_OPTIONS)
                          + r""")["']?\s+\S+|-\S+)\s+)*["']?([A-Za-z_][\w-]*(?:\.[\w-]+){2,})""")
_FLATPAK_EXPORT = re.compile(r"/flatpak/exports/bin/([A-Za-z_][\w-]*(?:\.[\w-]+){2,})")


def flatpak_app(exe: str, launch_options: str) -> str | None:
    """The Flatpak a Steam shortcut starts, straight or through the script a launcher wrote for it."""
    # With %command% Steam runs the shortcut's own program there: `VAR=1 %command% run com.example.App`.
    text = launch_options.replace("%command%", exe) if "%command%" in launch_options else f"{exe} {launch_options}"
    script = Path(exe.strip().strip('"'))
    try:
        if script.suffix.lower() in (".sh", ".desktop") and script.is_file() and script.stat().st_size <= 64 * 1024:
            text += "\n" + script.read_text(encoding="utf-8", errors="replace")
    except OSError:
        pass
    match = _FLATPAK_RUN.search(text) or _FLATPAK_EXPORT.search(text)
    return match.group(1) if match else None


def _json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return None


def _relative(root: Path, exe: str | None) -> str | None:
    if not exe:
        return None
    path = Path(exe)
    if not path.is_absolute():
        return path.as_posix() if (root / path).is_file() else None
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError):
        return None


def _heroic_entry(base: Path, app: str, runner: str | None) -> tuple[str, Path, str | None, bool] | None:
    if runner in (None, "legendary"):
        info = (_json(base / "legendaryConfig/legendary/installed.json") or {}).get(app)
        if isinstance(info, dict) and info.get("install_path"):
            root = Path(info["install_path"])
            native = str(info.get("platform", "")).lower() in ("linux", "mac")
            return str(info.get("title") or app), root, _relative(root, info.get("executable")), native
    if runner in (None, "gog"):
        for info in (_json(base / "gog_store/installed.json") or {}).get("installed", []):
            if isinstance(info, dict) and str(info.get("appName")) == app and info.get("install_path"):
                root = Path(info["install_path"])
                tasks = (_json(root / f"goggame-{app}.info") or {}).get("playTasks") or []
                primary = next((t for t in tasks if isinstance(t, dict) and t.get("isPrimary")), None)
                return app, root, _relative(root, (primary or {}).get("path")), info.get("platform") == "linux"
    if runner in (None, "nile"):
        for info in _json(base / "nile_config/nile/installed.json") or []:
            if isinstance(info, dict) and info.get("id") == app and info.get("path"):
                root = Path(info["path"])
                command = ((_json(root / "fuel.json") or {}).get("Main") or {}).get("Command")
                return app, root, _relative(root, command), False
    if runner in (None, "sideload"):
        for info in (_json(base / "sideload_apps/library.json") or {}).get("games", []):
            if isinstance(info, dict) and info.get("app_name") == app:
                install = info.get("install") or {}
                exe = Path(str(install.get("executable") or ""))
                if exe.is_absolute():
                    return (str(info.get("title") or app), exe.parent, exe.name,
                            str(install.get("platform", "")).lower() == "linux")
    return None


def _lutris_row(data: Path, key: str) -> tuple[str, str, str] | None:
    """(name, slug, configpath) from pga.db; sqlite3 may be missing from the plugin's runtime."""
    try:
        import sqlite3
    except ImportError:
        return None
    column, value = ("slug", key[5:]) if key.startswith("slug:") else ("id", key)
    try:
        with sqlite3.connect(f"file:{data / 'pga.db'}?mode=ro", uri=True) as db:
            row = db.execute(f"SELECT name, slug, configpath FROM games WHERE {column} = ?", (value,)).fetchone()
    except sqlite3.Error:
        return None
    return (str(row[0]), str(row[1]), str(row[2])) if row and row[2] else None


def _yaml_scalar(text: str, section: str, key: str) -> str | None:
    """`key` under the top-level `section` of a Lutris game file (plain block YAML)."""
    current = None
    for line in text.splitlines():
        if line and not line[0].isspace():
            current = line.split(":", 1)[0].strip()
        elif current == section:
            stripped = line.strip()
            if stripped.startswith(f"{key}:"):
                value = stripped.split(":", 1)[1].strip()
                return value.strip("'\"") or None
    return None


# The line PortProton writes in steam_scripts/<name>.sh (add_in_steam.sh), natively or through its Flatpak.
_PORTPROTON_LINE = re.compile(r'^[^#\n]*?(?:"([^"\n]*/start\.sh)"|flatpak\s+run\s+\S*PortProton\S*)\s+"([^"\n]+\.exe)"', re.I | re.M)


def _portproton_target(script: Path) -> tuple[Path, Path | None] | None:
    """(game executable, PortProton's scripts folder) named by one of its Steam scripts."""
    try:
        if script.suffix.lower() != ".sh" or not script.is_file() or script.stat().st_size > 64 * 1024:
            return None
        match = _PORTPROTON_LINE.search(script.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return None
    if not match or not Path(match.group(2)).is_file():
        return None
    return Path(match.group(2)), Path(match.group(1)).parent if match.group(1) else None


def find(home: str, launcher: str, key: str, runner: str | None = None) -> LauncherGame | None:
    if launcher == "portproton":
        target = _portproton_target(Path(key))
        if not target:
            return None
        exe, _ = target
        root = game_root(exe)
        return LauncherGame("portproton", key, Path(key).stem, root, exe.relative_to(root).as_posix(), False,
                            exe.with_name(exe.name + ".ppdb"))
    if launcher == "heroic":
        for directory in HEROIC_DIRS:
            base = Path(home) / directory
            entry = _heroic_entry(base, key, runner)
            if entry and entry[1].is_dir():
                name, root, exe, native = entry
                return LauncherGame("heroic", key, name, root, exe, native, base / "GamesConfig" / f"{key}.json")
        return None
    for config_dir, data_dir in LUTRIS_DIRS:
        config, data = Path(home) / config_dir, Path(home) / data_dir
        row = _lutris_row(data, key)
        if not row:
            continue
        games_dir = (config if config.is_dir() else data) / "games"
        path = games_dir / f"{row[2]}.yml"
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        exe = _yaml_scalar(text, "game", "exe")
        if not exe:
            continue
        exe_path = Path(exe)
        if not exe_path.is_absolute():
            prefix = _yaml_scalar(text, "game", "prefix")
            exe_path = Path(prefix or "") / exe
        native = exe_path.suffix.lower() != ".exe"
        return LauncherGame("lutris", key, row[0], exe_path.parent, exe_path.name, native, path)
    return None


OVERRIDE = "n,b"


# ---- overrides --------------------------------------------------------------------------------

def _merge(existing: str, dlls: list[str], remove: bool, before: dict | None) -> tuple[str, dict]:
    """The overrides with Panel's in or out, and the mode each of `dlls` had. What the user had comes back on removal."""
    kept, found = [], dict.fromkeys(dlls)
    for part in (p for p in existing.split(";") if p.strip()) if existing else ():
        names, separator, mode = part.partition("=")
        others = []
        for name in (name.strip() for name in names.split(",")):
            if name in found:
                found[name] = mode.strip()
            else:
                others.append(name)
        if others:
            kept.append(",".join(others) + separator + mode)
    if remove:
        kept += [f"{dll}={mode}" for dll, mode in _returning(found, before).items()]
    else:
        kept.append(f"{','.join(dlls)}={OVERRIDE}")
    return ";".join(kept), found


def _returning(found: dict, before: dict | None) -> dict:
    """What each DLL goes back to: the mode it had before Panel, or the one the user gave it since."""
    back = {dll: mode if mode is not None and mode.strip("'\"") != OVERRIDE else (before or {}).get(dll) for dll, mode in found.items()}
    return {dll: mode for dll, mode in back.items() if mode is not None}


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ownership.replace_bytes(path, text.encode("utf-8"))
    ownership.own_like_ancestor(path)


def _heroic_plan(game: LauncherGame, dlls: list[str], remove: bool, before: dict | None) -> tuple[str, dict]:
    try:
        data = json.loads(game.config.read_text(encoding="utf-8"))
    except FileNotFoundError:
        data = {}
    except ValueError as error:
        raise OSError("unreadable launcher config") from error
    settings = data.setdefault(game.key, {}) if isinstance(data, dict) else None
    if not isinstance(settings, dict) or not isinstance(settings.get("enviromentOptions") or [], list):
        raise OSError("unreadable launcher config")
    env = settings.get("enviromentOptions") or []
    # Heroic takes the last one: any other stays as the user left it.
    current = next((e for e in reversed(env) if isinstance(e, dict) and e.get("key") == ENV_KEY), None)
    value, found = _merge(str(current.get("value", "")) if current else "", dlls, remove, before)
    if current is None:
        env = [*env, {"key": ENV_KEY, "value": value}] if value else env
    elif value:
        current["value"] = value
    else:
        env = [e for e in env if e is not current]
    settings["enviromentOptions"] = env
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n", found


def _lutris_plan(game: LauncherGame, dlls: list[str], remove: bool, before: dict | None) -> tuple[str, dict]:
    """Adds or drops `dll: n,b` lines under `wine:` → `overrides:`, leaving everything else as is."""
    lines = game.config.read_text(encoding="utf-8").splitlines()
    wine = next((i for i, line in enumerate(lines) if line.rstrip() == "wine:"), None)
    if wine is None:
        lines += ["wine:", "  overrides:"]
        wine = len(lines) - 2
    end = next((i for i in range(wine + 1, len(lines)) if lines[i] and not lines[i][0].isspace()), len(lines))
    overrides = next((i for i in range(wine + 1, end) if lines[i].strip() == "overrides:"), None)
    if overrides is None:
        lines.insert(wine + 1, "  overrides:")
        overrides, end = wine + 1, end + 1
    block_end = overrides + 1
    while block_end < end and lines[block_end].startswith("    "):
        block_end += 1
    block, found = [], dict.fromkeys(dlls)
    for line in lines[overrides + 1:block_end]:
        name, _, mode = line.strip().partition(":")
        name = name.strip("'\"")
        if name in found:
            found[name] = mode.strip()
        else:
            block.append(line)
    block += [f"    {dll}: {mode}" for dll, mode in (_returning(found, before) if remove else dict.fromkeys(dlls, OVERRIDE)).items()]
    lines[overrides + 1:block_end] = block
    if not block:
        del lines[overrides]
    return "\n".join(lines) + "\n", found


_PPDB_OVERRIDES = re.compile(r'^export WINEDLLOVERRIDES="(.*)"[ \t]*$', re.M)


def _portproton_plan(game: LauncherGame, dlls: list[str], remove: bool, before: dict | None) -> tuple[str, dict]:
    """Sets `export WINEDLLOVERRIDES="…"` in the game's .ppdb, the way PortProton's own settings window does."""
    try:
        text = game.config.read_text(encoding="utf-8")
    except FileNotFoundError:
        if remove:
            return "", {}
        target = _portproton_target(Path(game.key))
        exe = (game.root / game.exe) if game.exe else None
        database = target[1] / "portwine_db" if target and target[1] else None
        marker = f"#{exe.stem}.exe".lower() if exe else ""
        known = next((path for path in sorted(database.glob("*")) if marker and marker in path.read_text(encoding="utf-8", errors="replace").lower()), None) \
            if database and database.is_dir() else None
        # PortProton takes an existing .ppdb as it is, so its own profile for the game has to be the starting point.
        text = known.read_text(encoding="utf-8", errors="replace") if known else f"#!/usr/bin/env bash\n#{exe.stem if exe else game.name}.exe\n#Rating=1-5\n"
    current = _PPDB_OVERRIDES.search(text)
    value, found = _merge(current.group(1) if current else "", dlls, remove, before)
    line = f'export WINEDLLOVERRIDES="{value}"'
    if current:
        text = text[:current.start()] + (line if value else "") + text[current.end():]
        if not value:
            text = text.replace("\n\n", "\n")
    elif value:
        text = text.rstrip("\n") + "\n" + line + "\n"
    return text if text.endswith("\n") else text + "\n", found


def plan_overrides(game: LauncherGame, dlls: list[str], remove: bool = False, before: dict | None = None) -> tuple[str, dict]:
    """The launcher's config with the overrides in or out, and the mode each DLL had, to be given back as `before`."""
    return {"heroic": _heroic_plan, "lutris": _lutris_plan, "portproton": _portproton_plan}[game.launcher](game, dlls, remove, before)


def set_overrides(game: LauncherGame, dlls: list[str], remove: bool = False, before: dict | None = None) -> dict:
    text, found = plan_overrides(game, dlls, remove, before)
    if text:
        _write_text(game.config, text)
    return found


UNIFIDECK_MAP = ".local/share/unifideck/games.map"
_UNIFIDECK_ID = re.compile(r"\b(?:epic|gog|amazon|ubisoft|battlenet|microsoft|gamevault|itch|ea):[a-zA-Z0-9][a-zA-Z0-9._-]*")
_EXE_PATH = re.compile(r'"([^"\n]+?\.exe)"|\'([^\'\n]+?\.exe)\'|((?:~|\$HOME|\$\{HOME\}|/)(?:\\ |[^\s"\'])*?\.exe)(?=[\s"\']|$)', re.I)
_SCRIPT_PATH = re.compile(r'"([^"\n]+?\.sh)"|\'([^\'\n]+?\.sh)\'|((?:~|\$HOME|\$\{HOME\}|/)(?:\\ |[^\s"\'])*?\.sh)(?=[\s"\']|$)')
_SCRIPT_LIMIT = 64 * 1024


def _paths(pattern: re.Pattern, text: str, home: str, base: Path) -> list[Path]:
    found = []
    for match in pattern.finditer(text):
        raw = next(group for group in match.groups() if group).replace("\\ ", " ")
        for prefix in ("${HOME}", "$HOME", "~"):
            if raw.startswith(prefix + "/"):
                raw = home + raw[len(prefix):]
                break
        if "$" in raw:
            continue
        found.append(Path(raw) if Path(raw).is_absolute() else base / raw)
    return found


def _first_exe(text: str, home: str, base: Path) -> Path | None:
    return next((path for path in _paths(_EXE_PATH, text, home, base) if path.is_file()), None)


def _script_text(path: Path) -> str:
    try:
        if not path.is_file() or path.stat().st_size > _SCRIPT_LIMIT:
            return ""
        data = path.read_bytes()
    except OSError:
        return ""
    return data.decode("utf-8", "replace") if data.startswith(b"#!") or path.suffix.lower() in (".sh", ".desktop") else ""


def unifideck_key(launch_options: str) -> str | None:
    store = _UNIFIDECK_ID.search(launch_options)
    return store.group(0) if store else None


def unifideck_row(home: str, key: str) -> tuple[str, str] | None:
    """(exe, work_dir) that Unifideck's games.map lists for `store:id`; None when the game has no row (not installed).

    Unifideck adds a shortcut for every game of every connected store; only installed ones get a row."""
    try:
        lines = (Path(home) / UNIFIDECK_MAP).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    for line in lines:
        # `store:id=exe<TAB>workdir<TAB>appid` today, `store:id|exe|workdir` in older releases.
        name, separator, value = line.partition("=") if "=" in line.split("|")[0] else line.partition("|")
        if name.strip() != key:
            continue
        columns = [column.strip() for column in re.split(r"[\t|]" if separator == "|" else r"\t", value)]
        return columns[0], columns[1] if len(columns) > 1 else ""
    return None


def wrapped_exe(home: str, exe: str, launch_options: str) -> Path | None:
    """The Windows executable a script shortcut ends up running, when the shortcut or its script names one that exists."""
    shortcut = Path(exe.strip().strip('"'))
    base = shortcut.parent
    key = unifideck_key(launch_options)
    row = unifideck_row(home, key) if key else None
    if row and Path(row[0]).suffix.lower() == ".exe" and Path(row[0]).is_file():
        return Path(row[0])
    direct = _first_exe(launch_options, home, base)
    if direct:
        return direct
    for script in (shortcut, *_paths(_SCRIPT_PATH, launch_options, home, base)):
        found = _first_exe(_script_text(script), home, script.parent)
        if found:
            return found
    return None


def game_root(exe: Path) -> Path:
    """Unreal keeps the executable three folders under the game; anything else is taken to live beside it."""
    parents = exe.parents
    if len(parents) > 3 and [parents[0].name.lower(), parents[1].name.lower()] == ["win64", "binaries"] and (parents[3] / "Engine").is_dir():
        return parents[3]
    return exe.parent

