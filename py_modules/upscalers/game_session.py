"""One record per game session: its duration and the injections active when it started.

An outcome (short/normal) is only claimed for sessions whose start Panel observed as a launch; a game already running
when Panel loaded, or a context set by a profile editor, is "attached" with no outcome.
"""

import threading
import time

from . import proton_runtime

SHORT_SESSION_S = 90
PROBE_DELAYS_S = (5, 20)
LAST_PROBE_EVERY_S = 120
MAX_PROCESS_NAMES = 10
_QUIET = frozenset({"reaper", "bwrap", "pv-adverb", "pressure-vessel", "wineserver", "services.exe", "winedevice.exe",
                    "plugplay.exe", "svchost.exe", "rpcss.exe", "conhost.exe", "explorer.exe", "tabtip.exe", "steam.exe",
                    "steamwebhelper.exe", "start.exe", "wine", "wine64", "wine-preloader", "wine64-preloader",
                    # Launcher browser processes can otherwise crowd out the game's executable.
                    "crbrowsermain", "crgpumain", "crrenderermain", "crutilitymain", "network.crutili"})


def process_summary(table, appid, game_tree):
    """Whether Steam's reaper for the game exists and which non-infrastructure processes sit under it."""
    from game_force_close import is_reaper_for, normalize_appid
    number = normalize_appid(appid)
    if number is None:
        return {"reaper": False, "processes": 0, "names": []}
    tree = game_tree(table, number)
    reaper = any(is_reaper_for(process, number) for process in tree)
    names = []
    for process in tree:
        name = process.name[:32]
        if name not in _QUIET and name not in names and len(names) < MAX_PROCESS_NAMES:
            names.append(name)
    result = {"reaper": reaper, "processes": len(tree), "names": names}
    for process in tree:
        if process.name in ("python3", "python", "reaper"):
            runtime = proton_runtime.from_command(process.argv)
            if runtime:
                result["proton"] = runtime
                break
    return result


def runtime_signal(record: dict) -> str | None:
    injections = record.get("injections")
    if record.get("ended_by") != "game_stopped" or not isinstance(injections, dict) or not injections:
        return None
    runtime = record.get("mako_runtime")
    mako = injections.get("mako")
    if isinstance(mako, dict) and not (mako.get("spatial") or mako.get("fg")):
        if len(injections) == 1:
            return None
        mako = None
    if isinstance(mako, dict) and isinstance(runtime, dict) and runtime.get("observed") is True:
        if runtime.get("error") == "mako_runtime_error":
            return "mako_error"
        if mako.get("spatial") and runtime.get("scaling_active") is False:
            if runtime.get("scaling_inactive_reason") == "gamescope-presentation-target-no-headroom":
                return "mako_no_headroom"
            return "mako_scaling_inactive"
    probes = record.get("process")
    if record.get("outcome") == "short" and isinstance(probes, list) and any(
        isinstance(p, dict) and p.get("names") for p in probes
    ):
        return "scaler_short_session"
    log = record.get("lsfg_log")
    log = log if isinstance(log, dict) else {}
    # Mako only scales here and Lossless generates: its log is the one that tells whether frames could be generated.
    if isinstance(mako, dict) and not mako.get("fg") and "lossless" in injections and log.get("status") in ("observed", "no_new_lines"):
        return "lsfg_profile_seen" if log.get("profile_selected") else "lsfg_profile_unseen"
    if isinstance(mako, dict) and isinstance(runtime, dict):
        if runtime.get("observed") is False:
            last = runtime.get("last_run") or {}
            if mako.get("fg") and last.get("this_session") and last.get("role") == "frame-generation":
                if last.get("error"):
                    return "mako_error"
                if type(last.get("active")) is bool:
                    return "mako_active" if last["active"] else "mako_inactive"
            return "mako_unobserved"
        if runtime.get("observed") is True and mako.get("fg") and isinstance(runtime.get("active"), bool):
            return "mako_active" if runtime["active"] else "mako_inactive"
    if "lossless" in injections and log.get("status") == "observed":
        return "lsfg_profile_seen" if log.get("profile_selected") else "lsfg_profile_unseen"
    return None


