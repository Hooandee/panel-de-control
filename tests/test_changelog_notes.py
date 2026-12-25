import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "changelog_notes.py"


def _run(tmp_path: Path, mode: str, changelog: str) -> subprocess.CompletedProcess[str]:
    (tmp_path / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(SCRIPT), mode],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=False,
    )


def test_check_accepts_separate_blocks_for_every_supported_language(tmp_path):
    changelog = """# Changelog

## [0.37.0](https://example.test/0.37.0)

### Español

* Abre el panel desde el QAM.
* Reinicia Decky para aplicar el cambio.

### English

* Open the panel from the QAM.
* Restart Decky to apply the change.

### Italiano

* Apri il pannello dal QAM.
* Riavvia Decky per applicare la modifica.

### Deutsch

* Öffne das Panel über das QAM.
* Starte Decky neu, um die Änderung anzuwenden.

### Português (Brasil)

* Abra o painel pelo QAM.
* Reinicie o Decky para aplicar a mudança.

### Français

* Ouvrez le panneau depuis le QAM.
* Redémarrez Decky pour appliquer la modification.

### 简体中文

* 从快速访问菜单打开面板。
* 重启 Decky 以应用更改。

## [0.36.0](https://example.test/0.36.0)
"""

    result = _run(tmp_path, "--check", changelog)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "seven languages" in result.stdout


def test_check_requires_and_renders_brazilian_portuguese(tmp_path):
    changelog = """# Changelog

## [0.50.0](https://example.test/0.50.0)

### Español

* Abre el panel desde el QAM.

### English

* Open the panel from the QAM.

### Italiano

* Apri il pannello dal QAM.

### Deutsch

* Öffne das Panel über das QAM.

### Português (Brasil)

* Abra o painel pelo QAM.

### Français

* Ouvrez le panneau depuis le QAM.

### 简体中文

* 从快速访问菜单打开面板。
"""

    checked = _run(tmp_path, "--check", changelog)
    rendered = _run(tmp_path, "--release-body", changelog)

    assert checked.returncode == 0, checked.stdout + checked.stderr
    assert "seven languages" in checked.stdout
    assert rendered.returncode == 0, rendered.stdout + rendered.stderr
    assert "### Novidades em português (Brasil)\n\n- Abra o painel pelo QAM.\n" in rendered.stdout


def test_check_rejects_missing_brazilian_portuguese(tmp_path):
    changelog = """# Changelog

## [0.50.0](https://example.test/0.50.0)

* **ES:** Abre el panel desde el QAM.
* **EN:** Open the panel from the QAM.
* **IT:** Apri il pannello dal QAM.
* **DE:** Öffne das Panel über das QAM.
"""

    result = _run(tmp_path, "--check", changelog)

    assert result.returncode == 1
    assert "Brazilian Portuguese (**PT-BR:**)" in result.stdout


def test_release_body_groups_and_strips_all_language_labels(tmp_path):
    changelog = """# Changelog

## [0.37.0](https://example.test/0.37.0)

### Español

* Abre el panel desde el QAM. ([#415](https://example.test/415))

### English

* Open the panel from the QAM. ([#415](https://example.test/415))

### Italiano

* Apri il pannello dal QAM. ([#415](https://example.test/415))

### Deutsch

* Öffne das Panel über das QAM. ([#415](https://example.test/415))

### Português (Brasil)

* Abra o painel pelo QAM. ([#415](https://example.test/415))

### Français

* Ouvrez le panneau depuis le QAM. ([#415](https://example.test/415))

### 简体中文

* 从快速访问菜单打开面板。

## [0.36.0](https://example.test/0.36.0)
"""

    result = _run(tmp_path, "--release-body", changelog)

    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout == """### Novedades

- Abre el panel desde el QAM.

### What's new

- Open the panel from the QAM.

### Novità

- Apri il pannello dal QAM.

### Neuigkeiten

- Öffne das Panel über das QAM.

### Novidades em português (Brasil)

- Abra o painel pelo QAM.

### Nouveautés

- Ouvrez le panneau depuis le QAM.

### 新内容

- 从快速访问菜单打开面板。
"""


def test_release_body_rejects_incomplete_translations(tmp_path):
    changelog = """# Changelog

## [0.38.0](https://example.test/0.38.0)

* **ES:** Abre el panel desde el QAM.
* **EN:** Open the panel from the QAM.
* **IT:** Apri il pannello dal QAM.
"""

    result = _run(tmp_path, "--release-body", changelog)

    assert result.returncode == 1
    assert "German (**DE:**)" in result.stderr


def test_check_accepts_complete_german_translation(tmp_path):
    changelog = """# Changelog

## [0.38.0](https://example.test/0.38.0)

### Español

* Abre el panel desde el QAM.

### English

* Open the panel from the QAM.

### Italiano

* Apri il pannello dal QAM.

### Deutsch

* Öffne das Panel über das QAM.

### Português (Brasil)

* Abra o painel pelo QAM.

### Français

* Ouvrez le panneau depuis le QAM.

### 简体中文

* 从快速访问菜单打开面板。
"""

    result = _run(tmp_path, "--check", changelog)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "seven languages" in result.stdout


