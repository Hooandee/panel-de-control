"""Reversible standalone game mods, independent of OptiScaler."""

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from json_store import atomic_json_save
from pdc_platform.host_env import clean_env
from . import games, user_deps, user_mods
from .assets import AssetCache, AssetError, sha256
from .catalog import Asset
from .safe_files import open_parent

CATALOG = user_mods._shared("eclipse.json")
PACKS = {".pak", ".ucas", ".utoc"}
DBSZ = "1790600"
GTA_IV = "12210"
STANDALONE = (DBSZ, GTA_IV)
_GTA_SETTINGS = ("GTAIV/plugins/DLSS-IV.cfg", "GTAIV/plugins/GTAIV.EFLC.FusionFix.ini",
                 "GTAIV/plugins/GTAIV.EFLC.FusionFix.cfg", "GTAIV/d3d9.cfg")
_GTA_LOGS = ("GTAIV/DLSS-IV.log", "GTAIV/DLSS-IV.prev.log", "GTAIV/DLSSIV/vkd3d-proton.cache",
             "GTAIV/DLSSIV/vkd3d-proton.cache.write")
_DBSZ_INI = "Upscaler/Upscaler.ini"
ROGUE = "2186680"
_UMM = Path("compatdata/2186680/pfx/drive_c/users/steamuser/AppData/LocalLow/"
            "Owlcat Games/Warhammer 40000 Rogue Trader/UnityModManager")
_ENHANCED = _UMM / "EnhancedGraphics"
_ROGUE_GAME = Path("common/Warhammer 40,000 Rogue Trader")


def _older(game, recipe):
    """The game moved past the build the mod was tested on."""
    return bool(game.build_id and game.build_id.isdigit() and int(game.build_id) > recipe["build"])


def _build_supported(game):
    recipe = CATALOG[game.appid]
    return game.build_id == str(recipe["build"]) or _older(game, recipe)


def _mutable(appid, name):
    return ((appid == DBSZ and name.endswith("/" + _DBSZ_INI))
            or (appid == GTA_IV and name in _GTA_SETTINGS)
            or (appid == ROGUE and name == (_ENHANCED / "Settings.xml").as_posix()))


def _rogue_dlss(directory):
    asset = Asset("rogue-dlss", "nvngx_dlss.dll", "d00b5b0ab29c3ca101b70c3a5ecb3a01b7ef33766a3383a28a18623083e6123e",
                  58956912, ("https://raw.githubusercontent.com/NVIDIA/DLSS/9981c6350dc58c0ce21f024fd65e31e851c31689/"
                             "lib/Windows_x86_64/rel/nvngx_dlss.dll",))
    return _verified_asset(directory, asset)


def _direct_asset(game, recipe):
    url = recipe.get("download_url", "")
    size = recipe.get("size", 0)
    if (game.native or game.shortcut or "package_root" not in recipe
            or not re.fullmatch(r"[a-f0-9]{64}", recipe.get("sha256", ""))
            or not isinstance(size, int) or not 0 < size <= user_deps.MAX_ARCHIVE
            or not re.fullmatch(r"https://(?:github\.com/[\w.-]+/[\w.-]+/releases/download/[\w.-]+"
                                r"|file\.steamdeckbase\.org/Eclipse_Mods)/[\w.-]+\.(zip|7z|rar)", url)):
        return None
    replaces_exe = any(p.lower().endswith(".exe") for p in recipe.get("files", ()))
    if replaces_exe and game.build_id != str(recipe["build"]):
        return None
    if game.appid in (GTA_IV, ROGUE) and not _build_supported(game):
        return None
    if recipe.get("requires_7zip") and not user_deps.rar_archiver():
        return None
    if url.endswith(".rar") and not user_deps.rar_reader():
        return None
    return Asset("eclipse-" + game.appid, url.rsplit("/", 1)[1], recipe["sha256"], size, (url,))


def _verified_asset(directory, asset):
    cache = AssetCache(_safe(directory, "cache"))
    path = cache.file(asset)
    try:
        for candidate in (path, cache.partial(asset)):
            _safe(directory, candidate.relative_to(directory))
        # AssetCache treats any published file as ready, including a damaged cache entry.
        if path.is_file():
            if path.stat().st_size == asset.size and sha256(path) == asset.sha256:
                return path
            path.unlink()
        path = cache.ensure(asset, lambda _: None, lambda: False)
        if sha256(path) != asset.sha256:
            raise user_mods.ModError("layout")
    except (AssetError, OSError) as error:
        raise user_mods.ModError("download") from error
    return path


