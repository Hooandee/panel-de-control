from __future__ import annotations

import gzip
import hashlib
import io
import ipaddress
import logging
import os
import socket
import ssl
import tempfile
import time
import zlib
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import (
    HTTPRedirectHandler,
    OpenerDirector,
    ProxyHandler,
    Request,
    build_opener,
)

from http_util import RacingHTTPSHandler
from theme_remote_contract import normalize_pages_base_url


_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_MAX_REDIRECTS = 3
_CONNECT_ATTEMPTS = 3
_CONNECT_RETRY_S = 1.0
_MAX_METADATA_BYTES = 64 * 1024
_MAX_ARTIFACT_BYTES = 64 * 1024 * 1024
_SHA256 = frozenset("0123456789abcdef")
_CHUNK_BYTES = 64 * 1024
_CATALOG_PATH = "themes/v1/catalog.json"
_ZIP_CONTENT_TYPES = frozenset({"application/zip", "application/x-zip-compressed"})
_SYSTEM_CA_BUNDLES = (
    Path("/etc/ssl/cert.pem"),
    Path("/etc/ssl/certs/ca-certificates.crt"),
    Path("/etc/pki/tls/certs/ca-bundle.crt"),
)


class ThemeTransportError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class DownloadReceipt:
    path: Path
    size: int
    sha256: str


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(
        self,
        req: Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> None:
        return None


def _default_ssl_context() -> ssl.SSLContext:
    default_cafile = ssl.get_default_verify_paths().cafile
    candidates = (
        *((Path(default_cafile),) if default_cafile else ()),
        *_SYSTEM_CA_BUNDLES,
    )
    cafile = next((path for path in candidates if path.is_file()), None)
    context = ssl.create_default_context(
        **({"cafile": str(cafile)} if cafile is not None else {})
    )
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    return context


def _default_opener() -> OpenerDirector:
    context = _default_ssl_context()
    return build_opener(
        ProxyHandler({}),
        RacingHTTPSHandler(context=context),
        _NoRedirectHandler(),
    )


def _header(response: Any, name: str) -> str | None:
    value = response.headers.get(name)
    if value is not None:
        return str(value)
    lower_name = name.lower()
    for key, child in response.headers.items():
        if str(key).lower() == lower_name:
            return str(child)
    return None


def _response_length(response: Any) -> str:
    raw = _header(response, "Content-Length")
    if raw is None:
        return "missing"
    return raw if len(raw) <= 20 and raw.isascii() and raw.isdecimal() else "invalid"


def _fsync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


class ThemeHttpTransport:
    def __init__(
        self,
        pages_base_url: str,
        *,
        opener: Any | None = None,
        logger: logging.Logger | None = None,
        clock: Any = time.monotonic,
        sleep: Any = time.sleep,
        connect_timeout: float = 5.0,
        read_timeout: float = 10.0,
        operation_timeout: float = 30.0,
    ):
        self.pages_base_url = normalize_pages_base_url(pages_base_url)
        self._base = urlsplit(self.pages_base_url)
        try:
            ipaddress.ip_address(self._base.hostname or "")
        except ValueError:
            pass
        else:
            raise ThemeTransportError("channel_disabled", "Pages origin cannot be an IP address")
        if connect_timeout <= 0 or read_timeout <= 0 or operation_timeout <= 0:
            raise ValueError("Theme transport timeouts must be positive")
        self._prefix = f"{self._base.path.rstrip('/')}/themes/v1/"
        self._opener = opener if opener is not None else _default_opener()
        self._logger = logger or logging.getLogger(__name__)
        self._clock = clock
        self._sleep = sleep
        self._connect_timeout = connect_timeout
        self._read_timeout = read_timeout
        self._operation_timeout = operation_timeout

    def _resolve(self, relative_path: str) -> str:
        if (
            not isinstance(relative_path, str)
            or not relative_path
            or relative_path.startswith(("/", "//"))
            or "?" in relative_path
            or "#" in relative_path
        ):
            raise ThemeTransportError("redirect_rejected", "Theme path is invalid")
        decoded = unquote(relative_path)
        if any(part in ("", ".", "..") for part in decoded.split("/")):
            raise ThemeTransportError("redirect_rejected", "Theme path is invalid")
        target = urljoin(f"{self.pages_base_url}/", relative_path)
        self._validate_target(target)
        return target

    def _validate_target(self, value: str) -> None:
        try:
            target = urlsplit(value)
            target_port = target.port
        except ValueError as error:
            raise ThemeTransportError("redirect_rejected", "Theme URL is invalid") from error
        if (
            target.scheme != "https"
            or target.hostname != self._base.hostname
            or target_port not in (None, 443)
            or target.username is not None
            or target.password is not None
            or target.fragment
            or not target.path.startswith(self._prefix)
            or any(part in (".", "..") for part in unquote(target.path).split("/"))
        ):
            raise ThemeTransportError(
                "redirect_rejected", "Theme redirect escaped the registered Pages prefix"
            )

    def _deadline(self) -> float:
        return float(self._clock()) + self._operation_timeout

    def _check_deadline(self, deadline: float) -> None:
        if float(self._clock()) > deadline:
            raise ThemeTransportError("timeout", "Theme request exceeded its deadline")

    def _map_failure(self, error: BaseException) -> ThemeTransportError:
        if isinstance(error, ThemeTransportError):
            return error
        if isinstance(error, ssl.SSLError):
            return ThemeTransportError("tls_error", "Theme TLS verification failed")
        if isinstance(error, (TimeoutError, socket.timeout)):
            return ThemeTransportError("timeout", "Theme request timed out")
        if isinstance(error, URLError):
            reason = error.reason
            if isinstance(reason, ssl.SSLError):
                return ThemeTransportError("tls_error", "Theme TLS verification failed")
            if isinstance(reason, (TimeoutError, socket.timeout)):
                return ThemeTransportError("timeout", "Theme request timed out")
            return ThemeTransportError("offline", "Theme service is unavailable")
        if isinstance(error, OSError):
            return ThemeTransportError("offline", "Theme service is unavailable")
        return ThemeTransportError("offline", "Theme service is unavailable")

    def _set_read_timeout(self, response: Any) -> None:
        setter = getattr(response, "set_read_timeout", None)
        if callable(setter):
            setter(self._read_timeout)
            return
        try:
            response.fp.raw._sock.settimeout(self._read_timeout)
        except (AttributeError, OSError):
            return

    def _connect(self, request: Request, deadline: float) -> Any:
        attempt = 1
        while True:
            started = float(self._clock())
            try:
                return self._opener.open(request, timeout=self._connect_timeout)
            except HTTPError as error:
                return error
            except BaseException as error:
                failure = self._map_failure(error)
                cause = getattr(error, "reason", error)
                self._logger.info(
                    "Theme connection failed attempt=%d code=%s cause=%s errno=%s",
                    attempt, failure.code, type(cause).__name__, getattr(cause, "errno", None),
                )
                now = float(self._clock())
                # Name resolution has no timeout of its own: another try can take as long as this one did.
                no_time = now + _CONNECT_RETRY_S + max(self._connect_timeout, now - started) > deadline
                if failure.code not in ("offline", "timeout") or attempt == _CONNECT_ATTEMPTS or no_time:
                    raise failure from error
            attempt += 1
            self._sleep(_CONNECT_RETRY_S)

    def _open_final(
        self, relative_path: str, accept: str, deadline: float, *, encoding: str = "identity",
    ) -> Any:
        target = self._resolve(relative_path)
        for redirects in range(_MAX_REDIRECTS + 1):
            self._check_deadline(deadline)
            request = Request(
                target,
                headers={
                    "Accept": accept,
                    "Accept-Encoding": encoding,
                    "Cache-Control": "no-cache",
                    "User-Agent": "Panel-de-Control-theme-client/1",
                },
                method="GET",
            )
            response = self._connect(request, deadline)
            status = int(getattr(response, "status", getattr(response, "code", 0)))
            if status in _REDIRECT_STATUSES:
                location = _header(response, "Location")
                response.close()
                if redirects >= _MAX_REDIRECTS or not location:
                    raise ThemeTransportError(
                        "redirect_rejected", "Theme redirect limit was exceeded"
                    )
                target = urljoin(target, location)
                self._validate_target(target)
                continue
            if status == 429:
                response.close()
                raise ThemeTransportError("rate_limited", "Theme service rate limit was reached")
            if status != 200:
                response.close()
                raise ThemeTransportError("http_status", "Theme service returned an invalid status")
            self._set_read_timeout(response)
            return response
        raise ThemeTransportError("redirect_rejected", "Theme redirect limit was exceeded")

    def _read_block(self, response: Any, deadline: float, remaining: int) -> bytes:
        self._check_deadline(deadline)
        try:
            # One extra byte distinguishes an exact fit from a truncated oversized response.
            return response.read(min(_CHUNK_BYTES, remaining + 1))
        except Exception as error:
            raise self._map_failure(error) from error

    @staticmethod
    def _require_mime(
        response: Any,
        expected: str | frozenset[str],
        code: str,
    ) -> None:
        content_type = (_header(response, "Content-Type") or "").split(";", 1)[0].strip().lower()
        expected_types = frozenset({expected}) if isinstance(expected, str) else expected
        if content_type not in expected_types:
            raise ThemeTransportError(code, "Theme response type is invalid")

    def _read_metadata(self, response: Any, deadline: float, maximum: int) -> bytes:
        body = bytearray()
        while block := self._read_block(response, deadline, maximum - len(body)):
            body.extend(block)
            if len(body) > maximum:
                raise ThemeTransportError("descriptor_too_large", "Theme metadata exceeds its size limit")
        if not body:
            return b""
        self._require_mime(response, "application/json", "invalid_descriptor")
        declared = _response_length(response)
        if declared.isdecimal() and len(body) != int(declared):
            raise ThemeTransportError("size_mismatch", "Incomplete theme metadata")
        if (_header(response, "Content-Encoding") or "").lower() == "gzip":
            try:
                with gzip.GzipFile(fileobj=io.BytesIO(body)) as stream:
                    decoded = stream.read(maximum + 1)
            except (OSError, EOFError, zlib.error) as error:
                raise ThemeTransportError("invalid_descriptor", "Invalid compressed metadata") from error
            if len(decoded) > maximum:
                raise ThemeTransportError("descriptor_too_large", "Decoded metadata exceeds its size limit")
            return decoded
        return bytes(body)

    def fetch_metadata(self, relative_path: str, *, maximum: int = _MAX_METADATA_BYTES) -> bytes:
        deadline = self._deadline()
        for encoding in ("identity", "gzip"):
            with closing(self._open_final(relative_path, "application/json", deadline, encoding=encoding)) as response:
                body = self._read_metadata(response, deadline, maximum)
                if body and encoding == "identity":
                    return body
                result = "retry" if encoding == "identity" else "empty"
                self._logger.info(
                    "Theme metadata %s variant=%s content_length=%s decoded=%d result=%s",
                    relative_path, encoding, _response_length(response), len(body),
                    "received" if body else result,
                )
                if body:
                    return body
        raise ThemeTransportError("invalid_descriptor", "Theme metadata is empty")

    def fetch_catalog(self) -> bytes:
        return self.fetch_metadata(_CATALOG_PATH)

    def download_artifact(
        self,
        relative_path: str,
        destination: str | Path,
        *,
        expected_size: int,
        expected_sha256: str,
    ) -> DownloadReceipt:
        if (
            not isinstance(expected_size, int)
            or isinstance(expected_size, bool)
            or expected_size <= 0
        ):
            raise ThemeTransportError("invalid_descriptor", "Theme artifact size is invalid")
        if expected_size > _MAX_ARTIFACT_BYTES:
            raise ThemeTransportError("artifact_too_large", "Theme artifact exceeds its size limit")
        if (
            not isinstance(expected_sha256, str)
            or len(expected_sha256) != 64
            or any(character not in _SHA256 for character in expected_sha256)
        ):
            raise ThemeTransportError("hash_mismatch", "Theme artifact digest is invalid")
        destination_path = Path(destination)
        destination_path.parent.mkdir(parents=True, exist_ok=True)
        deadline = self._deadline()
        temporary: Path | None = None
        total = 0
        outcome = "interrupted"
        response = None
        try:
            # Pages varies its cache by Accept-Encoding. An empty 200 can be cached for identity alone.
            for encoding in ("identity", "gzip"):
                length = "unavailable"
                response = self._open_final(relative_path, "application/zip", deadline, encoding=encoding)
                length = _response_length(response)
                block = self._read_block(response, deadline, expected_size)
                if block:
                    self._require_mime(response, _ZIP_CONTENT_TYPES, "invalid_archive")
                    break
                if encoding == "gzip":
                    raise ThemeTransportError("size_mismatch", "Theme archive is empty")
                response.close()
                response = None
                self._logger.info(
                    "Theme download %s variant=identity catalog=%d content_length=%s received=0 result=retry",
                    relative_path, expected_size, length,
                )
            digest = hashlib.sha256()
            with tempfile.NamedTemporaryFile(
                mode="wb",
                prefix=f".{destination_path.name}.",
                suffix=".part",
                dir=destination_path.parent,
                delete=False,
            ) as stream:
                temporary = Path(stream.name)
                while block:
                    total += len(block)
                    if total > expected_size:
                        raise ThemeTransportError(
                            "size_mismatch", "Theme artifact exceeds its declared size"
                        )
                    stream.write(block)
                    digest.update(block)
                    block = self._read_block(response, deadline, expected_size - total)
                stream.flush()
                os.fsync(stream.fileno())
            if total != expected_size:
                raise ThemeTransportError(
                    "size_mismatch", "Theme artifact size does not match its descriptor"
                )
            actual_digest = digest.hexdigest()
            if actual_digest != expected_sha256:
                raise ThemeTransportError(
                    "hash_mismatch", "Theme artifact hash does not match its descriptor"
                )
            os.replace(temporary, destination_path)
            temporary = None
            _fsync_directory(destination_path.parent)
            outcome = "verified"
            return DownloadReceipt(
                path=destination_path,
                size=total,
                sha256=actual_digest,
            )
        except ThemeTransportError as error:
            outcome = error.code
            raise
        finally:
            if response is not None:
                response.close()
            if temporary is not None:
                temporary.unlink(missing_ok=True)
            self._logger.info(
                "Theme download %s variant=%s catalog=%d content_length=%s received=%d result=%s",
                relative_path, encoding, expected_size, length, total, outcome,
            )
