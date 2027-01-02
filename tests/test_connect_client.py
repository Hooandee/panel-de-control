from __future__ import annotations

import hashlib
import io
import json
import stat
from http.client import BadStatusLine
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

from connect_client import ConnectClient, ConnectError, LinkCode
from theme_keeps import Answer

ANSWERS = json.loads((Path(__file__).parent.parent / "shared/contracts/channels/connect.json").read_text())["answers"]
ORIGIN = "https://connect.test"
TOKEN, OTHER = "a" * 64, "b" * 64
ZIP = b"zip bytes" * 100
BUILD = {"size": len(ZIP), "sha256": hashlib.sha256(ZIP).hexdigest()}
LINK = LinkCode("BCDF-GHJK", f"{ORIGIN}/link?code=BCDFGHJK", 600, 3, "device-secret")


class Response(io.BytesIO):
    def __init__(self, body: bytes, status: int = 200, headers: dict | None = None):
        super().__init__(body)
        self.status = status
        self.headers = headers or {}


class Server:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests = []

    def open(self, request, timeout):
        self.requests.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        # What urllib does with anything outside 2xx when nobody handles it.
        if answer.status >= 300:
            raise HTTPError(request.full_url, answer.status, "", answer.headers, answer)
        return answer


def reply(body: object, status: int = 200, **headers: str) -> Response:
    return Response(json.dumps(body).encode(), status, {key.replace("_", "-"): value for key, value in headers.items()})


@pytest.fixture
def session(tmp_path):
    path = tmp_path / "connect.json"
    path.write_text(json.dumps({"token": TOKEN}))
    return path


def client(session, *answers) -> tuple[ConnectClient, Server]:
    server = Server(*answers)
    return ConnectClient(ORIGIN, session, opener=server), server


def documented(answer: dict) -> Response:
    if answer["name"] == "build delivered":
        return Response(ZIP)
    examples = {"deviceCode": "device-secret", "userCode": "BCDF-GHJK", "url": LINK.url, "token": TOKEN}
    body = {key: examples[key] if value == "string" else value for key, value in answer.get("body", {}).items()}
    headers = {"Retry-After": str(answer["retryAfter"])} if "retryAfter" in answer else {}
    return Response(json.dumps(body).encode() if body else b"", answer["status"], headers)


def test_an_approval_that_comes_after_cancelling_links_nothing(session) -> None:
    connect, server = client(session, reply({"token": OTHER}), Response(b"", 204))
    assert connect.finish_link(LINK, lambda: False) is False
    assert json.loads(session.read_text()) == {"token": TOKEN}
    assert server.requests[-1].get_method() == "DELETE"
    assert OTHER in str(server.requests[-1].headers)


@pytest.mark.parametrize("answer", ANSWERS, ids=lambda answer: answer["name"])
def test_understands_every_documented_answer(session, tmp_path, answer) -> None:
    connect, _ = client(session, documented(answer))
    target = tmp_path / "theme.zip"
    call = {
        "POST /v1/links": lambda: connect.start_link("Steam Deck"),
        "POST /v1/links/token": lambda: connect.finish_link(LINK),
        "POST /v1/links/end": lambda: connect.end_link(LINK, "cancelled"),
        "GET /v1/access": lambda: connect.access("hooandee-gallery"),
        "GET /v1/builds": lambda: connect.download("hooandee-gallery", "1.0.0", "any", target, **BUILD),
        "DELETE /v1/device": connect.unlink,
    }[answer["request"]]
    if answer["status"] < 400:
        result = call()
        expected = {
            "link started": LINK, "link waiting": False, "link approved": True, "build delivered": None, "console unlinked": None, "link ended": None,
        }
        if answer["name"].startswith("access "):
            body = answer["body"]
            expected[answer["name"]] = Answer(
                body["access"], body["installed"], body["version"], tuple(body["theirs"]), tuple(body["lost"])
            )
        assert result == expected[answer["name"]]
        assert target.exists() == (answer["name"] == "build delivered")
    else:
        with pytest.raises(ConnectError) as refusal:
            call()
        error = answer["body"]["error"]
        assert refusal.value.code == ("unavailable" if error == "invalid_name" else error)
        assert refusal.value.retry_after == answer.get("retryAfter")
        assert not target.exists()
    assert connect.linked == (answer["console"] != "forget_session")


