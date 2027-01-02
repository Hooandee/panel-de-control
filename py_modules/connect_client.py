"""The only place that talks to Connect. The rest of Panel de Control asks for a link, an answer or a file, and never
sees addresses, sessions or HTTP."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import threading
import time
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import Request

from json_store import atomic_json_save
from theme_keeps import Answer
from theme_transport import _default_opener, _header

_TIMEOUT_SECONDS = 10.0
# Waiting long for an address that is cut off only delays the other one.
_CONNECT_SECONDS = 5.0
_PROBE_SECONDS = 4.0
_STAY_SECONDS = 15 * 60
_DOWNLOAD_SECONDS = 60.0
_AGENT = "Panel-de-Control/1 (Linux)"
_CHUNK_BYTES = 64 * 1024
_MAX_ANSWER_BYTES = 4096
_DEFAULT_RETRY_SECONDS = 10
_MAX_RETRY_SECONDS = 24 * 60 * 60
_TOKEN = re.compile(r"^[0-9a-f]{64}$")
_ACCESS = frozenset({"granted", "none", "relink", "unverified"})
_REFERENCE = re.compile(r"^[0-9a-f]{16}(?=-|$)")
_REFUSALS = frozenset(
    {"denied", "expired", "no_access", "relink", "unverified", "not_found", "unlinked", "too_many_requests", "daily_limit"}
)


class ConnectError(Exception):
    """`code` is one of the refusals above, `offline`, `unavailable` or `mismatch`. `reference` finds the request in Connect's log."""

    def __init__(self, code: str, retry_after: int | None = None, reference: str | None = None):
        super().__init__(code)
        self.reference = reference
        self.code = code
        self.retry_after = retry_after


@dataclass(frozen=True, slots=True)
class LinkCode:
    user_code: str
    url: str
    expires_in: int
    interval: int
    device_code: str = field(repr=False)


def _is_token(value: object) -> bool:
    return isinstance(value, str) and _TOKEN.fullmatch(value) is not None


@dataclass(frozen=True, slots=True)
class Sessions:
    """The one in use and those Connect still has to hear are over."""

    token: str | None = field(default=None, repr=False)
    closing: tuple[str, ...] = field(default=(), repr=False)

    def with_closing(self, token: str | None) -> tuple[str, ...]:
        return self.closing if token is None or token in self.closing else (*self.closing, token)


def _builds(value: object) -> tuple[str, ...]:
    return tuple(build for build in value if isinstance(build, str)) if isinstance(value, list) else ()


def _origin(address: str) -> str:
    base = urlsplit(address)
    if base.scheme != "https" or not base.hostname or base.path.strip("/") or base.query or base.fragment:
        raise ValueError("Connect address must be an HTTPS origin")
    return f"https://{base.netloc}"


