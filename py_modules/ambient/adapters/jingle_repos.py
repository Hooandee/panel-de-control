"""Jingle packs hosted on GitHub: download, cache and look up the jingle of a game.

`refresh` blocks on the network and is meant for a worker thread; `status` and `lookup` only read memory.
"""
from __future__ import annotations

import http.client
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import zlib
from typing import Any, Optional

from json_store import atomic_json_save

from ..core.jingles import MAX_PACKS, MAX_TITLE, entry_title, is_pc_platform, parse_slug, query_keys, title_keys, title_year
from .remote_sources import Opener, build_request, default_opener

INDEX_FILE = "index.json"
BRANCHES = ("main", "master")
MAX_INDEX_BYTES = 16 * 1024 * 1024
MAX_ENTRIES = 50000
FRESH_SEC = 24 * 3600
TIMEOUT_SEC = 20.0
AUDIO_EXTENSIONS = (".ogg", ".mp3", ".wav", ".flac", ".m4a", ".opus")
RAW_BASE = "https://raw.githubusercontent.com"


class _Fail(Exception):
    def __init__(self, error: str):
        super().__init__(error)
        self.error = error


def _safe_path(file: Any) -> Optional[str]:
    """Repository-relative audio path, or None for anything that could leave the repository."""
    if not isinstance(file, str) or not 0 < len(file) <= 512 or "\\" in file or file.startswith("/"):
        return None
    if any(ord(ch) < 32 or ch == "\x7f" or 0xD800 <= ord(ch) <= 0xDFFF for ch in file):
        return None
    if any(part in ("", ".", "..") for part in file.split("/")):
        return None
    return file if file.lower().endswith(AUDIO_EXTENSIONS) else None


def _creator(entry: dict[str, Any], file: str) -> str:
    for key in ("creator", "author"):
        if isinstance(entry.get(key), str) and entry[key].strip():
            return entry[key].strip()[:80]
    parts = file.split("/")
    stem = parts[-1].rsplit(".", 1)[0].rstrip()
    if stem.endswith(")") and "(" in stem:
        return stem[stem.rfind("(") + 1:-1].strip()[:80]
    return parts[-2][:80] if len(parts) >= 3 else ""


def _sections(raw: Any) -> list[tuple[str, list[Any]]]:
    """Cocoon has both flat entries and platform-specific lists."""
    if isinstance(raw, list):
        return [("", raw)]
    if not isinstance(raw, dict):
        return []
    return [(key, value) for key, value in raw.items() if isinstance(value, list)]


class _Pack:
    def __init__(self, slug: str, name: str, keys: dict[str, dict[str, list[dict[str, Any]]]], count: int):
        self.slug, self.name, self.keys, self.count = slug, name, keys, count


def build_pack(slug: str, branch: str, raw: Any) -> _Pack:
    """Index of a downloaded index.json; raises _Fail("invalid") when it holds no usable jingle."""
    keys: dict[str, dict[str, list[dict[str, Any]]]] = {"exact": {}, "edition": {}}
    seen: set[str] = set()
    for platform, entries in _sections(raw):
        pc = is_pc_platform(platform[:MAX_TITLE])
        for entry in entries:
            if len(seen) >= MAX_ENTRIES:
                break
            file = _safe_path(entry.get("file")) if isinstance(entry, dict) else None
            if file is None or file in seen:
                continue
            stem = file.rsplit("/", 1)[-1].rsplit(".", 1)[0]
            raw_title = entry.get("game") or entry.get("name")
            title = entry_title(raw_title if isinstance(raw_title, str) else stem, stem)
            exact, edition = title_keys(title)
            if not exact:
                continue
            seen.add(file)
            item = {
                "url": f"{RAW_BASE}/{slug}/{branch}/{urllib.parse.quote(file, safe='/')}",
                "game": title, "creator": _creator(entry, file), "pc": pc,
                "year": title_year(title),
            }
            keys["exact"].setdefault(exact, []).append(item)
            keys["edition"].setdefault(edition, []).append(item)
    if not seen:
        raise _Fail("invalid")
    name = raw.get("name") if isinstance(raw, dict) else None
    return _Pack(slug, name.strip()[:120] if isinstance(name, str) and name.strip() else slug.split("/")[1], keys, len(seen))


