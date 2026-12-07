import hashlib
import json
import shutil
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from upscalers import auto_recipes, recipe_catalog, recipes, user_deps


APPID = '489830'
USER_FILES = (
    'skyrim-skse', 'skyrim-address-library', 'skyrim-engine-fixes', 'skyrim-engine-fixes-preloader',
)


def test_skyrim_packages_are_available_only_through_the_linux_recipe(monkeypatch, tmp_path):
    monkeypatch.setattr(recipe_catalog.host_platform, 'system', lambda: 'Linux')
    monkeypatch.setattr(recipe_catalog.host_platform, 'machine', lambda: 'x86_64')
    assert APPID not in recipe_catalog.bundled().games
    assert set(USER_FILES).isdisjoint(recipe_catalog.bundled().dependencies)
    assert recipe_catalog.skyrim_linux().match(APPID, 'optiscaler', 'windows', 'x86_64') is None
    assert not getattr(recipes.recipe_for(APPID, local_appid='manual:test'), 'dependencies', ())

    recipe = recipes.recipe_for(APPID)
    assert recipe.exe == 'SkyrimSE.exe'
    assert recipe.ini['Spoofing.StreamlineSpoofing'] == 'true'
    selected = auto_recipes.plan(recipe, SimpleNamespace(build_id=None, native=False, launcher=None, shortcut=False))
    assert tuple(item['id'] for item in auto_recipes.user_files(selected, user_deps.Store(tmp_path))) == USER_FILES
    assert tuple((asset.id, asset.size) for asset in auto_recipes.assets(selected)) == (
        ('d3dcompiler-47-10-0-28000-2705', 9495635),
        ('skyrim-community-shaders-203', 74254736), ('skyrim-upscaling-140', 57985545),
    )
    assert auto_recipes.verbs(selected) == ('vcrun2022',)
    assert recipe.mod_launch_exe == ('SkyrimSELauncher.exe', 'skse64_loader.exe')
    assert recipe.mod_settings['Data/SKSE/Plugins/CommunityShaders/SettingsUser.json'] == {
        'Upscaling.upscaleMethod': '3', 'Upscaling.qualityMode': '1',
        'Replace Original Shaders.Lighting': 'false',
    }
    assert recipe.mod_frame_generation == 'FSR FG' and recipe.optiscaler_fg is False


def test_unpinned_package_can_install_one_member_to_two_destinations(tmp_path):
    catalog = tmp_path / 'catalog'
    shutil.copytree(recipe_catalog.CATALOG_PATH, catalog)
    manifest = catalog / 'dependencies.json'
    items = json.loads(manifest.read_text())
    items['puredark-upscaler-base']['files'] = {'A/base.dll': 'base.dll', 'B/base.dll': 'base.dll'}
    manifest.write_text(json.dumps(items))
    dependency = recipe_catalog.load(catalog).dependencies['puredark-upscaler-base']
    archive = tmp_path / 'download.zip'
    with ZipFile(archive, 'w') as package:
        package.writestr('release/base.dll', b'base')
    store = user_deps.Store(tmp_path / 'store')
    store.adopt(dependency, archive)
    assert {dest: path.read_bytes() for dest, path in store.sources(dependency).items()} == {
        'A/base.dll': b'base', 'B/base.dll': b'base',
    }


def test_skyrim_downloads_open_the_exact_nexus_files():
    files = recipe_catalog.skyrim_linux().dependencies
    expected = (('30379', '795992'), ('32444', '795954'), ('17230', '794484'), ('17230', '725261'))
    for dependency, (mod, file_id) in zip(USER_FILES, expected, strict=True):
        assert files[dependency].download_url == (
            f'https://www.nexusmods.com/skyrimspecialedition/mods/{mod}?tab=files&file_id={file_id}'
        )


def _pinned_zip(dependency, path: Path, members: dict[str, bytes]):
    with ZipFile(path, 'w') as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    return replace(dependency, sha256=hashlib.sha256(path.read_bytes()).hexdigest(), size=path.stat().st_size)


def test_skyrim_archive_adoption_pins_the_hash_and_exact_anniversary_member(tmp_path):
    dependency = recipe_catalog.skyrim_linux().dependencies['skyrim-engine-fixes']
    downloads = tmp_path / 'Downloads'
    downloads.mkdir()
    archive = downloads / 'renamed.zip'
    members = {member: b'AE' for member in dependency.files.values()}
    member = dependency.files['Data/SKSE/Plugins/EngineFixes.dll']
    members[member.replace('/AE/', '/SE/')] = b'SE'
    dependency = _pinned_zip(dependency, archive, members)
    conflicting = downloads / 'same-size.zip'
    _pinned_zip(dependency, conflicting, {**members, member: b'SE'})
    assert conflicting.stat().st_size == archive.stat().st_size
    for number in range(user_deps.MAX_SCANNED + 1):
        (downloads / f'unrelated-{number}.zip').write_bytes(b'noise')
    store = user_deps.Store(tmp_path / 'store')

    assert [file['filename'] for file in user_deps.candidates(dependency, [downloads])] == [archive.name]
    assert store.adopt(dependency, archive)['installed_version'] == '7.0.21'
    assert store.sources(dependency)['Data/SKSE/Plugins/EngineFixes.dll'].read_bytes() == b'AE'
    with pytest.raises(user_deps.UserFileError, match='missing_files'):
        store.adopt(dependency, conflicting)
    assert store.sources(dependency)['Data/SKSE/Plugins/EngineFixes.dll'].read_bytes() == b'AE'


def test_skyrim_archive_rejects_traversal_and_non_exact_members(tmp_path):
    dependency = recipe_catalog.skyrim_linux().dependencies['skyrim-address-library']
    archive = tmp_path / 'test.zip'
    member = 'SKSE/Plugins/versionlib-1-7-104-0.bin'
    wrong_layout = _pinned_zip(dependency, archive, {Path(member).name: b'address library'})
    assert user_deps.inspect(wrong_layout, archive)['reason'] == 'missing_files'
    unsafe = _pinned_zip(dependency, archive, {member: b'address library', '../escape': b'escape'})
    assert user_deps.inspect(unsafe, archive)['reason'] == 'unsafe_archive'