def test_release_body_includes_german_notes(tmp_path):
    changelog = """# Changelog

## [0.38.0](https://example.test/0.38.0)

* **ES:** Abre el panel desde el QAM.
* **EN:** Open the panel from the QAM.
* **IT:** Apri il pannello dal QAM.
* **DE:** Öffne das Panel über das QAM.
* **PT-BR:** Abra o painel pelo QAM.
* **FR:** Ouvrez le panneau depuis le QAM.
* **ZH-CN:** 从快速访问菜单打开面板。
"""

    result = _run(tmp_path, "--release-body", changelog)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "### Neuigkeiten\n\n- Öffne das Panel über das QAM." in result.stdout


def test_check_rejects_partial_german_translation(tmp_path):
    changelog = """# Changelog

## [0.38.0](https://example.test/0.38.0)

### Español

* Primera entrada.
* Segunda entrada.

### English

* First entry.
* Second entry.

### Italiano

* Prima voce.
* Seconda voce.

### Deutsch

* Erster Eintrag.
"""

    result = _run(tmp_path, "--check", changelog)

    assert result.returncode == 1
    assert "German (**DE:**)" in result.stdout


def test_check_rejects_partial_italian_translation(tmp_path):
    changelog = """# Changelog

## [0.37.0](https://example.test/0.37.0)

### Español

* Primera entrada.
* Segunda entrada.

### English

* First entry.
* Second entry.

### Italiano

* Prima voce.
"""

    result = _run(tmp_path, "--check", changelog)

    assert result.returncode == 1
    assert "Italian (**IT:**)" in result.stdout


def test_check_rejects_missing_italian_translation(tmp_path):
    changelog = """# Changelog

## [0.38.0](https://example.test/0.38.0)

* **ES:** Abre el panel desde el QAM.
* **EN:** Open the panel from the QAM.
* **DE:** Öffne das Panel über das QAM.
* **PT-BR:** Abra o painel pelo QAM.
* **FR:** Ouvrez le panneau depuis le QAM.
"""

    result = _run(tmp_path, "--check", changelog)

    assert result.returncode == 1
    assert "Italian (**IT:**)" in result.stdout


def test_check_keeps_release_please_english_bullets_compatible(tmp_path):
    changelog = """# Changelog

## [0.37.0](https://example.test/0.37.0)

* Open the panel from the QAM.
* **ES:** Abre el panel desde el QAM.
* **IT:** Apri il pannello dal QAM.
* **DE:** Öffne das Panel über das QAM.
* **PT-BR:** Abra o painel pelo QAM.
* **FR:** Ouvrez le panneau depuis le QAM.
* **ZH-CN:** 从快速访问菜单打开面板。
"""

    result = _run(tmp_path, "--check", changelog)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "seven languages" in result.stdout


def test_check_keeps_explicit_language_labels_compatible(tmp_path):
    changelog = """# Changelog

## [0.37.0](https://example.test/0.37.0)

* **ES:** Abre el panel desde el QAM.
* **EN:** Open the panel from the QAM.
* **IT:** Apri il pannello dal QAM.
* **DE:** Öffne das Panel über das QAM.
* **PT-BR:** Abra o painel pelo QAM.
* **FR:** Ouvrez le panneau depuis le QAM.
* **ZH-CN:** 从快速访问菜单打开面板。
"""

    result = _run(tmp_path, "--check", changelog)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "seven languages" in result.stdout


def test_check_rejects_unknown_language_labels(tmp_path):
    changelog = """# Changelog

## [0.37.0](https://example.test/0.37.0)

* **ES:** Abre el panel desde el QAM.
* **EN:** Open the panel from the QAM.
* **JA:** QAM からパネルを開きます。
"""

    result = _run(tmp_path, "--check", changelog)

    assert result.returncode == 1
    assert "unsupported language label: JA" in result.stdout


def test_check_requires_and_renders_french(tmp_path):
    changelog = """# Changelog

## [0.75.0](https://example.test/0.75.0)

* **ES:** Abre el panel desde el QAM.
* **EN:** Open the panel from the QAM.
* **IT:** Apri il pannello dal QAM.
* **DE:** Öffne das Panel über das QAM.
* **PT-BR:** Abra o painel pelo QAM.
* **ZH-CN:** 从快速访问菜单打开面板。
"""

    missing = _run(tmp_path, "--check", changelog)

    assert missing.returncode == 1
    assert "French (**FR:**)" in missing.stdout

    rendered = _run(tmp_path, "--release-body", changelog + "* **FR:** Ouvrez le panneau depuis le QAM.\n")

    assert rendered.returncode == 0, rendered.stdout + rendered.stderr
    assert rendered.stdout.endswith("### Nouveautés\n\n- Ouvrez le panneau depuis le QAM.\n\n### 新内容\n\n- 从快速访问菜单打开面板。\n")


def test_check_requires_and_renders_simplified_chinese(tmp_path):
    changelog = """# Changelog

## [0.114.1](https://example.test/0.114.1)

* **ES:** Abre el panel desde el QAM.
* **EN:** Open the panel from the QAM.
* **IT:** Apri il pannello dal QAM.
* **DE:** Öffne das Panel über das QAM.
* **PT-BR:** Abra o painel pelo QAM.
* **FR:** Ouvrez le panneau depuis le QAM.
"""

    missing = _run(tmp_path, "--check", changelog)

    assert missing.returncode == 1
    assert "Simplified Chinese (**ZH-CN:**)" in missing.stdout

    rendered = _run(tmp_path, "--release-body", changelog + "* **ZH-CN:** 从快速访问菜单打开面板。\n")

    assert rendered.returncode == 0, rendered.stdout + rendered.stderr
    assert rendered.stdout.endswith("### 新内容\n\n- 从快速访问菜单打开面板。\n")
