from __future__ import annotations

import json
from pathlib import Path

import pytest

import steam_class_map
import theme_class_translation as translation
import theme_packages
from test_theme_packages import (
    THEME_ID,
    THEME_NAME,
    THEME_VERSION,
    _commit_theme_install,
    _mark_owned,
    _prepare_theme_archive,
    _receipts,
    _rollback_theme_install,
    _write_package,
)

MAP = {"AAA": "bbbbbbbbbbb-", "CCC": "ddddddddddd-"}


@pytest.fixture()
def maps(tmp_path, monkeypatch):
    def write(table):
        path = tmp_path / "map.json"
        path.write_text(json.dumps({"schemaVersion": 1, "stable": {}, "beta": {}, "map": table}), encoding="utf-8")
        monkeypatch.setattr(steam_class_map, "_MAP_PATH", path)
        steam_class_map._cache.clear()
    write(MAP)
    yield write
    steam_class_map._cache.clear()


def _package(tmp_path, css: bytes):
    return _write_package(tmp_path, extra_entries={f"{THEME_NAME}/tokens.css": css})


def test_install_translates_the_theme_and_keeps_the_original_outside_the_theme_dir(tmp_path, maps):
    archive, descriptor = _package(tmp_path, b".AAA { a: b }\n")
    themes = tmp_path / "themes"
    result = _prepare_theme_archive(archive, descriptor, themes)

    assert (themes / THEME_NAME / "tokens.css").read_text() == ":is(.AAA,.bbbbbbbbbbb-) { a: b }\n"
    _commit_theme_install(result["transaction"], themes)
    store = translation.store_root(_receipts(themes))
    assert (store / THEME_NAME / "tokens.css").read_text() == ".AAA { a: b }\n"
    assert not list(store.glob(".staging-*"))
    assert not list((themes / THEME_NAME).rglob("*.orig"))


def test_rollback_keeps_the_previous_original_and_drops_the_staged_one(tmp_path, maps):
    archive, descriptor = _package(tmp_path, b".AAA { a: b }\n")
    themes = tmp_path / "themes"
    _commit_theme_install(_prepare_theme_archive(archive, descriptor, themes)["transaction"], themes)
    (tmp_path / "v2").mkdir()
    archive2, descriptor2 = _write_package(
        tmp_path / "v2",
        version="1.2.4",
        extra_entries={f"{THEME_NAME}/tokens.css": b".CCC { a: c }\n"},
    )
    second = _prepare_theme_archive(archive2, descriptor2, themes)
    _rollback_theme_install(second["transaction"], themes)

    store = translation.store_root(_receipts(themes))
    assert (store / THEME_NAME / "tokens.css").read_text() == ".AAA { a: b }\n"
    assert not list(store.glob(".staging-*"))


def test_map_change_retranslates_from_the_pristine_copy(tmp_path, maps):
    archive, descriptor = _package(tmp_path, b".AAA { a: b }\n")
    themes = tmp_path / "themes"
    _commit_theme_install(_prepare_theme_archive(archive, descriptor, themes)["transaction"], themes)
    receipts = _receipts(themes)

    assert translation.retranslate_installed(themes, receipts) == []
    assert translation.retranslate_installed(themes, receipts) == []

    maps({"AAA": "zzzzzzzzzzz-"})
    assert translation.retranslate_installed(themes, receipts) == [THEME_NAME]
    css = (themes / THEME_NAME / "tokens.css").read_text()
    assert css == ":is(.AAA,.zzzzzzzzzzz-) { a: b }\n"
    assert "bbbbbbbbbbb-" not in css

    assert translation.pending_reload(receipts) == [THEME_NAME]
    translation.acknowledge_reload(receipts)
    assert translation.pending_reload(receipts) == []


def test_untranslated_install_without_pristine_is_seeded_but_translated_output_is_not(tmp_path, maps):
    themes = tmp_path / "themes"
    receipts = _receipts(themes)
    plain = themes / THEME_NAME
    plain.mkdir(parents=True)
    _mark_owned(plain)
    (plain / "tokens.css").write_text(".AAA { a: b }\n", encoding="utf-8")
    other = themes / "Mine"
    other.mkdir()
    (other / "theme.json").write_text("{}", encoding="utf-8")
    (other / "x.css").write_text(".AAA { a: b }\n", encoding="utf-8")

    assert translation.retranslate_installed(themes, receipts) == [THEME_NAME]
    assert (plain / "tokens.css").read_text() == ":is(.AAA,.bbbbbbbbbbb-) { a: b }\n"
    assert (other / "x.css").read_text() == ".AAA { a: b }\n"

    store = translation.store_root(_receipts(themes))
    for stale in (store / THEME_NAME).glob("*"):
        stale.unlink()
    maps({"AAA": "zzzzzzzzzzz-"})
    assert translation.retranslate_installed(themes, receipts) == []
    assert (plain / "tokens.css").read_text() == ":is(.AAA,.bbbbbbbbbbb-) { a: b }\n"


def test_pristine_of_a_removed_theme_is_cleaned_up(tmp_path, maps):
    themes = tmp_path / "themes"
    themes.mkdir()
    store = translation.store_root(_receipts(themes))
    (store / "Gone").mkdir(parents=True)
    maps({"AAA": "yyyyyyyyyyy-"})
    translation.retranslate_installed(themes, _receipts(themes))
    assert not (store / "Gone").exists()


def test_install_without_a_map_leaves_css_alone(tmp_path, maps):
    maps({})
    archive, descriptor = _package(tmp_path, b".AAA { a: b }\n")
    themes = tmp_path / "themes"
    _prepare_theme_archive(archive, descriptor, themes)
    assert (themes / THEME_NAME / "tokens.css").read_text() == ".AAA { a: b }\n"


def test_swallowed_translation_errors_are_logged_with_the_theme_name(tmp_path, monkeypatch, caplog):
    def fail(*_args):
        raise OSError("disk full")

    monkeypatch.setattr(translation, "translate_tree", fail)
    with caplog.at_level("WARNING"):
        theme_packages._translate_staged_classes(tmp_path / "extracted", tmp_path / "receipts", "token", "Some Theme")
    assert "Some Theme" in caplog.text and "disk full" in caplog.text

    caplog.clear()
    themes = tmp_path / "themes"
    (themes / "Broken Theme").mkdir(parents=True)
    monkeypatch.setattr(translation, "_is_panel_theme", lambda _directory: True)
    monkeypatch.setattr(translation, "_retranslate_theme", lambda *_args: (_ for _ in ()).throw(OSError("read-only")))
    monkeypatch.setattr(translation.steam_class_map, "fingerprint", lambda: "new")
    with caplog.at_level("WARNING"):
        translation.retranslate_installed(themes, tmp_path / "receipts" / "r.json")
    assert "Broken Theme" in caplog.text and "read-only" in caplog.text
