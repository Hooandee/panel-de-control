import contextlib
import socket
import threading
import time
import urllib.error
import urllib.request

import pytest

import http_util


def _address(host, port, family=socket.AF_INET):
    target = (host, port) if family == socket.AF_INET else (host, port, 0, 0)
    return family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", target


def _resolve(monkeypatch, *addresses):
    monkeypatch.setattr(http_util.socket, "getaddrinfo", lambda *_: list(addresses))


def test_an_address_that_never_answers_does_not_hold_back_the_next_one(monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        _resolve(monkeypatch, *(_address(f"198.51.100.{n}", port) for n in (1, 2, 3)), _address("127.0.0.1", port))
        started = time.monotonic()
        with http_util.race_connection(("example.invalid", port), 5) as connection:
            assert connection.getpeername() == ("127.0.0.1", port)
            assert connection.gettimeout() == 5
        assert time.monotonic() - started < 4


def test_every_address_shares_one_timeout(monkeypatch):
    pairs = [socket.socketpair() for _ in range(4)]
    for end, _ in pairs:
        end.setblocking(False)
        with contextlib.suppress(BlockingIOError):
            while True:
                end.send(bytes(65536))

    class Silent:
        opened = 0
        closed = 0

        def __init__(self, *_):
            self.pair = pairs[Silent.opened]
            Silent.opened += 1

        def fileno(self):
            return self.pair[0].fileno()

        def setblocking(self, _):
            pass

        def connect_ex(self, _):
            return http_util.errno.EINPROGRESS

        def close(self):
            Silent.closed += 1
            for end in self.pair:
                end.close()

    _resolve(monkeypatch, *[_address("198.51.100.1", 443)] * 4)
    monkeypatch.setattr(http_util.socket, "socket", Silent)
    started = time.monotonic()
    with pytest.raises(TimeoutError):
        http_util.race_connection(("example.invalid", 443), 1)
    assert time.monotonic() - started < 2
    assert Silent.closed == 4


def test_refused_everywhere_reports_the_refusal(monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
    _resolve(monkeypatch, _address("127.0.0.1", port), _address("127.0.0.1", port))
    with pytest.raises(ConnectionRefusedError):
        http_util.race_connection(("example.invalid", port), 5)


def test_a_name_lookup_that_never_ends_stops_with_the_operation(monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(http_util.socket, "getaddrinfo", lambda *_: release.wait(10) and [])
    request = urllib.request.Request("https://example.invalid/")
    request.total_timeout = 0.3
    started = time.monotonic()
    try:
        with pytest.raises(urllib.error.URLError) as error:
            urllib.request.build_opener(http_util.RacingHTTPSHandler()).open(request, timeout=5)
    finally:
        release.set()
    assert isinstance(error.value.reason, TimeoutError)
    assert time.monotonic() - started < 2


def test_a_name_that_does_not_exist_reports_it(monkeypatch):
    def missing(*_):
        raise socket.gaierror(socket.EAI_NONAME, "unknown")

    monkeypatch.setattr(http_util.socket, "getaddrinfo", missing)
    with pytest.raises(socket.gaierror):
        http_util.race_connection(("example.invalid", 443), 5)
