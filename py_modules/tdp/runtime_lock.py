import json
import os

from json_store import record_check


class RuntimeSafetyLock:
    def __init__(self, path: str | None = None) -> None:
        self._path = path
        self.signed = False

    def exists(self) -> bool:
        return bool(self._path) and os.path.exists(self._path)

    def load(self) -> str | None:
        if not self._path:
            return None
        try:
            with open(self._path, encoding="utf-8") as handle:
                detail = handle.read(4096).strip()
        except OSError:
            return None
        except ValueError:
            return "damaged"
        return detail or None

    def persist(self, detail: str) -> bool:
        if not self._path:
            return True
        directory = os.path.dirname(self._path)
        temporary = f"{self._path}.tmp-{os.getpid()}"
        try:
            os.makedirs(directory, mode=0o700, exist_ok=True)
            with open(temporary, "w", encoding="utf-8") as handle:
                handle.write(str(detail)[:4096])
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self._path)
            return True
        except OSError:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            return False

    def load_payload(self) -> dict | None:
        detail = self.load()
        if detail is None:
            return None
        try:
            payload = json.loads(detail)
        except (TypeError, ValueError):
            state = "damaged" if detail.startswith("{") else detail
            return {"state": state, "detail": state}
        if not isinstance(payload, dict) or not isinstance(payload.get("state"), str):
            return {"state": detail, "detail": detail}
        check = payload.pop("check", None)
        self.signed = check is not None
        if self.signed and check != record_check(payload):
            return {"state": "damaged", "detail": "damaged"}
        return payload

    def load_copy(self) -> dict | None:
        """The power a backend found. Damaged it counts for nothing: Panel remembers that power too."""
        payload = self.load_payload()
        if payload is None or payload["state"] != "damaged":
            return payload
        self.clear()
        return None

    def persist_payload(self, payload: dict) -> bool:
        try:
            encoded = json.dumps({**payload, "check": record_check(payload)}, sort_keys=True, separators=(",", ":"))
        except (TypeError, ValueError):
            return False
        return self.persist(encoded)

    def clear(self) -> bool:
        if not self._path:
            return True
        try:
            os.unlink(self._path)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            return False
