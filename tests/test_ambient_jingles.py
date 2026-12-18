import email.message
import io
import json
import threading
import urllib.error
from pathlib import Path

import pytest

from ambient.adapters import jingle_repos
from ambient.adapters.jingle_repos import JingleCatalog
from ambient.core.jingles import normalize_packs, parse_slug, query_keys, tokens

CONTRACT = Path(__file__).resolve().parent.parent / "shared" / "contracts" / "ambient" / "jingles"
LOOKUP = json.loads((CONTRACT / "lookup-cases.json").read_text(encoding="utf-8"))
RAW = "https://raw.githubusercontent.com"


class Response(io.BytesIO):
    def __init__(self, body: bytes, etag=None):
        super().__init__(body)
        self.status = 200
        self.headers = {"ETag": etag} if etag else {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class Server:
    """Fake raw.githubusercontent.com: url -> (body, etag) or an HTTP status code."""

    def __init__(self, routes=None):
        self.routes = dict(routes or {})
        self.calls = []
        self.lock = threading.Lock()

    def __call__(self, request, timeout):
        with self.lock:
            self.calls.append((request.full_url, request.get_header("If-none-match")))
        route = self.routes.get(request.full_url, 404)
        if isinstance(route, Exception):
            raise route
        if isinstance(route, int):
            raise urllib.error.HTTPError(request.full_url, route, "x", email.message.Message(), None)
        body, etag = route
        if etag and request.get_header("If-none-match") == etag:
            raise urllib.error.HTTPError(request.full_url, 304, "x", email.message.Message(), None)
        return Response(body, etag)


class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


def index_url(slug, branch="main"):
    return f"{RAW}/{slug}/{branch}/index.json"


def contract_server():
    routes = {}
    for slug, pack in LOOKUP["packs"].items():
        routes[index_url(slug, pack["branch"])] = ((CONTRACT / pack["index"]).read_bytes(), None)
    return Server(routes)


@pytest.mark.parametrize("case", json.loads((CONTRACT / "slug-cases.json").read_text(encoding="utf-8")))
def test_parse_slug_contract(case):
    assert parse_slug(case["input"]) == case["expect"]


@pytest.mark.parametrize("case", json.loads((CONTRACT / "packs-cases.json").read_text(encoding="utf-8")), ids=lambda c: c["name"])
def test_normalize_packs_contract(case):
    assert normalize_packs(case["input"]) == case["expect"]


@pytest.fixture(scope="module")
def contract_catalog(tmp_path_factory):
    catalog = JingleCatalog(str(tmp_path_factory.mktemp("jingles")), opener=contract_server())
    for slug in LOOKUP["packs"]:
        catalog.refresh(slug)
    return catalog


def test_contract_packs_load(contract_catalog):
    for slug, pack in LOOKUP["packs"].items():
        status = contract_catalog.status(slug)
        assert (status["name"], status["count"], status["error"]) == (pack["name"], pack["count"], None)


@pytest.mark.parametrize("case", LOOKUP["cases"], ids=lambda c: c["name"])
def test_lookup_contract(contract_catalog, case):
    assert contract_catalog.lookup(case["slugs"], case["appid"], case["title"], case["store"]) == case["expect"]


def test_marks_are_removed_before_nfkd():
    assert tokens("Diablo™ III") == ["diablo", "3"]
    assert tokens("Ōkami™") == ["okami"]


def test_query_keeps_years_and_strips_editions():
    assert query_keys("DOOM (1993)", True) == ("doom 1993", "doom")
    assert query_keys("Sonic Mania Plus", True) == ("sonic mania plus", "sonic mania")
    assert query_keys("Game for Linux", True)[1] == "game for"
    assert query_keys("Super Game (USA) (Rev 1).sfc", False) == ("super game", "super game")
    assert query_keys("x" * 5000, True)[0] == "x" * 200


def test_status_before_any_load(tmp_path):
    catalog = JingleCatalog(str(tmp_path), opener=Server())
    assert catalog.status("a/b") == {"slug": "a/b", "name": "", "count": 0, "updated": 0, "error": None}
    assert catalog.status("nope")["error"] == "invalid"


def test_main_then_master_and_missing(tmp_path):
    body = (CONTRACT / "index-list.json").read_bytes()
    server = Server({index_url("a/b", "master"): (body, None)})
    catalog = JingleCatalog(str(tmp_path), opener=server)
    assert catalog.refresh("a/b")["count"] == 3
    assert [url for url, _ in server.calls] == [index_url("a/b"), index_url("a/b", "master")]
    assert catalog.refresh("x/y")["error"] == "missing"


def test_cache_etag_and_24h(tmp_path):
    clock = Clock()
    body = (CONTRACT / "index-platforms.json").read_bytes()
    server = Server({index_url("a/b"): (body, '"v1"')})
    assert JingleCatalog(str(tmp_path), opener=server, clock=clock).refresh("a/b")["updated"] == int(clock.now)

    offline = Server()
    later = JingleCatalog(str(tmp_path), opener=offline, clock=clock)
    clock.now += 3600
    status = later.refresh("a/b")
    assert (status["count"], status["error"], offline.calls) == (11, None, [])
    assert later.lookup(["a/b"], "4", "Star Voyage", True)["url"].startswith(f"{RAW}/a/b/main/")

    clock.now += 24 * 3600
    later._opener = server
    status = later.refresh("a/b")
    assert server.calls[-1] == (index_url("a/b"), '"v1"')
    assert (status["count"], status["error"], status["updated"]) == (11, None, int(clock.now))


@pytest.mark.parametrize("route, error", [
    (OSError("down"), "network"),
    (500, "network"),
    ((b"{not json", None), "invalid"),
    ((b"[" * 100000, None), "invalid"),
    ((json.dumps({"pc": [{"game": "x", "file": "../x.ogg"}]}).encode(), None), "invalid"),
])
def test_failures_keep_the_previous_copy(tmp_path, route, error):
    clock = Clock()
    body = (CONTRACT / "index-platforms.json").read_bytes()
    server = Server({index_url("a/b"): (body, None)})
    catalog = JingleCatalog(str(tmp_path), opener=server, clock=clock)
    catalog.refresh("a/b")
    clock.now += 25 * 3600
    server.routes[index_url("a/b")] = route
    status = catalog.refresh("a/b")
    assert (status["count"], status["error"]) == (11, error)
    assert catalog.lookup(["a/b"], "4", "Star Voyage", True) is not None
    reloaded = JingleCatalog(str(tmp_path), opener=Server(), clock=lambda: 0)
    assert reloaded.refresh("a/b")["count"] == 11


def test_too_big_index_is_invalid(tmp_path, monkeypatch):
    monkeypatch.setattr(jingle_repos, "MAX_INDEX_BYTES", 100)
    server = Server({index_url("a/b"): ((CONTRACT / "index-platforms.json").read_bytes(), None)})
    assert JingleCatalog(str(tmp_path), opener=server).refresh("a/b")["error"] == "invalid"


def test_concurrent_refresh_downloads_once(tmp_path):
    server = Server({index_url("a/b"): ((CONTRACT / "index-platforms.json").read_bytes(), None)})
    catalog = JingleCatalog(str(tmp_path), opener=server)
    threads = [threading.Thread(target=catalog.refresh, args=("a/b",)) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(server.calls) == 1


def test_flat_cocoon_pack_preserves_unicode_and_ignores_external_patterns(tmp_path):
    body = json.dumps({"entries": [
        {"game": "星の旅", "file": "音楽/星 #1.ogg", "regex": ".*"},
        {"game": "Bad", "file": "\ud800.ogg"},
    ]}).encode()
    server = Server({index_url("a/b"): (body, None)})
    catalog = JingleCatalog(str(tmp_path), opener=server)
    assert catalog.refresh("a/b")["count"] == 1
    assert catalog.lookup(["a/b"], "1", "星の旅", True)["url"].endswith("/%E9%9F%B3%E6%A5%BD/%E6%98%9F%20%231.ogg")
    assert catalog.lookup(["a/b"], "1", "星の旅 2", True) is None
