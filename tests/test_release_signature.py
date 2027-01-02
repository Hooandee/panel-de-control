from __future__ import annotations

import base64
import json
import re
from pathlib import Path

import pytest

from release_channels import MAX_SIGNED_LIST_BYTES, NewestList
from release_signature import RELEASE_KEYS, open_signed
from release_signing import CONTRACT, KEYS, signed
from theme_remote_contract import ThemeContractError

PAGES = "https://hooandee.github.io/panel-de-control"
SIGNED = CONTRACT["signed"]


def opened(envelope: dict, keys=KEYS) -> bytes:
    return open_signed(json.dumps(envelope).encode(), keys, MAX_SIGNED_LIST_BYTES)


def test_reads_what_the_publishing_tool_signs() -> None:
    assert opened(SIGNED).decode() == SIGNED["payload"]
    spare = "f" * 768
    assert opened(SIGNED, (spare, *KEYS)).decode() == SIGNED["payload"]


def test_refuses_anything_else() -> None:
    signature = base64.b64decode(SIGNED["signature"])
    beyond = (int.from_bytes(signature, "big") + int(KEYS[0], 16)).to_bytes(385, "big")
    for change in (
        {"payload": SIGNED["payload"].replace("7", "8")},
        {"payload": SIGNED["payload"] + " "},
        {"signature": base64.b64encode(bytes(384)).decode()},
        {"signature": base64.b64encode(signature[:-1] + bytes([signature[-1] ^ 1])).decode()},
        {"signature": base64.b64encode(beyond).decode()},
        {"signature": base64.b64encode(b"\0" + signature).decode()},
        {"signature": "?"},
        {"signature": "ñ"},
        {"signature": None},
        {"payload": None},
        {"payload": "\ud800"},
        {"extra": "é"},
    ):
        with pytest.raises(ThemeContractError):
            opened({**SIGNED, **change})
    with pytest.raises(ThemeContractError):
        opened(SIGNED, ("f" * 768,))
    with pytest.raises(ThemeContractError):
        opened(SIGNED, ())
    with pytest.raises(ThemeContractError):
        opened(json.loads(SIGNED["payload"]))


def test_the_keys_in_use_are_strong_enough() -> None:
    assert all(len(key) == 768 and int(key, 16).bit_length() == 3072 for key in RELEASE_KEYS)


def listed(revision: int) -> bytes:
    return signed({"schemaVersion": 2, "revision": revision, "products": []})


def test_an_older_list_never_replaces_a_newer_one_even_after_restarting(tmp_path) -> None:
    path = tmp_path / "releases.json"
    first = NewestList(path, PAGES, KEYS)
    assert first.get() is None
    assert first.offer(listed(5)).revision == 5
    assert first.offer(listed(4)).revision == 5
    again = NewestList(path, PAGES, KEYS)
    assert again.get().revision == 5
    assert again.offer(listed(4)).revision == 5
    assert again.offer(listed(6)).revision == 6


def test_a_list_that_cannot_be_read_right_now_is_not_forgotten(tmp_path, monkeypatch) -> None:
    path = tmp_path / "releases.json"
    NewestList(path, PAGES, KEYS).offer(listed(5))
    again = NewestList(path, PAGES, KEYS)
    with monkeypatch.context() as held:
        held.setattr(Path, "read_bytes", lambda _: (_ for _ in ()).throw(PermissionError()))
        assert again.get() is None
        with pytest.raises(ThemeContractError):
            again.offer(listed(4))
    assert again.get().revision == 5


def test_a_list_full_of_accents_can_be_read_back(tmp_path) -> None:
    path = tmp_path / "releases.json"
    text = json.dumps({"schemaVersion": 2, "revision": 5, "products": [], "note": "é" * 120_000}, ensure_ascii=False)
    envelope = json.dumps(json.loads(signed(text)), ensure_ascii=False).encode()
    assert NewestList(path, PAGES, KEYS).offer(envelope).revision == 5
    assert NewestList(path, PAGES, KEYS).get().revision == 5


@pytest.mark.parametrize("hostile", [b"[" * 100_000, b"9" * 5_000, b"\xff", b""])
def test_garbage_is_only_an_invalid_list(tmp_path, hostile) -> None:
    with pytest.raises(ThemeContractError):
        NewestList(tmp_path / "releases.json", PAGES, KEYS).offer(hostile)


def test_what_is_stored_is_not_trusted_either(tmp_path) -> None:
    path = tmp_path / "releases.json"
    for stored in (b"", b"{}", json.dumps({**SIGNED, "payload": SIGNED["payload"].replace("7", "9")}).encode()):
        path.write_bytes(stored)
        assert NewestList(path, PAGES, KEYS).get() is None


def test_windows_trusts_the_same_keys() -> None:
    source = Path(__file__).parent.parent / "windows/src/PanelDeControl.Hardware/Themes/ReleaseSignature.cs"
    written = "".join(re.findall(r'"([0-9a-f]{96})"', source.read_text()))
    assert written == "".join(RELEASE_KEYS)