class GameSessions:
    def __init__(self, *, injections, runtime, probe, emit, submit, submit_later,
                 on_start=None, on_launch=None, log_cursor=None, log_window=None, resolve=None, clock=time.monotonic, wall=time.time):
        self._injections = injections
        self._runtime = runtime
        self._probe = probe
        self._emit = emit
        self._submit = submit
        self._submit_later = submit_later
        self._on_start = on_start
        self._on_launch = on_launch
        self._log_cursor = log_cursor
        self._log_window = log_window
        self._resolve = resolve
        self._clock = clock
        self._wall = wall
        self._lock = threading.Lock()
        self._session = None

    def transition(self, previous, current, launch=False, *, signal=None):
        if previous == current:
            return
        now = self._clock()
        wall_ms = self._wall() * 1000
        live = self._live(current) if current is not None else None
        cursor = self._cursor(live) if live is not None else None
        with self._lock:
            ended, self._session = self._session, None
            started = None
            if current is not None:
                started = self._session = {
                    "appid": str(current), "live": live, "started": now, "start": "launch" if launch else "attached",
                    "injections": None, "reason": "not_captured", "probes": [], "timers": [],
                    "log_start": cursor, "start_ms": wall_ms, "signal": signal}
        if ended is not None:
            ended["end_ms"] = wall_ms
            ended["log_end"] = self._cursor(ended["live"])
            self._cancel(ended)
            ended["ended"], ended["ended_by"] = now, "game_stopped" if current is None else "context_change"
            self._submit(lambda: self._finish(ended))
        if started is not None:
            if self._on_start is not None:
                try:
                    self._on_start(started["appid"])
                except Exception:  # noqa: BLE001 — a restart hint never breaks tracking
                    pass
            if launch and self._on_launch is not None:
                self._submit(lambda: self._launch(started))
            self._submit(lambda: self._capture(started))
            for delay in PROBE_DELAYS_S:
                timer = self._submit_later(delay, lambda delay=delay: self._sample(started, delay))
                started["timers"].append(timer)

    def _launch(self, session):
        with self._lock:
            if self._session is not session:
                return
        self._on_launch(session["appid"])

    def close(self):
        """Emit the open session without blocking: plugin unload must not lose it nor wait for probes."""
        with self._lock:
            ended, self._session = self._session, None
        if ended is None:
            return
        self._cancel(ended)
        ended["ended"], ended["ended_by"] = self._clock(), "plugin_unload"
        self._emit(self._record(ended, "not_collected"))

    @staticmethod
    def _cancel(session):
        for timer in (*session["timers"], session.get("last_timer")):
            cancel = getattr(timer, "cancel", None)
            if cancel is not None:
                cancel()

    def _live(self, appid):
        """The appid Steam runs the game under: a shortcut's sessions arrive under its name."""
        try:
            return str(self._resolve(str(appid))) if self._resolve is not None else str(appid)
        except Exception:  # noqa: BLE001 — logging cannot interrupt a session
            return str(appid)

    def _cursor(self, live):
        try:
            return self._log_cursor(live) if self._log_cursor is not None else None
        except Exception:  # noqa: BLE001 — logging cannot interrupt a session
            return None

    def _capture(self, session):
        try:
            found = self._injections(session["appid"])
        except Exception as error:  # noqa: BLE001 — a missing snapshot must not hide the session itself
            session["injections"], session["reason"] = None, "error:" + type(error).__name__
            return
        if found is None:
            session["injections"], session["reason"] = None, "service_unavailable"
        else:
            session["injections"], session["reason"] = found, None

    def _probe_at(self, session, label):
        if session["live"].startswith("ns:"):
            # A game already running when Panel starts comes before the service that knows its appid.
            session["live"] = self._live(session["appid"])
        try:
            sample = self._probe(session["live"])
        except Exception as error:  # noqa: BLE001
            sample = {"error": type(error).__name__}
        if session["live"] != session["appid"] and sample.get("names"):
            # Under a shortcut there may only be its launcher, and `names` is taken as proof that the game itself ran.
            sample = {**sample, "names": [], "shortcut_names": sample["names"]}
        return {"at": label} | sample

    def _sample(self, session, delay):
        with self._lock:
            if self._session is not session:
                return
        session["probes"].append(self._probe_at(session, delay))
        if delay == PROBE_DELAYS_S[-1]:
            self._schedule_last(session)

    def _schedule_last(self, session):
        with self._lock:
            if self._session is session:
                session["last_timer"] = self._submit_later(LAST_PROBE_EVERY_S, lambda: self._sample_last(session))

    def _sample_last(self, session):
        with self._lock:
            if self._session is not session:
                return
        session["last"] = self._probe_at(session, round(self._clock() - session["started"]))
        self._schedule_last(session)

    def _finish(self, session):
        if not session["probes"]:
            session["probes"].append(self._probe_at(session, "finish"))
        try:
            runtime = self._runtime(session["appid"])
            # A queued finish can run after the same game has already relaunched.
            last = runtime.get("last_run") or {}
            updated = last.get("updated_unix_ms")
            if (last.get("writer_lock") == "released" and type(updated) in (float, int)
                    and session["start_ms"] <= updated < session["end_ms"]):
                runtime = {**runtime, "last_run": {**last, "this_session": True}}
        except Exception as error:  # noqa: BLE001
            runtime = {"error": type(error).__name__}
        record = self._record(session, runtime)
        self._emit(record)
        if session["signal"] and (signal := runtime_signal(record)):
            session["signal"](signal)

    def _record(self, session, runtime):
        seconds = round(session["ended"] - session["started"], 1)
        record = {
            "appid": session["appid"], "seconds": seconds, "start": session["start"],
            "ended_by": session["ended_by"],
            "injections": session["injections"], "process": session["probes"] or "not_sampled",
            "mako_runtime": runtime,
        }
        if session.get("last"):
            record["process_last"] = session["last"]
        if session["injections"] is None:
            record["injections_reason"] = session["reason"]
        if self._log_window is not None:
            try:
                record["lsfg_log"] = (
                    {"status": "not_collected_on_unload"} if session["ended_by"] == "plugin_unload"
                    else self._log_window(session["live"], session["log_start"], session["log_end"])
                )
            except Exception as error:  # noqa: BLE001
                record["lsfg_log"] = {"status": "error:" + type(error).__name__}
        if session["start"] == "launch":
            record["outcome"] = "short" if seconds < SHORT_SESSION_S else "normal"
        return record
