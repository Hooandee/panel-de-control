"""Several callers asking for the same expensive reading at once share one."""

import copy
import threading


class SharedReading:
    def __init__(self, read):
        self._read = read
        self._turn = threading.Condition()
        self._running = False
        self._started = 0
        self._latest = (0, None)

    def __call__(self):
        """Never a reading already under way: it may have missed what the caller has just changed."""
        with self._turn:
            wanted = self._started + 1
            while self._running and self._latest[0] < wanted:
                self._turn.wait()
            if self._latest[0] >= wanted:
                return copy.deepcopy(self._latest[1])
            self._started += 1
            latest, self._running = self._latest, True
            started = self._started
        try:
            latest = (started, self._read())
        finally:
            with self._turn:
                self._running, self._latest = False, latest
                self._turn.notify_all()
        return copy.deepcopy(latest[1])
