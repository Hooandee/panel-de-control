"""Shared HTTPS helper. Decky's bundled Python can ship without a usable CA
bundle, so the default SSL context fails to verify certs (CERTIFICATE_VERIFY_FAILED).
Load the system CA bundle explicitly. Used by self_updater and the bug reporter."""
from __future__ import annotations

import errno
import http.client
import os
import selectors
import socket
import ssl
import threading
import time
import urllib.request
from functools import partial

_CA_BUNDLES = (
    "/etc/ssl/certs/ca-certificates.crt",
    "/etc/ssl/cert.pem",
    "/etc/pki/tls/certs/ca-bundle.crt",
    "/etc/ssl/ca-bundle.pem",
)


def ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    for path in _CA_BUNDLES:
        if os.path.exists(path):
            try:
                ctx.load_verify_locations(path)
            except Exception:  # noqa: BLE001
                continue
            break
    return ctx


_NEXT_ADDRESS_S = 0.25
_TOTAL_S = 30.0


def _resolve(host: str, port: int, timeout: float) -> list:
    """getaddrinfo has no timeout of its own: with the name servers down it can hold the caller for a minute."""
    outcome: dict = {}

    def lookup() -> None:
        try:
            outcome["found"] = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)
        except BaseException as error:  # noqa: BLE001
            outcome["failure"] = error

    thread = threading.Thread(target=lookup, name="resolve", daemon=True)
    thread.start()
    thread.join(timeout)
    if "failure" in outcome:
        raise outcome["failure"]
    if "found" not in outcome:
        raise TimeoutError("name resolution timed out")
    return outcome["found"]


def race_connection(
    address: tuple[str, int], timeout: float, source_address=None, *, total: float = _TOTAL_S,
) -> socket.socket:
    """Connect to whichever of the host's addresses answers first, all of them within one timeout, and finding
    those addresses and connecting within `total`.

    socket.create_connection waits the whole timeout for each address in turn: a host with four that
    do not answer takes four timeouts, and reports the last one's error instead of the wait."""
    host, port = address
    end = time.monotonic() + total
    pending = _resolve(host, port, total)
    timeout = min(timeout, max(end - time.monotonic(), 0.1))
    deadline = time.monotonic() + timeout
    failure: OSError | None = None
    with selectors.DefaultSelector() as selector:
        try:
            while pending or selector.get_map():
                if pending:
                    family, kind, protocol, _, target = pending.pop(0)
                    try:
                        attempt = socket.socket(family, kind, protocol)
                    except OSError as error:
                        failure = failure or error
                        continue
                    selector.register(attempt, selectors.EVENT_WRITE)
                    attempt.setblocking(False)
                    if source_address:
                        attempt.bind(source_address)
                    code = attempt.connect_ex(target)
                    if code not in (0, errno.EINPROGRESS, errno.EWOULDBLOCK):
                        failure = failure or OSError(code, os.strerror(code))
                        selector.unregister(attempt)
                        attempt.close()
                        continue
                left = deadline - time.monotonic()
                if left <= 0:
                    raise TimeoutError("timed out")
                for key, _ in selector.select(min(left, _NEXT_ADDRESS_S) if pending else left):
                    attempt = key.fileobj
                    selector.unregister(attempt)
                    code = attempt.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                    if not code:
                        attempt.settimeout(timeout)
                        return attempt
                    failure = failure or OSError(code, os.strerror(code))
                    attempt.close()
        finally:
            for key in list(selector.get_map().values()):
                key.fileobj.close()
    raise failure or OSError("getaddrinfo returns an empty list")


class _RacingConnection(http.client.HTTPSConnection):
    def __init__(self, *args, total: float = _TOTAL_S, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = partial(race_connection, total=total)

    def connect(self) -> None:
        super().connect()
        # `total` is for getting there: whoever answers still has the whole timeout.
        self.sock.settimeout(self.timeout)


class RacingHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_RacingConnection, req, context=self._context, total=getattr(req, "total_timeout", _TOTAL_S))