def test_a_connect_that_cannot_hear_how_it_ended_changes_nothing(session) -> None:
    for answer in (URLError("offline"), Response(b"", 404)):
        connect, server = client(session, answer)
        connect.end_link(LINK, "closed")
        assert json.loads(server.requests[0].data) == {"deviceCode": "device-secret", "reason": "closed"}
        assert connect.linked


def test_another_way_in_when_the_network_cuts_off_the_first(session) -> None:
    now, second = [0.0], "https://second.test"
    started = reply({"deviceCode": "d", "userCode": "u", "url": f"{second}/link?code=u", "expiresIn": 600, "interval": 3}, 201)
    granted = [reply({"access": "granted"}) for _ in range(3)]
    server = Server(URLError(TimeoutError()), started, granted[0], granted[1], granted[2])
    connect = ConnectClient(ORIGIN, session, second=second, opener=server, clock=lambda: now[0])
    assert connect.start_link("Claw").url.startswith(second)
    connect.access("a-theme")
    now[0] += 15 * 60
    connect.access("a-theme")
    connect.access("a-theme")
    assert [request.full_url.split("/v1")[0] for request in server.requests] == [ORIGIN, second, second, ORIGIN, ORIGIN]


def test_the_phone_gets_the_address_that_works_on_every_network(session) -> None:
    second = "https://second.test"
    for page, shown in ((Response(b""), second), (URLError("down"), ORIGIN), (Response(b"", 503), ORIGIN)):
        server = Server(reply({"deviceCode": "d", "userCode": "u", "url": f"{ORIGIN}/link?code=u", "expiresIn": 600, "interval": 3}, 201), page)
        link = ConnectClient(ORIGIN, session, second=second, opener=server).start_link("Claw")
        assert link.url == f"{shown}/link?code=u"
        assert server.requests[1].get_header("Authorization") is None


def test_a_refusal_is_an_answer_and_both_ways_cut_off_is_offline(session) -> None:
    json_answer = {"Content_Type": "application/json"}
    somebody_else = Response(b"<html>", 503, {"Content-Type": "text/html"})
    for server, code, asked in (
        (Server(reply({"error": "relink"}, 403, **json_answer)), "relink", 1),
        (Server(URLError("cut"), URLError("cut")), "offline", 2),
        # Halfway through an answer: asking again elsewhere could do the same work twice.
        (Server(TimeoutError()), "offline", 1),
        (Server(somebody_else, reply({"error": "relink"}, 403, **json_answer)), "relink", 2),
    ):
        connect = ConnectClient(ORIGIN, session, second="https://second.test", opener=server)
        with pytest.raises(ConnectError) as refusal:
            connect.access("a-theme")
        assert (refusal.value.code, len(server.requests), connect.linked) == (code, asked, True)


def test_the_session_is_private_and_only_travels_in_its_header(tmp_path) -> None:
    path = tmp_path / "connect.json"
    connect, server = client(path, reply({"token": TOKEN}), reply({"access": "granted"}))
    assert not connect.linked
    assert connect.finish_link(LINK)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    connect.access("a b&c")
    request = server.requests[1]
    assert request.get_header("Authorization") == f"Bearer {TOKEN}"
    assert request.full_url == f"{ORIGIN}/v1/access?product=a%20b%26c"
    assert "device-secret" not in repr(LINK)


def test_linking_again_closes_the_old_session_only_after_keeping_the_new_one(session) -> None:
    connect, server = client(session, reply({"token": OTHER}), URLError("offline"))
    assert connect.finish_link(LINK)
    assert json.loads(session.read_text()) == {"token": OTHER, "closing": [TOKEN]}
    assert (server.requests[1].get_method(), server.requests[1].get_header("Authorization")) == ("DELETE", f"Bearer {TOKEN}")


def test_a_late_refusal_does_not_erase_a_newer_session(session) -> None:
    connect, server = client(session)

    class Relinked(Response):
        def read(self, amount=-1):
            session.write_text(json.dumps({"token": OTHER}))
            return super().read(amount)

    server.answers.append(Relinked(b'{"error": "unlinked"}', 401))
    with pytest.raises(ConnectError):
        connect.access("hooandee-gallery")
    assert json.loads(session.read_text()) == {"token": OTHER}


def test_unlinking_works_without_a_network(session) -> None:
    connect, _ = client(session, URLError("offline"))
    connect.unlink()
    assert not connect.linked


