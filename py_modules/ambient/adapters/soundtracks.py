from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from collections import OrderedDict
from pathlib import Path

from pdc_platform.user_session import spawn_for_home

from ..core.jingles import rom_title, title_keys, tokens

LIMIT = 500_000_000
APP = re.compile(r"[1-9][0-9]{0,9}")
VIDEO = re.compile(r"[A-Za-z0-9_-]{11}")
TOOL = str(Path(__file__).with_name("youtube_tool.py"))
NON_GAME = re.compile(r"(?:launchers?|\.appimage|\.exe|battle\.net|chiaki-ng)$", re.I)


def matches_game(game, words):
    parts = game.split()
    for i, word in enumerate(words):
        if word != parts[0]:
            continue
        end = i + len(parts)
        if words[i:end] != parts:
            # Paired editions can share one soundtrack, e.g. Pokémon Red & Blue.
            if len(parts) < 2 or words[i:end - 1] != parts[:-1] or words[end:end + 2] != ["and", parts[-1]]:
                continue
            end += 2
        if end == len(words) or not words[end].isdigit():
            return True
    return False


def candidates(name, rows):
    game = title_keys(name)[1]
    matches = {}
    for row in rows:
        title = str(row.get("title") or "")[:180]
        video = str(row.get("id"))
        seconds = row.get("duration")
        if not VIDEO.fullmatch(video) or not isinstance(seconds, (float, int)) or not 25 <= seconds <= 900:
            continue
        words = tokens(title)
        if game and (not matches_game(game, words) or
                     set(words).intersection(("trailer", "cover", "remix", "gameplay", "walkthrough", "reaction", "extended"))):
            continue
        score = sum(w in words for w in ("ost", "soundtrack", "theme", "opening", "intro"))
        score += int(bool(score) and "official" in words)
        score += 3 * sum(w in words for w in ("main", "title", "menu", "overture"))
        if not game or score:
            matches[video] = {"id": video, "title": title, "score": score}
    return sorted(matches.values(), key=lambda item: -item["score"])


