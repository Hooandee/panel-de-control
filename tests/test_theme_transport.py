from __future__ import annotations

import gzip
import hashlib
import logging
import ssl
import types
from itertools import chain, repeat
from pathlib import Path
from urllib.error import URLError

import pytest

import theme_transport
from theme_transport import ThemeHttpTransport, ThemeTransportError


PAGES_BASE = "https://example.invalid/panel-de-control"


def test_default_ssl_context_uses_an_existing_system_ca_bundle(monkeypatch) -> None:
    captured: dict[str, str | None] = {}
    context = types.SimpleNamespace(check_hostname=False, verify_mode=ssl.CERT_NONE)
    monkeypatch.setattr(
        theme_transport.ssl,
        "get_default_verify_paths",
        lambda: types.SimpleNamespace(cafile="/missing/embedded-cert.pem"),
    )
    monkeypatch.setattr(
        theme_transport.Path,
        "is_file",
        lambda path: str(path) == "/etc/ssl/cert.pem",
    )
    monkeypatch.setattr(
        theme_transport.ssl,
        "create_default_context",
        lambda *, cafile=None: captured.update(cafile=cafile) or context,
    )

    result = theme_transport._default_ssl_context()

    assert result is context
    assert captured == {"cafile": "/etc/ssl/cert.pem"}
    assert context.check_hostname is True
    assert context.verify_mode == ssl.CERT_REQUIRED


class FakeResponse:
    def __init__(
        self,
        body: bytes = b"",
        *,
        status: int = 200,
        content_type: str = "application/json",
        content_length: int | None = None,
        location: str | None = None,
        read_error: Exception | None = None,
    ):
        self.status = status
        self.headers = {
            "Content-Type": content_type,
            "Content-Length": str(len(body) if content_length is None else content_length),
        }
        if location is not None:
            self.headers["Location"] = location
        self._body = body
        self._offset = 0
        self._read_error = read_error
        self.read_timeout: float | None = None

    def read(self, size: int) -> bytes:
        if self._read_error is not None:
            raise self._read_error
        block = self._body[self._offset : self._offset + min(size, 7)]
        self._offset += len(block)
        return block

    def close(self) -> None:
        return None

    def set_read_timeout(self, timeout: float) -> None:
        self.read_timeout = timeout


class FakeOpener:
    def __init__(self, *responses: FakeResponse | Exception):
        self.responses = list(responses)
        self.requests: list[tuple[object, float]] = []

    def open(self, request: object, timeout: float) -> FakeResponse:
        self.requests.append((request, timeout))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def transport(opener: FakeOpener, **values: object) -> ThemeHttpTransport:
    return ThemeHttpTransport(PAGES_BASE, opener=opener, **{"sleep": lambda _: None, **values})


def test_fetches_the_fixed_catalog_without_proxy_or_compression_headers() -> None:
    body = b'{"schemaVersion":1,"themes":[]}'
    response = FakeResponse(body)
    opener = FakeOpener(response)

    result = transport(opener, connect_timeout=2.0, read_timeout=3.0).fetch_catalog()

    assert result == body
    request, timeout = opener.requests[0]
    assert request.full_url == f"{PAGES_BASE}/themes/v1/catalog.json"
    assert timeout == 2.0
    assert request.get_header("Accept-encoding") == "identity"
    assert request.get_header("Cache-control") == "no-cache"
    assert response.read_timeout == 3.0


def test_chunked_catalog_is_bounded_even_without_content_length() -> None:
    body = b'{"schemaVersion":1,"themes":[]}'
    response = FakeResponse(body)
    oversized = FakeResponse(b"x" * (64 * 1024 + 1))
    for item in (response, oversized):
        del item.headers["Content-Length"]
    client = transport(FakeOpener(response, oversized))

    assert client.fetch_catalog() == body
    with pytest.raises(ThemeTransportError) as error:
        client.fetch_catalog()
    assert error.value.code == "descriptor_too_large"


def test_recovers_an_empty_catalog_from_the_gzip_variant() -> None:
    body = b'{"schemaVersion":1,"themes":[]}'
    alternate = FakeResponse(gzip.compress(body))
    alternate.headers["Content-Encoding"] = "gzip"
    empty = FakeResponse()
    del empty.headers["Content-Type"]
    opener = FakeOpener(empty, alternate)
    assert transport(opener).fetch_catalog() == body
    assert [r.get_header("Accept-encoding") for r, _ in opener.requests] == ["identity", "gzip"]


