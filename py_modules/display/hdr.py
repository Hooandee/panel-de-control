"""HDR output on/off via gamescope's `hdr_enabled` convar. The `supported` gate lives in
main (device.hdr AND the color backend's gamescope probe). On/off is all we expose:
HDR content scans out directly, so its color can't be tuned from here. Never raises."""

import re
import subprocess
import time

from pdc_platform.user_session import find_session, session_command
from user_session import x11_displays


class HdrBackend:
    """Toggles gamescope HDR. `runner(args) -> (rc, stdout)` is the shared gamescopectl
    runner (injected for testing)."""

    def __init__(self, runner):
        self._run = runner
        self._owner_pid = None
        self._pending_pid = None
        self.last_transition = None

    @staticmethod
    def feedback():
        session = find_session()
        displays = x11_displays() or [":0"]
        for display in displays:
            cmd, env, identity = session_command(session, [
                "xprop", "-display", display, "-root", "GAMESCOPE_PID", "GAMESCOPE_HDR_OUTPUT_FEEDBACK",
            ])
            if not cmd:
                return None
            try:
                result = subprocess.run(cmd, env=env, capture_output=True, text=True,
                                        timeout=1 / len(displays), **identity)
            except (OSError, subprocess.SubprocessError):
                continue
            pid = re.search(r"^GAMESCOPE_PID\(CARDINAL\) = ([1-9]\d*)$", result.stdout, re.M)
            hdr = re.search(r"^GAMESCOPE_HDR_OUTPUT_FEEDBACK\(CARDINAL\) = ([01])$", result.stdout, re.M)
            if result.returncode == 0 and pid and hdr:
                return int(pid[1]), hdr[1] == "1"
        return None

    @property
    def restore_pending(self):
        return self._owner_pid is not None or self._pending_pid is not None

    def reconcile(self, enabled, *, explicit=False, temporary=False):
        """Only undo an automatic switch in the same Gamescope session."""
        if not enabled and not explicit and not self.restore_pending:
            return None
        before = self.feedback()
        if enabled and temporary and not before:
            self.last_transition = {"requested": True, "result": "baseline_unavailable"}
            return False
        if before and before[0] != self._owner_pid:
            self._owner_pid = None
        if before and self._pending_pid is not None:
            # On exit, cancel the pending write even if scanout is still SDR.
            if before[0] == self._pending_pid and (before[1] or not enabled):
                self._owner_pid = self._pending_pid
            self._pending_pid = None
        if not enabled and not explicit and (not before or self._owner_pid is None):
            self.last_transition = {"requested": False, "result": "session_unconfirmed",
                                    "observed": before and before[1]}
            return None
        ok = self.set_enabled(enabled)
        after = None
        if ok and before:
            self._run(["debug_force_repaint"])
            for attempt in range(5):
                after = self.feedback()
                if after and (after[0] != before[0] or after[1] == enabled):
                    break
                if attempt < 4:
                    time.sleep(0.05)
            ok = after == (before[0], enabled)
            if ok and enabled and temporary and not before[1]:
                self._owner_pid = before[0]
            elif enabled and temporary and not before[1] and after is None:
                # The write succeeded but the output disappeared during the mode switch.
                self._pending_pid = before[0]
            elif enabled and temporary and not before[1] and after == before:
                # Cancel an unconfirmed request before a later scanout can pick it up.
                self.set_enabled(False)
                self._owner_pid = None
        if ok and (not enabled or not temporary):
            self._owner_pid = None
            self._pending_pid = None
        self.last_transition = {"requested": enabled, "ok": ok, "observed": after and after[1],
                                "previous": before and before[1], "owned": self._owner_pid is not None,
                                "pending": self._pending_pid is not None}
        return ok

    def set_enabled(self, on):
        rc, _ = self._run(["hdr_enabled", "1" if on else "0"])
        return rc == 0