class Soundtracks:
    def __init__(self, cache, home, report=None):
        self.root = Path(cache) / "soundtracks"
        self.home = home
        self.report = report
        self.lock = threading.RLock()
        self.queue = OrderedDict()
        self.active = ""
        self.manual = ""
        self.failed = {}
        self.failures = 0
        self.error = ""
        self.worker = None
        self.cancel = threading.Event()
        self.paused = True
        self.search_cancel = threading.Event()
        self.retry_after = 0.0

    def path(self, appid):
        if not isinstance(appid, str) or not APP.fullmatch(appid):
            return None
        path = self.root / f"{appid}.m4a"
        return str(path) if path.is_file() and not path.is_symlink() and not self.root.is_symlink() else None

    def status(self):
        with self.lock:
            files = {f.stem: f.stat().st_size for f in self.root.glob("*.m4a") if self.path(f.stem)}
            return {"files": files, "current": self.active, "pending": len(self.queue),
                    "failed": list(self.failed), "error": self.error, "limit": LIMIT}

    def stop(self, *, resume=False):
        with self.lock:
            self.paused = True
            if resume and self.active and self.manual and not self.cancel.is_set():
                self.queue.setdefault(self.active, (self.active, self.manual))
            self.cancel.set()
            self.search_cancel.set()
            if resume:
                self._keep_manual()
            else:
                self.queue.clear()

    def _keep_manual(self):
        self.queue = OrderedDict((key, job) for key, job in self.queue.items() if job[1])

    def sync(self, games, paused):
        with self.lock:
            if paused:
                self.stop(resume=True)
                return
            if self.paused:
                self.search_cancel = threading.Event()
            self.paused = False
            self._keep_manual()
            for appid, name in games.items():
                self.enqueue(appid, name)
            if self.active and self.active not in games and not self.manual:
                self.cancel.set()
            self._start()

    def _start(self):
        if not self.paused and self.queue and self.worker is None:
            self.worker = threading.Thread(target=self._work, daemon=True, name="ambient-ost")
            self.worker.start()

    def pending(self, appid):
        with self.lock:
            return self.active == appid or appid in self.queue

    def _auto_title(self, appid, name):
        if self.paused or time.monotonic() < max(self.retry_after, self.failed.get(appid, 0)):
            return None
        if self.active == appid and not self.cancel.is_set():
            return None
        title = name.strip()[:120]
        if int(appid) >= 2**31:
            title = rom_title(title)
        if not title or title == appid or NON_GAME.search(title):
            return None
        if self.path(appid) or (self.root / f"{appid}.skip").exists():
            return None
        return title

    def enqueue(self, appid, name, video="", first=False):
        with self.lock:
            if not isinstance(appid, str) or not APP.fullmatch(appid) or not isinstance(name, str):
                return
            if not isinstance(video, str) or (video and not VIDEO.fullmatch(video)):
                return
            if video:
                if appid == self.active:
                    self.cancel.set()
                self.queue[appid] = (appid, video)
            else:
                title = self._auto_title(appid, name)
                if not title:
                    return
                self.queue.setdefault(appid, (title, ""))
            if first or video:
                self.queue.move_to_end(appid, last=False)
            self._start()

    def remove(self, appid):
        with self.lock:
            if not isinstance(appid, str) or not APP.fullmatch(appid):
                return
            if self.active == appid:
                self.cancel.set()
            self.queue.pop(appid, None)
            if self.path(appid):
                (self.root / f"{appid}.m4a").unlink()
                (self.root / f"{appid}.skip").touch(exist_ok=False)
            self.retry_after = 0
            self.error = ""
            self.failed.pop(appid, None)

    def _run(self, args, output, cancel):
        spawn = spawn_for_home(self.home, ["/usr/bin/python3", "-I", TOOL, *args])
        if not spawn or cancel.is_set():
            raise RuntimeError("unavailable")
        command, options = spawn
        options["env"] = {"HOME": self.home, "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
        with subprocess.Popen(command, **options, cwd=self.home, start_new_session=True,
                              stdout=output, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL) as proc:
            deadline = time.monotonic() + 150
            while proc.poll() is None:
                if cancel.wait(0.25) or time.monotonic() > deadline:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    raise RuntimeError("cancelled")
            if proc.returncode:
                raise RuntimeError("unavailable")

    def search(self, query, game="", cancel=None):
        with tempfile.TemporaryFile() as output:
            self._run(["--flat-playlist", "--print", "%(.{id,title,duration})j", "--", f"ytsearch8:{query}"],
                      output, cancel or self.search_cancel)
            output.seek(0)
            return candidates(game, [json.loads(line) for line in output.read(128 * 1024).splitlines()])

    def _download(self, appid, name, video, cancel):
        if self.root.is_symlink():
            return "unavailable"
        self.root.mkdir(parents=True, exist_ok=True)
        files = self.status()["files"]
        remaining = LIMIT - sum(files.values()) + files.get(appid, 0)
        if remaining < 500_000 or shutil.disk_usage(self.root).free < 512 * 1024**2:
            return "full"
        if not video:
            rows = self.search(f"{name} OST main theme", name, cancel)
            if not rows:
                return "missing"
            video = rows[0]["id"]
        with tempfile.NamedTemporaryFile(dir=self.root, delete=False) as out:
            try:
                self._run(["--max-filesize", "16M", "--fixup", "never", "-f", "140/bestaudio[ext=m4a][abr<=150]",
                           "-o", "-", "--", f"https://www.youtube.com/watch?v={video}"], out, cancel)
                size = out.tell()
                out.seek(4)
                if not 1024 < size <= 16 * 1024**2 or out.read(4) != b"ftyp":
                    return "unavailable"
                if size > remaining:
                    return "full"
                with self.lock:
                    if not cancel.is_set():
                        os.replace(out.name, self.root / f"{appid}.m4a")
                        (self.root / f"{appid}.skip").unlink(missing_ok=True)
                return ""
            finally:
                Path(out.name).unlink(missing_ok=True)

    def _work(self):
        while True:
            with self.lock:
                if self.paused or not self.queue:
                    self.worker = None
                    return
                appid, (name, video) = self.queue.popitem(last=False)
                self.active = appid
                self.manual = video
                self.cancel = threading.Event()
            try:
                error = self._download(appid, name, video, self.cancel)
            except Exception:
                error = "unavailable"
            with self.lock:
                self.active = ""
                if self.cancel.is_set():
                    continue
                self.error = error
                self.failures = self.failures + 1 if error == "unavailable" else 0
                if error:
                    self.failed[appid] = time.monotonic() + 3600
                    if error == "full" or self.failures >= 3:
                        self.retry_after = time.monotonic() + 600
                        self._keep_manual()
                else:
                    self.retry_after = 0
                    self.failed.pop(appid, None)
            if self.report:
                self.report("soundtrack", error or "downloaded")
