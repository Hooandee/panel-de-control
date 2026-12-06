from upscalers import recipe_catalog, recipes


def test_skyrim_recipe_is_linux_only_and_outside_the_shared_catalog():
    assert "489830" not in recipe_catalog.load().games
    assert "489830" not in recipe_catalog.bundled().games
    assert recipe_catalog.skyrim_linux().match("489830", "optiscaler", "windows", "amd64") is None
    recipe = recipes.recipe_for("489830", platform="linux", arch="x86_64")
    assert recipe.exe == "SkyrimSE.exe"
    assert recipe.ini["Spoofing.StreamlineSpoofing"] == "true"
