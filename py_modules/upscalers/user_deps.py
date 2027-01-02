"""Files a recipe needs that only the user can download (PureDark's plugins on Nexus): Panel finds the archive the
user saved, checks it carries what the recipe names, keeps a copy and installs it like any other dependency."""

from functools import lru_cache
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath

from pdc_platform.host_env import clean_env, resolve_bin

from . import pe
from .assets import sha256

ARCHIVES = (".zip", ".7z", ".rar")
MAX_ARCHIVE = 512 * 1024 * 1024
MAX_MEMBER = 256 * 1024 * 1024
MAX_TOTAL = 2 * 1024 * 1024 * 1024
# No member Panel unpacks may be larger: 7-Zip and bsdtar take no limit of their own.
MAX_WRITTEN = 1024 * 1024 * 1024
MAX_SCANNED = 200
MAX_CANDIDATES = 5
# The system library behind bsdtar, for distributions that ship it without the command.
LIBARCHIVE = "libarchive"
_LIBARCHIVE_CLI = str(Path(__file__).with_name("libarchive_cli.py"))
# Nexus names downloads `<name>-<mod id>-<version with dashes>-<unix time>.<ext>`.
_NEXUS = re.compile(r"-\d+-(\d+(?:-\d+){1,3})-\d{1,12}\.[A-Za-z0-9]+$")
_DOTTED = re.compile(r"(?<![\d.])v?(\d+\.\d+(?:\.\d+){0,2})(?![\d.])")


class UserFileError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _filename_version(name: str) -> str | None:
    nexus = _NEXUS.search(name)
    if nexus:
        return nexus.group(1).replace("-", ".")
    dotted = _DOTTED.search(name)
    return dotted.group(1) if dotted else None


def _dll_version(path: Path) -> str | None:
    strings = pe.version_strings(str(path))
    for key in ("FileVersion", "ProductVersion"):
        found = _DOTTED.search(strings.get(key, "").replace(",", ".").replace(" ", ""))
        if found:
            return ".".join(found.group(1).split(".")[:3])
    return None


def has_archiver(tool: str) -> bool:
    return bool(shutil.which(tool)) or os.path.isabs(resolve_bin(tool))


@lru_cache(maxsize=2)
def supports_rar(tool: str) -> bool:
    # Some distributions ship 7-Zip without the RAR codecs.
    info = run_archiver([tool, "i"], 5)
    info.check_returncode()
    return bool(re.search(rb"\bRar5\s+rar\b", info.stdout) and re.search(rb"\bD\s+40305\s+Rar5\b", info.stdout))


def rar_archiver() -> str | None:
    # Large RAR dictionaries exceed libarchive's limit. Prefer standalone 7-Zip.
    for tool in ("7zz", "7z"):
        try:
            if has_archiver(tool) and supports_rar(tool):
                return tool
        except (OSError, subprocess.SubprocessError):
            continue
    return None


