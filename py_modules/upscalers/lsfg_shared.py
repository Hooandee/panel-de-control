"""The place every lsfg-vk install shares: `~/.local/lib`, its implicit layer and `~/.config/lsfg-vk/conf.toml`.

Panel used to install there too and other tools wrote over it. Its own layer lives apart now (see lsfg.py). What is left
here is retiring what an earlier Panel wrote and giving back the files it had set aside from another tool.
"""

import os
import re
import stat
import time
from pathlib import Path

from .assets import sha256
from .safe_move import UnsafePath, check_move, exists, move_entry, prune, remove, same_file

LAYER_FILES = (
    "lib/liblsfg-vk-layer.so",
    "lib/liblsfg-vk-layer.x86.so",
    "share/vulkan/implicit_layer.d/VkLayer_LSFGVK_frame_generation.json",
    "share/vulkan/implicit_layer.d/VkLayer_LSFGVK_frame_generation.x86.json",
)
# ARM64 has no downloadable build: Panel only drives a native v1 layer the user already installed.
NATIVE_LAYER_FILES = (
    "lib/liblsfg-vk.so",
    "share/vulkan/implicit_layer.d/VkLayer_LS_frame_generation.json",
)
SHARED_CONFIG = ".config/lsfg-vk/conf.toml"
MARKER = "# Managed by Panel de Control"
# Another tool's files, next to the manifest; one numbered folder per set.
BACKUP_DIR = "lsfg-foreign"


class LsfgError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _home_item(name: str) -> str:
    return (Path(".local") / name).as_posix()