class JingleCatalog:
    def __init__(self, cache_dir: str, opener: Opener = default_opener, clock=time.time):
        self._dir = cache_dir
        self._opener = opener
        self._clock = clock
        self._lock = threading.Lock()
        self._packs: dict[str, _Pack] = {}
        self._meta: dict[str, dict[str, Any]] = {}
        self._errors: dict[str, Optional[str]] = {}
        self._slug_locks = [threading.Lock() for _ in range(16)]

    def refresh(self, slug: str) -> dict[str, Any]:
        """Loads the cached copy, then revalidates it once it is 24 h old. Keeps the copy on failure."""
        canonical = parse_slug(slug)
        if canonical is None:
            return {"slug": str(slug)[:200], "name": "", "count": 0, "updated": 0, "error": "invalid"}
        key = canonical.lower()
        with self._slug_locks[hash(key) % len(self._slug_locks)]:
            with self._lock:
                loaded = key in self._meta
            if not loaded:
                self._load_cache(canonical)
            with self._lock:
                meta = dict(self._meta.get(key) or {})
            fresh = meta and self._clock() - meta["fetched"] < FRESH_SEC
            if not fresh:
                error = None
                try:
                    self._download(canonical, meta)
                except _Fail as fail:
                    error = fail.error
                with self._lock:
                    self._errors[key] = error
        return self.status(canonical)

    def prune(self, keep: list[str]) -> None:
        """Bound the working set when packs are removed or replaced."""
        active = {slug.lower() for slug in keep}
        with self._lock:
            for key in (self._packs.keys() | self._errors.keys()) - active:
                self._packs.pop(key, None)
                self._meta.pop(key, None)
                self._errors.pop(key, None)
        try:
            names = os.listdir(self._dir)
            if len(names) <= MAX_PACKS:
                return
            retained = {self._cache_path(slug) for slug in keep}
            for name in names:
                path = os.path.join(self._dir, name)
                if name.endswith(".json") and path not in retained:
                    os.unlink(path)
        except OSError:
            pass

    def status(self, slug: str) -> dict[str, Any]:
        canonical = parse_slug(slug)
        if canonical is None:
            return {"slug": str(slug)[:200], "name": "", "count": 0, "updated": 0, "error": "invalid"}
        key = canonical.lower()
        with self._lock:
            pack, meta, error = self._packs.get(key), self._meta.get(key) or {}, self._errors.get(key)
        return {
            "slug": pack.slug if pack else canonical, "name": pack.name if pack else "",
            "count": pack.count if pack else 0, "updated": int(meta["fetched"]) if pack and "fetched" in meta else 0,
            "error": error,
        }

    def lookup(self, slugs: list[str], appid: str, name: str, store: bool) -> Optional[dict[str, Any]]:
        """Best jingle among the given packs: exact title before edition match and, for Steam games,
        PC before consoles. Ties resolve by appid so a game keeps the same jingle across launches.
        """
        exact, edition = query_keys(name or "", store)
        if not exact:
            return None
        year = title_year(name[:MAX_TITLE]) if store else None
        wanted = list(dict.fromkeys(s.lower() for s in (parse_slug(x) for x in slugs or []) if s))
        with self._lock:
            packs = [self._packs[k] for k in wanted if k in self._packs]
        for tier, query in (("exact", exact), ("edition", edition)):
            found = [(item, pack.slug) for pack in packs for item in pack.keys[tier].get(query, ())
                     if not (year and item["year"] and item["year"] != year)]
            if not found:
                continue
            if store:
                found = [c for c in found if c[0]["pc"]] or found
            found.sort(key=lambda c: c[0]["url"])
            item, pack_slug = found[zlib.crc32(str(appid or name).encode("utf-8")) % len(found)]
            return {"url": item["url"], "game": item["game"], "creator": item["creator"], "pack": pack_slug, "tier": tier}
        return None

    def _cache_path(self, slug: str) -> str:
        return os.path.join(self._dir, slug.lower().replace("/", "__") + ".json")

    def _load_cache(self, slug: str) -> None:
        path = self._cache_path(slug)
        try:
            with open(path, encoding="utf-8") as f:
                cached = json.load(f)
                fetched = os.fstat(f.fileno()).st_mtime
            if cached.get("branch") not in BRANCHES:
                return
            pack = build_pack(slug, cached["branch"], cached.get("index"))
            meta = {"branch": cached["branch"], "etag": cached.get("etag"), "fetched": fetched}
        except (OSError, ValueError, AttributeError, RecursionError, _Fail):
            return
        with self._lock:
            self._packs[slug.lower()], self._meta[slug.lower()] = pack, meta

    def _store(self, slug: str, meta: dict[str, Any], pack: Optional[_Pack] = None, raw: Any = None) -> None:
        with self._lock:
            self._meta[slug.lower()] = meta
            if pack is not None:
                self._packs[slug.lower()] = pack
        path = self._cache_path(slug)
        try:
            if pack is not None:
                atomic_json_save(path, {"branch": meta["branch"], "etag": meta["etag"], "index": raw})
            # A 304 renews the copy without rewriting the whole catalogue.
            os.utime(path, (meta["fetched"], meta["fetched"]))
        except OSError:
            pass

    def _download(self, slug: str, meta: dict[str, Any]) -> None:
        branches = sorted(BRANCHES, key=lambda b: b != meta.get("branch"))
        for branch in branches:
            request = build_request(f"{RAW_BASE}/{slug}/{branch}/{INDEX_FILE}")
            if branch == meta.get("branch") and isinstance(meta.get("etag"), str):
                request.add_header("If-None-Match", meta["etag"])
            try:
                with self._opener(request, TIMEOUT_SEC) as response:
                    if getattr(response, "status", 200) == 304:
                        return self._revalidated(slug, meta)
                    body = response.read(MAX_INDEX_BYTES + 1)
                    etag = response.headers.get("ETag")
            except urllib.error.HTTPError as err:
                if err.code == 304:
                    return self._revalidated(slug, meta)
                if err.code == 404:
                    continue
                raise _Fail("network") from err
            except (OSError, ValueError, http.client.HTTPException) as err:
                raise _Fail("network") from err
            if len(body) > MAX_INDEX_BYTES:
                raise _Fail("invalid")
            try:
                raw = json.loads(body.decode("utf-8-sig"))
            except (ValueError, RecursionError) as err:
                raise _Fail("invalid") from err
            pack = build_pack(slug, branch, raw)
            meta = {"etag": etag if isinstance(etag, str) else None, "branch": branch, "fetched": self._clock()}
            self._store(slug, meta, pack, raw)
            return None
        raise _Fail("missing")

    def _revalidated(self, slug: str, meta: dict[str, Any]) -> None:
        self._store(slug, {**meta, "fetched": self._clock()})
