"""Whether the sound server announced a change, so a steady output needs no polling."""

import contextlib
import subprocess
import threading

# "client" is left out: every pactl call is one, Panel's own included.
_OBJECTS = (" on sink ", " on sink-input ", " on server ", " on card ")


class AudioChanges:
    def __init__(self, spawn):
        self._spawn = spawn
        self._proc = None
        self._stops = 0
        self._lock = threading.Lock()
        self._changed = threading.Event()

    def pending(self) -> bool:
        """True after a change, and whenever nothing was listening for one."""
        if self._proc is None or self._proc.poll() is not None:
            self._listen()
            return True
        if not self._changed.is_set():
            return False
        self._changed.clear()
        return True

    def stop(self) -> None:
        with self._lock:
            self._stops += 1
            proc, self._proc = self._proc, None
        self._end(proc)

    def _listen(self) -> None:
        self._changed.clear()
        stops, proc = self._stops, None
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            proc = self._spawn(["pactl", "subscribe"])
        with self._lock:
            stopped = stops != self._stops
            self._proc = None if stopped else proc
        if stopped:
            self._end(proc)
        elif proc is not None:
            threading.Thread(target=self._read, args=(proc,), name="audio-changes", daemon=True).start()

    @staticmethod
    def _end(proc) -> None:
        if proc is not None:
            with contextlib.suppress(OSError):
                proc.terminate()

    def _read(self, proc) -> None:
        for line in proc.stdout:
            if any(name in line for name in _OBJECTS):
                self._changed.set()
        proc.wait()