class SharedLayer:
    def _pristine(self, path: Path, digest: str | None) -> bool:
        """Whether `path` is the file with that hash. Read once per file version: every status asks."""
        info = path.lstat()
        if not digest or not stat.S_ISREG(info.st_mode):
            return False
        version = info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns
        known = self._digests.get(path)
        if known is None or known[0] != version:
            known = self._digests[path] = version, sha256(path)
        return known[1] == digest

    def _foreign_config(self) -> bool:
        if not self.shared_config.is_file():
            return self.shared_config.exists() or self.shared_config.is_symlink()
        try:
            with self.shared_config.open(encoding="utf-8", errors="replace") as config:
                return config.readline().rstrip("\r\n") != MARKER
        except FileNotFoundError:
            return False

    def _own_layer(self, data: dict) -> list[str]:
        return [relative for relative, digest in data["files"].items()
                if (self.local / relative).is_file() and (not digest or sha256(self.local / relative) == digest)]

    def _shared_ours(self) -> bool:
        """Whether the shared config is still the one an earlier Panel wrote."""
        try:
            return self.shared_config.is_file() and not self.shared_config.is_symlink() and not self._foreign_config()
        except OSError:
            return False

    def _user_part(self) -> tuple[str, str]:
        """The shared config an earlier Panel wrote without that Panel's games: its start, and the games the user added."""
        content = self._read(self.shared_config)
        if content is None:
            raise LsfgError("lsfg_conflict")
        text = content.decode(errors="replace").removeprefix(MARKER).lstrip("\r\n")
        head, *rows = re.split(r"(?m)^(?=[ \t]*\[\[[ \t]*[\"']?(?:profile|game)[\"']?[ \t]*\]\])", text)
        return head, "".join(row for row in rows if not re.search(r"""(?m)^[ \t]*[\"']?(?:name|exe)[\"']?[ \t]*=[ \t]*["']pdc-(?:\d+|none)["']""", row))

    def _take_out(self, layer) -> None:
        """Panel's `layer` files and its part of the shared config; the games the user added there stay, as theirs."""
        for name in layer:
            self._safe_path((self.local / name).parent, self.home)
            self._unlink(self.local / name)
        if self._shared_ours():
            head, users = self._user_part()
            self._safe_path(self.shared_config.parent, self.home)
            if users:
                self._write_bytes(self.shared_config, (head + users).encode())
            else:
                self._unlink(self.shared_config)

    def shared_left(self) -> bool:
        """Whether an earlier Panel's install is still in the shared place."""
        with self._lock:
            return bool(self._manifest()["files"]) or self._shared_ours()

    def retire_shared(self) -> None:
        """Take an earlier Panel's files out of the shared place, once no game asks for them. Another tool's stay, and what
        Panel had set aside from one comes back where nothing took its place."""
        with self._lock:
            data = self._manifest()
            backups = self._backups(data)
            layer = {_home_item(name) for name in LAYER_FILES}
            # Another tool's config with no layer of its own to come back runs on Panel's: the files become that tool's.
            adopted = (self._foreign_config() or self._shared_ours() and self._user_part()[1]) and not any(layer.intersection(row["items"]) for row in backups)
            self._take_out(() if adopted else self._own_layer(data))
            moves = []
            for group in (layer, {SHARED_CONFIG}):
                row = next((row for row in backups if group.intersection(row["items"])), None)
                if row and not any(os.path.lexists(self.home / item) for item in group):
                    moves += [(Path(row["dir"]) / item, self.home / item) for item in row["items"] if item in group]
            if moves:
                self._exchange("retire", data, data, moves, returned=[target.relative_to(self.home).as_posix() for _, target in moves])
                for row in backups:
                    prune(Path(row["dir"]), self.manifest_path.parent)
            data["files"] = {}
            data.pop("shared_version", None)
            self._save(self._with_backups(data, self._backups(data)))

    def _tracked(self) -> dict[str, Path]:
        paths = [] if self.arm else [self.local / name for name in LAYER_FILES]
        return {path.relative_to(self.home).as_posix(): path for path in (*paths, self.shared_config)}

    @staticmethod
    def _recorded(data: dict) -> dict[str, dict]:
        record = data.get("foreign_backup") or {}
        rows = [record, *record.get("older", [])] if record else []
        return {Path(str(row.get("dir"))).name: row for row in rows}

    def _backups(self, data: dict) -> list[dict]:
        """The copies set aside that are still on disk, the one to go back to first. Folders the manifest lost come last.

        The manifest only gives the order: the folders are always Panel's own next to it, and the items the tracked files."""
        root = self.manifest_path.parent
        rows = self._recorded(data)
        names = [*rows, *sorted(path.name for path in root.glob(BACKUP_DIR + "*"))]
        stored = []
        for name in dict.fromkeys(names):
            if not re.fullmatch(re.escape(BACKUP_DIR) + r"(-\d+)?", name):
                continue
            at = rows.get(name, {}).get("at")
            stored.append({"dir": str(root / name), "items": [item for item in self._tracked() if exists(root / name / item, root)],
                           "at": at if type(at) in (int, float) else 0})
        return [row for row in stored if row["items"]]

    @staticmethod
    def _with_backups(data: dict, backups: list[dict]) -> dict:
        data = {key: value for key, value in data.items() if key != "foreign_backup"}
        if backups:
            first, *older = backups
            data["foreign_backup"] = {**first, **({"older": older} if older else {})}
        return data

    def _new_backup_dir(self) -> Path:
        index = 1
        while True:
            path = self.manifest_path.parent / (BACKUP_DIR if index == 1 else f"{BACKUP_DIR}-{index}")
            if not path.is_symlink() and not any(os.path.lexists(path / item) for item in self._tracked()):
                return path
            index += 1

    def _ends(self, source: Path, target: Path) -> tuple[Path, Path, Path, Path]:
        state = self.manifest_path.parent
        return (source, state if state in source.parents else self.home, target, state if state in target.parents else self.home)

    def _move(self, source: Path, target: Path) -> None:
        source, source_root, target, target_root = self._ends(source, target)
        try:
            move_entry(source, source_root, target, target_root, target_root == self.home)
        except UnsafePath:
            raise LsfgError("lsfg_conflict") from None

    def _check_moves(self, action: str, moves: list[tuple[Path, Path]], **items) -> None:
        self.exchange = {"action": action, "state": "refused", **items}
        try:
            for move in moves:
                check_move(*self._ends(*move))
        except UnsafePath:
            raise LsfgError("lsfg_conflict") from None

    def _exchange(self, action: str, data: dict, pending: dict, moves: list[tuple[Path, Path]], **items) -> None:
        self._check_moves(action, moves, **items)
        self.exchange["state"] = "started"
        # Both places are on record before the first move, so an interrupted one loses track of nothing.
        self._save(pending)
        done = []
        try:
            for source, target in moves:
                self._move(source, target)
                done.append((source, target))
        except (OSError, LsfgError) as error:
            try:
                for source, target in reversed(done):
                    self._move(target, source)
            except (OSError, LsfgError):
                self.exchange["state"] = "incomplete"
                raise LsfgError("lsfg_restore_failed") from error
            self.exchange["state"] = "undone"
            self._save(data)
            raise
        self.exchange["state"] = "done"

    def _return_plan(self, data: dict) -> dict:
        """What comes back and what it replaces. The first copy goes first; what neither it nor the home has comes from
        the last copy set aside with it. The layer's files only make sense together: they come from one copy, and
        replace every one in place."""
        backups = self._backups(data)
        root = self.manifest_path.parent
        aside = self._new_backup_dir()
        recorded = self._recorded(data)
        present = [item for item, path in self._tracked().items() if os.path.lexists(path)]
        plan = {"same": [], "returned": [], "set_aside": [], "backups": backups, "aside": aside, "moves": []}
        out, back = plan["moves"], []
        for group in ([item for item in self._tracked() if item != SHARED_CONFIG], [SHARED_CONFIG]):
            here = [item for item in present if item in group]
            rows = [row for row in backups if any(item in group for item in row["items"])]
            if not rows:
                continue

            def came_back(row):
                """Files an interrupted return had already moved out of this copy."""
                listed = recorded.get(Path(row["dir"]).name, {}).get("items") or []
                return [item for item in here if item in listed and item not in row["items"]]

            row = next((row for row in rows if came_back(row)), rows[0] if rows[0] is backups[0] else None)
            if row is None:
                if here:
                    continue
                row = max(rows, key=lambda row: row["at"])
            moved = came_back(row)
            replaced = [item for item in here if item not in moved]
            items = [item for item in row["items"] if item in group]
            folder = Path(row["dir"])
            plan["returned"] += items
            if items == replaced and all(same_file(folder / item, root, self.home / item, self.home) for item in items):
                plan["same"] += [folder / item for item in items]
                continue
            plan["set_aside"] += replaced
            out += [(self.home / item, aside / item) for item in replaced]
            back += [(folder / item, self.home / item) for item in items]
        out += back
        return plan

    def restore_foreign(self) -> dict:
        """Put another tool's files back where they were. Panel's games don't use that place and stay as they are."""
        with self._lock:
            self.exchange = {}
            data = self._manifest()
            if not self._backups(data):
                raise LsfgError("lsfg_no_backup")
            self._check_moves("restore", self._return_plan(data)["moves"])
            self._sync()  # games an earlier Panel set up get the private layer before the shared one goes
            data = self._manifest()
            if not self.arm and not data["private"] and len(self._own_layer(data)) == len(LAYER_FILES):
                raise LsfgError("lsfg_restore_failed")
            self._take_out(self._own_layer(data))
            data["files"] = {}
            self._save(data)
            plan = self._return_plan(data)
            root = self.manifest_path.parent
            replaced = [{"dir": str(plan["aside"]), "items": plan["set_aside"], "at": time.time()}] if plan["set_aside"] else []
            pending = self._with_backups(data, [*plan["backups"], *replaced])
            self._exchange("restore", data, pending, plan["moves"], returned=plan["returned"], set_aside=plan["set_aside"])
            try:
                for path in plan["same"]:
                    remove(path, root)
            except UnsafePath:
                raise LsfgError("lsfg_conflict") from None
            for row in plan["backups"]:
                prune(Path(row["dir"]), root)
            self._save(self._with_backups(data, self._backups(pending)))
            return self.status()

    def _foreign_files(self) -> dict:
        tracked = self._tracked()
        others = {} if self.arm else {_home_item(name): self.local / name for name in NATIVE_LAYER_FILES}
        owned = {_home_item(name): digest for name, digest in self._manifest()["files"].items()}
        present = {}
        for item, path in {**tracked, **others}.items():
            try:
                info = path.lstat()
                row = present[item] = {"uid": info.st_uid, "size": info.st_size, "modified": info.st_mtime}
                if not stat.S_ISREG(info.st_mode):
                    row["kind"] = "symlink" if stat.S_ISLNK(info.st_mode) else "other"
                elif path == self.shared_config:
                    with path.open("rb") as config:
                        head = config.read(4096)
                    row["writer"] = "panel" if head.startswith(MARKER.encode()) else "decky-lsfg-vk" if b"decky-lsfg-vk" in head else "unknown"
                elif item in tracked:
                    row["writer"] = "panel" if sha256(path) == owned.get(item) else "unknown"
            except FileNotFoundError:
                continue
            except OSError as error:
                present[item] = {"error": type(error).__name__}
        return {"present": present, "backups": [
            {"items": row["items"], "clashing": [item for item in row["items"] if os.path.lexists(self.home / item)]}
            for row in self._backups(self._manifest())]}