def test_limits_the_decoded_catalog_size() -> None:
    alternate = FakeResponse(gzip.compress(b"x" * (64 * 1024 + 1)))
    alternate.headers["Content-Encoding"] = "gzip"
    with pytest.raises(ThemeTransportError) as error:
        transport(FakeOpener(FakeResponse(), alternate)).fetch_catalog()
    assert error.value.code == "descriptor_too_large"


def test_follows_only_bounded_redirects_inside_the_fixed_prefix() -> None:
    target = f"{PAGES_BASE}/themes/v1/catalog.json"
    opener = FakeOpener(
        FakeResponse(status=302, location=target),
        FakeResponse(b'{"schemaVersion":1,"themes":[]}'),
    )

    assert transport(opener).fetch_catalog() == b'{"schemaVersion":1,"themes":[]}'

    escaped = FakeOpener(
        FakeResponse(status=302, location="https://attacker.invalid/catalog.json")
    )
    with pytest.raises(ThemeTransportError, match="redirect") as error:
        transport(escaped).fetch_catalog()
    assert error.value.code == "redirect_rejected"


@pytest.mark.parametrize(
    ("response", "code"),
    [
        (FakeResponse(b"{}", status=503), "http_status"),
        (FakeResponse(b"{}", content_type="text/html"), "invalid_descriptor"),
        (FakeResponse(b"{}", content_length=8), "size_mismatch"),
        (FakeResponse(b"x" * (65 * 1024)), "descriptor_too_large"),
    ],
)
def test_rejects_bad_catalog_status_mime_and_length(
    response: FakeResponse,
    code: str,
) -> None:
    with pytest.raises(ThemeTransportError) as error:
        transport(FakeOpener(response)).fetch_catalog()
    assert error.value.code == code


def test_streams_and_atomically_verifies_a_neutral_immutable_artifact(
    tmp_path: Path,
) -> None:
    body = b"a verified zip payload"
    digest = hashlib.sha256(body).hexdigest()
    destination = tmp_path / "theme.zip"
    opener = FakeOpener(FakeResponse(body, content_type="application/zip"))

    receipt = transport(opener).download_artifact(
        "themes/v1/example-theme/1.2.3/theme.zip",
        destination,
        expected_size=len(body),
        expected_sha256=digest,
    )

    assert destination.read_bytes() == body
    assert receipt.path == destination
    assert receipt.size == len(body)
    assert receipt.sha256 == digest
    assert list(tmp_path.glob("*.part")) == []


@pytest.mark.parametrize("length", [None, "invalid", "225847"])
def test_cromo_download_uses_catalog_size_and_hash_without_relying_on_content_length(
    tmp_path: Path, length: str | None, caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    body = b"x" * 225846
    response = FakeResponse(body, content_type="application/x-zip-compressed")
    if length is None:
        del response.headers["Content-Length"]
        response.headers["Transfer-Encoding"] = "chunked"
    else:
        response.headers["Content-Length"] = length

    receipt = transport(FakeOpener(response)).download_artifact(
        "themes/v1/hooandee-cromo/0.1.0/theme.zip",
        tmp_path / "theme.zip",
        expected_size=len(body),
        expected_sha256=hashlib.sha256(body).hexdigest(),
    )
    assert receipt.path.read_bytes() == body
    assert f"content_length={length or 'missing'} received=225846 result=verified" in caplog.text


@pytest.mark.parametrize("second_empty", [False, True])
def test_retries_an_empty_cached_zip_once_with_the_other_pages_variant(
    tmp_path: Path, second_empty: bool, caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    body = b"x" * 225846
    empty = FakeResponse(content_type="application/x-zip-compressed")
    if not second_empty:
        del empty.headers["Content-Type"]
    opener = FakeOpener(
        empty, FakeResponse(b"" if second_empty else body, content_type="application/x-zip-compressed"),
    )
    destination = tmp_path / "theme.zip"

    def download():
        return transport(opener).download_artifact(
            "themes/v1/hooandee-cromo/0.1.0/theme.zip",
            destination,
            expected_size=len(body),
            expected_sha256=hashlib.sha256(body).hexdigest(),
        )

    if second_empty:
        with pytest.raises(ThemeTransportError) as error:
            download()
        assert error.value.code == "size_mismatch"
        assert not list(tmp_path.iterdir())
    else:
        assert download().path.read_bytes() == body
    assert [r.get_header("Accept-encoding") for r, _ in opener.requests] == ["identity", "gzip"]
    assert "received=0 result=retry" in caplog.text


def test_accepts_the_zip_content_type_served_by_github_pages(tmp_path: Path) -> None:
    body = b"a verified GitHub Pages zip payload"
    digest = hashlib.sha256(body).hexdigest()
    destination = tmp_path / "theme.zip"
    opener = FakeOpener(FakeResponse(body, content_type="application/x-zip-compressed"))

    receipt = transport(opener).download_artifact(
        "themes/v1/example-theme/1.2.3/theme.zip",
        destination,
        expected_size=len(body),
        expected_sha256=digest,
    )

    assert destination.read_bytes() == body
    assert receipt == theme_transport.DownloadReceipt(
        path=destination,
        size=len(body),
        sha256=digest,
    )


@pytest.mark.parametrize(
    ("expected_size", "expected_digest", "code"),
    [
        (6, hashlib.sha256(b"payload").hexdigest(), "size_mismatch"),
        (23, hashlib.sha256(b"payload").hexdigest(), "size_mismatch"),
        (7, "0" * 64, "hash_mismatch"),
    ],
)
def test_removes_partial_artifacts_after_verification_failure(
    tmp_path: Path,
    expected_size: int,
    expected_digest: str,
    code: str,
) -> None:
    destination = tmp_path / "theme.zip"
    destination.write_bytes(b"previous")
    response = FakeResponse(b"payload", content_type="application/zip")
    del response.headers["Content-Length"]
    with pytest.raises(ThemeTransportError) as error:
        transport(FakeOpener(response)).download_artifact(
            "themes/v1/example-theme/1.2.3/theme.zip",
            destination,
            expected_size=expected_size,
            expected_sha256=expected_digest,
        )
    assert error.value.code == code
    assert list(tmp_path.iterdir()) == [destination]
    assert destination.read_bytes() == b"previous"


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        (ssl.SSLError("certificate failed"), "tls_error"),
        (TimeoutError("timed out"), "timeout"),
        (URLError("offline"), "offline"),
    ],
)
def test_maps_transport_failures_to_stable_codes(failure: Exception, code: str) -> None:
    with pytest.raises(ThemeTransportError) as error:
        transport(FakeOpener(failure, failure, failure)).fetch_catalog()
    assert error.value.code == code


