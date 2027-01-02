from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from pathlib import Path

import pytest

import theme_packages
from connect_client import ConnectError, LinkCode
from release_channels import ChannelChoices, NewestList
from release_signing import KEYS, signed
from test_theme_rpc import theme_rpc
from theme_access import AccessRecord
from theme_channels import ThemeChannelService
from theme_keeps import Answer, ThemeKeeps
from theme_remote import OfficialThemeChannel, ThemeRemoteError, ThemeRemoteService, ThemeRuntimeVersions
from theme_transport import ThemeTransportError

PAGES = "https://hooandee.github.io/panel-de-control"
LIST = Path(__file__).parent.parent / "shared/contracts/channels/releases.json"


class Pages:
    def __init__(self):
        self.payload = signed(LIST.read_text())
        self.offline = False
        self.reads = 0
        self.downloads = []

    def fetch_metadata(self, path, *, maximum):
        assert path == "themes/v1/releases.json"
        if self.offline:
            raise ThemeTransportError("offline", "")
        self.reads += 1
        return self.payload

    def download_artifact(self, path, destination, *, expected_size, expected_sha256):
        self.downloads.append(path)
        Path(destination).write_bytes(b"zip")


class Connect:
    linked = True
    reference = "a6efe63b3cb1ec9b"

    def __init__(self):
        self.refuse = None
        self.downloads = []
        self.answers = [False, True]
        self.answer = None
        self.asked = []

    def download(self, product, version, platform, destination, *, size, sha256):
        if self.refuse:
            raise ConnectError(self.refuse, reference="b6efe63b3cb1ec9b")
        self.downloads.append((product, version, platform))
        Path(destination).write_bytes(b"zip")

    def access(self, product):
        self.asked.append(product)
        if self.answer:
            return self.answer
        if self.refuse == "unlinked":
            raise ConnectError("unlinked")
        return Answer("none" if self.refuse == "no_access" else self.refuse or "granted")

    @property
    def unlinked(self):
        return not self.linked

    def unlink(self):
        self.linked = False

    def close_pending(self):
        pass

    def start_link(self, name):
        return LinkCode("BCDF-GHJK", "https://connect.test/link", 600, 3, "device-secret")

    def end_link(self, link, reason):
        self.ended = [*getattr(self, "ended", []), reason]

    def finish_link(self, link, wanted):
        assert link.device_code == "device-secret"
        return self.answers.pop(0) and wanted()


@pytest.fixture
def channels(tmp_path, monkeypatch):
    pages, connect, installed, now = Pages(), Connect(), {}, [0.0]
    monkeypatch.setattr(theme_packages, "prepare_theme_archive", lambda archive, descriptor, root, receipts_path: {
        "ok": archive.read_bytes() == b"zip", "version": descriptor["version"], "theme_id": descriptor["id"],
    })
    service = ThemeChannelService(
        PAGES,
        transport=pages,
        remote=ThemeRemoteService(
            OfficialThemeChannel(PAGES, "themes/v1/catalog.json"), transport=pages,
            runtime_versions=lambda: ThemeRuntimeVersions("0.120.0"),
        ),
        connect=connect,
        choices=ChannelChoices(tmp_path / "channels.json"),
        newest=NewestList(tmp_path / "releases.json", PAGES, KEYS),
        record=AccessRecord(tmp_path / "access.json", lambda: now[0]),
        keeps=ThemeKeeps(tmp_path / "keeps.json", tmp_path / "copies", lambda: now[0]),
        panel_version=lambda: "0.120.0",
        installed=lambda: installed,
    )
    service.pages, service.server, service.present = pages, connect, installed
    service.now = now
    service.install = lambda theme, version: service.prepare_install(theme, version, tmp_path / "themes", tmp_path / "r.json")
    service.of = lambda theme: next(entry for entry in service.check()["themes"] if entry["catalogId"] == theme)
    return service


def name_of(theme: str) -> str:
    return next(product["cssLoaderName"] for product in json.loads(LIST.read_text())["products"] if product["id"] == theme)


