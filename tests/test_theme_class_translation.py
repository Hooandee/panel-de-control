from __future__ import annotations

import json
import re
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
        theme_packages._translate_staged_classes(tmp_path / "extracted", tmp_path, tmp_path / "receipts", "token", "Some Theme")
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


def test_stale_pristine_of_another_version_is_never_reused(tmp_path, maps):
    themes = tmp_path / "themes"
    archive, descriptor = _package(tmp_path, b".AAA { v: 1 }\n")
    _commit_theme_install(_prepare_theme_archive(archive, descriptor, themes)["transaction"], themes)
    receipts = _receipts(themes)
    theme = themes / THEME_NAME
    (translation.store_root(receipts) / THEME_NAME / "b.css").write_text(".CCC { v: 1 }\n", encoding="utf-8")
    meta = json.loads((theme / "theme.json").read_text())
    (theme / "theme.json").write_text(json.dumps({**meta, "version": "9.9.9"}), encoding="utf-8")
    (theme / "tokens.css").write_text(".AAA { v: 2 }\n", encoding="utf-8")
    (theme / "b.css").write_text(":is(.CCC,.ddddddddddd-) { v: 2 }\n", encoding="utf-8")

    maps({**MAP, "EEE": "eeeeeeeeeee-"})
    translation.retranslate_installed(themes, receipts)
    maps({**MAP, "EEE": "fffffffffff-"})
    translation.retranslate_installed(themes, receipts)

    assert "v: 1" not in (theme / "b.css").read_text()
    assert not (translation.store_root(receipts) / THEME_NAME / ".pristine.json").exists()


def test_translate_tree_is_all_or_nothing(tmp_path, monkeypatch):
    steam_class_map._cache.clear()
    path = tmp_path / "map.json"
    path.write_text(json.dumps({"schemaVersion": 1, "map": MAP}), encoding="utf-8")
    monkeypatch.setattr(steam_class_map, "_MAP_PATH", path)
    tree = tmp_path / "tree"
    tree.mkdir()
    (tree / "a.css").write_text(".AAA { a: b }\n", encoding="utf-8")
    (tree / "b.css").write_text(".CCC { a: b }\n", encoding="utf-8")
    real = translation._write_like
    calls = []

    def flaky(target, text):
        calls.append(target.name)
        if target.name == "b.css" and len(calls) == 2:
            raise OSError("disk full")
        real(target, text)

    monkeypatch.setattr(translation, "_write_like", flaky)
    with pytest.raises(OSError):
        translation.translate_tree(tree, tmp_path / "pristine")
    assert (tree / "a.css").read_text() == ".AAA { a: b }\n"
    assert (tree / "b.css").read_text() == ".CCC { a: b }\n"
    steam_class_map._cache.clear()


def test_failed_theme_keeps_the_previous_fingerprint_for_a_retry(tmp_path, maps, monkeypatch):
    archive, descriptor = _package(tmp_path, b".AAA { a: b }\n")
    themes = tmp_path / "themes"
    _commit_theme_install(_prepare_theme_archive(archive, descriptor, themes)["transaction"], themes)
    receipts = _receipts(themes)
    translation.retranslate_installed(themes, receipts)
    before = translation._read_marker(translation.marker_path(receipts))["fingerprint"]

    maps({"AAA": "zzzzzzzzzzz-"})
    monkeypatch.setattr(translation, "_retranslate_theme", lambda *_a: (_ for _ in ()).throw(OSError("ro")))
    translation.retranslate_installed(themes, receipts)
    assert translation._read_marker(translation.marker_path(receipts))["fingerprint"] == before
    monkeypatch.undo()
    assert translation.retranslate_installed(themes, receipts) == [THEME_NAME]


def _css_loader(css: str, published: dict[str, list[str]]) -> str:
    """The renaming CSS Loader 2.1 applies to every stylesheet it loads (css_inject.Inject.load)."""
    newest = {name: names[-1] for names in published.values() for name in names[:-1]}
    parts = re.split(r"(\.[_a-zA-Z]+[_a-zA-Z0-9-]*)", css)
    css = "".join("." + newest[part[1:]] if part.startswith(".") and part[1:] in newest else part for part in parts)
    parts = re.split(r'(\[class[*^|~]="[_a-zA-Z0-9-]*"\])', css)
    return "".join(
        part[:9] + newest[part[9:-2]] + part[-2:] if part.startswith("[class") and part[9:-2] in newest else part
        for part in parts
    )


# #1951: AYN Odin 3 on Steam 1792618285 (webpack) with the class table deckthemes published by then.
QAM_MENU = "_1gJzx0OgstpPqW34DFUKC6"
SLIDER = "_11PBfip2UlKlY3vWSz8PA4"
PUBLISHED = {
    "2zh9IsDz_Menu": ["_2zh9IsDz_Menu", "quickaccessmenu_Menu_1gJzx", "quickaccessmenu_Menu", QAM_MENU, "kJMfcnIo664-"],
    "slider": ["SliderHandle", SLIDER, "XBfip2UlKlY-"],
}


def test_a_webpack_steam_keeps_the_classes_css_loader_renames_to_the_vite_build(tmp_path, monkeypatch):
    steam_class_map._cache.clear()
    themes = tmp_path / "themes"
    theme = themes / THEME_NAME
    theme.mkdir(parents=True)
    _mark_owned(theme)
    (themes / "css_translations.json").write_text(json.dumps(PUBLISHED), encoding="utf-8")
    (theme / "qam.css").write_text(
        f'#QuickAccess-Menu .quickaccessmenu_Menu_1gJzx, [class*="{QAM_MENU}"], .SliderHandle {{ gap: 0 }}\n',
        encoding="utf-8",
    )
    receipts = _receipts(themes)
    translation.retranslate_installed(themes, receipts)
    vite = (theme / "qam.css").read_text()
    assert QAM_MENU not in _css_loader(vite, PUBLISHED)

    assert translation.retranslate_installed(themes, receipts, "webpack") == [THEME_NAME]
    assert translation.pending_reload(receipts) == [THEME_NAME]
    menu, attribute, slider = _css_loader((theme / "qam.css").read_text(), PUBLISHED).split("{")[0].split(", ")
    assert f"[class~='{QAM_MENU}']" in menu and ".kJMfcnIo664-" in menu
    assert f"[class*='{QAM_MENU}']" in attribute
    assert f"[class~='{SLIDER}']" in slider and "[class~='SliderHandle']" in slider

    assert translation.retranslate_installed(themes, receipts, "webpack") == []
    assert translation.retranslate_installed(themes, receipts, "unknown") == []
    assert translation.classic_names(themes, receipts)["quickaccessmenu_Menu_1gJzx"] == QAM_MENU
    assert translation.retranslate_installed(themes, receipts, "vite") == [THEME_NAME]
    assert (theme / "qam.css").read_text() == vite
    assert translation.classic_names(themes, receipts) is None
    steam_class_map._cache.clear()


def test_a_theme_installed_on_a_webpack_steam_is_written_for_it(tmp_path, maps):
    themes = tmp_path / "themes"
    themes.mkdir()
    translation.retranslate_installed(themes, _receipts(themes), "webpack")
    archive, descriptor = _package(tmp_path, b".AAA { a: b }\n")
    _commit_theme_install(_prepare_theme_archive(archive, descriptor, themes)["transaction"], themes)
    assert (themes / THEME_NAME / "tokens.css").read_text() == ":is([class~='AAA'],.bbbbbbbbbbb-) { a: b }\n"