@pytest.mark.parametrize(
    ("answer", "code"),
    [
        (URLError("no route"), "offline"),
        (TimeoutError(), "offline"),
        (reply({}, 302, Location="https://evil.test"), "unavailable"),
        (Response(b"<html>", 502), "unavailable"),
        (Response(b"<html>"), "unavailable"),
        (reply({"access": "maybe"}), "unavailable"),
        (Response(b'{"access": "granted"' + b" " * 9000 + b"}"), "unavailable"),
    ],
)
def test_anything_unexpected_changes_nothing(session, answer, code) -> None:
    connect, server = client(session, answer)
    with pytest.raises(ConnectError) as refusal:
        connect.access("hooandee-gallery")
    assert refusal.value.code == code
    assert connect.linked and len(server.requests) == 1


@pytest.mark.parametrize(
    ("body", "code"), [(ZIP + b"x", "mismatch"), (ZIP[:-1], "offline"), (ZIP[:-1] + b"x", "mismatch")]
)
def test_only_the_published_build_is_kept(session, tmp_path, body, code) -> None:
    connect, _ = client(session, Response(body))
    target = tmp_path / "theme.zip"
    with pytest.raises(ConnectError) as refusal:
        connect.download("hooandee-gallery", "1.0.0", "any", target, **BUILD)
    assert refusal.value.code == code
    assert not target.exists()


def test_a_code_that_points_elsewhere_is_refused(tmp_path) -> None:
    connect, _ = client(tmp_path / "s", reply(
        {"deviceCode": "d", "userCode": "u", "url": "https://connect.test.evil.test/link", "expiresIn": 600, "interval": 3}, 201))
    with pytest.raises(ConnectError):
        connect.start_link("Steam Deck")


@pytest.mark.parametrize("address", ["http://connect.test", "https://connect.test/path", "https://", "connect.test"])
def test_only_accepts_a_secure_address(tmp_path, address) -> None:
    with pytest.raises(ValueError):
        ConnectClient(address, tmp_path / "s", opener=Server())


@pytest.mark.parametrize("ray, expected", [("a6efe63b3cb1ec9b-MAD", "a6efe63b3cb1ec9b"), ("<b>", None), ("", None)])
def test_a_refusal_carries_what_finds_it_in_the_log(session, ray, expected) -> None:
    connect, _ = client(session, reply({"error": "no_access"}, 403, CF_Ray=ray))
    with pytest.raises(ConnectError) as refusal:
        connect.access("hooandee-gallery")
    assert refusal.value.reference == expected


def test_unlinking_offline_is_finished_later(session) -> None:
    connect, server = client(session, URLError("offline"), reply({"error": "unavailable"}, 500), reply({"error": "unlinked"}, 401))
    connect.unlink()
    assert not connect.linked
    connect.close_pending()
    assert session.exists()
    connect.close_pending()
    connect.close_pending()
    assert not session.exists()
    assert [request.get_header("Authorization") for request in server.requests] == [f"Bearer {TOKEN}"] * 3


def test_a_broken_answer_is_a_connection_problem(session) -> None:
    connect, _ = client(session, BadStatusLine("?"))
    with pytest.raises(ConnectError, match="offline"):
        connect.access("a-theme")


def test_an_unfinished_unlink_survives_linking_again(session) -> None:
    connect, _ = client(session, URLError("offline"), reply({"token": OTHER}), URLError("offline"), Response(b"", 204))
    connect.unlink()
    assert connect.finish_link(LINK)
    assert json.loads(session.read_text()) == {"token": OTHER, "closing": [TOKEN]}
    connect.close_pending()
    assert json.loads(session.read_text()) == {"token": OTHER}


def test_a_file_that_cannot_be_read_keeps_its_sessions(session, monkeypatch) -> None:
    kept = json.dumps({"token": TOKEN, "closing": [OTHER]})
    session.write_text(kept)
    connect, server = client(session, Response(b"", 204), reply({"error": "unlinked"}, 401))
    read, blocked = Path.read_bytes, []

    def read_bytes(path):
        if blocked:
            raise PermissionError("held by another program")
        return read(path)

    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    ask = server.open
    server.open = lambda request, timeout: (blocked.append(True), ask(request, timeout))[1]

    connect.close_pending()
    with pytest.raises(OSError):
        connect.unlink()
    assert not connect.linked
    blocked.clear()
    with pytest.raises(ConnectError, match="unlinked"):
        connect.access("a-theme")
    assert session.read_text() == kept