def _check_gta(root, game):
    exe = _safe(root, "GTAIV/GTAIV.exe")
    if not _build_supported(game) or not exe.is_file():
        raise user_mods.ModError("layout")
    reserved = {"plugins", "update", "dlssiv", "d3d9.cfg", "d3d9.dll", "dinput8.dll", "vulkan.dll",
                "dlss-iv-readme.txt", "dlss-iv.log", "dlss-iv.prev.log", "optiscaler.ini", *games.PROXY_NAMES}
    if any(p.name.casefold() in reserved for p in exe.parent.iterdir()):
        raise user_mods.ModError("conflict")


def _stage_gta(directory, snapshot, payload):
    fusion = Asset("fusionfix", "GTAIV.EFLC.FusionFix.zip",
                   "138f4067a2d2f09df2df80c4378407ad7c742be0e3b99f090633d50820bb2450", 213539085,
                   ("https://github.com/ThirteenAG/GTAIV.EFLC.FusionFix/releases/download/v5.1.2/GTAIV.EFLC.FusionFix.zip",))
    mapping = {}
    for package in (_verified_asset(directory, fusion), snapshot):
        with zipfile.ZipFile(package) as archive:
            members = {"GTAIV/" + entry.filename.replace("\\", "/"): entry.filename
                       for entry in archive.infolist() if not entry.is_dir()}
        for name in members:
            _safe(payload, name)
        if mapping.keys() & members.keys():
            raise user_mods.ModError("layout")
        user_deps._extract(package, members, payload, pinned=True, max_member=1024**3)
        mapping.update(members)
    cfg = payload / _GTA_SETTINGS[0]
    cfg.write_bytes(cfg.read_bytes().replace(b"upscaler = -1", b"upscaler = 1", 1))
    for name, initial in zip(_GTA_SETTINGS[2:], (b"[MAIN]\r\nGraphicsAPI = 1\r\nWindowed = 0", b"[MAIN]\nAPI=1\n")):
        (payload / name).write_bytes(initial)
        mapping[name] = ""
    for name in _GTA_SETTINGS:
        saved = _safe(directory, "gta-iv-settings/" + Path(name).name)
        if saved.is_file():
            shutil.copyfile(saved, payload / name)
    return mapping


def _root(game):
    root = game.root.resolve()
    if game.appid != ROGUE:
        return root
    if game.manual_location or root.parts[-2:] != _ROGUE_GAME.parts or root.parent.parent.name.casefold() != "steamapps":
        raise user_mods.ModError("layout")
    return root.parent.parent


def _check_rogue(root, game):
    if (not _build_supported(game) or not _safe(root, _ROGUE_GAME / "WH40KRT.exe").is_file()
            or not _safe(root, _UMM / "UnityModManager.dll").is_file()):
        raise user_mods.ModError("layout")
    for path in (_ENHANCED, _ROGUE_GAME / "nvngx.dll"):
        if any(p.name.casefold() == path.name.casefold() for p in (root / path.parent).iterdir()):
            raise user_mods.ModError("conflict")


def _dbsz_target(root, game):
    recipe = CATALOG[DBSZ]
    exe = _safe(root, recipe["anchor"])
    if not _build_supported(game) or not exe.is_file():
        raise user_mods.ModError("layout")
    conflicts = {*games.PROXY_NAMES, "dinput8.dll", "upscaler", "optiscaler.ini"}
    if any(p.name.casefold() in conflicts for p in exe.parent.iterdir()):
        raise user_mods.ModError("conflict")
    return Path(recipe["anchor"]).parent


def _stamp(path):
    stat = path.stat()
    return [stat.st_size, stat.st_mtime_ns, stat.st_ino]


def _safe(root, relative):
    path = root / relative
    if Path(relative).is_absolute() or path.resolve() != path or not path.is_relative_to(root) or ".." in path.parts:
        raise user_mods.ModError("layout")
    return path


