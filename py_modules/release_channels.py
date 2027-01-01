"""Which build each product offers: the published release list, the channel chosen on this device and the result."""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from json_store import atomic_json_save
from release_signature import open_signed
from theme_remote_contract import (
    _LOCALES,
    _MAX_ARTIFACT_BYTES,
    _MAX_DESCRIPTION_LENGTH,
    _MAX_DISPLAY_NAME_LENGTH,
    _MAX_NOTE_LENGTH,
    _SAFE_CATALOG_ID,
    _SHA256,
    ThemeContractError,
    _author,
    _css_loader_name,
    _decode_json,
    _fail,
    _localized,
    _object,
    _safe_id,
    _stable_version,
    _tags,
    normalize_pages_base_url,
)

MAX_RELEASE_LIST_BYTES = 256 * 1024
# The list travels inside a JSON string, where every quote and line break takes two bytes.
MAX_SIGNED_LIST_BYTES = 2 * MAX_RELEASE_LIST_BYTES + 4096
# Our own copy escapes every accent, which makes it up to three times longer.
_MAX_STORED_LIST_BYTES = 3 * MAX_RELEASE_LIST_BYTES + 4096
STABLE = "stable"
EARLY = "early"
_CHANNELS = (STABLE, EARLY)
_PLATFORMS = {"theme": ("any",), "app": ("linux", "windows")}
_APP_URL = re.compile(
    r"https://github\.com/Hooandee/panel-de-control/releases/download/[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*"
)
_MAX_VERSION_LENGTH = 32


@dataclass(frozen=True, slots=True)
class Artifact:
    size: int
    sha256: str
    url: str | None


@dataclass(frozen=True, slots=True)
class Build:
    version: str
    public: bool
    minimum_panel: str
    notes: Mapping[str, str]
    artifacts: Mapping[str, Artifact]


@dataclass(frozen=True, slots=True)
class Product:
    id: str
    kind: str
    css_loader_name: str | None
    display_name: Mapping[str, str]
    description: Mapping[str, str]
    author: str
    tags: tuple[str, ...]
    exclusive_group: str | None
    channels: Mapping[str, str]
    builds: Mapping[str, Build]


@dataclass(frozen=True, slots=True)
class ReleaseList:
    revision: int
    products: Mapping[str, Product]


@dataclass(frozen=True, slots=True)
class Offer:
    """`none`, `install`, `update`, `return` to an older stable build, or `needs_panel`."""

    channel: str
    action: str
    build: Build | None = None

    @property
    def source(self) -> str | None:
        if self.build is None or self.action == "needs_panel":
            return None
        return "pages" if self.build.public else "connect"


def _version(value: object) -> str:
    version = _stable_version(value, "Build version")
    if len(version) > _MAX_VERSION_LENGTH:
        _fail("Build version is too long")
    return version


