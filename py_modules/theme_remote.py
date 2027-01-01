from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import stat
import math
import re
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, TypeVar

import theme_packages
from json_store import atomic_json_save
from theme_remote_contract import (
    ThemeCatalog,
    ThemeCatalogRelease,
    ThemeContractError,
    ThemeEarlyCatalog,
    ThemeEarlyRelease,
    parse_theme_catalog,
    parse_theme_early_catalog,
)
from theme_transport import ThemeTransportError


_RUNTIME_SEMVER = re.compile(
    r"^(?:v)?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:-([0-9A-Za-z.-]+))?$"
)
_SAFE_CATALOG_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_STABLE_SEMVER = re.compile(
    r"^(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)$"
)
_CACHE_SECONDS = 15 * 60
_MAX_CATALOG_BYTES = 64 * 1024
_MAX_CACHE_FILE_BYTES = 128 * 1024
_MAX_EARLY_ARCHIVE_BYTES = 64 * 1024 * 1024
_COPY_CHUNK = 1024 * 1024
_CACHE_FIELDS = frozenset({"schemaVersion", "checkedAt", "catalog"})
_Parsed = TypeVar("_Parsed")


@dataclass(frozen=True)
class OfficialThemeChannel:
    pages_base_url: str
    catalog_path: str
    early_path: str = "themes/v1/early.json"


@dataclass(frozen=True)
class ThemeRuntimeVersions:
    panel: str


class ThemeMetadataTransport(Protocol):
    def fetch_metadata(self, relative_path: str) -> bytes: ...

    def download_artifact(
        self,
        relative_path: str,
        destination: str | Path,
        *,
        expected_size: int,
        expected_sha256: str,
    ) -> object: ...


class ThemeCatalogCache(Protocol):
    def load(self) -> object | None: ...

    def save(self, payload: bytes, checked_at: float) -> None: ...


class ThemeCatalogCacheStore:
    def __init__(self, path: str | Path):
        self._path = Path(path)
        self._lock = threading.Lock()

    @staticmethod
    def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, child in pairs:
            if key in value:
                raise ValueError("duplicate cache field")
            value[key] = child
        return value

    def load(self) -> object | None:
        try:
            with self._lock:
                raw = self._path.read_bytes()
            if not raw or len(raw) > _MAX_CACHE_FILE_BYTES:
                return None
            return json.loads(raw, object_pairs_hook=self._object)
        except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError):
            return None

    def save(self, payload: bytes, checked_at: float) -> None:
        record = {
            "schemaVersion": 1,
            "checkedAt": checked_at,
            "catalog": base64.b64encode(payload).decode("ascii"),
        }
        with self._lock:
            atomic_json_save(self._path, record)


@dataclass(frozen=True)
class _CachedCatalog:
    catalog: ThemeCatalog
    checked_at: float


class ThemeRemoteError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _parse_runtime_version(
    value: str,
) -> tuple[str, str, str, tuple[str, ...]] | None:
    if not isinstance(value, str):
        return None
    match = _RUNTIME_SEMVER.fullmatch(value)
    if match is None:
        return None
    return (
        match.group(1),
        match.group(2),
        match.group(3),
        tuple(match.group(4).split(".")) if match.group(4) else (),
    )


def _compare_numeric_component(left: str, right: str) -> int:
    if len(left) != len(right):
        return 1 if len(left) > len(right) else -1
    if left == right:
        return 0
    return 1 if left > right else -1


def _runtime_meets(value: str, minimum: str) -> bool:
    running = _parse_runtime_version(value)
    required = _parse_runtime_version(minimum)
    if running is None or required is None:
        return False
    for running_component, required_component in zip(
        running[:3],
        required[:3],
        strict=True,
    ):
        comparison = _compare_numeric_component(
            running_component,
            required_component,
        )
        if comparison:
            return comparison > 0
    if not required[3]:
        return not running[3]
    if not running[3]:
        return True
    return running[3] >= required[3]


def _compatibility(
    release: ThemeCatalogRelease | ThemeEarlyRelease,
    runtime: ThemeRuntimeVersions,
) -> str:
    minimum = release.minimum_versions
    if not _runtime_meets(runtime.panel, minimum.panel):
        return "incompatible-panel"
    return "compatible"