def _layout(root, archive, recipe):
    if "package_root" in recipe:
        if archive.is_symlink() or not archive.is_file() or archive.stat().st_size > user_deps.MAX_ARCHIVE:
            raise user_mods.ModError("layout")
        mapping = {}
        for path in recipe["files"]:
            _safe(root, path)
            mapping[path] = f"{recipe['package_root']}/{path}"
        if not _safe(root, recipe["anchor"]).exists():
            raise user_mods.ModError("layout")
        return mapping
    members = user_mods._readable(archive, max_member=1024**3)
    if recipe.get("exe"):
        exes = [p for p in root.glob("*/Binaries/Win64/*")
                if p.name.casefold() == recipe["exe"].casefold() and p.is_file()]
        if len(exes) != 1:
            raise user_mods.ModError("layout")
        exe = exes[0]
        packs = exe.parents[2] / "Content/Paks"
    else:
        exe = None
        packs = root / recipe["project"] / "Content/Paks"
        if "wuchang" not in archive.name.casefold() and not any(recipe["project"].casefold() in m.casefold() for m in members):
            raise user_mods.ModError("layout")
    result = {}
    seen = set()
    for member in members:
        source = PurePosixPath(member.replace("\\", "/"))
        suffix = source.suffix.lower()
        if recipe.get("standard_variant") and any(re.match(r"^v2(?:\W|$)", part, re.I) for part in source.parts[:-1]):
            continue
        if suffix in (".txt", ".md"):
            continue
        if exe and source.name.casefold() == exe.name.casefold():
            target = exe
        elif packs and packs.is_dir() and suffix in PACKS:
            # Preserve a mod subdirectory only when the archive explicitly names Content/Paks.
            parts = source.parts
            start = next((i + 2 for i in range(len(parts) - 2)
                          if tuple(p.lower() for p in parts[i:i + 2]) == ("content", "paks")), None)
            target = packs.joinpath(*parts[start:]) if start else packs / source.name
        else:
            raise user_mods.ModError("layout")
        relative = target.relative_to(root).as_posix()
        _safe(root, relative)
        if relative.casefold() in seen:
            raise user_mods.ModError("layout")
        seen.add(relative.casefold())
        result[relative] = member
    if not result or (exe and exe.relative_to(root).as_posix() not in result) or (not exe and len(result) != 3):
        raise user_mods.ModError("layout")
    return result


def _replace(source, target, digest, expected=None):
    fd, name = tempfile.mkstemp(dir=target.parent)
    os.close(fd)
    try:
        shutil.copy2(source, name)
        if sha256(Path(name)) != digest:
            raise user_mods.ModError("copy")
        if (sha256(target) if target.exists() else None) != expected:
            raise user_mods.ModError("conflict")
        os.replace(name, target)
    finally:
        Path(name).unlink(missing_ok=True)


