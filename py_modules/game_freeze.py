"""Freezes the running game while a theme's menus are over it.

The game keeps the GPU busy behind Steam's interface and the menus' frames come late (Deck OLED, The Witcher 3:
GPU 100 %, Home p95 50 ms; frozen, GPU 0 % and p95 17 ms). Only the processes Steam launched for the game stop:
its reaper's tree as game_force_close finds it, never the reaper itself, Steam, gamescope or root. A freeze is a
lease the theme renews while its menus are open, and it always thaws by itself: it lasts at most MAX_MS past the
last renewal even if the theme never asks to resume.

A theme can also hold several games frozen behind the one in front, to switch between them where each was left.
That is a second lease over a set of games, so leaving a menu never wakes a game left in the background. A Panel that
dies with games frozen cannot thaw them: what is stopped is written down and woken by the next start (`recover`).

The clock keeps running for a stopped game, and engines watch it: Unreal kills itself when its game thread has waited
30 s for the render thread, which a longer freeze turns into a crash on waking. So a frozen game breathes: every
BREATH_EVERY_S it runs for BREATH_S, long enough to finish such a wait and too short to notice.
"""

import json
import math
import os
import signal
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Iterator

import game_force_close
from game_force_close import Process

MAX_MS = 3000
HOLD_MAX_MS = 10_000
MAX_HELD = 4
# A launcher can start the game's own process while it is being stopped.
FREEZE_PASSES = 3
BREATH_EVERY_S = 10.0
BREATH_S = 0.06
# Only root can create names in /run, so nothing can plant a link here, and pids mean nothing after a reboot.
LEDGER = "/run/pdc-frozen-games.json"


def game_processes(
    appid: int, proc_root: str | os.PathLike[str] = "/proc", table: dict[int, Process] | None = None,
) -> list[Process]:
    """The game's processes under its reaper; the reaper keeps the tree and reaps it, so it never stops."""
    if table is None:
        table = game_force_close.process_table(proc_root)
    tree = game_force_close.game_tree(table, appid, proc_root=proc_root)
    return [process for process in tree if not game_force_close.is_reaper_for(process, appid)]


def asked_to_quit(pid: int, proc_root: str | os.PathLike[str] = "/proc") -> bool:
    """Whether the process has a SIGTERM waiting: a stopped one cannot answer it until it runs."""
    waiting = 0
    try:
        for line in (Path(proc_root) / str(pid) / "status").read_text().splitlines():
            name, _, value = line.partition(":")
            if name in ("SigPnd", "ShdPnd"):
                waiting |= int(value, 16)
    except (OSError, ValueError):
        return False
    return bool(waiting & 1 << signal.SIGTERM - 1)


def available_memory(meminfo: str | os.PathLike[str] = "/proc/meminfo") -> dict[str, int] | None:
    """Memory Linux can still hand out and the total, in MiB; None when it cannot be read."""
    values: dict[str, int] = {}
    try:
        for line in Path(meminfo).read_text().splitlines():
            name, _, rest = line.partition(":")
            if name in ("MemTotal", "MemAvailable"):
                values[name] = int(rest.split()[0]) // 1024
    except (OSError, ValueError, IndexError):
        return None
    if len(values) != 2:
        return None
    return {"available": values["MemAvailable"], "total": values["MemTotal"]}


