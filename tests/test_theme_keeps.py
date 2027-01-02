"""What happens on the device to an early build when its owner stops paying or gets the money back."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from connect_client import ConnectError
from release_signing import signed
from test_theme_channels import LIST, channels, name_of  # noqa: F401
from theme_keeps import Answer, ThemeKeeps
from theme_remote import ThemeRemoteError

ONLY = "early-only"
HOUR = 3600


@pytest.fixture
def device(channels):  # noqa: F811
    """A device that downloaded the only early build there was, and then a newer one is published."""
    published = json.loads(LIST.read_text())
    for product in published["products"]:
        for build in product["releases"]:
            if build["access"] == "early":
                build["artifacts"]["any"].update(size=3, sha256=hashlib.sha256(b"zip").hexdigest())
    product = next(entry for entry in published["products"] if entry["id"] == ONLY)

    def publish(version: str) -> None:
        published["revision"] += 1
        product["channels"]["early"] = version
        channels.pages.payload = signed(published)
        channels.check(force=True)

    def install(version: str, theme: str = ONLY) -> None:
        channels.install(theme, version)
        channels.present[name_of(theme)] = version

    def told(access: str, installed: str, version: str | None = None, *lost: str, theirs: tuple[str, ...] | None = None) -> None:
        if theirs is None:
            theirs = (version,) if installed == "keeps" and version else ()
        channels.server.answer = Answer(access, installed, version, theirs, lost)
        channels.now[0] += 7 * HOUR
        channels.review()

    def held(theme: str = ONLY) -> str | None:
        hold = channels.of(theme)["hold"]
        assert hold is None or hold["version"] == channels.present[name_of(theme)]
        return hold and hold["reason"]

    channels.publish, channels.put, channels.told, channels.held = publish, install, told, held
    publish("0.1.0")
    install("0.1.0")
    publish("0.2.0")
    return channels


def test_paid_a_month_and_left_keeps_the_build_and_can_install_it_again(device) -> None:
    device.told("none", "keeps", "0.1.0")
    assert (device.held(), device.of(ONLY)["kept"]) == (None, "0.1.0")
    device.server.refuse = "no_access"
    with pytest.raises(ThemeRemoteError):
        device.install(ONLY, "0.2.0")
    device.present.clear()
    device.put("0.1.0")
    assert device.held() is None


def test_their_build_is_installed_from_the_copy_without_a_connection(device) -> None:
    device.told("none", "keeps", "0.1.0")
    device.present.clear()
    device.pages.offline = True
    device.server.refuse = "offline"
    device.put("0.1.0")
    with pytest.raises(ThemeRemoteError) as refusal:
        device.install(ONLY, "0.2.0")
    assert refusal.value.code == "offline"


def test_a_damaged_or_missing_copy_is_asked_for_again(device, tmp_path) -> None:
    device.told("none", "keeps", "0.1.0")
    (tmp_path / "copies" / ONLY / "0.1.0.zip").write_bytes(b"bad")
    device.server.downloads.clear()
    device.install(ONLY, "0.1.0")
    assert device.server.downloads == [(ONLY, "0.1.0", "any")]


def test_money_back_turns_it_off_and_leaves_no_copy(device, tmp_path) -> None:
    device.told("none", "stops", None, "0.1.0")
    assert (device.held(), device.of(ONLY)["kept"]) == ("no_access", None)
    assert not list((tmp_path / "copies").rglob("*.zip"))
    device.told("granted", "while_linked", "0.1.0")
    assert device.held() is None


def test_what_was_downloaded_with_the_money_back_goes_and_the_paid_one_returns(device) -> None:
    device.put("0.2.0")
    device.told("none", "keeps", "0.1.0", "0.2.0")
    assert (device.held(), device.of(ONLY)["kept"]) == ("no_access", "0.1.0")
    device.put("0.1.0")
    assert device.held() is None


@pytest.mark.parametrize("answer", [("unverified", "unknown"), ("none", "unknown"), ("relink", "unknown"), ("granted", "something new")])
def test_nothing_is_turned_off_when_connect_cannot_tell(device, answer) -> None:
    device.told(*answer)
    assert device.held() is None


def test_nothing_is_turned_off_offline(device) -> None:
    def offline(_product):
        raise ConnectError("offline")

    device.server.access = offline
    device.now[0] += 1000 * HOUR
    device.review()
    assert device.held() is None


def test_unlinking_in_the_first_month_turns_it_off_until_linked_again(device) -> None:
    device.unlink()
    assert device.held() == "unlinked"
    device.server.linked = True
    device.told("granted", "while_linked", "0.1.0")
    assert device.held() is None


@pytest.mark.parametrize("how", ["session_gone", "removed_by_connect"])
def test_losing_the_session_any_other_way_is_the_same(device, how) -> None:
    if how == "session_gone":
        device.server.linked = False
    else:
        device.server.refuse = "unlinked"
    device.now[0] += 7 * HOUR
    device.review()
    assert device.held() == "unlinked"


def test_unlinking_does_not_touch_what_is_theirs_for_good(device) -> None:
    device.told("none", "keeps", "0.1.0")
    device.unlink()
    assert (device.held(), device.of(ONLY)["kept"]) == (None, "0.1.0")


def test_unlinking_takes_the_build_of_the_month_still_running_and_leaves_the_paid_one(device) -> None:
    device.told("granted", "keeps", "0.1.0")
    device.put("0.2.0")
    device.told("granted", "keeps", "0.2.0", theirs=("0.1.0",))
    assert device.held() is None
    device.unlink()
    assert (device.held(), device.of(ONLY)["kept"]) == ("unlinked", "0.1.0")
    device.pages.offline = True
    device.put("0.1.0")
    assert device.held() is None


def test_a_theme_with_a_stable_version_is_never_turned_off(device) -> None:
    device.choose("both-channels", "early")
    device.put("1.1.0", "both-channels")
    device.unlink()
    assert device.held("both-channels") is None
    device.server.answer = Answer("none", "stops")
    device.access("both-channels")
    assert device.held("both-channels") is None


def test_asks_a_few_times_a_day_and_an_old_server_changes_nothing(device) -> None:
    device.told("none", "keeps", "0.1.0")
    device.server.asked.clear()
    device.review()
    assert not device.server.asked
    device.told("none", "unknown")
    assert device.of(ONLY)["kept"] == "0.1.0"


@pytest.mark.parametrize("theme", ["../outside", "..", "/tmp", "linked"])
def test_never_writes_or_deletes_outside_its_own_folder(tmp_path, theme) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "theirs.zip").write_bytes(b"theirs")
    (tmp_path / "copies").mkdir()
    (tmp_path / "copies" / "linked").symlink_to(outside)
    archive: Path = tmp_path / "theme.part"
    archive.write_bytes(b"zip")
    keeps = ThemeKeeps(tmp_path / "keeps.json", tmp_path / "copies")
    keeps.delivered(theme, "0.1.0", archive)
    keeps.noted(theme, Answer("none", "stops"))
    assert [path.name for path in outside.iterdir()] == ["theirs.zip"]
    assert keeps.copy(theme, "0.1.0", 3, hashlib.sha256(b"zip").hexdigest()) is None


def test_a_download_of_somebody_who_already_paid_a_month_also_needs_the_link(device) -> None:
    device.server.answer = Answer("granted", "keeps")
    device.access(ONLY)
    device.put("0.2.0")
    device.unlink()
    assert (device.held(), device.of(ONLY)["kept"]) == ("unlinked", None)


def test_linking_another_account_does_not_take_what_was_theirs(device) -> None:
    device.told("none", "keeps", "0.1.0")
    device.told("none", "stops")
    assert (device.held(), device.of(ONLY)["kept"]) == (None, "0.1.0")
    device.put("0.2.0")
    device.told("none", "stops")
    assert (device.held(), device.of(ONLY)["kept"]) == ("no_access", "0.1.0")
    device.told("none", "stops", None, "0.1.0")
    assert device.of(ONLY)["kept"] is None


def test_a_month_completed_since_the_last_answer_counts_when_unlinking(device) -> None:
    device.told("granted", "while_linked", "0.1.0")
    device.server.answer = Answer("granted", "keeps", "0.1.0", ("0.1.0",))
    device.unlink()
    assert device.held() is None


def test_does_not_offer_again_what_could_not_be_installed(device, tmp_path) -> None:
    device.told("none", "keeps", "0.1.0")
    (tmp_path / "copies" / ONLY / "0.1.0.zip").unlink()
    device.present.clear()
    assert device.of(ONLY)["kept"] == "0.1.0"
    device.unlink()
    device.server.linked = False
    assert device.of(ONLY)["kept"] is None


def _copied_from_a_friend(device) -> None:
    device.now[0] += 7 * HOUR
    device.present[name_of(ONLY)] = "0.2.0"


def test_a_copy_of_somebody_elses_needs_the_link(device) -> None:
    device.unlink()
    device.server.linked = False
    _copied_from_a_friend(device)
    assert device.held() == "unlinked"


@pytest.mark.parametrize(("access", "installed", "held"), [
    ("none", "stops", "no_access"), ("none", "keeps", "no_access"), ("granted", "while_linked", None), ("unverified", "unknown", None),
])
def test_a_copy_of_somebody_elses_is_on_only_for_who_may_have_it(device, access, installed, held) -> None:
    _copied_from_a_friend(device)
    device.told(access, installed, "0.1.0" if installed == "keeps" else None)
    assert device.held() == held


def test_a_copy_waits_for_the_connection_and_is_looked_at_then(device) -> None:
    _copied_from_a_friend(device)
    device.server.refuse = "offline"
    device.review()
    assert device.held() is None
    device.server.refuse = None
    device.told("none", "stops")
    assert device.held() == "no_access"


def test_never_writes_or_deletes_through_a_link(device, tmp_path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "9.9.9.zip").write_bytes(b"mine")
    folder = tmp_path / "copies" / ONLY
    for copy in folder.iterdir():
        copy.unlink()
    folder.rmdir()
    folder.symlink_to(outside)
    device.put("0.2.0")
    device.told("none", "stops", None, "0.2.0")
    assert [path.name for path in outside.iterdir()] == ["9.9.9.zip"]
