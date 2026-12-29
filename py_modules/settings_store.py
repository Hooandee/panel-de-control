import copy
import json
import threading

from json_store import SpareCopy, atomic_json_save

SPARE_PATH = "/run/panel-de-control/settings.json"
_READ_ATTEMPTS = 3


class SettingsStore:
    """Atomic JSON persistence. Merges stored values over a DEFAULTS dict so adding
    a new key never breaks an old save, and only known keys are kept."""

    def __init__(self, path):
        self._path = path
        self._spare = SpareCopy(SPARE_PATH)
        self._save_lock = threading.Lock()
        self.unsaved = False

    def load(self, defaults):
        self.missing_at_load = False
        stored = self._spare.read()
        self.unsaved = stored is not None
        try:
            stored = stored or self._read()
        except FileNotFoundError:
            self.missing_at_load = True
            return dict(defaults)
        except (OSError, ValueError):
            return dict(defaults)
        merged = dict(defaults)
        merged.update({k: v for k, v in stored.items() if k in defaults})
        return merged

    def _read(self):
        for attempt in range(1, _READ_ATTEMPTS + 1):
            try:
                with open(self._path) as handle:
                    return json.load(handle)
            except FileNotFoundError:
                raise
            except OSError:
                if attempt == _READ_ATTEMPTS:
                    raise

    def save(self, data):
        with self._save_lock:
            atomic_json_save(self._path, copy.deepcopy(data))
            self.unsaved = False
            self._spare.clear()

    def save_or_keep(self, data):
        """For what is already in force: a disk that takes nothing does not undo it. False: still to be saved."""
        try:
            self.save(data)
        except OSError:
            self.unsaved = True
            self._spare.write(copy.deepcopy(data))
        return not self.unsaved