class ConnectClient:
    """`second` is another way in to the same Connect, for networks that cut off the first one."""

    def __init__(
        self,
        base_url: str,
        session_path: str | Path,
        *,
        second: str | None = None,
        opener: Any | None = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._origins = (_origin(base_url), *((_origin(second),) if second else ()))
        self._second_until: float | None = None
        self._session_path = Path(session_path)
        self._opener = opener if opener is not None else _default_opener()
        self._clock = clock
        self._lock = threading.Lock()
        self._closing = threading.Lock()
        self._answered = threading.local()

    @property
    def linked(self) -> bool:
        try:
            return self._session() is not None
        except OSError:
            return False

    @property
    def unlinked(self) -> bool:
        """Only when there is surely no session: one that cannot be read right now is not one that is gone."""
        try:
            return self._session() is None
        except OSError:
            return False

    @property
    def reference(self) -> str | None:
        """Finds in Connect's log the last request made from this thread."""
        return getattr(self._answered, "reference", None)

    def start_link(self, device_name: str) -> LinkCode:
        answer = self._ask("POST", "/v1/links", body={"name": device_name}, token=self._session())
        try:
            link = LinkCode(
                user_code=str(answer["userCode"]),
                url=str(answer["url"]),
                expires_in=int(answer["expiresIn"]),
                interval=max(1, int(answer["interval"])),
                device_code=str(answer["deviceCode"]),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise ConnectError("unavailable") from error
        if not link.url.startswith(tuple(f"{origin}/" for origin in self._origins)):
            raise ConnectError("unavailable")
        return replace(link, url=self._for_phone(link.url))

    def _for_phone(self, url: str) -> str:
        """The phone may be on a network that cuts off the first address while this console is not: the second serves both."""
        first, second = self._origins[0], self._origins[-1]
        if first == second or not url.startswith(f"{first}/"):
            return url
        try:
            request = Request(f"{second}/link", headers={"User-Agent": _AGENT})
            request.total_timeout = _PROBE_SECONDS
            with closing(self._opener.open(request, timeout=_PROBE_SECONDS)) as page:
                reached = int(getattr(page, "status", 0)) == 200
        except (OSError, http.client.HTTPException):
            reached = False
        return second + url[len(first):] if reached else url

    def finish_link(self, link: LinkCode, wanted: Callable[[], bool] = lambda: True) -> bool:
        """False while the person has not answered on their phone, or when this console stopped waiting for it."""
        answer = self._ask("POST", "/v1/links/token", body={"deviceCode": link.device_code})
        if answer.get("status") == "waiting":
            return False
        token = answer.get("token")
        if not isinstance(token, str) or _TOKEN.fullmatch(token) is None:
            raise ConnectError("unavailable")
        with self._lock:
            sessions = self._read_sessions()
            kept = wanted()
            if kept:
                previous = sessions.token if sessions.token != token else None
                self._write_sessions(Sessions(token, sessions.with_closing(previous)))
            elif sessions.token != token:
                self._write_sessions(Sessions(sessions.token, sessions.with_closing(token)))
        self.close_pending()
        return kept

    def end_link(self, link: LinkCode, reason: str) -> None:
        """Tells why this console stopped waiting. Nobody waits for it, and a Connect that cannot be reached changes nothing."""
        try:
            self._send("POST", "/v1/links/end", body={"deviceCode": link.device_code, "reason": reason}).close()
        except ConnectError:
            pass

    def access(self, product: str) -> Answer:
        answer = self._ask("GET", f"/v1/access?product={quote(product, safe='')}", token=self._require_session())
        access = answer.get("access")
        if access not in _ACCESS:
            raise ConnectError("unavailable")
        version = answer.get("version")
        return Answer(
            access=access,
            installed=str(answer.get("installed", "unknown")),
            version=version if isinstance(version, str) else None,
            theirs=_builds(answer.get("theirs")),
            lost=_builds(answer.get("lost")),
        )

    def download(
        self, product: str, version: str, platform: str, destination: str | Path, *, size: int, sha256: str
    ) -> None:
        """Leaves `destination` only when it is exactly the published build; the caller owns its folder."""
        path = "/v1/builds/" + "/".join(quote(part, safe="") for part in (product, version, platform))
        deadline = self._clock() + _DOWNLOAD_SECONDS
        target = Path(destination)
        digest = hashlib.sha256()
        received = 0
        verified = False
        try:
            with closing(self._send("GET", path, token=self._require_session())) as response, open(target, "wb") as stream:
                while block := self._read(response, min(_CHUNK_BYTES, size - received + 1)):
                    received += len(block)
                    if received > size:
                        raise ConnectError("mismatch")
                    if self._clock() > deadline:
                        raise ConnectError("offline")
                    digest.update(block)
                    stream.write(block)
                stream.flush()
                os.fsync(stream.fileno())
            if received < size:
                raise ConnectError("offline")
            if digest.hexdigest() != sha256:
                raise ConnectError("mismatch")
            verified = True
        finally:
            if not verified:
                target.unlink(missing_ok=True)

    def unlink(self) -> None:
        """Done for this console at once, even offline; Connect hears about it as soon as it can be reached."""
        with self._lock:
            sessions = self._read_sessions()
            self._write_sessions(Sessions(None, sessions.with_closing(sessions.token)))
        self.close_pending()

    def close_pending(self) -> None:
        """Closes the sessions this console no longer uses, so they do not keep places in the account."""
        if not self._closing.acquire(blocking=False):
            return
        try:
            self._close_pending()
        except OSError:
            pass  # Still pending: the next check tries again.
        finally:
            self._closing.release()

    def _close_pending(self) -> None:
        with self._lock:
            pending = self._read_sessions().closing
        for token in pending:
            try:
                self._send("DELETE", "/v1/device", token=token).close()
            except ConnectError as error:
                if error.code != "unlinked":
                    return
            with self._lock:
                sessions = self._read_sessions()
                self._write_sessions(Sessions(sessions.token, tuple(old for old in sessions.closing if old != token)))

    def _read_sessions(self) -> Sessions:
        """Only a missing or damaged file means no sessions. One that cannot be read right now raises, or it would be overwritten."""
        try:
            raw = json.loads(self._session_path.read_bytes())
        except (FileNotFoundError, ValueError):
            return Sessions()
        if not isinstance(raw, dict):
            return Sessions()
        token, closing = raw.get("token"), raw.get("closing")
        return Sessions(
            token if _is_token(token) else None,
            tuple(filter(_is_token, closing)) if isinstance(closing, list) else (),
        )

    def _write_sessions(self, sessions: Sessions) -> None:
        if sessions.token is None and not sessions.closing:
            self._session_path.unlink(missing_ok=True)
            return
        atomic_json_save(self._session_path, {
            **({"token": sessions.token} if sessions.token else {}),
            **({"closing": list(sessions.closing)} if sessions.closing else {}),
        })

    def _session(self) -> str | None:
        with self._lock:
            return self._read_sessions().token

    def _require_session(self) -> str:
        token = self._session()
        if token is None:
            raise ConnectError("unlinked")
        return token

    def _forget(self, token: str | None) -> None:
        """Only that session: a new link may have replaced it meanwhile."""
        with self._lock:
            sessions = self._read_sessions()
            if token is not None and sessions.token == token:
                self._write_sessions(Sessions(None, sessions.closing))

    def _ask(self, method: str, path: str, *, body: dict | None = None, token: str | None = None) -> dict:
        with closing(self._send(method, path, body=body, token=token)) as response:
            return self._decode(response)

    def _decode(self, response: Any) -> dict:
        raw = self._read(response, _MAX_ANSWER_BYTES + 1)
        try:
            answer = json.loads(raw) if len(raw) <= _MAX_ANSWER_BYTES else None
        except ValueError:
            answer = None
        if not isinstance(answer, dict):
            raise ConnectError("unavailable")
        return answer

    @staticmethod
    def _read(response: Any, amount: int) -> bytes:
        try:
            return response.read(amount)
        except Exception as error:
            raise ConnectError("offline") from error

    def _send(self, method: str, path: str, *, body: dict | None = None, token: str | None = None) -> Any:
        headers = {"Accept": "application/json, application/zip", "User-Agent": _AGENT}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        response = self._reach(path, data, headers, method)
        reference = _REFERENCE.match(_header(response, "CF-Ray") or "")
        self._answered.reference = reference.group() if reference else None
        status = int(getattr(response, "status", None) or getattr(response, "code", 0))
        if 200 <= status < 300:
            return response
        with closing(response):
            raise self._refusal(response, status, token)

    def _reach(self, path: str, data: bytes | None, headers: dict[str, str], method: str) -> Any:
        """Any answer of Connect counts, also a refusal: only an address that cannot be reached, or where something else
        answers for it, is left for the other. One that is slow to answer is not: it may be halfway through the work."""
        staying = self._second_until is not None and self._clock() < self._second_until
        origins = self._origins[::-1] if staying else self._origins
        for origin in origins:
            last = origin == origins[-1]
            request = Request(origin + path, data=data, headers=headers, method=method)
            request.total_timeout = _CONNECT_SECONDS
            try:
                response = self._opener.open(request, timeout=_TIMEOUT_SECONDS)
            except HTTPError as error:
                # Refusals also arrive as an exception, and carry the answer. Redirects do too, and are never followed.
                response = error
                if not self._from_connect(error):
                    if last:
                        return response
                    response.close()
                    continue
            except (OSError, http.client.HTTPException) as error:
                if last or not isinstance(error, (URLError, ConnectionError)):
                    raise ConnectError("offline") from error
                continue
            if origin == self._origins[0]:
                self._second_until = None
            elif not staying:
                self._second_until = self._clock() + _STAY_SECONDS
            return response
        raise ConnectError("offline")

    @staticmethod
    def _from_connect(refusal: HTTPError) -> bool:
        return refusal.code < 400 or (_header(refusal, "Content-Type") or "").startswith("application/json")

    def _refusal(self, response: Any, status: int, token: str | None) -> ConnectError:
        try:
            code = self._decode(response).get("error")
        except ConnectError:
            code = None
        if code not in _REFUSALS or not 400 <= status < 600:
            code = "unavailable"
        if code == "unlinked":
            try:
                self._forget(token)
            except OSError:
                pass  # The refusal is what matters; the next one forgets it.
        return ConnectError(code, self._retry_after(response) if status in (429, 500, 503) else None, self.reference)

    @staticmethod
    def _retry_after(response: Any) -> int:
        value = _header(response, "Retry-After") or ""
        seconds = int(value) if value.isascii() and value.isdecimal() and len(value) < 8 else _DEFAULT_RETRY_SECONDS
        return min(max(1, seconds), _MAX_RETRY_SECONDS)