@lru_cache(maxsize=1)
def has_libarchive() -> bool:
    try:
        return has_archiver("python3") and run_archiver([LIBARCHIVE], 10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def rar_reader() -> str | None:
    return rar_archiver() or ("bsdtar" if has_archiver("bsdtar") else LIBARCHIVE if has_libarchive() else None)


def _reader(path: Path) -> str:
    if path.suffix.lower() != ".rar":
        return _archiver()
    reader = rar_reader()
    if reader is None:
        raise UserFileError("rar_unsupported")
    return reader


def reads_like_bsdtar(reader: str) -> bool:
    return reader in ("bsdtar", LIBARCHIVE)


def unsupported_dictionary(result: subprocess.CompletedProcess) -> bool:
    """libarchive refuses RAR files packed with a dictionary over 64 MB; only 7-Zip opens those."""
    return b"dictionary size is not supported" in result.stderr


def extract_command(reader: str, path: Path, staging: Path, members, *, max_member: int, password: str = "") -> list[str]:
    """Only the members the caller has checked, never the whole archive."""
    if reader == LIBARCHIVE:
        return [reader, "-xf", str(path.resolve()), "-C", str(staging),
                "--max-member", str(max_member), "--max-total", str(MAX_TOTAL), "--", *members]
    if reader != "bsdtar":
        # -p always, even empty: an encrypted archive otherwise waits for a password.
        return [reader, "x", "-y", f"-p{password}", f"-o{staging}", "-spd", "--", str(path.resolve()), *members]
    # bsdtar reads member names as patterns: escape so "Plugin [1.1.2]/x.dll" means itself.
    patterns = [re.sub(r"([][*?\\])", r"\\\1", member) for member in members]
    return [reader, "-xf", str(path.resolve()), "-C", str(staging), "--", *patterns]


def extract_failure(result: subprocess.CompletedProcess) -> str:
    if b"member too large" in result.stderr:
        return "too_large"
    return "rar_unsupported" if unsupported_dictionary(result) else "unreadable"


def _archiver() -> str:
    """bsdtar reads every format Nexus serves, but not every distribution ships it; 7z is the fallback. Decky's
    backend can run with a minimal PATH, so the tools are looked up in the system folders too."""
    for tool in ("bsdtar", "7z"):
        if has_archiver(tool):
            return tool
    raise OSError("no archive tool")


def run_archiver(arguments: list[str], timeout: int) -> subprocess.CompletedProcess:
    """The archive tool by its full path, without Decky's bundled libraries."""
    tool = [resolve_bin("python3"), "-I", _LIBARCHIVE_CLI] if arguments[0] == LIBARCHIVE else [resolve_bin(arguments[0])]
    if "x" in arguments[1:2] or "-xf" in arguments[1:2]:
        # What a member unpacks to can differ from what the archive declares. ulimit counts blocks of 512 bytes.
        tool = ["/bin/sh", "-c", f'ulimit -f {MAX_WRITTEN // 512}; exec "$@"', "sh", *tool]
    return subprocess.run([*tool, *arguments[1:]], capture_output=True, timeout=timeout,
                          check=False, env={**clean_env(), "LC_ALL": "C.UTF-8"}, stdin=subprocess.DEVNULL)


def tar_listing(output: bytes) -> list[tuple[str, int, str]]:
    """(type, size, name) for each line of bsdtar's `-tvf`."""
    rows = []
    for line in filter(None, output.decode("utf-8", "replace").split("\n")):
        fields = line.split(None, 8)
        if len(fields) < 9 or not fields[4].isdecimal():
            raise ValueError("unreadable listing")
        rows.append((fields[0][0], int(fields[4]), fields[8]))
    return rows


def _members(path: Path) -> list[tuple[str, int]]:
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as archive:
            return [(info.filename, info.file_size) for info in archive.infolist() if not info.is_dir()]
    reader = _reader(path)
    if not reads_like_bsdtar(reader):
        result = run_archiver([reader, "l", "-slt", "-ba", str(path.resolve())], 60)
        if result.returncode != 0:
            raise OSError("unreadable archive")
        members = []
        for block in result.stdout.decode("utf-8", "replace").replace("\r", "").split("\n\n"):
            fields = dict(line.split(" = ", 1) for line in block.splitlines() if " = " in line)
            if fields.get("Path") and fields.get("Folder") != "+" and not fields.get("Attributes", "").startswith("D"):
                members.append((fields["Path"], int(fields.get("Size") or 0)))
        return members
    result = run_archiver([reader, "-tvf", str(path.resolve())], 60)
    if result.returncode != 0:
        if unsupported_dictionary(result):
            raise UserFileError("rar_unsupported")
        raise OSError("unreadable archive")
    return [(name, size) for kind, size, name in tar_listing(result.stdout) if kind == "-"]


def _unsafe(member: str) -> bool:
    parts = PurePosixPath(member.replace("\\", "/")).parts
    # Member names reach bsdtar's command line: none may read as an option.
    return member.startswith(("/", "\\")) or ":" in member or ".." in parts or any(part.startswith("-") for part in parts)


def _locate(dependency, path: Path) -> dict[str, str]:
    """Wanted name or pinned path -> its member inside the archive."""
    wanted = {member.casefold(): member for member in dependency.files.values()}
    if path.suffix.lower() == ".dll":
        if set(wanted) != {path.name.casefold()}:
            raise UserFileError("missing_files")
        return {wanted[path.name.casefold()]: path.name}
    members = _members(path)
    if any(_unsafe(member) for member, _ in members):
        raise UserFileError("unsafe_archive")
    found: dict[str, str] = {}
    for member, size in members:
        path_name = member.replace("\\", "/")
        name = (path_name if dependency.sha256 else PurePosixPath(path_name).name).casefold()
        if name in wanted:
            if wanted[name] in found:
                raise UserFileError("ambiguous_files")
            if size > MAX_MEMBER:
                raise UserFileError("too_large")
            found[wanted[name]] = member
    if len(found) != len(wanted):
        raise UserFileError("missing_files")
    return found


def _extract(path: Path, members: dict[str, str], destination: Path, *, max_member: int = MAX_MEMBER) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() == ".dll":
        shutil.copyfile(path, destination / next(iter(members)))
        return
    for wanted in members:
        (destination / wanted).parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as archive:
            for wanted, member in members.items():
                if archive.getinfo(member).file_size > max_member:
                    raise UserFileError("too_large")
                with archive.open(member) as source, open(destination / wanted, "wb") as target:
                    shutil.copyfileobj(source, target)
        return
    staging = Path(tempfile.mkdtemp(dir=destination, prefix=".unpack-"))
    try:
        command = extract_command(_reader(path), path, staging, members.values(), max_member=max_member)
        result = run_archiver(command, 300)
        if result.returncode != 0:
            raise UserFileError(extract_failure(result))
        for wanted, member in members.items():
            source = staging / member
            if source.is_symlink() or not source.is_file() or not source.resolve().is_relative_to(staging.resolve()):
                raise UserFileError("unsafe_archive")
            if source.stat().st_size > max_member:
                raise UserFileError("too_large")
            os.replace(source, destination / wanted)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _version(dependency, path: Path, extracted: Path | None) -> str | None:
    if dependency.sha256:
        return dependency.version
    if extracted is not None:
        for member in dependency.files.values():
            if (extracted / member).suffix.lower() == ".dll":
                version = _dll_version(extracted / member)
                if version:
                    return version
    return _filename_version(path.name)


def _check_file(path: Path) -> int:
    if path.is_symlink() or not path.is_file() or path.suffix.lower() not in (*ARCHIVES, ".dll"):
        raise UserFileError("unreadable")
    size = path.stat().st_size
    if size > MAX_ARCHIVE:
        raise UserFileError("too_large")
    return size


def _readable(dependency, path: Path) -> dict[str, str]:
    size = _check_file(path)
    if dependency.sha256 and (size != dependency.size or sha256(path) != dependency.sha256):
        raise UserFileError("missing_files")
    return _locate(dependency, path)


def inspect(dependency, path: Path) -> dict:
    """Whether this file is what the dependency asks for, with the version it carries."""
    path = Path(path)
    result = {"ok": False, "reason": None, "version": None, "filename": path.name}
    try:
        members = _readable(dependency, path)
        if dependency.sha256:
            result["version"] = dependency.version
        else:
            with tempfile.TemporaryDirectory(prefix="pdc-user-file-") as scratch:
                dll_members = {k: v for k, v in members.items() if k.lower().endswith(".dll")}
                extracted = None
                if dll_members:
                    _extract(path, dll_members, Path(scratch))
                    extracted = Path(scratch)
                result["version"] = _version(dependency, path, extracted)
    except UserFileError as error:
        result["reason"] = error.code
        return result
    except (OSError, zipfile.BadZipFile, KeyError, subprocess.SubprocessError, ValueError):
        result["reason"] = "unreadable"
        return result
    result["ok"] = True
    return result


_INSPECTED: dict[tuple, dict] = {}


def _inspect_cached(dependency, path: Path) -> dict:
    """inspect() once per file version: the download watcher asks again every few seconds."""
    try:
        stat = path.stat()
    except OSError:
        return inspect(dependency, path)
    key = (dependency.id, dependency.sha256, tuple(sorted(dependency.files.values())), str(path),
           stat.st_ino, stat.st_ctime_ns, stat.st_mtime_ns, stat.st_size)
    if key not in _INSPECTED:
        if len(_INSPECTED) > 512:
            _INSPECTED.clear()
        _INSPECTED[key] = inspect(dependency, path)
    return _INSPECTED[key]


def _named_like(dependency, name: str) -> bool:
    """Whether a download is the dependency's without opening it: Nexus puts the mod's id in every name."""
    mod = re.search(r"/mods/(\d+)", dependency.page_url or "")
    return name == dependency.filename or bool(mod and re.search(rf"[- ]{mod[1]}[- ]", name))


def candidates(dependency, folders) -> list[dict]:
    """Downloads that carry what the dependency asks for, newest first, and then its RAR files this system can't open:
    adding one of those is what tells the user."""
    files: list[tuple[float, Path]] = []
    for folder in folders:
        try:
            for entry in os.scandir(folder):
                if entry.is_file(follow_symlinks=False) and entry.name.lower().endswith((*ARCHIVES, ".dll")):
                    stat = entry.stat()
                    if dependency.size is None or stat.st_size == dependency.size:
                        files.append((stat.st_mtime, Path(entry.path)))
        except OSError:
            continue
    found, unsupported = [], []
    for _, path in sorted(files, key=lambda item: (item[1].name != dependency.filename, -item[0]))[:MAX_SCANNED]:
        checked = _inspect_cached(dependency, path)
        if checked["ok"]:
            found.append({"path": str(path), "filename": path.name, "version": checked["version"]})
            if len(found) >= MAX_CANDIDATES:
                break
        elif checked["reason"] == "rar_unsupported" and (dependency.sha256 or _named_like(dependency, path.name)):
            unsupported.append({"path": str(path), "filename": path.name, "version": _filename_version(path.name)})
    return [*found, *unsupported][:MAX_CANDIDATES]


def _state(dependency, version: str | None) -> str:
    if version and version in dependency.avoid_versions:
        return "avoid"
    if version and dependency.version and version != dependency.version:
        return "other_version"
    return "ready"


class Store:
    """The user's chosen file for each dependency, kept so reinstalling never asks again."""

    def __init__(self, root: Path):
        self.root = Path(root)

    def _folder(self, dependency) -> Path:
        return self.root / dependency.id

    def _meta(self, dependency) -> dict:
        try:
            data = json.loads((self._folder(dependency) / "meta.json").read_text())
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def status(self, dependency) -> dict:
        meta = self._meta(dependency)
        ready = (bool(meta) and meta.get("sha256") == dependency.sha256
                 and all((self._folder(dependency) / "files" / m).is_file() for m in dependency.files.values()))
        return {
            "id": dependency.id, "name": dependency.name, "page_url": dependency.page_url,
            "download_url": dependency.download_url or dependency.page_url,
            "version": dependency.version, "installed_version": meta.get("version") if ready else None,
            "filename": meta.get("filename") if ready else None,
            "state": _state(dependency, meta.get("version")) if ready else "missing",
        }

    def sources(self, dependency) -> dict[str, Path]:
        if self.status(dependency)["state"] == "missing":
            return {}
        files = self._folder(dependency) / "files"
        return {destination: files / member for destination, member in dependency.files.items()}

    def adopt(self, dependency, path: Path) -> dict:
        path = Path(path)
        self.root.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(dir=self.root, prefix=f".{dependency.id}-"))
        try:
            source = path
            if dependency.sha256:
                if _check_file(path) != dependency.size:
                    raise UserFileError("missing_files")
                source = staging / ("download" + path.suffix)
                with path.open("rb") as downloaded, source.open("wb") as copy:
                    remaining = dependency.size + 1
                    while remaining and (block := downloaded.read(min(remaining, 1024 * 1024))):
                        copy.write(block)
                        remaining -= len(block)
            _extract(source, _readable(dependency, source), staging / "files")
            if source != path:
                source.unlink()
            version = _version(dependency, path, staging / "files")
            metadata = {"filename": path.name, "version": version, "at": time.time()}
            if dependency.sha256:
                metadata["sha256"] = dependency.sha256
            (staging / "meta.json").write_text(json.dumps(metadata))
            old = self._folder(dependency)
            trash = None
            if old.exists():
                trash = self.root / f".{dependency.id}-old-{time.time_ns()}"
                os.replace(old, trash)
            os.replace(staging, old)
            if trash:
                shutil.rmtree(trash, ignore_errors=True)
        except (OSError, zipfile.BadZipFile, KeyError, subprocess.SubprocessError, ValueError):
            raise UserFileError("unreadable") from None
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        return self.status(dependency)

    def remove(self, dependency) -> dict:
        shutil.rmtree(self._folder(dependency), ignore_errors=True)
        return self.status(dependency)