def test_the_notes_are_always_those_of_the_chosen_channel(channels) -> None:
    published = json.loads(LIST.read_text())
    product = next(entry for entry in published["products"] if entry["id"] == "both-channels")
    for release in product["releases"]:
        release["notes"] = {language: release["version"] for language in ("es", "en", "it")}
    channels.pages.payload = signed({**published, "revision": published["revision"] + 1})
    channels.present[name_of("both-channels")] = "1.1.0"
    channels.choose("both-channels", "early")
    offer = channels.of("both-channels")
    assert (offer["action"], offer["notes"]["en"]) == ("none", "1.1.0")
    channels.choose("both-channels", "stable")
    assert channels.of("both-channels")["notes"]["en"] == "1.0.0"


def test_a_theme_no_catalog_names_comes_with_what_its_card_needs(channels) -> None:
    offer = channels.of("early-only")
    product = next(entry for entry in json.loads(LIST.read_text())["products"] if entry["id"] == "early-only")
    assert offer["theme"]["cssLoaderName"] == product["cssLoaderName"]
    assert offer["theme"]["displayName"] == product["displayName"]
    assert offer["theme"]["compatibility"] == "compatible"

    channels.choose("needs-newer-panel", "early")
    assert channels.of("needs-newer-panel")["theme"]["compatibility"] == "incompatible-panel"
    channels.present[name_of("needs-newer-panel")] = "0.0.1"
    assert channels.of("needs-newer-panel")["theme"]["compatibility"] == "compatible"


def test_whoever_was_in_early_stays_there_once_that_build_is_the_stable_one(channels) -> None:
    channels.present[name_of("both-channels")] = "1.1.0"
    assert channels.of("both-channels")["channel"] == "early"
    published = json.loads(LIST.read_text())
    product = next(entry for entry in published["products"] if entry["id"] == "both-channels")
    build = next(release for release in product["releases"] if release["version"] == "1.1.0")
    build["access"] = "public"
    build["artifacts"]["any"]["url"] = f"{PAGES}/themes/v1/both-channels/1.1.0/theme.zip"
    product["channels"]["stable"] = "1.1.0"
    channels.pages.payload = signed({**published, "revision": published["revision"] + 1})
    channels.check(force=True)
    offer = channels.of("both-channels")
    assert (offer["versions"]["stable"], offer["channel"]) == ("1.1.0", "early")


def test_a_list_that_could_not_be_saved_is_saved_with_the_next_answer(channels, tmp_path, monkeypatch) -> None:
    def full(*_):
        raise OSError("disk full")

    with monkeypatch.context() as broken:
        broken.setattr("release_channels.atomic_json_save", full)
        channels.check()
    assert not (tmp_path / "releases.json").exists()
    channels.check(force=True)
    assert (tmp_path / "releases.json").exists()


def test_a_theme_goes_to_early_and_back(channels) -> None:
    channels.present[name_of("both-channels")] = "1.0.0"
    assert channels.of("both-channels")["action"] == "none"

    channels.choose("both-channels", "early")
    offer = channels.of("both-channels")
    assert (offer["action"], offer["version"], offer["source"]) == ("update", "1.1.0", "connect")
    assert offer["versions"] == {"stable": "1.0.0", "early": "1.1.0"}
    result, early = channels.install("both-channels", "1.1.0")
    assert result["version"] == "1.1.0" and early
    assert channels.server.downloads == [("both-channels", "1.1.0", "any")] and not channels.pages.downloads

    channels.present[name_of("both-channels")] = "1.1.0"
    channels.choose("both-channels", "stable")
    assert channels.of("both-channels")["action"] == "return"
    result, early = channels.install("both-channels", "1.0.0")
    assert result["version"] == "1.0.0" and not early
    assert channels.pages.downloads == ["themes/v1/both-channels/1.0.0/theme.zip"]


def test_installs_only_what_the_channel_offers(channels) -> None:
    with pytest.raises(ThemeRemoteError) as refusal:
        channels.install("both-channels", "1.1.0")
    assert refusal.value.code == "publication_changed"
    with pytest.raises(ThemeRemoteError) as refusal:
        channels.install("nobody", "1.0.0")
    assert refusal.value.code == "unsupported_theme"
    assert not channels.server.downloads and not channels.pages.downloads


