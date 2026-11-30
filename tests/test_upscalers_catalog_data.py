import json
from pathlib import Path

import pytest

from upscalers import catalog


def _raw():
    return json.loads(catalog.CATALOG_PATH.read_text(encoding="utf-8"))


def _parsed(raw, tmp_path):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    return catalog._parse(catalog._read(path))


def test_catalog_file_lives_beside_the_plugin_not_inside_python_modules():
    plugin_root = Path(catalog.__file__).resolve().parents[2]
    assert catalog.CATALOG_PATH == plugin_root / "shared" / "upscalers" / "catalog.json"
    assert catalog.CATALOG_PATH.is_file()
    payload = (plugin_root / "scripts" / "copy-plugin-payload.mjs").read_text(encoding="utf-8")
    assert f'"{catalog.CATALOG_PATH.parent.relative_to(plugin_root).as_posix()}",' in payload


@pytest.mark.parametrize("change", [
    lambda raw: raw.update(schema_version=2),
    lambda raw: raw.update(unexpected=True),
    lambda raw: raw["builds"][0].update(unexpected=True),
    lambda raw: raw["builds"][0].pop("archive"),
    lambda raw: raw["builds"][0].update(replace={"a.dll": "missing-asset"}),
    lambda raw: raw["builds"].append(dict(raw["builds"][0])),
    lambda raw: raw["assets"][0].update(sha256="no"),
    lambda raw: raw["assets"][0].update(size=True),
    lambda raw: raw["preferred"].update(rdna2="missing-build"),
    lambda raw: raw["archives"].update(lsfg="missing-asset"),
])
def test_invalid_catalog_rejected(tmp_path, change):
    raw = _raw()
    change(raw)
    with pytest.raises(catalog.CatalogError):
        _parsed(raw, tmp_path)


def test_duplicate_key_rejected(tmp_path):
    path = tmp_path / "catalog.json"
    path.write_text('{"schema_version": 1, "schema_version": 1}', encoding="utf-8")
    with pytest.raises(catalog.CatalogError, match="duplicate_key"):
        catalog._read(path)

def test_linux_ignores_platform_assets():
    build = catalog.BUILDS["hlx-fsr4"]
    python = catalog.ASSETS["python-3.14.8-embed-amd64"]
    assert build.platform_assets == {"windows": ("python-3.14.8-embed-amd64",)}
    assert catalog.build_assets(build) == [catalog.ASSETS[build.archive]]
    entry = next(item for item in catalog.describe("rdna4") if item["id"] == "hlx-fsr4")
    assert entry["download_bytes"] == catalog.ASSETS[build.archive].size
    assert python not in catalog.build_assets(build)