def _order(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def _artifact(value: object, *, public: bool, expected_url: Callable[[str], bool]) -> Artifact:
    raw = _object(value, "Build artifact")
    size, digest, url = raw.get("size"), raw.get("sha256"), raw.get("url")
    if not isinstance(size, int) or isinstance(size, bool) or not 0 < size <= _MAX_ARTIFACT_BYTES:
        _fail("Build artifact size is invalid")
    if not isinstance(digest, str) or _SHA256.fullmatch(digest) is None:
        _fail("Build artifact digest is invalid")
    if public and not (isinstance(url, str) and expected_url(url)):
        _fail("Build artifact URL is invalid")
    return Artifact(size, digest, url if public else None)


def _build(value: object, product_id: str, kind: str, base: str) -> Build:
    raw = _object(value, "Build")
    version = _version(raw.get("version"))
    if raw.get("access") not in ("public", "early"):
        _fail("Build access is invalid")
    public = raw["access"] == "public"

    def expected_url(url: str) -> bool:
        if kind == "theme":
            return url == f"{base}/themes/v1/{product_id}/{version}/theme.zip"
        return _APP_URL.fullmatch(url) is not None

    artifacts = _object(raw.get("artifacts"), "Build artifacts")
    return Build(
        version=version,
        public=public,
        minimum_panel=_version(_object(raw.get("minimumVersions"), "Minimum versions").get("panel")),
        notes=_texts(raw["notes"], "Build notes", _MAX_NOTE_LENGTH) if "notes" in raw else {},
        artifacts={
            platform: _artifact(artifacts[platform], public=public, expected_url=expected_url)
            for platform in _PLATFORMS[kind]
            if platform in artifacts
        },
    )


def _texts(value: object, label: str, maximum: int) -> Mapping[str, str]:
    """Languages this version does not know are for later ones."""
    texts = _object(value, label)
    return _localized({locale: texts[locale] for locale in _LOCALES if locale in texts}, label, maximum)


def _product(value: object, base: str) -> Product:
    raw = _object(value, "Product")
    product_id = _safe_id(raw.get("id"), "Product id")
    kind = raw.get("kind")
    if kind not in _PLATFORMS:
        _fail("Product kind is unknown")
    releases = raw.get("releases")
    if not isinstance(releases, list):
        _fail("Product releases are invalid")
    builds = [_build(release, product_id, kind, base) for release in releases]
    by_version = {build.version: build for build in builds}
    if len(by_version) != len(builds):
        _fail("Product releases repeat a version")
    pointers = _object(raw.get("channels"), "Product channels")
    channels = {channel: _version(pointers[channel]) for channel in _CHANNELS if channel in pointers}
    if not channels or not set(channels.values()) <= set(by_version):
        _fail("Product channels are invalid")
    if STABLE in channels and not by_version[channels[STABLE]].public:
        _fail("Stable build is not public")
    return Product(
        id=product_id,
        kind=kind,
        css_loader_name=_css_loader_name(raw.get("cssLoaderName")) if kind == "theme" else None,
        display_name=_texts(raw.get("displayName"), "Product name", _MAX_DISPLAY_NAME_LENGTH),
        description=_texts(raw.get("description"), "Product description", _MAX_DESCRIPTION_LENGTH),
        author=_author(raw.get("author")),
        tags=_tags(raw.get("tags")),
        exclusive_group=_safe_id(raw["exclusiveGroup"], "Exclusive group") if "exclusiveGroup" in raw else None,
        channels=channels,
        builds=by_version,
    )


def parse_release_list(payload: bytes, pages_base_url: str) -> ReleaseList:
    """Unknown fields are ignored and a product this version cannot read is left out, so the list can grow."""
    raw = _object(_decode_json(payload, "Release list", MAX_RELEASE_LIST_BYTES), "Release list")
    if raw.get("schemaVersion") != 2 or not isinstance(raw.get("products"), list):
        _fail("Release list schema is unsupported")
    revision = raw.get("revision")
    if not isinstance(revision, int) or isinstance(revision, bool) or revision < 1:
        _fail("Release list revision is invalid")
    base = normalize_pages_base_url(pages_base_url)
    products: dict[str, Product] = {}
    for value in raw["products"]:
        try:
            product = _product(value, base)
        except ThemeContractError:
            continue
        if product.id in products:
            _fail("Release list repeats a product")
        products[product.id] = product
    return ReleaseList(revision, products)


class NewestList:
    """The newest list signed by us that this device has seen. It outlives restarts, so nobody can bring an older one
    back, and Panel keeps offering what it knew while the published one cannot be read."""

    def __init__(self, path: str | Path, pages_base_url: str, keys: tuple[str, ...]):
        self._path = Path(path)
        self._base = pages_base_url
        self._keys = keys
        self._lock = threading.Lock()
        self._known: ReleaseList | None = None
        self._loaded = False
        self._damaged = False
        self._unsaved = False

    @property
    def enabled(self) -> bool:
        return bool(self._keys)

    @property
    def readable(self) -> bool:
        """False while there is a stored list that cannot be read, so what it names is not known."""
        with self._lock:
            self._current()
            return self._loaded and not self._damaged

    def _open(self, envelope: bytes, maximum: int) -> ReleaseList:
        return parse_release_list(open_signed(envelope, self._keys, maximum), self._base)

    def _current(self) -> ReleaseList | None:
        if not self._loaded:
            try:
                self._known = self._open(self._path.read_bytes(), _MAX_STORED_LIST_BYTES)
            except FileNotFoundError:
                self._known = None
            except ThemeContractError:
                self._known, self._damaged = None, True
            except OSError:
                return None  # Not now, which does not mean there is none.
            self._loaded = True
        return self._known

    def get(self) -> ReleaseList | None:
        with self._lock:
            return self._current()

    def offer(self, envelope: bytes) -> ReleaseList:
        """The newest of the two. Raises ThemeContractError when this one is not ours."""
        published = self._open(envelope, MAX_SIGNED_LIST_BYTES)
        with self._lock:
            known = self._current()
            if not self._loaded:
                _fail("The stored release list cannot be read")
            if known is not None and (published.revision < known.revision or (published.revision == known.revision and not self._unsaved)):
                return known
            self._known, self._damaged, self._unsaved = published, False, True
            try:
                atomic_json_save(self._path, json.loads(envelope))
                self._unsaved = False
            except OSError:
                pass  # Tried again with the next answer: until then a restart would forget this revision.
            return published


def current_channel(product: Product, saved: str | None, installed: str | None) -> str:
    if STABLE not in product.channels:
        return EARLY
    if saved in _CHANNELS:
        return saved
    if installed is None or EARLY not in product.channels:
        return STABLE
    build = product.builds.get(installed)
    if build is not None:
        return STABLE if build.public else EARLY
    try:
        # A build the list no longer names, past stable: it came from early.
        return EARLY if _order(_version(installed)) > _order(product.channels[STABLE]) else STABLE
    except ThemeContractError:
        return STABLE


def resolve_offer(
    product: Product,
    *,
    saved: str | None,
    installed: str | None,
    panel_meets: Callable[[str], bool],
) -> Offer:
    channel = current_channel(product, saved, installed)
    build = product.builds[product.channels.get(channel) or product.channels[STABLE]]
    action = "install"
    if installed is not None:
        try:
            present = _order(_version(installed))
        except ThemeContractError:
            return Offer(channel, "none")
        target = _order(build.version)
        if target == present or (target < present and channel == EARLY):
            return Offer(channel, "none")
        action = "update" if target > present else "return"
    if not panel_meets(build.minimum_panel):
        return Offer(channel, "needs_panel", build)
    return Offer(channel, action, build)


class ChannelChoices:
    """The channel chosen for each product. An unreadable file counts as nothing chosen."""

    def __init__(self, path: str | Path):
        self._path = Path(path)
        self._lock = threading.Lock()

    def _load(self) -> dict[str, str]:
        try:
            raw = json.loads(self._path.read_bytes())
        except (OSError, ValueError):
            return {}
        if not isinstance(raw, dict):
            return {}
        return {key: value for key, value in raw.items() if _SAFE_CATALOG_ID.fullmatch(key) and value in _CHANNELS}

    def get(self, product_id: str) -> str | None:
        with self._lock:
            return self._load().get(product_id)

    def set(self, product_id: str, channel: str) -> None:
        if channel not in _CHANNELS or _SAFE_CATALOG_ID.fullmatch(product_id) is None:
            raise ValueError("invalid channel choice")
        with self._lock:
            choices = self._load()
            if choices.get(product_id) != channel:
                atomic_json_save(self._path, {**choices, product_id: channel})
