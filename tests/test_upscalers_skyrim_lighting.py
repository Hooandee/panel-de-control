import json
from dataclasses import replace

import pytest

from test_upscalers import fake_catalog, steam  # noqa: F401
from test_upscalers_skyrim import APPID, BUILD, SETTINGS, skyrim_install  # noqa: F401

from upscalers.service import UpscalerError

SECTION = "Replace Original Shaders"
LITE = {"build": BUILD, "model": "lite"}


def read(path):
    return json.loads(path.read_text())


@pytest.mark.parametrize("initial", [
    None,
    {"Menu": {"show": True}},
    {SECTION: {}},
    {SECTION: {"Water": True}},
    {SECTION: {"Lighting": True, "Water": True}, "Upscaling": {"qualityMode": 3}},
    {SECTION: {"Lighting": False, "Water": True}},
])
def test_skyrim_activation_adds_lighting_only_and_removal_restores_its_original_state(skyrim_install, initial):
    service, game = skyrim_install
    path = game / SETTINGS
    if initial is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(initial))

    service.install(APPID, LITE)

    applied = read(path)
    assert applied[SECTION] == {**(initial or {}).get(SECTION, {}), "Lighting": False}
    assert applied[SECTION]["Lighting"] is False
    assert applied["Upscaling"]["upscaleMethod"] == 3
    assert applied.get("Menu") == (initial or {}).get("Menu")

    service.uninstall(APPID)
    if initial is None:
        assert not path.exists()
    else:
        assert read(path) == initial


def test_skyrim_reinstall_and_removal_preserve_a_later_lighting_preference(skyrim_install):
    service, game = skyrim_install
    path = game / SETTINGS
    service.install(APPID, LITE)
    applied = read(path)
    applied[SECTION].update(Lighting=True, Water=False)
    path.write_text(json.dumps(applied))

    service.install(APPID, LITE)
    assert read(path)[SECTION] == {"Lighting": True, "Water": False}
    service.uninstall(APPID)
    assert read(path) == {SECTION: {"Lighting": True, "Water": False}}


def test_skyrim_reinstall_adopts_lighting_for_a_previous_recipe_and_rollback_preserves_the_old_install(skyrim_install, monkeypatch):
    service, game = skyrim_install
    path = game / SETTINGS
    recipe = service._recipe
    with monkeypatch.context() as legacy:
        def old_recipe(*args):
            current = recipe(*args)
            settings = {key: value for key, value in current.mod_settings[SETTINGS].items() if key != f"{SECTION}.Lighting"}
            return replace(current, mod_settings={**current.mod_settings, SETTINGS: settings})
        legacy.setattr(service, "_recipe", old_recipe)
        service.install(APPID, LITE)
    previous = read(path)
    assert SECTION not in previous

    checkpoint = service.begin_scaler_transition(APPID)
    service.install(APPID, LITE)
    assert read(path)[SECTION]["Lighting"] is False
    service.finish_scaler_transition(APPID, checkpoint["token"], rollback=True)
    assert read(path) == previous

    service.install(APPID, LITE)
    assert read(path)[SECTION]["Lighting"] is False
    service.uninstall(APPID)
    assert not path.exists()


def test_skyrim_rejects_an_invalid_lighting_section_before_replacing_the_install(skyrim_install):
    service, game = skyrim_install
    path = game / SETTINGS
    service.install(APPID, LITE)
    applied = read(path)
    applied[SECTION] = ["Water"]
    path.write_text(json.dumps(applied))
    previous = service.game(APPID)["install"]

    with pytest.raises(UpscalerError, match="recipe_files_invalid"):
        service.install(APPID, LITE)

    assert read(path) == applied
    assert service.game(APPID)["install"] == previous