def _retry_snapshot(archive: Path, expected: str, staging: Path) -> Path:
    # Keep the original basename for recipes that recognise the game's name.
    folder = staging / "download"
    folder.mkdir(mode=0o700)
    snapshot = folder / archive.name
    try:
        parent = open_parent(Path("/"), archive.relative_to("/"))
        try:
            fd = os.open(archive.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        finally:
            os.close(parent)
    except (OSError, ValueError):
        raise user_mods.ModError("download_changed") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or user_mods.download_identity(info) != expected:
            raise user_mods.ModError("download_changed")
        if info.st_size > user_deps.MAX_ARCHIVE:
            raise user_mods.ModError("too_large")
        remaining = info.st_size
        with snapshot.open("xb") as target:
            while remaining:
                chunk = os.read(fd, min(remaining, 1024 * 1024))
                if not chunk:
                    raise user_mods.ModError("download_changed")
                target.write(chunk)
                remaining -= len(chunk)
        if user_mods.download_identity(os.fstat(fd)) != expected:
            raise user_mods.ModError("download_changed")
    except OSError:
        raise user_mods.ModError("copy") from None
    finally:
        os.close(fd)
    return snapshot


class Store:
    def __init__(self, directory):
        self.directory = directory.resolve()

    def status(self, game):
        recipe = CATALOG.get(game.appid)
        if not recipe or game.native or game.shortcut:
            return None
        receipt = self.directory / game.appid / "receipt.json"
        if game.appid in (*STANDALONE, ROGUE) and not _build_supported(game) and not receipt.exists():
            return None
        state = "off"
        if receipt.is_file():
            state = "changed"
            try:
                root = _root(game)
                data = json.loads(receipt.read_text())
                compatible = (game.build_id not in recipe.get("packs_only_builds", ())
                              or all(Path(name).suffix.lower() in PACKS for name in data["files"]))
                if (compatible and data["complete"] and data["build"] == game.build_id and data["root"] == str(root)
                        and all(_safe(root, name).is_file() if _mutable(game.appid, name)
                                else _stamp(_safe(root, name)) == item["stamp"] for name, item in data["files"].items())):
                    state = "active"
            except (OSError, KeyError, TypeError, ValueError, user_mods.ModError):
                pass  # An interrupted install or an externally changed file can still be removed.
        url = recipe.get("download_url") or f"https://www.nexusmods.com/{recipe['page']}?tab=files&file_id={recipe['file_id']}"
        return {"url": url, "state": state, "direct": _direct_asset(game, recipe) is not None,
                "older": _older(game, recipe)}

    def enable(self, game, archive, home=None, expected=None):
        root = _root(game)
        folder = _safe(self.directory, game.appid)
        receipt = folder / "receipt.json"
        if receipt.exists():
            raise user_mods.ModError("conflict")
        recipe = CATALOG[game.appid]
        dbsz = game.appid == DBSZ
        direct = archive == "download"
        if direct:
            asset = _direct_asset(game, recipe)
            if not asset:
                raise user_mods.ModError("layout")
            if "anchor" in recipe and not _safe(root, recipe["anchor"]).exists():
                raise user_mods.ModError("layout")
        elif game.appid in (*STANDALONE, ROGUE):
            if archive.suffix.lower() != ".zip" or archive.stat().st_size > user_deps.MAX_ARCHIVE:
                raise user_mods.ModError("layout")
        if game.appid == GTA_IV:
            _check_gta(root, game)
            mapping = {}
        elif game.appid == ROGUE:
            _check_rogue(root, game)
            mapping = {(_ENHANCED / name).as_posix(): f"EnhancedGraphics/{name}" for name in recipe["files"]}
        elif dbsz:
            target_dir = _dbsz_target(root, game)
            mapping = {(target_dir / name).as_posix(): name for name in recipe["files"]}
        if direct:
            archive = _verified_asset(self.directory, asset)
        self.directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.directory) as tmp:
            staging = Path(tmp)
            if expected is not None:
                archive = _retry_snapshot(archive, expected, staging)
            if game.appid not in (*STANDALONE, ROGUE):
                mapping = _layout(root, archive, recipe)
            if game.build_id in recipe.get("packs_only_builds", ()):
                # Validate the archive's game executable above, but keep the matching Steam binary.
                mapping = {path: member for path, member in mapping.items() if Path(path).suffix.lower() in PACKS}
                if not mapping:
                    raise user_mods.ModError("layout")
            payload = staging / "files"
            journal = staging / "journal"
            journal.mkdir()
            if "package_root" in recipe:
                # Extract only the licensed variant; other variants can be several GB.
                snapshot = archive
                if expected is None:
                    snapshot = staging / ("package" + archive.suffix)
                    shutil.copyfile(archive, snapshot)
                digest = sha256(snapshot)
                if digest != recipe["sha256"] and (direct or digest != recipe.get("previous_sha256")):
                    raise user_mods.ModError("layout")
                try:
                    if game.appid == GTA_IV:
                        mapping = _stage_gta(self.directory, snapshot, payload)
                    else:
                        user_deps._extract(snapshot, mapping, payload, pinned=True, max_member=1024**3)
                except user_deps.UserFileError as error:
                    raise user_mods.ModError(error.code) from None
            else:
                user_mods._extract_all(archive, mapping, payload)
            if game.appid == ROGUE:
                dll = _rogue_dlss(self.directory)
                for path in (_ROGUE_GAME / "nvngx.dll", _ENHANCED / "nvngx_dlss.dll"):
                    (payload / path).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(dll, payload / path)
                    mapping[path.as_posix()] = ""
                settings = (_ENHANCED / "Settings.xml").as_posix()
                saved = _safe(self.directory, "rogue-settings.xml")
                if saved.is_file():
                    shutil.copyfile(saved, payload / settings)
                else:
                    (payload / settings).write_text(
                        "<EGSettings><SelectedUpscaler>DlssUpscaler</SelectedUpscaler><SelectedPreset><item>"
                        "<key><string>DlssUpscaler</string></key><value><string>Quality</string></value>"
                        "</item></SelectedPreset></EGSettings>", encoding="ascii")
                mapping[settings] = ""
            if dbsz:
                settings = (target_dir / _DBSZ_INI).as_posix()
                saved = _safe(self.directory, "dbsz-settings.ini")
                if saved.is_file():
                    shutil.copyfile(saved, payload / settings)
                else:
                    (payload / settings).write_text(
                        "[Upscaler]\nEnableUpscaler=1\nUpscaler=1\nFsrVersion=4\nFsr4ForceInt8=1\n"
                        "EnableFrameGen=0\nFrameGenBackend=1\n", encoding="ascii")
                mapping[settings] = ""
            files = {}
            for index, relative in enumerate(mapping):
                target = _safe(root, relative)
                original = None
                if target.exists():
                    if game.appid in (*STANDALONE, ROGUE):
                        raise user_mods.ModError("conflict")
                    original = sha256(target)
                    _replace(target, journal / str(index), original)
                    shutil.copymode(target, payload / relative)
                files[relative] = {"backup": str(index), "original": original, "mod": sha256(payload / relative)}
            new_dirs = {parent.relative_to(root).as_posix() for relative in files
                        for parent in (root / relative).parents if parent.is_relative_to(root) and not parent.exists()}
            data = {"root": str(root), "build": game.build_id, "complete": False, "files": files, "dirs": sorted(new_dirs)}
            atomic_json_save(journal / "receipt.json", data)
            # Extraction and backup can take long enough for Steam to launch or update the game.
            if home and not game.manual_location:
                current = games.find_installed(home, game.appid)
                if (not current or current.root != game.root or current.build_id != game.build_id
                        or games.update_state(current.state_flags)):
                    raise user_mods.ModError("updating")
            if games.running_under(game.root.resolve()):
                raise user_mods.ModError("game_running")
            if game.appid == ROGUE:
                _check_rogue(root, game)
            if dbsz:
                _dbsz_target(root, game)
            if game.appid == GTA_IV:
                _check_gta(root, game)
            journal.rename(folder)
            try:
                for relative, item in files.items():
                    target = _safe(root, relative)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    _replace(payload / relative, target, item["mod"], item["original"])
                    item["stamp"] = _stamp(target)
                data["complete"] = True
                atomic_json_save(receipt, data)
            except Exception:
                self.disable(game)
                raise

    def _save_settings(self, root, relative, name, files):
        relative = Path(relative).as_posix()
        path = _safe(root, relative)
        if relative not in files or not path.is_file():
            return
        saved = _safe(self.directory, name)
        saved.parent.mkdir(exist_ok=True)
        digest = sha256(path)
        _replace(path, saved, digest, sha256(saved) if saved.exists() else None)
        files[relative].update(mod=digest, stamp=_stamp(path))

    def disable(self, game):
        folder = _safe(self.directory, game.appid)
        receipt = folder / "receipt.json"
        if not receipt.exists():
            return
        data = json.loads(receipt.read_text())
        root = _root(game)
        moved = str(root) != data["root"]
        prefix_root = root
        previous_root = Path(data["root"])
        if moved and game.appid == ROGUE and _safe(previous_root, _ENHANCED).is_dir():
            # Steam can move common/ while leaving compatdata in the original library.
            if previous_root.name.casefold() != "steamapps" or _safe(root, _ENHANCED).exists():
                raise user_mods.ModError("conflict")
            prefix_root = previous_root

        def location(name):
            return prefix_root if game.appid == ROGUE and Path(name).is_relative_to(_ENHANCED) else root

        if moved and any(location(name) == root and (previous_root / name).is_file() for name in data["files"]):
            raise user_mods.ModError("conflict")
        files = data["files"]
        loader = None
        if game.appid == GTA_IV and data["complete"]:
            plugin = _safe(root, "GTAIV/plugins/DLSS-IV.asi")
            if plugin.is_file() and sha256(plugin) == files["GTAIV/plugins/DLSS-IV.asi"]["mod"]:
                for name in _GTA_SETTINGS:
                    self._save_settings(root, name, "gta-iv-settings/" + Path(name).name, files)
                for name in _GTA_LOGS:
                    _safe(root, name).unlink(missing_ok=True)
                loader = "GTAIV/plugins/DLSS-IV.asi"
        if game.appid == ROGUE and data["complete"]:
            dll = _safe(prefix_root, _ENHANCED / "EnhancedGraphics.dll")
            digest = files[(_ENHANCED / "EnhancedGraphics.dll").as_posix()]["mod"]
            if dll.is_file() and sha256(dll) == digest:
                self._save_settings(prefix_root, _ENHANCED / "Settings.xml", "rogue-settings.xml", files)
                for cache in dll.parent.glob("EnhancedGraphics.dll.*.cache"):
                    if not cache.is_symlink() and cache.is_file() and sha256(cache) == digest:
                        cache.unlink()
                loader = (_ENHANCED / "EnhancedGraphics.dll").as_posix()
        if game.appid == DBSZ and data["complete"]:
            directory = Path(CATALOG[DBSZ]["anchor"]).parent
            proxy_name = (directory / "dxgi.dll").as_posix()
            proxy = _safe(root, proxy_name)
            if proxy.exists() and sha256(proxy) != files.get(proxy_name, {}).get("mod"):
                raise user_mods.ModError("conflict")
            if proxy.is_file():
                self._save_settings(root, directory / _DBSZ_INI, "dbsz-settings.ini", files)
                for name in ("Upscaler/Upscaler.log", "Upscaler/nvsdk_ngx.log"):
                    _safe(root, directory / name).unlink(missing_ok=True)
                loader = proxy_name
        if loader:
            # A retry after removing the loader needs the hashes of the user's saved settings.
            atomic_json_save(receipt, data)
            files = {loader: files[loader], **files}
        for relative, item in files.items():
            target = _safe(location(relative), relative)
            current = sha256(target) if target.is_file() else None
            if data["build"] != game.build_id and current == item["mod"]:
                stamp = _stamp(target)
                previous = item.get("stamp")
                # A library move can change the inode while preserving size and modification time.
                if previous and stamp != previous and not (moved and stamp[:2] == previous[:2]):
                    continue  # The updated depot may ship the same bytes as the mod.
            missing_original = current is None and item["original"] and data["build"] == game.build_id
            if not missing_original and current != item["mod"]:
                continue  # Steam or the user already replaced this file.
            if item["original"]:
                backup = _safe(folder, item["backup"])
                target.parent.mkdir(parents=True, exist_ok=True)
                _replace(backup, target, item["original"], current)
            else:
                target.unlink()
        for relative in reversed(data["dirs"]):
            directory = _safe(location(relative), relative)
            if directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()
        # A crash while deleting retired backups must not block a later installation.
        with tempfile.TemporaryDirectory(dir=self.directory) as retired:
            folder.rename(Path(retired) / "restored")

    def change(self, game, archive, home, expected=None):
        """Decky runs as root. Read archives and change game files only as the Steam user."""
        if os.geteuid() != 0:
            return self.disable(game) if archive is None else self.enable(game, archive, home, expected)
        owner = Path(home).stat()
        if not owner.st_uid:
            raise user_mods.ModError("conflict")
        # Decky's sys.executable is the frozen plugin loader, not a Python interpreter.
        command = ["/usr/bin/python3", "-I", "-c",
                   "import sys; sys.path.insert(0,sys.argv[1]); from upscalers.eclipse import worker; worker()",
                   str(Path(__file__).resolve().parents[1])]
        request = [str(self.directory), game.appid, str(game.root), game.build_id, game.manual_location,
                   str(archive) if archive else None, expected]
        result = subprocess.run(command, input=json.dumps(request), capture_output=True, text=True,
                                user=owner.st_uid, group=owner.st_gid, extra_groups=[], cwd=home,
                                env={**clean_env(), "HOME": str(home)})
        if result.returncode:
            raise user_mods.ModError("copy")
        if result.stdout.strip():
            raise user_mods.ModError(result.stdout.strip())


def worker():
    directory, appid, root, build, manual, archive, *retry = json.load(sys.stdin)
    store = Store(Path(directory))
    game = games.Installed(appid, "", Path(root), None, build_id=build, manual_location=manual)
    try:
        store.change(game, archive if archive in (None, "download") else Path(archive), str(Path.home()), *retry)
    except user_mods.ModError as error:
        print(error.code)
