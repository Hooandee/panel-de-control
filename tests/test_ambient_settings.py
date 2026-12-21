import copy
import json
from pathlib import Path

import pytest

from ambient.core.settings import SETTINGS_VERSION, normalize_settings

FIXTURES = Path(__file__).resolve().parent.parent / "shared" / "contracts" / "ambient" / "fixtures"
DEFAULTS = json.loads((FIXTURES / "defaults.json").read_text())
CASES = json.loads((FIXTURES / "normalization-cases.json").read_text())


def _merge(base, patch):
    out = copy.deepcopy(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict) and key not in ("perGame", "claims"):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_normalization_contract(case):
    expected = DEFAULTS if case.get("expect") == "defaults" else _merge(DEFAULTS, case["patch"])
    assert normalize_settings(case["input"]) == expected


def test_version_matches_contract():
    assert DEFAULTS["version"] == SETTINGS_VERSION


def test_non_dict_input_yields_defaults():
    assert normalize_settings(None) == DEFAULTS
    assert normalize_settings([1, 2]) == DEFAULTS


def test_normalize_is_idempotent():
    once = normalize_settings({"version": 1, "background": {"intervalSec": 45}})
    assert normalize_settings(once) == once


def test_levels_come_from_old_choices_and_are_clamped():
    from ambient.core.settings import normalize_settings

    old = normalize_settings({"music": {"inGameMusic": "duck", "inGameRadio": "pause", "videoSize": "large"}})["music"]
    assert (old["inGameMusicLevel"], old["inGameRadioLevel"], old["videoScale"]) == (30, 0, 52)
    new = normalize_settings({"music": {"inGameMusicLevel": 250, "inGameRadioLevel": -4, "videoScale": 5}})["music"]
    assert (new["inGameMusicLevel"], new["inGameRadioLevel"], new["videoScale"]) == (100, 0, 20)


def test_pinned_background_keeps_only_media_refs():
    assert normalize_settings({"background": {"pinned": "local:abc"}})["background"]["pinned"] == "local:abc"
    assert normalize_settings({"background": {"pinned": "javascript:x"}})["background"]["pinned"] == ""
    assert normalize_settings({})["background"]["pinned"] == ""


def test_selected_backgrounds_keep_unique_original_refs_in_selection_order():
    raw = {"background": {"selectedRefs": ["local:first", "remote:https://example.test/a.jpg", "local:first", "steam:10", "opt:copy", "url:copy", "javascript:x", "local:", None, 12, "local:bad\n"]}}
    assert normalize_settings(raw)["background"]["selectedRefs"] == ["local:first", "remote:https://example.test/a.jpg", "steam:10"]


@pytest.mark.parametrize("selected", [None, {}, "local:first"])
def test_invalid_selection_preserves_collection_fallback(selected):
    normalized = normalize_settings({"background": {"selectedRefs": selected, "collections": ["suggested.bing"]}})
    assert normalized["background"]["selectedRefs"] == []
    assert normalized["background"]["collections"] == ["suggested.bing"]


def test_selected_backgrounds_do_not_silently_truncate_large_selections():
    refs = [f"local:photo-{number}" for number in range(250)]
    assert normalize_settings({"background": {"selectedRefs": refs}})["background"]["selectedRefs"] == refs


def test_old_settings_have_no_explicit_selection():
    assert normalize_settings({"version": 1})["background"]["selectedRefs"] == []


def test_media_level_starts_from_the_old_radio_level_and_game_at_full():
    music = normalize_settings({"music": {"inGameRadio": "duck"}})["music"]
    assert music["inGameMediaLevel"] == 30
    assert music["inGameGameLevel"] == 100
    assert normalize_settings({"music": {"inGameGameLevel": 250}})["music"]["inGameGameLevel"] == 100


def test_a_fresh_install_leaves_steam_home_untouched_until_the_background_is_switched_on():
    fresh = normalize_settings({})
    assert fresh["background"]["enabled"] is False
    assert fresh["background"]["collections"] == ["suggested.library"]


def test_queue_and_play_modes_are_kept_only_when_valid():
    good = {"id": "local:abc", "url": "http://127.0.0.1:1/m/t/local%3Aabc", "title": "Song", "subtitle": "", "art": "", "kind": "audio", "live": False}
    out = normalize_settings({"version": 1, "music": {
        "repeat": "one", "shuffle": True,
        "queue": [good, {"id": "x", "url": "file:///etc/passwd"}, "nope", {**good, "id": "remote:https://a.test/s", "url": "https://a.test/s", "kind": "bogus", "live": True, "art": "javascript:x"}] + [good] * 300,
    }})
    music = out["music"]
    assert music["repeat"] == "one" and music["shuffle"] is True
    assert music["queue"][0] == good
    assert music["queue"][1] == {**good, "id": "remote:https://a.test/s", "url": "https://a.test/s", "kind": "audio", "live": True, "art": ""}
    assert len(music["queue"]) == 200
    defaults = normalize_settings({"version": 1, "music": {"repeat": "sometimes", "queue": "x"}})["music"]
    assert defaults["repeat"] == "all" and defaults["shuffle"] is False and defaults["queue"] == []


def test_non_finite_filter_levels_are_ignored():
    out = normalize_settings({"version": 1, "background": {"filters": {"blur": float("inf"), "dim": float("-inf"), "vignette": 30}}})
    assert out["background"]["filters"] == {"blur": 0, "dim": 0, "vignette": 30}


@pytest.mark.parametrize("value", ["auto", "trailerFirst", "musicOnly", "trailerOnly"])
def test_game_audio_source_is_kept_when_valid(value):
    assert normalize_settings({"version": SETTINGS_VERSION, "background": {"gameAudio": value}})["background"]["gameAudio"] == value


@pytest.mark.parametrize("value", ["apple", "", None, 3, ["musicOnly"]])
def test_game_audio_source_falls_back_to_auto(value):
    assert normalize_settings({"version": SETTINGS_VERSION, "background": {"gameAudio": value}})["background"]["gameAudio"] == "auto"


def test_jingle_packs_survive_reload_with_order_and_limit():
    packs = [{"slug": f"creator/pack-{i}", "enabled": i != 1} for i in range(10)]
    saved = normalize_settings({"background": {"jinglePacks": packs, "jingleEnd": "soundtrack"}})
    restored = normalize_settings(json.loads(json.dumps(saved)))["background"]
    assert restored["jinglePacks"] == packs[:8]
    assert restored["jingleEnd"] == "soundtrack"
