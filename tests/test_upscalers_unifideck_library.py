"""A Unifideck library read through shortcuts.vdf and games.map, the way Steam and Unifideck write them."""
import pytest
from concurrent.futures import ThreadPoolExecutor

from upscalers import games
from test_upscalers import _service, steam, fake_catalog, proc, _write  # noqa: F401

LAUNCHER = "homebrew/plugins/unifideck/bin/unifideck-launcher"


def _vdf(entries, twice=()):
    def string(key, value):
        return b"\x01" + key.encode() + b"\0" + value.encode() + b"\0"

    body = b""
    for index, entry in enumerate(entries):
        fields = b"\x02appid\0" + entry["appid"].to_bytes(4, "little") + string("AppName", entry["name"]) \
            + string("Exe", entry["exe"]) + string("StartDir", entry["start"]) + string("LaunchOptions", entry["opts"])
        if index in twice:
            fields += string("exe", entry["exe"]) + string("appname", entry["name"])
        body += b"\x00" + str(index).encode() + b"\0" + fields + b"\x08"
    return b"\x00shortcuts\0" + body + b"\x08\x08"


@pytest.fixture
def library(steam, request):
    home, _ = steam
    launcher = home / LAUNCHER
    _write(launcher, "#!/usr/bin/env bash\nexec true\n")
    windows = _write(home / "Games/unifideck/epic/Space Game/Binaries/Win64/SpaceGame.exe", b"MZ" + b"\0" * 64)
    linux = _write(home / "Games/unifideck/gog/Tiny Rogue/start.sh", "#!/bin/sh\nexec ./tiny\n")
    rows = [
        ("epic:aaa111", windows, "Space Game", 3927458460),
        ("gog:2002", linux, "Tiny Rogue", 3778260273),
        ("ubisoft:3003", "", "Uplay Game", 3223286528),
        ("microsoft:4004", "xcloud", "Cloud Game", 2827650483),
        ("epic:gone", home / "Games/unifideck/epic/Removed/Removed.exe", "Removed Game", 4262835099),
        ("epic:notinstalled", None, "Library Only", 3058439269),
    ]
    text = "# Unifideck non-Steam shortcut manifest (games.map)\n"
    entries = []
    for key, exe, name, appid in rows:
        if exe is not None:
            text += f"{key}={exe}\t{exe.parent if exe and exe != 'xcloud' else ''}\t{appid - 2 ** 32}\n"
        entries.append({"appid": appid, "name": name, "exe": f'"{launcher}"', "start": f'"{launcher.parent}"', "opts": key})
    _write(home / ".local/share/unifideck/games.map", text)
    _write(home / ".local/share/Steam/userdata/123/config/shortcuts.vdf", _vdf(entries, twice=getattr(request, "param", ())))
    return home


def test_ea_shortcuts_require_a_local_install_and_resolve_windows(library, steam, fake_catalog, proc):
    # 48YT: the launcher itself is a Linux script even for EA's Windows games.
    launcher = library / LAUNCHER
    exe = _write(library / "Games/unifideck/ea/Game/Game.exe", b"MZ" + bytes(64))
    _write(library / ".local/share/unifideck/games.map", f"ea:Origin.OFR.1={exe}\t{exe.parent}\t-1\n")
    entries = [{"appid": 2**32-i, "name": f"EA {i}", "exe": f'"{launcher}"',
                "start": f'"{launcher.parent}"', "opts": f"ea:Origin.OFR.{i}"} for i in (1, 2)]
    _write(library / ".local/share/Steam/userdata/123/config/shortcuts.vdf", _vdf(entries))
    result = _service(steam, fake_catalog, proc).compatibility(["4294967295", "4294967294"])
    assert result["4294967294"]["unavailable"] == "unifideck_not_installed"
    assert result["4294967295"]["native"] is False
    assert not result["4294967295"].get("unavailable")


def test_an_unifideck_library_is_sorted_into_what_panel_can_act_on(library, steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    result = service.compatibility([str(row) for row in (3927458460, 3778260273, 3223286528, 2827650483, 4262835099, 3058439269)])
    assert result["3927458460"].get("unavailable") is None and result["3927458460"]["native"] is False
    assert result["3778260273"]["native"] is True
    assert result["3223286528"]["unavailable"] == "unifideck_no_exe"
    assert result["2827650483"]["unavailable"] == "unifideck_not_installed"
    assert result["4262835099"]["unavailable"] == "unifideck_missing"
    assert result["3058439269"]["unavailable"] == "unifideck_not_installed"


@pytest.mark.parametrize("library", [(1, 3)], indirect=True)
def test_one_shortcut_listing_its_exe_in_two_cases_does_not_hide_the_whole_library(library, steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    result = service.compatibility(["3927458460", "3778260273", "3223286528"])
    assert result["3927458460"]["native"] is False and result["3778260273"]["native"] is True
    assert result["3223286528"]["unavailable"] == "unifideck_no_exe"


@pytest.fixture
def large_library(steam):
    home, _ = steam
    launcher = _write(home / LAUNCHER, "#!/usr/bin/env bash\nexec true\n")
    text, entries = "# Unifideck non-Steam shortcut manifest (games.map)\n", []
    for index in range(1538):
        appid, key = 2_800_000_000 + index, f"gog:{1000 + index}"
        if index % 22 == 0 or index == 1537:
            exe = _write(home / f"Games/unifideck/gog/Game {index}/Game{index}.exe", b"MZ" + b"\0" * 64)
            text += f"{key}={exe}\t{exe.parent}\t{appid - 2 ** 32}\n"
        entries.append({"appid": appid, "name": f"Game {index}", "exe": f'"{launcher}"', "start": f'"{launcher.parent}"', "opts": key})
    _write(home / ".local/share/unifideck/games.map", text)
    path = _write(home / ".local/share/Steam/userdata/123/config/shortcuts.vdf", _vdf(entries))
    return path, [str(entry["appid"]) for entry in entries]


def test_a_library_of_1500_shortcuts_is_parsed_once_not_once_per_shortcut(large_library, steam, fake_catalog, proc, monkeypatch):
    _, appids = large_library
    parsed = []
    original = games.vdf.read_shortcuts
    monkeypatch.setattr(games.vdf, "read_shortcuts", lambda *args, **kwargs: parsed.append(args[0]) or original(*args, **kwargs))
    service = _service(steam, fake_catalog, proc)
    batches = [appids[start:start + 400] for start in range(0, len(appids), 400)]
    with ThreadPoolExecutor(len(batches)) as pool:
        answers = list(pool.map(service.compatibility, batches))
    result = {appid: row for answer in answers for appid, row in answer.items()}
    assert len(result) == 1538
    assert sum(1 for row in result.values() if row.get("unavailable") == "unifideck_not_installed") == 1467
    assert len(parsed) == 1
    service.compatibility(appids[:400])
    assert len(parsed) == 1


def test_a_shortcut_added_after_the_first_answer_is_seen(large_library, steam, fake_catalog, proc):
    path, appids = large_library
    service = _service(steam, fake_catalog, proc)
    assert "3999999999" not in service.compatibility(["3999999999"])
    launcher = steam[0] / LAUNCHER
    entries = [{"appid": int(appid), "name": appid, "exe": f'"{launcher}"', "start": f'"{launcher.parent}"', "opts": f"gog:{appid}"}
               for appid in [*appids, "3999999999"]]
    path.write_bytes(_vdf(entries))
    assert service.compatibility(["3999999999"])["3999999999"]["unavailable"] == "unifideck_not_installed"