def test_a_connection_that_fails_once_is_tried_again() -> None:
    body = b'{"schemaVersion":1,"themes":[]}'
    opener = FakeOpener(URLError(OSError(101, "Network is unreachable")), FakeResponse(body))
    assert transport(opener).fetch_catalog() == body
    assert len(opener.requests) == 2


def test_a_tls_failure_is_not_retried() -> None:
    opener = FakeOpener(ssl.SSLError("certificate failed"))
    with pytest.raises(ThemeTransportError, match="TLS"):
        transport(opener).fetch_catalog()
    assert len(opener.requests) == 1


def test_an_attempt_that_used_up_most_of_the_deadline_is_not_repeated() -> None:
    now = iter((0.0, 0.0, 0.0, 20.0))
    opener = FakeOpener(URLError("name resolution"))
    with pytest.raises(ThemeTransportError, match="unavailable"):
        transport(opener, clock=lambda: next(now)).fetch_catalog()
    assert len(opener.requests) == 1


def test_a_stopping_plugin_starts_no_other_attempt() -> None:
    stopping: list[bool] = []
    opener = FakeOpener(URLError("unreachable"), FakeResponse(b"{}"))
    client = transport(opener, sleep=lambda _: stopping.append(True), stopping=lambda: bool(stopping))
    with pytest.raises(ThemeTransportError, match="unavailable"):
        client.fetch_catalog()
    assert len(opener.requests) == 1


def test_an_attempt_never_waits_past_the_deadline_of_the_operation() -> None:
    now = chain((0.0, 0.0, 0.0), repeat(28.0))
    opener = FakeOpener(
        FakeResponse(status=302, location=f"{PAGES_BASE}/themes/v1/catalog.json"),
        FakeResponse(b'{"schemaVersion":1,"themes":[]}'),
    )
    transport(opener, clock=lambda: next(now)).fetch_catalog()
    assert [timeout for _, timeout in opener.requests] == [5.0, 2.0]


@pytest.mark.parametrize("first", (
    FakeResponse(b""),
    FakeResponse(status=302, location=f"{PAGES_BASE}/themes/v1/catalog.json"),
))
def test_a_stopping_plugin_asks_for_nothing_after_an_answer(first) -> None:
    opener = FakeOpener(first, FakeResponse(b'{"schemaVersion":1,"themes":[]}'))
    client = transport(opener, stopping=lambda: bool(opener.requests))
    with pytest.raises(ThemeTransportError) as error:
        client.fetch_catalog()
    assert error.value.code == "lifecycle_stopping"
    assert len(opener.requests) == 1
