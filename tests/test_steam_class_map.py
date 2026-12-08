from __future__ import annotations

import json
from pathlib import Path

import pytest

import steam_class_map

MAP = {
    "AAA": "bbbbbbbbbbb-",
    "CCC": "7digitstart-",
    "DDD": "-5dash",
    "EEE": "-x",
    "FFF": "_under_scor-",
}


@pytest.fixture()
def map_path(tmp_path: Path) -> Path:
    path = tmp_path / "map.json"
    path.write_text(json.dumps({
        "schemaVersion": 1,
        "stable": {"manifest": "1", "clstamp": "10"},
        "beta": {"manifest": "2", "clstamp": "20"},
        "map": MAP,
        "aliases": {"legible_Key_2KhPX": "ggggggggggg-"},
    }), encoding="utf-8")
    return path


def tr(text: str, path: Path) -> str:
    return steam_class_map.translate_css(text, path)


def test_rewrites_a_class_selector_to_an_is_pair(map_path):
    assert tr(".AAA { color: red; }", map_path) == ":is(.AAA,.bbbbbbbbbbb-) { color: red; }"


def test_legible_aliases_translate_like_map_keys(map_path):
    assert tr(".legible_Key_2KhPX:hover{}", map_path) == ":is(.legible_Key_2KhPX,.ggggggggggg-):hover{}"
    assert steam_class_map.describe(map_path)["aliases"] == 1
    assert steam_class_map.raw(map_path)["aliases"] == {"legible_Key_2KhPX": "ggggggggggg-"}


def test_only_exact_tokens_are_rewritten(map_path):
    css = ".AAAx, .xAAA, .AAA-y, .AAA_z { top: 0 }"
    assert tr(css, map_path) == css


def test_leading_digit_and_dash_are_escaped(map_path):
    assert tr(".CCC{}", map_path) == ":is(.CCC,.\\37 digitstart-){}"
    assert tr(".DDD{}", map_path) == ":is(.DDD,.-\\35 dash){}"
    assert tr(".EEE{}", map_path) == ":is(.EEE,.-x){}"
    assert tr(".FFF{}", map_path) == ":is(.FFF,._under_scor-){}"


def test_css_escape_ident_matches_css_escape():
    assert steam_class_map.css_escape_ident("-") == "\\-"
    assert steam_class_map.css_escape_ident("9a") == "\\39 a"
    assert steam_class_map.css_escape_ident("-9a") == "-\\39 a"
    assert steam_class_map.css_escape_ident("a b") == "a\\ b"


def test_nested_rules_at_rules_and_functional_pseudos(map_path):
    css = (
        "@media (min-width: 10px) { .AAA > .CCC:hover::before { a: b } }\n"
        "@supports (display:grid) { .AAA:not(.DDD):has(.EEE) { a: b } }\n"
        ".AAA { &:hover .CCC { a: b } .DDD & { a: b } }\n"
    )
    out = tr(css, map_path)
    assert "@media (min-width: 10px) { :is(.AAA,.bbbbbbbbbbb-) > :is(.CCC,.\\37 digitstart-):hover::before" in out
    assert ":not(:is(.DDD,.-\\35 dash)):has(:is(.EEE,.-x))" in out
    assert ":is(.AAA,.bbbbbbbbbbb-) { &:hover :is(.CCC,.\\37 digitstart-) { a: b } :is(.DDD,.-\\35 dash) & { a: b } }" in out


def test_comments_strings_urls_attributes_and_declarations_are_untouched(map_path):
    css = (
        "/* .AAA { } */\n"
        '[class*="zzz"], [data-x=".AAA"], a[href=".AAA"] { content: ".AAA"; }\n'
        "div { background: url(a.AAA.png); mask: url('.AAA'); width: 1.5px; --x: .AAA; }\n"
        "p { background: url(data:image/png;base64,AAA.AAA;x) }\n"
    )
    assert tr(css, map_path) == css


def test_class_attribute_selectors_get_a_beta_variant(map_path):
    assert tr('[class="AAA"] { a: b }', map_path) == ':is([class="AAA"],[class*="bbbbbbbbbbb-"]) { a: b }'
    assert tr("[class~='AAA'] {}", map_path) == """:is([class~='AAA'],[class*="bbbbbbbbbbb-"]) {}"""
    assert tr("[class^=AAA] {}", map_path) == ':is([class^=AAA],[class*="bbbbbbbbbbb-"]) {}'


def test_class_attribute_substring_needs_one_long_stable_key(map_path, tmp_path):
    path = tmp_path / "sub.json"
    path.write_text(json.dumps({
        "schemaVersion": 1,
        "map": {"longstablekey1": "b1", "longstablekey2": "b2", "uniquepartkey": 'q"x\\'},
    }), encoding="utf-8")
    assert tr('[class*="uniquepart"] {}', path) == ':is([class*="uniquepart"],[class*="q\\"x\\\\"]) {}'
    assert tr('[class*="longstablekey"] {}', path) == '[class*="longstablekey"] {}'
    assert tr('[class*="unique"] {}', path) == '[class*="unique"] {}'
    assert tr('[class^="uniquepart"] {}', path) == '[class^="uniquepart"] {}'
    assert tr('[class*="nomatchhere"] {}', path) == '[class*="nomatchhere"] {}'


def test_selector_after_a_declaration_without_semicolon_is_still_a_selector(map_path):
    out = tr("a { color: red } .AAA { color: blue }", map_path)
    assert out == "a { color: red } :is(.AAA,.bbbbbbbbbbb-) { color: blue }"


def test_keyframes_and_font_face_are_not_corrupted(map_path):
    css = "@keyframes AAA { from { opacity: 0 } 12.5% { opacity: 1 } }\n@font-face { font-family: AAA; src: url(x.woff2) }"
    assert tr(css, map_path) == css


def test_translating_the_original_twice_gives_the_same_output(map_path):
    css = ".AAA .CCC { a: b }"
    assert tr(css, map_path) == tr(css, map_path)
    assert steam_class_map.looks_translated(tr(css, map_path), map_path)
    assert not steam_class_map.looks_translated(css, map_path)


def test_escaped_identifiers_in_selectors_are_not_split(map_path):
    css = ".AAA\\:x { a: b } .a\\.AAA { a: b }"
    assert tr(css, map_path) == css


def test_missing_map_translates_nothing(tmp_path):
    missing = tmp_path / "none.json"
    assert steam_class_map.translate_css(".AAA{}", missing) == ".AAA{}"
    assert steam_class_map.describe(missing)["loaded"] is False


def test_describe_reports_the_stamps(map_path):
    info = steam_class_map.describe(map_path)
    assert info["entries"] == len(MAP)
    assert (info["stable_clstamp"], info["beta_clstamp"]) == ("10", "20")


def test_shipped_map_loads_and_translates_a_real_pair():
    table = steam_class_map.load_map()["table"]
    assert len(table) > 9000
    stable, beta = next(iter(table.items()))
    out = steam_class_map.translate_css(f".{stable} {{ a: b }}")
    assert out.startswith(":is(.") and stable in out
    assert steam_class_map.css_escape_ident(beta) in out