class GameFreezer:
    """Two leases over the same games: the menu's (`pause`, one game) and the background's (`hold`, a set). A game
    is frozen while either wants it; renewing only moves that lease's deadline."""

    def __init__(
        self,
        schedule: Callable[[float, Callable[[], None]], object],
        cancel: Callable[[object], None],
        kill: Callable[[int, int], None] = os.kill,
        find: Callable[..., list[Process]] = game_processes,
        proc_root: str | os.PathLike[str] = "/proc",
        on_change: Callable[[str, dict[str, object]], None] | None = None,
        ledger: str | os.PathLike[str] | None = None,
    ) -> None:
        self._schedule = schedule
        self._cancel = cancel
        self._kill = kill
        self._find = find
        self._root = Path(proc_root)
        self._on_change = on_change
        self._ledger = Path(ledger) if ledger is not None else None
        self._frozen: dict[int, list[Process]] = {}
        self._menu = 0
        self._menu_timer: object | None = None
        self._held: set[int] = set()
        self._held_timer: object | None = None
        self._breath_timer: object | None = None
        self._closing: set[int] = set()
        self._quitting: dict[int, list[Process]] = {}
        self._shut = False

    @property
    def frozen(self) -> bool:
        return bool(self._frozen)

    def pause(self, appid: object, ms: object) -> bool:
        number = game_force_close.normalize_appid(appid)
        if number is None or not _is_duration(ms) or self._shut or number in self._closing:
            return False
        previous, self._menu = self._menu, number
        # Its end comes first: whatever fails below, nothing stays frozen without one.
        self._stop_menu_timer()
        self._menu_timer = self._schedule(max(0, min(int(ms), MAX_MS)) / 1000, self.resume)
        if not self._freeze(number):
            self._menu = 0
            self._stop_menu_timer()
            self._settle(previous)
            return False
        if previous != number:
            self._settle(previous)
        return True

    def resume(self) -> None:
        self._stop_menu_timer()
        number, self._menu = self._menu, 0
        self._settle(number)

    def hold(self, appids: object, ms: object) -> list[int]:
        """Freezes exactly these background games, thawing any held before and not listed now; an empty list lets
        them all go. Returns the ones frozen."""
        if not isinstance(appids, (list, tuple)) or not _is_duration(ms) or self._shut:
            return []
        wanted: list[int] = []
        for appid in appids:
            number = game_force_close.normalize_appid(appid)
            if number is not None and number not in wanted and number not in self._closing:
                wanted.append(number)
        wanted = wanted[:MAX_HELD]
        dropped, self._held = self._held.difference(wanted), set(wanted)
        self._stop_held_timer()
        if wanted:
            self._held_timer = self._schedule(max(0, min(int(ms), HOLD_MAX_MS)) / 1000, self.release_held)
        for number in dropped:
            self._settle(number)
        self._held = {number for number in wanted if self._freeze(number)}
        if not self._held:
            self._stop_held_timer()
        return [number for number in wanted if number in self._held]

    def release_held(self) -> None:
        self._stop_held_timer()
        held, self._held = self._held, set()
        for number in held:
            self._settle(number)

    def release(self, appid: object) -> None:
        """Thaws one game whoever holds it, so it can answer a request to close."""
        number = game_force_close.normalize_appid(appid)
        if number is None:
            return
        self._held.discard(number)
        if self._menu == number:
            self._stop_menu_timer()
            self._menu = 0
        self._settle(number)

    def release_all(self) -> None:
        self.resume()
        self.release_held()

    def shut(self) -> None:
        """Thaws everything for good: a renewal still on its way must not freeze a game nobody would wake."""
        self._shut = True
        self.release_all()
        for number in list(self._frozen):
            self._forget(number)

    @contextmanager
    def closing(self, appid: object) -> Iterator[None]:
        """Keeps a game awake while it is asked to close, whatever a theme renews meanwhile."""
        number = game_force_close.normalize_appid(appid)
        if number is None:
            yield
            return
        self._closing.add(number)
        self.release(number)
        try:
            yield
        finally:
            self._closing.discard(number)

    def recover(self) -> int:
        """Wakes what an earlier Panel left stopped, the same processes only. How many were."""
        if self._ledger is None:
            return 0
        try:
            entries = json.loads(self._ledger.read_text())
        except (OSError, ValueError):
            return 0
        woken = 0
        for entry in entries if isinstance(entries, list) else []:
            if not (isinstance(entry, list) and len(entry) == 2 and all(type(value) is int for value in entry)):
                continue
            current = game_force_close.read_process(self._root, entry[0])
            if current is None or current.start != entry[1]:
                continue
            # Whatever its state says: a stop can still be on its way, and "Z" may be only the main thread.
            try:
                self._kill(current.pid, signal.SIGCONT)
                woken += current.state in ("T", "t")
            except OSError:
                pass
        self._write_ledger()
        return woken

    def _freeze(self, number: int) -> bool:
        if number in self._frozen and self._running(number):
            return not self._let_quit(number)
        if number in self._frozen:
            self._forget(number)
        if number in self._quitting:
            if any(self._alive(process) for process in self._quitting[number]):
                return False
            del self._quitting[number]
        if not self._stop_new(number):
            return False
        if self._breath_timer is None:
            self._breath_timer = self._schedule(BREATH_EVERY_S, self._breathe)
        self._notify("freeze", {"appid": number, "processes": len(self._frozen[number])})
        return True

    def _let_quit(self, number: int) -> bool:
        """Wakes for good a game something else, such as Steam, has asked to close."""
        if not any(asked_to_quit(process.pid, self._root) for process in self._frozen[number] if self._current(process)):
            return False
        self._held.discard(number)
        if self._menu == number:
            self._stop_menu_timer()
            self._menu = 0
        self._quitting[number] = list(self._frozen[number])
        self._settle(number)
        return True

    def _stop_new(self, number: int, table: dict[int, Process] | None = None) -> bool:
        """Stops the game's processes not stopped yet, noting them down first. Whether any is frozen."""
        known = self._frozen.setdefault(number, [])
        seen = {(process.pid, process.start) for process in known}
        for attempt in range(FREEZE_PASSES):
            found = self._find(number, self._root, None if attempt else table)
            fresh = [process for process in found if (process.pid, process.start) not in seen]
            if not fresh:
                break
            seen.update((process.pid, process.start) for process in fresh)
            known.extend(fresh)
            self._write_ledger()
            for process in fresh:
                try:
                    self._kill(process.pid, signal.SIGSTOP)
                except OSError:
                    known.remove(process)
        if not known:
            self._forget(number)
        return bool(known)

    def _running(self, number: int) -> bool:
        return any(self._alive(process) for process in self._frozen[number])

    def _alive(self, process: Process) -> bool:
        current = self._current(process)
        return current is not None and current.state != "Z"

    def _forget(self, number: int) -> list[Process]:
        """Wakes the game and drops its record."""
        processes = self._frozen.pop(number, [])
        self._signal(processes, signal.SIGCONT)
        if not self._frozen and self._breath_timer is not None:
            self._cancel(self._breath_timer)
            self._breath_timer = None
        self._write_ledger()
        return processes

    def _settle(self, number: int) -> None:
        if not number or number == self._menu or number in self._held:
            return
        if number not in self._frozen:
            return
        processes = self._forget(number)
        self._notify("thaw", {"appid": number, "processes": len(processes)})

    def _breathe(self) -> None:
        for number in list(self._frozen):
            self._let_quit(number)
        if not self._frozen:
            return
        for processes in self._frozen.values():
            self._signal(processes, signal.SIGCONT)
        self._breath_timer = self._schedule(BREATH_S, self._hold_breath)

    def _hold_breath(self) -> None:
        # Whatever was thawed meanwhile is no longer here and stays awake.
        self._breath_timer = None
        for processes in self._frozen.values():
            self._signal(processes, signal.SIGSTOP)
        # One look at the processes for every game: this runs on the plugin's event loop.
        table = game_force_close.process_table(self._root)
        for number in list(self._frozen):
            if self._running(number):
                self._stop_new(number, table)
            else:
                self._forget(number)
        if self._frozen:
            self._breath_timer = self._schedule(BREATH_EVERY_S, self._breathe)

    def _signal(self, processes: list[Process], sig: int) -> None:
        for process in processes:
            if self._current(process) is None:
                continue
            try:
                self._kill(process.pid, sig)
            except OSError:
                pass

    def _current(self, process: Process) -> Process | None:
        # A pid reused meanwhile belongs to someone else. One whose main thread ended reads "Z" with the rest alive.
        current = game_force_close.read_process(self._root, process.pid)
        return current if current is not None and current.start == process.start else None

    def _stop_menu_timer(self) -> None:
        if self._menu_timer is not None:
            self._cancel(self._menu_timer)
            self._menu_timer = None

    def _stop_held_timer(self) -> None:
        if self._held_timer is not None:
            self._cancel(self._held_timer)
            self._held_timer = None

    def _write_ledger(self) -> None:
        if self._ledger is None:
            return
        entries = [[process.pid, process.start] for processes in self._frozen.values() for process in processes]
        try:
            if entries:
                draft = self._ledger.with_suffix(".tmp")
                draft.write_text(json.dumps(entries))
                draft.replace(self._ledger)
            else:
                self._ledger.unlink(missing_ok=True)
        except OSError:
            pass

    def _notify(self, event: str, fields: dict[str, object]) -> None:
        if self._on_change is None:
            return
        try:
            self._on_change(event, fields)
        except Exception:  # noqa: BLE001
            pass


def _is_duration(ms: object) -> bool:
    return isinstance(ms, (int, float)) and not isinstance(ms, bool) and math.isfinite(ms)