@pytest.mark.parametrize("reason", ["no_access", "unlinked"])
def test_without_early_what_is_installed_stays_and_only_new_early_builds_are_refused(channels, reason) -> None:
    published = json.loads(LIST.read_text())
    product = next(entry for entry in published["products"] if entry["id"] == "both-channels")
    newer = json.loads(json.dumps(next(build for build in product["releases"] if build["version"] == "1.1.0")))
    channels.choose("both-channels", "early")
    channels.install("both-channels", "1.1.0")
    channels.present[name_of("both-channels")] = "1.1.0"
    channels.server.downloads.clear()
    channels.server.refuse = reason
    newer["version"] = product["channels"]["early"] = "1.2.0"
    product["releases"].append(newer)
    channels.pages.payload = signed({**published, "revision": published["revision"] + 1})

    with pytest.raises(ThemeRemoteError) as refusal:
        channels.install("both-channels", "1.2.0")
    assert refusal.value.code == reason
    assert not channels.server.downloads
    offer = channels.of("both-channels")
    assert (offer["channel"], offer["action"], offer["version"]) == ("early", "update", "1.2.0")
    assert channels.diagnostics()["themes"]["both-channels"]["installed"] == "1.1.0"

    channels.choose("both-channels", "stable")
    assert channels.of("both-channels")["action"] == "return"
    assert channels.install("both-channels", "1.0.0")[0]["version"] == "1.0.0"


def test_the_report_tells_what_connect_last_answered(channels) -> None:
    channels.check()

    def told() -> dict:
        return {key: value for key, value in channels.diagnostics()["themes"]["both-channels"].items() if key != "keeps"}

    assert told() == {"chosen": None, "installed": None}
    channels.choose("both-channels", "early")
    channels.install("both-channels", "1.1.0")
    channels.now[0] = 3600
    channels.access("both-channels")
    assert told() == {
        "chosen": "early", "installed": None, "access": "granted",
        "confirmed": "1970-01-01T01:00:00Z", "changed": "1970-01-01T00:00:00Z", "reference": "a6efe63b3cb1ec9b",
    }
    channels.now[0] = 7200
    channels.server.refuse = "unverified"
    channels.access("both-channels")
    assert told()["confirmed"] == "1970-01-01T01:00:00Z"
    channels.server.refuse = "no_access"
    with pytest.raises(ThemeRemoteError):
        channels.install("both-channels", "1.1.0")
    assert (told()["access"], told()["changed"], told()["reference"]) == ("no_access", "1970-01-01T02:00:00Z", "b6efe63b3cb1ec9b")
    channels.unlink()
    assert (told()["access"], channels.diagnostics()["linked"]) == ("unlinked", False)


def test_a_stored_list_that_cannot_be_read_never_opens_the_unsigned_way(channels, tmp_path) -> None:
    channels.check()
    channels._newest = NewestList(tmp_path, PAGES, KEYS)
    assert channels.lists("both-channels") and not channels.accepts("both-channels", 1, "0" * 64)

    damaged = tmp_path / "damaged.json"
    damaged.write_bytes(b"{")
    channels._newest = NewestList(damaged, PAGES, KEYS)
    assert channels.lists("both-channels") and not channels.accepts("nobody", 1, "0" * 64)
    channels.check(force=True)
    assert channels.accepts("nobody", 1, "0" * 64) and not channels.lists("nobody")


def test_the_list_is_kept_while_offline_but_never_used_to_install(channels) -> None:
    channels.check()
    channels.check()
    assert channels.pages.reads == 1
    channels.pages.offline = True
    assert channels.check(force=True)["status"] == "published"
    with pytest.raises(ThemeRemoteError) as refusal:
        channels.install("both-channels", "1.0.0")
    assert refusal.value.code == "offline"


def test_a_list_nobody_signed_is_never_offered_or_installed(channels) -> None:
    honest = channels.pages.payload
    channels.pages.payload = LIST.read_bytes()
    assert channels.check() == {"status": "unavailable", "code": "invalid_descriptor"}
    assert not channels.lists("both-channels")
    channels.pages.payload = honest
    assert channels.check(force=True)["status"] == "published" and channels.lists("both-channels")
    channels.pages.payload = honest.replace(b"1.0.0", b"1.0.9")
    with pytest.raises(ThemeRemoteError) as refusal:
        channels.install("both-channels", "1.0.9")
    assert refusal.value.code == "invalid_descriptor"
    assert channels.diagnostics()["failure"] and not channels.pages.downloads