def _presentation_dto(
    release: ThemeCatalogRelease | ThemeEarlyRelease,
    runtime: ThemeRuntimeVersions,
) -> dict[str, object]:
    return {
        "catalogId": release.catalog_id,
        "cssLoaderName": release.css_loader_name,
        "displayName": dict(release.display_name),
        "description": dict(release.description),
        "author": release.author,
        "tags": list(release.tags),
        "notes": dict(release.notes),
        "compatibility": _compatibility(release, runtime),
    }


def _theme_dto(
    release: ThemeCatalogRelease,
    runtime: ThemeRuntimeVersions,
) -> dict[str, object]:
    result: dict[str, object] = {
        **_presentation_dto(release, runtime),
        "publishedVersion": release.version,
    }
    if release.exclusive_group is not None:
        result["exclusiveGroup"] = release.exclusive_group
    return result


def _early_dto(release: ThemeEarlyRelease, runtime: ThemeRuntimeVersions) -> dict[str, object]:
    return {**_presentation_dto(release, runtime), "earlyVersion": release.version}


def _copy_hashing(source: str, destination: Path) -> tuple[int, str]:
    """Copies a user-picked archive and hashes the copy itself, so what is installed is what was checked."""
    if not isinstance(source, str) or not os.path.isabs(source):
        raise ThemeRemoteError("invalid_archive", "Archive path is invalid")
    try:
        fd = os.open(source, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError as error:
        raise ThemeRemoteError("invalid_archive", "Archive cannot be read") from error
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ThemeRemoteError("invalid_archive", "Archive is not a regular file")
    digest = hashlib.sha256()
    size = 0
    with os.fdopen(fd, "rb") as reader:
        with open(destination, "wb") as writer:
            while chunk := reader.read(_COPY_CHUNK):
                size += len(chunk)
                if size > _MAX_EARLY_ARCHIVE_BYTES:
                    raise ThemeRemoteError("invalid_archive", "Archive is too large")
                digest.update(chunk)
                writer.write(chunk)
    return size, digest.hexdigest()


class ThemeRemoteService:
    def __init__(
        self,
        channel: OfficialThemeChannel | None,
        *,
        transport: ThemeMetadataTransport | None,
        runtime_versions: Callable[[], ThemeRuntimeVersions],
        cache: ThemeCatalogCache | None = None,
        early_cache: ThemeCatalogCache | None = None,
        cache_error_logger: Callable[[str], None] | None = None,
        clock: Callable[[], float] = time.time,
    ):
        if channel is not None and transport is None:
            raise ValueError("An enabled theme channel requires a transport")
        self._channel = channel
        self._transport = transport
        self._runtime_versions = runtime_versions
        self._cache_store = cache
        self._early_cache_store = early_cache
        self._cache_error_logger = cache_error_logger
        self._clock = clock
        self._memory: _CachedCatalog | None = None
        self._last_check: tuple[str, str | None, float] | None = None
        # The catalog last shown to the user, including the disk copy served while offline.
        self._served: _CachedCatalog | None = None
        self._early: tuple[ThemeEarlyCatalog, float] | None = None
        self._lock = threading.Lock()
        self._stopping = False
        self._active_preparations = 0

    def _require_running(self) -> None:
        if self._stopping:
            raise ThemeRemoteError("lifecycle_stopping", "Theme service is stopping")

    def check_releases(self, force: bool = False) -> dict[str, object]:
        try:
            result = self._check_releases(force)
        except Exception as error:
            with self._lock:
                self._last_check = ("error", type(error).__name__, float(self._clock()))
            raise
        status = result.get("status")
        code = result.get("code")
        with self._lock:
            self._last_check = (
                str(status),
                code if isinstance(code, str) else None,
                float(self._clock()),
            )
        return result

    def diagnostics(self) -> dict[str, object]:
        """Last catalog check since this process started and the versions it published; never touches the network."""
        with self._lock:
            last = self._last_check
            memory = self._memory or self._served
        now = float(self._clock())
        report: dict[str, object] = {"checked": last is not None}
        if last is not None:
            report["status"] = last[0]
            if last[1] is not None:
                report["code"] = last[1]
            report["checked_ago_s"] = max(0, int(now - last[2]))
        if memory is not None:
            report["published"] = {
                release.css_loader_name: release.version for release in memory.catalog.themes
            }
            report["catalog_age_s"] = max(0, int(now - memory.checked_at))
        return report

    def _check_releases(self, force: bool = False) -> dict[str, object]:
        if self._channel is None:
            return {"status": "disabled"}
        with self._lock:
            if self._stopping:
                return self._lifecycle_failure()
            now = float(self._clock())
            memory = self._memory
            if (
                not force
                and memory is not None
                and math.isfinite(now)
                and 0 <= now - memory.checked_at < _CACHE_SECONDS
            ):
                return self._success(memory.catalog, memory.checked_at)

        try:
            payload, catalog = self._fetch_catalog()
        except ThemeTransportError as error:
            return self._fallback_or_failure(error.code, self._transport_failure(error))
        except ThemeContractError:
            failure = {
                "status": "recoverable-failure",
                "code": "invalid_descriptor",
                "retryable": True,
            }
            return self._fallback_or_failure("invalid_descriptor", failure)

        checked_at = float(self._clock())
        if not math.isfinite(checked_at) or checked_at < 0:
            checked_at = 0.0
        result = self._success(catalog, checked_at)
        with self._lock:
            if self._stopping:
                return self._lifecycle_failure()
            self._memory = _CachedCatalog(catalog, checked_at)

        if self._cache_store is not None:
            try:
                self._cache_store.save(payload, checked_at)
            except Exception as error:  # noqa: BLE001
                if self._cache_error_logger is not None:
                    self._cache_error_logger(type(error).__name__)
        return result

    def prepare_install(
        self,
        theme_id: str,
        expected_version: str,
        themes_root: str | Path,
        receipts_path: str | Path,
    ) -> dict[str, object]:
        with self._lock:
            self._require_running()
        if (
            not isinstance(theme_id, str)
            or _SAFE_CATALOG_ID.fullmatch(theme_id) is None
        ):
            raise ThemeRemoteError("unsupported_theme", "Theme id is invalid")
        if (
            not isinstance(expected_version, str)
            or _STABLE_SEMVER.fullmatch(expected_version) is None
        ):
            raise ThemeRemoteError("invalid_descriptor", "Theme version is invalid")

        try:
            _, catalog = self._fetch_catalog()
        except ThemeTransportError as error:
            raise ThemeRemoteError(error.code, "Official theme catalog is unavailable") from error
        except ThemeContractError as error:
            raise ThemeRemoteError("invalid_descriptor", "Official theme catalog is invalid") from error

        release = next(
            (candidate for candidate in catalog.themes if candidate.catalog_id == theme_id),
            None,
        )
        if release is None:
            raise ThemeRemoteError("unsupported_theme", "Theme is not in the live catalog")
        if release.version != expected_version:
            raise ThemeRemoteError(
                "publication_changed",
                "Published theme version changed after confirmation",
            )
        compatibility = _compatibility(release, self._runtime_versions())
        if compatibility != "compatible":
            raise ThemeRemoteError(
                compatibility.replace("-", "_"),
                "Published theme is incompatible with the running environment",
            )

        def download(archive: Path) -> None:
            if self._transport is None:
                raise ThemeRemoteError("channel_disabled", "Official theme updates are disabled")
            try:
                self._transport.download_artifact(
                    f"themes/v1/{release.catalog_id}/{release.version}/theme.zip",
                    archive,
                    expected_size=release.artifact.size,
                    expected_sha256=release.artifact.sha256,
                )
            except ThemeTransportError as error:
                raise ThemeRemoteError(error.code, "Official theme download failed") from error

        return self.prepare_download(
            {
                "schemaVersion": 1,
                "id": release.catalog_id,
                "cssLoaderName": release.css_loader_name,
                "version": release.version,
                "artifact": {
                    "file": "theme.zip",
                    "size": release.artifact.size,
                    "sha256": release.artifact.sha256,
                },
            },
            download,
            themes_root,
            receipts_path,
        )

    def prepare_download(
        self,
        descriptor: dict[str, object],
        download: Callable[[Path], None],
        themes_root: str | Path,
        receipts_path: str | Path,
    ) -> dict[str, object]:
        """`download` leaves the verified archive at the path it is given."""
        with self._lock:
            self._require_running()
        root = Path(themes_root)
        root.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix=".panel-theme-download-",
            dir=root.parent,
        ) as temporary:
            archive = Path(temporary) / "theme.zip"
            download(archive)
            with self._lock:
                self._require_running()
                self._active_preparations += 1
            try:
                return theme_packages.prepare_theme_archive(
                    archive,
                    descriptor,
                    root,
                    receipts_path=receipts_path,
                )
            finally:
                with self._lock:
                    self._active_preparations -= 1

    def check_early(self, force: bool = False) -> dict[str, object]:
        if self._channel is None:
            return {"status": "disabled"}
        with self._lock:
            if self._stopping:
                return self._lifecycle_failure()
            now = float(self._clock())
            early = self._early
            if not force and early is not None and math.isfinite(now) and 0 <= now - early[1] < _CACHE_SECONDS:
                return self._early_success(early[0])
        try:
            payload, catalog = self._fetch_early()
        except ThemeTransportError as error:
            return self._early_fallback_or_failure(error.code, self._transport_failure(error))
        except ThemeContractError:
            failure = {"status": "recoverable-failure", "code": "invalid_descriptor", "retryable": True}
            return self._early_fallback_or_failure("invalid_descriptor", failure)
        checked_at = float(self._clock())
        if not math.isfinite(checked_at) or checked_at < 0:
            checked_at = 0.0
        result = self._early_success(catalog)
        with self._lock:
            if self._stopping:
                return self._lifecycle_failure()
            self._early = (catalog, checked_at)
        if self._early_cache_store is not None:
            try:
                self._early_cache_store.save(payload, checked_at)
            except Exception as error:  # noqa: BLE001
                if self._cache_error_logger is not None:
                    self._cache_error_logger(type(error).__name__)
        return result

    def prepare_early_install(
        self,
        archive_path: str,
        themes_root: str | Path,
        receipts_path: str | Path,
        *,
        catalog_id: str | None = None,
        accepts: Callable[[str, int, str], bool] | None = None,
    ) -> dict[str, object]:
        with self._lock:
            self._require_running()
        root = Path(themes_root)
        root.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".panel-theme-early-", dir=root.parent) as temporary:
            archive = Path(temporary) / "theme.zip"
            size, digest = _copy_hashing(archive_path, archive)
            # A fresh read: an archive is only accepted against what is published now, never the
            # copy persisted for offline listing.
            try:
                _, catalog = self._fetch_early()
            except ThemeTransportError as error:
                raise ThemeRemoteError(error.code, "Early theme list is unavailable") from error
            except ThemeContractError as error:
                raise ThemeRemoteError("invalid_descriptor", "Early theme list is invalid") from error
            match = next(
                (
                    (release, artifact)
                    for release in catalog.themes
                    for artifact in release.artifacts
                    if artifact.sha256 == digest and artifact.size == size
                ),
                None,
            )
            if match is None:
                raise ThemeRemoteError("unknown_archive", "Archive is not a published early build")
            release, artifact = match
            if accepts is not None and not accepts(release.catalog_id, size, digest):
                raise ThemeRemoteError("unknown_archive", "Archive is not in the signed list")
            if catalog_id is not None and release.catalog_id != catalog_id:
                raise ThemeRemoteError("identity_mismatch", "Archive belongs to a different theme")
            compatibility = _compatibility(release, self._runtime_versions())
            if compatibility != "compatible":
                raise ThemeRemoteError(compatibility.replace("-", "_"), "Early theme is incompatible with the running environment")
            with self._lock:
                self._require_running()
                self._active_preparations += 1
            descriptor = {
                "schemaVersion": 1,
                "id": release.catalog_id,
                "cssLoaderName": release.css_loader_name,
                "version": artifact.version,
                "artifact": {"file": "theme.zip", "size": artifact.size, "sha256": artifact.sha256},
            }
            try:
                result = theme_packages.prepare_theme_archive(archive, descriptor, root, receipts_path=receipts_path)
            finally:
                with self._lock:
                    self._active_preparations -= 1
            return {**result, "catalogId": release.catalog_id, "version": artifact.version}

    def _fetch_early(self) -> tuple[bytes, ThemeEarlyCatalog]:
        if self._transport is None or self._channel is None:
            raise ThemeRemoteError("channel_disabled", "Official theme updates are disabled")
        payload = self._transport.fetch_metadata(self._channel.early_path)
        return payload, parse_theme_early_catalog(payload)

    def _early_fallback_or_failure(self, code: str, failure: dict[str, object]) -> dict[str, object]:
        """Without the network, the last verified early list keeps solo-early themes on screen."""
        with self._lock:
            if self._stopping:
                return self._lifecycle_failure()
            memory = self._early
        catalog = memory[0] if memory is not None else self._load_persisted_early()
        if catalog is None:
            return failure
        return {**self._early_success(catalog), "status": "cached", "code": code, "retryable": True}


    def _early_success(self, catalog: ThemeEarlyCatalog) -> dict[str, object]:
        runtime = self._runtime_versions()
        return {"status": "published", "themes": [_early_dto(release, runtime) for release in catalog.themes]}

    def _fetch_catalog(self) -> tuple[bytes, ThemeCatalog]:
        if self._transport is None or self._channel is None:
            raise ThemeTransportError("channel_disabled", "Theme channel is disabled")
        payload = self._transport.fetch_metadata(self._channel.catalog_path)
        return payload, parse_theme_catalog(payload, self._channel.pages_base_url)

    def _load_persisted(self) -> _CachedCatalog | None:
        channel = self._channel
        if channel is None:
            return None
        loaded = self._load_persisted_list(
            self._cache_store,
            lambda payload: parse_theme_catalog(payload, channel.pages_base_url),
        )
        return None if loaded is None else _CachedCatalog(*loaded)

    def _load_persisted_early(self) -> ThemeEarlyCatalog | None:
        if self._channel is None:
            return None
        loaded = self._load_persisted_list(self._early_cache_store, parse_theme_early_catalog)
        return None if loaded is None else loaded[0]

    def _load_persisted_list(
        self,
        store: ThemeCatalogCache | None,
        parse: Callable[[bytes], _Parsed],
    ) -> tuple[_Parsed, float] | None:
        """A persisted list, revalidated with its own contract; anything unreadable is no copy."""
        if store is None:
            return None
        try:
            record = store.load()
            if not isinstance(record, dict) or frozenset(record) != _CACHE_FIELDS:
                return None
            if record.get("schemaVersion") != 1 or isinstance(
                record.get("schemaVersion"), bool
            ):
                return None
            checked_at = record.get("checkedAt")
            encoded = record.get("catalog")
            if (
                not isinstance(checked_at, (int, float))
                or isinstance(checked_at, bool)
                or not math.isfinite(float(checked_at))
                or float(checked_at) < 0
                or not isinstance(encoded, str)
                or len(encoded) > ((_MAX_CATALOG_BYTES + 2) // 3) * 4
            ):
                return None
            payload = base64.b64decode(encoded, validate=True)
            if base64.b64encode(payload).decode("ascii") != encoded:
                return None
            return parse(payload), float(checked_at)
        except (
            binascii.Error,
            ThemeContractError,
            UnicodeEncodeError,
            ValueError,
        ):
            return None
        except Exception as error:  # noqa: BLE001
            if self._cache_error_logger is not None:
                self._cache_error_logger(type(error).__name__)
            return None

    def _fallback_or_failure(
        self,
        code: str,
        failure: dict[str, object],
    ) -> dict[str, object]:
        with self._lock:
            if self._stopping:
                return self._lifecycle_failure()
            memory = self._memory
        cached = memory if memory is not None else self._load_persisted()
        if cached is None:
            return failure
        with self._lock:
            self._served = cached
        result = self._success(cached.catalog, cached.checked_at)
        result.update({"status": "cached", "code": code, "retryable": True})
        return result

    def _success(
        self,
        catalog: ThemeCatalog,
        checked_at: float,
    ) -> dict[str, object]:
        runtime = self._runtime_versions()
        return {
            "status": "published",
            "checkedAt": checked_at,
            "themes": [_theme_dto(release, runtime) for release in catalog.themes],
        }

    @staticmethod
    def _transport_failure(error: ThemeTransportError) -> dict[str, object]:
        status = (
            "temporarily-unavailable"
            if error.code in {"offline", "timeout", "rate_limited", "http_status"}
            else "recoverable-failure"
        )
        return {"status": status, "code": error.code, "retryable": True}

    @staticmethod
    def _lifecycle_failure() -> dict[str, object]:
        return {
            "status": "recoverable-failure",
            "code": "lifecycle_stopping",
            "retryable": False,
        }

    def close(self) -> None:
        with self._lock:
            self._stopping = True
            self._memory = None
            self._early = None
