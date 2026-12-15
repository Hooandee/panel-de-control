"""A logind delay inhibitor: lets an accessory finish its last write before the machine sleeps.

logind waits for delay inhibitors at most InhibitDelayMaxSec (5 s on SteamOS), so `before_sleep`
must return well within that.
"""

import threading
from collections.abc import Callable

from jeepney import DBusAddress, MatchRule, new_method_call
from jeepney.bus_messages import message_bus
from jeepney.io.blocking import DBusConnection, open_dbus_connection
from jeepney.wrappers import unwrap_msg

_LOGIN1 = DBusAddress("/org/freedesktop/login1", bus_name="org.freedesktop.login1",
                      interface="org.freedesktop.login1.Manager")
_SIGNAL = dict(type="signal", interface="org.freedesktop.login1.Manager", member="PrepareForSleep",
               path="/org/freedesktop/login1")
# The bus matches the well-known sender; signals arrive from logind's unique name (":1.x"), so the
# local filter must not compare the sender or it never fires and every suspend waits out the delay.
BUS_RULE = MatchRule(sender="org.freedesktop.login1", **_SIGNAL)
LOCAL_RULE = MatchRule(**_SIGNAL)


def _system_bus() -> DBusConnection:
    return open_dbus_connection(bus="SYSTEM", enable_fds=True)


class SleepDelay:
    def __init__(self, who: str, why: str, before_sleep: Callable[[], object], after_wake: Callable[[], object],
                 log: Callable[..., None], bus_factory: Callable[[], DBusConnection] = _system_bus):
        self._who, self._why = who, why
        self._before_sleep, self._after_wake, self._log = before_sleep, after_wake, log
        self._bus_factory = bus_factory
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name=f"sleep-delay-{self._who}", daemon=True)
            self._thread.start()

    def stop(self, timeout: float = 3.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout)
            self._thread = None

    def _inhibit(self, conn: DBusConnection):
        reply = conn.send_and_get_reply(new_method_call(_LOGIN1, "Inhibit", "ssss",
                                                        ("sleep", self._who, self._why, "delay")), timeout=5)
        return unwrap_msg(reply)[0]

    def _run(self) -> None:
        self._failures = 0
        while not self._stop.is_set():
            try:
                self._session()
            except Exception as error:  # noqa: BLE001 - a broken bus must not take the plugin down
                self._failures += 1
                self._log("WARNING", "sleep_delay_failed", error=repr(error)[:160], failures=self._failures)
                # Reconnect: without the inhibitor the accessory loses its last write before every sleep.
                self._stop.wait(min(300.0, 5.0 * 2 ** min(self._failures - 1, 6)))

    def _session(self) -> None:
        conn = self._bus_factory()
        lock = None
        try:
            # The filter goes in before the inhibitor, so a sleep that starts right away is not missed.
            with conn.filter(LOCAL_RULE) as queue:
                unwrap_msg(conn.send_and_get_reply(message_bus.AddMatch(BUS_RULE), timeout=5))
                lock = self._inhibit(conn)
                self._failures = 0
                while not self._stop.is_set():
                    try:
                        signal = conn.recv_until_filtered(queue, timeout=1.0)
                    except TimeoutError:
                        continue
                    if signal.body and signal.body[0]:
                        self._hook(self._before_sleep)
                        if lock is not None:
                            lock.close()
                            lock = None
                    else:
                        if lock is None:
                            lock = self._inhibit(conn)
                        self._hook(self._after_wake)
        finally:
            if lock is not None:
                lock.close()
            conn.close()

    def _hook(self, fn: Callable[[], object]) -> None:
        try:
            fn()
        except Exception as error:  # noqa: BLE001 - never keep the machine awake over a hook bug
            self._log("WARNING", "sleep_delay_hook_failed", error=repr(error)[:160])