def test_without_keys_nothing_is_asked(channels, tmp_path) -> None:
    channels._newest = NewestList(tmp_path / "other.json", PAGES, ())
    assert channels.check(force=True) == {"status": "unavailable", "code": "channel_disabled"}
    assert channels.pages.reads == 0 and not channels.lists("both-channels")


def test_a_failed_list_is_not_asked_again_at_once(channels) -> None:
    now = [0.0]
    channels._clock = lambda: now[0]
    channels.pages.payload = b"{}"
    assert [channels.check()["code"] for _ in range(3)] == ["invalid_descriptor", "retry_later", "retry_later"]
    assert channels.pages.reads == 1
    now[0] = 61.0
    channels.check()
    assert channels.pages.reads == 2


def test_a_file_picked_by_hand_has_to_be_in_the_list_only_for_the_themes_it_names(channels) -> None:
    assert channels.accepts("both-channels", 1, "0" * 64)
    channels.check()
    product = next(entry for entry in json.loads(LIST.read_text())["products"] if entry["id"] == "both-channels")
    build = product["releases"][0]["artifacts"]["any"]
    assert channels.accepts("both-channels", build["size"], build["sha256"])
    assert not channels.accepts("both-channels", build["size"], "0" * 64)
    assert channels.accepts("nobody", build["size"], build["sha256"])


def test_the_unsigned_catalog_stops_installing_what_the_signed_list_names(theme_rpc) -> None:
    _, plugin, _ = theme_rpc

    class Service:
        def lists(self, theme):
            return theme == "a-theme"

    plugin._theme_channel_service = Service()
    assert asyncio.run(plugin.prepare_remote_theme_install("a-theme", "1.0.0"))["code"] == "publication_changed"


def test_without_a_list_there_are_no_channels(channels) -> None:
    channels.pages.offline = True
    assert channels.check() == {"status": "unavailable", "code": "offline"}


def test_the_link_secret_never_reaches_the_screen(channels) -> None:
    shown = channels.start_link("Steam Deck")
    assert "device-secret" not in json.dumps(shown)
    assert channels.finish_link("BCDF-GHJK") is False
    assert channels.finish_link("BCDF-GHJK") is True
    with pytest.raises(ConnectError) as refusal:
        channels.finish_link("BCDF-GHJK")
    assert refusal.value.code == "expired"


def test_how_the_wait_ended_is_told_once(channels) -> None:
    channels._clock = lambda: channels.now[0]
    channels.start_link("Steam Deck")
    channels.now[0] += 2
    channels.finish_link("BCDF-GHJK")
    assert channels.cancel_link("closed", "BCDF-GHJK") == {"reason": "closed", "seconds": 2, "checks": 1}
    assert channels.cancel_link("gone", "BCDF-GHJK") is None
    assert channels.server.ended == ["closed"]


def test_a_late_goodbye_ends_its_own_code_and_not_the_one_on_screen(channels) -> None:
    codes = iter(("AAAA-AAAA", "BBBB-BBBB"))
    start = channels._connect.start_link
    channels._connect.start_link = lambda name: replace(start(name), user_code=next(codes))
    channels.start_link("Steam Deck")
    channels.start_link("Steam Deck")
    assert channels.cancel_link("closed", "AAAA-AAAA")["reason"] == "closed"
    assert channels.finish_link("BBBB-BBBB") is False


def test_rpcs_report_the_reason_and_remember_the_early_install(theme_rpc) -> None:
    _, plugin, _ = theme_rpc
    remembered = []
    plugin._remember_prepared_theme = lambda result, *, early: remembered.append(early)

    class Service:
        def prepare_install(self, theme, version, root, receipts):
            return {"ok": True, "code": "prepared"}, True

        def access(self, theme):
            raise ConnectError("too_many_requests", 30)

        def unlink(self):
            return None

    plugin._theme_channel_service = Service()
    assert asyncio.run(plugin.prepare_channel_theme_install("a-theme", "1.0.0"))["ok"] and remembered == [True]
    assert asyncio.run(plugin.prepare_channel_theme_install("../a", "1.0.0")) == {"ok": False, "code": "invalid_descriptor"}
    assert asyncio.run(plugin.get_connect_access("a-theme")) == {"ok": False, "code": "too_many_requests", "retryAfter": 30}
    assert asyncio.run(plugin.unlink_connect()) == {"ok": True}
