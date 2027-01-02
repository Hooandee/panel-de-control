import json
import os
import logging
from pathlib import Path

import pytest

from upscalers import games
from upscalers.service import UpscalerError, UpscalerService


APPID = "870780"
GAME_NAME = "Control"


@pytest.fixture
def steam_install(tmp_path):
    home = tmp_path / "private-home"
    steamapps = home / ".local/share/Steam/steamapps"
    steamapps.mkdir(parents=True)
    service = UpscalerService(
        str(home),
        str(tmp_path / "state"),
        "rdna2",
        logger=logging.getLogger(__name__),
        proc=str(tmp_path / "proc"),
    )
    return service, steamapps


def _write_index(steamapps, entries):
    (steamapps / "libraryfolders.vdf").write_text(f'"libraryfolders" {{ {entries} }}')


def _write_manifest(steamapps):
    steamapps.mkdir(parents=True, exist_ok=True)
    (steamapps / f"appmanifest_{APPID}.acf").write_text(
        f'"AppState" {{ "appid" "{APPID}" "name" "{GAME_NAME}" "installdir" "{GAME_NAME}" "StateFlags" "4" }}'
    )


def _install(steamapps):
    _write_manifest(steamapps)
    game = steamapps / "common" / GAME_NAME
    game.mkdir(parents=True)
    (game / "Control.exe").write_bytes(b"MZ" + b"\0" * 64)


@pytest.mark.parametrize("entry_format", ["direct_path", "path_object"])
def test_game_resolves_a_secondary_steam_library(tmp_path, steam_install, entry_format):
    service, steamapps = steam_install
    secondary = tmp_path / "private-secondary"
    _install(secondary / "steamapps")
    entry = f'"{secondary}"' if entry_format == "direct_path" else f'{{ "path" "{secondary}" }}'
    _write_index(steamapps, f'"1" {entry}')

    game = service.game(APPID)

    assert game["appid"] == APPID
    assert game["name"] == GAME_NAME
    assert game["shortcut"] is False
    assert service.report()["steam_libraries"][entry_format] == 1
    assert service.diagnose(APPID)["steam_lookup"]["found"] == 1


def test_mixed_library_index_ignores_nonnumeric_metadata(tmp_path, steam_install):
    service, steamapps = steam_install
    secondary = tmp_path / "private-secondary"
    metadata = tmp_path / "private-metadata"
    (secondary / "steamapps").mkdir(parents=True)
    _install(metadata / "steamapps")
    _write_index(
        steamapps,
        f'"0" {{ "path" "{steamapps.parent}" }} "1" "{secondary}" '
        f'"contentstatsid" "{metadata}" "metadata" {{ "path" "{metadata}" }}',
    )

    with pytest.raises(UpscalerError) as refused:
        service.game(APPID)

    assert refused.value.code == "not_installed"
    libraries = service.report()["steam_libraries"]
    assert libraries["direct_path"] == 1
    assert libraries["path_object"] == 1
    assert libraries["available"] == 2
    assert service.diagnose(APPID)["steam_lookup"]["manifest_missing"] == 2


@pytest.mark.parametrize("reason", ["missing_index", "invalid_index", "unreadable_index"])
def test_library_index_errors_preserve_the_default_steam_library(steam_install, reason):
    service, steamapps = steam_install
    alias = Path(service.home) / ".steam/steam"
    alias.parent.mkdir()
    alias.symlink_to("steam")
    index = steamapps / "libraryfolders.vdf"
    _install(steamapps)
    if reason == "invalid_index":
        index.write_text('"libraryfolders" {')
    elif reason == "unreadable_index":
        index.mkdir()

    assert service.game(APPID)["name"] == GAME_NAME
    libraries = service.report()["steam_libraries"]
    assert libraries[reason] == 1
    assert libraries["available"] == 1


def test_uninstalled_game_records_steam_lookup_failures_without_paths(tmp_path, steam_install, caplog):
    service, steamapps = steam_install
    corrupt = tmp_path / "private-corrupt"
    absent = tmp_path / "private-missing-folder"
    (corrupt / "steamapps").mkdir(parents=True)
    (corrupt / "steamapps" / f"appmanifest_{APPID}.acf").write_text('"AppState" {')
    _write_manifest(absent / "steamapps")
    _write_index(
        steamapps,
        f'"0" {{ "path" "{steamapps.parent}" }} "1" "{corrupt}" "2" {{ "path" "{absent}" }}',
    )

    with caplog.at_level(logging.INFO, logger=__name__), pytest.raises(UpscalerError) as refused:
        service.game(APPID)

    assert refused.value.code == "not_installed"
    for label in ("direct_path", "path_object", "manifest_missing", "manifest_invalid", "folder_missing"):
        assert label in caplog.text
    assert APPID in caplog.text

    lookup = service.diagnose(APPID)["steam_lookup"]
    for reason in ("manifest_missing", "manifest_invalid", "folder_missing"):
        assert lookup[reason] == 1
    assert lookup.get("found", 0) == 0
    libraries = service.report()["steam_libraries"]
    for private in ("private-home", "private-corrupt", "private-missing-folder"):
        assert private not in caplog.text
        assert private not in json.dumps(lookup)
        assert private not in json.dumps(libraries)


@pytest.mark.parametrize("index", [
    '"libraryfolders" {{ "1" {{ "path" "{lib}" "apps" {{ "870780" "1" "870780" "1" }} }} }}',
    '"libraryfolders" {{ "1" {{ "path" "{lib}" "label" "SD\udce9" }} }}',
])
def test_index_the_strict_reader_refuses_still_yields_its_libraries(tmp_path, steam_install, index):
    service, steamapps = steam_install
    secondary = tmp_path / "private-secondary"
    _install(secondary / "steamapps")
    (steamapps / "libraryfolders.vdf").write_bytes(index.format(lib=secondary).encode("utf-8", "surrogateescape"))

    assert service.game(APPID)["name"] == GAME_NAME
    lookup = service.diagnose(APPID)["steam_lookup"]
    assert lookup["invalid_index"] == 1
    assert lookup["found_lenient_index"] == 1


def test_library_steam_lists_is_used_when_the_index_omits_it(tmp_path, steam_install):
    service, steamapps = steam_install
    secondary = tmp_path / "private-secondary"
    _install(secondary / "steamapps")
    _write_index(steamapps, f'"0" {{ "path" "{steamapps.parent}" }}')

    with pytest.raises(UpscalerError):
        service.game(APPID)
    assert APPID in service.compatibility([APPID], [str(secondary)])
    assert service.game(APPID)["name"] == GAME_NAME
    lookup = service.diagnose(APPID)["steam_lookup"]
    assert lookup["steam_unindexed"] == 1
    assert lookup["found_steam"] == 1


def test_manifest_the_strict_reader_refuses_still_resolves(tmp_path, steam_install):
    service, steamapps = steam_install
    _install(steamapps)
    (steamapps / f"appmanifest_{APPID}.acf").write_text(
        f'"AppState" {{ "appid" "{APPID}" "name" "{GAME_NAME}" "installdir" "{GAME_NAME}" "StateFlags" "4" '
        '"UserConfig" { "language" "english" "Language" "english" } }'
    )

    assert service.game(APPID)["name"] == GAME_NAME


def test_compatibility_learns_the_libraries_steam_lists(tmp_path, steam_install):
    service, steamapps = steam_install
    secondary = tmp_path / "private-secondary"
    _install(secondary / "steamapps")

    assert APPID not in service.compatibility([APPID])
    assert APPID in service.compatibility([APPID], [str(secondary), "relative/path", 7])
    assert APPID not in service.compatibility([APPID], [])


def test_unlisted_library_on_a_mounted_drive_is_discovered(tmp_path, steam_install, monkeypatch):
    from upscalers import games

    service, steamapps = steam_install
    media = tmp_path / "private-media"
    _install(media / "deck" / "SD card" / "steamapps")
    monkeypatch.setattr(games, "MOUNT_ROOTS", (str(media),))

    assert service.game(APPID)["name"] == GAME_NAME
    lookup = service.diagnose(APPID)["steam_lookup"]
    assert lookup["discovered"] == 1
    assert lookup["found_discovery"] == 1
    assert "private-media" not in json.dumps(service.report()["steam_libraries"])


def test_library_folder_inside_a_card_is_found_and_accepts_the_selected_executable(tmp_path, steam_install, monkeypatch):
    from upscalers import games

    service, _ = steam_install
    media = tmp_path / "media"
    monkeypatch.setattr(games, "MOUNT_ROOTS", (str(media),))
    mounts = ["empty"]
    monkeypatch.setattr(games, "_mounts", lambda: mounts[0])
    with pytest.raises(UpscalerError):
        service.game(APPID)

    steamapps = media / "deck" / "DECKSD2" / "steamlibrary" / "steamapps"
    _install(steamapps)
    folder = steamapps / "common" / "Monster Hunter World"
    folder.mkdir()
    exe = folder / "MonsterHunterWorld.exe"
    exe.write_bytes(b"MZ" + bytes(64))
    mounts[0] = "card in"

    assert service.game(APPID)["name"] == GAME_NAME
    with pytest.raises(UpscalerError):
        service.game("582010")
    assert service.set_exe("582010", str(exe))["analysis"]["target"] == str(folder)
    assert service.game("582010")["analysis"]["exe"] == exe.name


def test_refused_game_carries_the_lookup_for_the_diary(steam_install):
    service, _steamapps = steam_install

    with pytest.raises(UpscalerError) as refused:
        service.game(APPID)

    assert refused.value.lookup["available"] == 1
    assert refused.value.lookup["manifest_missing"] == 1


def test_stale_copy_on_a_drive_never_beats_the_install_steam_knows(tmp_path, steam_install, monkeypatch):
    from upscalers import games

    service, steamapps = steam_install
    _write_manifest(steamapps)  # Steam's own record, its folder gone while the game moves
    backup = tmp_path / "private-media"
    _install(backup / "backup" / "SteamLibrary" / "steamapps")
    monkeypatch.setattr(games, "MOUNT_ROOTS", (str(backup),))

    with pytest.raises(UpscalerError) as refused:
        service.game(APPID)
    assert refused.value.lookup["folder_missing"] == 1
    assert "found_discovery" not in refused.value.lookup


def test_one_library_reached_through_two_paths_counts_once(tmp_path, steam_install, monkeypatch):
    from upscalers import games

    service, steamapps = steam_install
    media = tmp_path / "private-media"
    card = media / "deck" / "SD"
    (card / "steamapps").mkdir(parents=True)
    alias = tmp_path / "private-mmcblk0p1"
    alias.symlink_to(card)
    _write_index(steamapps, f'"1" {{ "path" "{alias}" }}')
    games.set_steam_libraries([str(card), f"{card}/../SD"])
    monkeypatch.setattr(games, "MOUNT_ROOTS", (str(media),))

    assert games.library_paths(service.home) == [steamapps.parent, card.resolve()]


def test_steam_library_list_is_replaced_not_accumulated(tmp_path, steam_install):
    from upscalers import games

    service, _steamapps = steam_install
    first, second = tmp_path / "private-a", tmp_path / "private-b"
    for library in (first, second):
        (library / "steamapps").mkdir(parents=True)
    service.compatibility([], [str(first)])
    service.compatibility([], [str(second)])

    assert first.resolve() not in games.library_paths(service.home)
    assert second.resolve() in games.library_paths(service.home)


def test_discovery_skips_network_shares(tmp_path, monkeypatch):
    from upscalers import games

    share, local = tmp_path / "private-nfs", tmp_path / "private-disk"
    for library in (share, local):
        (library / "Games" / "steamapps").mkdir(parents=True)
    mountinfo = tmp_path / "mountinfo"
    mountinfo.write_text(f"36 25 0:52 / {share} rw - nfs4 server:/export rw\n37 25 8:1 / {local} rw - ext4 /dev/sda1 rw\n")
    read = games._network_mounts
    monkeypatch.setattr(games, "_network_mounts", lambda: read(str(mountinfo)))
    monkeypatch.setattr(games, "MOUNT_ROOTS", (str(share), str(local)))

    assert games._discover(str(tmp_path / "private-home")) == [(local / "Games").resolve()]


def test_discovery_reaches_network_shares_through_a_linked_mount_root_and_skips_them(tmp_path, monkeypatch):
    from upscalers import games

    real = tmp_path / "private-var-mnt"
    (real / "nas" / "Games" / "steamapps").mkdir(parents=True)
    (real / "disk" / "Games" / "steamapps").mkdir(parents=True)
    linked = tmp_path / "private-mnt"
    linked.symlink_to(real)
    mountinfo = tmp_path / "mountinfo"
    mountinfo.write_text(f"36 25 0:52 / {real.resolve()}/nas rw - nfs4 server:/export rw\n")
    read = games._network_mounts
    monkeypatch.setattr(games, "_network_mounts", lambda: read(str(mountinfo)))
    monkeypatch.setattr(games, "MOUNT_ROOTS", (str(linked),))

    assert games._discover(str(tmp_path / "private-home")) == [(real / "disk" / "Games").resolve()]


def test_discovered_game_folder_linking_outside_its_library_is_refused(tmp_path, steam_install, monkeypatch):
    from upscalers import games

    service, _steamapps = steam_install
    media = tmp_path / "private-media"
    apps = media / "usb" / "steamapps"
    _write_manifest(apps)
    elsewhere = tmp_path / "private-elsewhere"
    elsewhere.mkdir()
    (apps / "common").mkdir()
    (apps / "common" / GAME_NAME).symlink_to(elsewhere)
    monkeypatch.setattr(games, "MOUNT_ROOTS", (str(media),))

    with pytest.raises(UpscalerError) as refused:
        service.game(APPID)
    assert refused.value.lookup["discovery_folder_outside"] == 1


def test_lenient_manifest_reads_only_top_level_fields(tmp_path, steam_install):
    service, steamapps = steam_install
    _install(steamapps)
    (steamapps / f"appmanifest_{APPID}.acf").write_text(
        f'"AppState" {{ "appid" "{APPID}" "name" "{GAME_NAME}" "installdir" "{GAME_NAME}" "StateFlags" "4" '
        '"InstalledDepots" { "1" { "installdir" "Other" "name" "Other" } } "UserConfig" { "x" "1" "X" "1" } }'
    )

    assert service.game(APPID)["name"] == GAME_NAME


def test_selector_confirms_fully_installed_manifest_in_accessible_secondary_library(tmp_path, steam_install):
    service, apps = steam_install
    secondary = tmp_path / "second"
    missing = tmp_path / "missing"
    folder = secondary / "steamapps"
    (folder / "common" / "Resident Evil Requiem").mkdir(parents=True)
    _write_index(apps, f'"0" {{ "path" "{apps.parent}" }} "1" {{ "path" "{secondary}" }} "2" {{ "path" "{missing}" }}')
    (folder / "common" / "Updating").mkdir()
    for appid, flags, directory in [("3764200", 4, "Resident Evil Requiem"), ("10", 1024, "Resident Evil Requiem"),
                                    ("20", 4, "Removed"), ("30", 4, ".."), ("418370", 516, "Updating"),
                                    ("40", "x", "Updating")]:
        (folder / f"appmanifest_{appid}.acf").write_text(
            f'"AppState" {{ "appid" "{appid}" "StateFlags" "{flags}" "installdir" "{directory}" }}'
        )

    from upscalers import games

    rejected = {"not_installed": 1, "no_folder": 2, "invalid": 1}
    assert games.selector_installs(service.home) == {
        "appids": [418370, 3764200], "complete": False, "rejected": rejected, "unavailable_libraries": 1}
    _write_index(apps, f'"0" {{ "path" "{apps.parent}" }}')
    assert games.selector_installs(service.home, (str(secondary),)) == {
        "appids": [418370, 3764200], "complete": True, "rejected": rejected}


def test_selector_skips_nonregular_index_and_partial_manifest_without_waiting(steam_install):
    import os
    from upscalers import games

    service, apps = steam_install
    os.mkfifo(apps / "libraryfolders.vdf")
    os.mkfifo(apps / "appmanifest_20.acf")
    _install(apps)
    assert games.selector_installs(service.home) == {"appids": [int(APPID)], "complete": False, "rejected": {"unreadable": 1}}


def test_selector_reports_matches_before_checking_the_next_drive(tmp_path, steam_install, monkeypatch):
    from upscalers import games

    service, apps = steam_install
    _install(apps)
    secondary = tmp_path / "secondary"
    _write_index(apps, f'"1" {{ "path" "{secondary}" }}')
    confirmed = []
    has_apps = games._has_steamapps

    def check(path):
        if path == secondary:
            assert confirmed == [int(APPID)]
        return has_apps(path)

    monkeypatch.setattr(games, "_has_steamapps", check)
    assert games.selector_installs(service.home, on_confirmed=confirmed.append)["appids"] == [int(APPID)]


@pytest.mark.parametrize("manifest_present", [True, False])
def test_silent_hill_2_recovers_the_selected_executable(steam_install, manifest_present):
    service, steamapps = steam_install
    appid = "2124490"
    _write_index(steamapps, f'"0" {{ "path" "{steamapps.parent}" "apps" {{}} }}')
    if manifest_present:
        (steamapps / f"appmanifest_{appid}.acf").write_text(
            f'"AppState" {{ "appid" "{appid}" "name" "SILENT HILL 2" "installdir" "Missing Folder" "StateFlags" "4" }}'
        )
    folder = steamapps / "common" / "SILENT HILL 2"
    folder.mkdir(parents=True)
    exe = folder / "shproto.exe"
    exe.write_bytes(b"MZ" + bytes(64))

    with pytest.raises(UpscalerError) as refused:
        service.game(appid)
    assert refused.value.code == "not_installed"
    assert refused.value.lookup["folder_missing" if manifest_present else "manifest_missing"] == 1

    detail = service.set_exe(appid, str(exe))
    assert detail["appid"] == appid
    assert detail["analysis"]["manual"] is True
    assert detail["analysis"]["exe"] == exe.name
    assert detail["analysis"]["target"] == str(folder)
    assert service.game(appid)["analysis"]["target"] == str(folder)
    report = service.diagnose(appid)
    assert report["steam_lookup"]["found_manual"] == 1
    assert report["provenance"]["source"] == "manual"
    assert str(steamapps) not in json.dumps(report["steam_lookup"])

    restarted = UpscalerService(service.home, str(service.state_path.parent), "rdna2", proc=service.proc)
    assert restarted.game(appid)["analysis"]["exe"] == exe.name
    assert json.loads(service.state_path.read_text())["games"][appid]["exe"] == exe.name
    with pytest.raises(UpscalerError) as cleared:
        restarted.set_exe(appid, None)
    assert cleared.value.code == "not_installed"
    with pytest.raises(UpscalerError):
        restarted.game(appid)


def test_manual_recovery_refuses_other_games_and_unsafe_paths(steam_install, tmp_path):
    service, steamapps = steam_install
    _install(steamapps)
    appid = "2124490"
    common = steamapps / "common"
    outside = tmp_path / "outside.exe"
    outside.write_bytes(b"MZ" + bytes(64))
    fake_library = tmp_path / "unknown-library" / "steamapps" / "common" / "Game"
    fake_library.mkdir(parents=True)
    (fake_library / "game.exe").write_bytes(b"MZ" + bytes(64))
    selected = common / "SILENT HILL 2"
    selected.mkdir()
    exe = selected / "shproto.exe"
    exe.write_bytes(b"MZ" + bytes(64))
    link = selected / "linked.exe"
    link.symlink_to(outside)
    alias = common / "Linked Game"
    alias.symlink_to(selected, target_is_directory=True)

    for path in (common / GAME_NAME / "Control.exe", outside, fake_library / "game.exe", alias / exe.name, link):
        with pytest.raises(UpscalerError) as refused:
            service.set_exe(appid, str(path))
        assert refused.value.code == "invalid_exe"
        assert appid not in service.state["games"]

    service.set_exe(appid, str(exe))
    with pytest.raises(UpscalerError) as refused:
        service.set_exe("111111", str(exe))
    assert refused.value.code == "invalid_exe"
    with pytest.raises(UpscalerError) as refused:
        service.set_exe(appid, str(link))
    assert refused.value.code == "invalid_exe"
    assert service.game(appid)["analysis"]["exe"] == exe.name

    exe.unlink()
    exe.symlink_to(outside)
    with pytest.raises(UpscalerError) as refused:
        service.game(appid)
    assert refused.value.code == "not_installed"


def test_manual_recovery_rechecks_a_changed_linked_manifest(steam_install, tmp_path, monkeypatch):
    service, steamapps = steam_install
    folder = steamapps / "common" / "SILENT HILL 2"
    folder.mkdir(parents=True)
    exe = folder / "shproto.exe"
    exe.write_bytes(b"MZ" + bytes(64))

    manifest = steamapps / "metadata" / "manifest.acf"
    manifest.parent.mkdir()
    link = steamapps / f"appmanifest_{APPID}.acf"
    link.symlink_to(manifest)
    read = games._regular_bytes
    reads = []

    def tracked(path, *args, **kwargs):
        if Path(path).name == manifest.name:
            reads.append(Path(path))
        return read(path, *args, **kwargs)

    monkeypatch.setattr(games, "_regular_bytes", tracked)
    pad = "a" * (128 * 1024)
    state = f'"AppState" {{ "appid" "{APPID}" "UserConfig" {{ "padding" "{pad}" }} "installdir" "{{}}" }}'
    manifest.write_text(state.replace("{}", "Different Game"))
    service.set_exe("2124490", str(exe))
    assert service.game("2124490")["analysis"]["target"] == str(folder)
    assert reads == [manifest]

    manifest.write_text(state.replace("{}", folder.name))
    with pytest.raises(UpscalerError) as refused:
        service.game("2124490")
    assert refused.value.code == "not_installed"
    assert refused.value.lookup["manual_claimed"] == 1

    assert reads == [manifest, manifest]

    outside = tmp_path / manifest.name
    outside.write_bytes(manifest.read_bytes())
    link.unlink()
    link.symlink_to(outside)
    with pytest.raises(UpscalerError) as refused:
        service.game("2124490")
    assert refused.value.lookup["manual_unreadable"] == 1
    assert reads == [manifest, manifest]


def test_selector_counts_unmounted_libraries_holding_the_games(tmp_path, steam_install):
    """PDC-AQAE: after a SteamOS update three of four libraries were not mounted and only shortcuts were listed."""
    from upscalers import games

    service, apps = steam_install
    offline = [tmp_path / name for name in ("sdcard", "external", "old")]
    _write_index(apps, f'"0" {{ "path" "{apps.parent}" }}' + "".join(
        f' "{index}" {{ "path" "{path}" }}' for index, path in enumerate(offline, 1)))

    inventory = games.selector_installs(service.home, (str(offline[0]),))
    assert inventory["unavailable_libraries"] == 3
    assert inventory["complete"] is False


def test_selector_does_not_ask_to_mount_a_library_that_hides_no_game(tmp_path, steam_install):
    """PDC-KZ3P: an old SD card entry without games asked for a drive to be mounted on every visit."""
    from upscalers import games

    service, apps = steam_install
    _install(apps)
    here = f'"0" {{ "path" "{apps.parent}" }}'
    old, card = tmp_path / "old", tmp_path / "card"
    _write_index(apps, f'{here} "1" {{ "path" "{old}" "apps" {{ }} }}')
    assert "unavailable_libraries" not in games.selector_installs(service.home)
    # Moved to this device since: the card no longer hides it.
    _write_index(apps, f'{here} "1" {{ "path" "{old}" "apps" {{ "{APPID}" "1" }} }}')
    assert "unavailable_libraries" not in games.selector_installs(service.home, (str(old),))
    _write_index(apps, f'{here} "1" {{ "path" "{old}" "apps" {{ }} }} "2" {{ "path" "{card}" "apps" {{ "954740" "1" }} }}')
    assert games.selector_installs(service.home)["unavailable_libraries"] == 1


def test_report_says_why_a_library_is_offline_and_whether_it_hides_games(tmp_path, steam_install):
    """PDC-FGHU: one of three libraries was out of reach and the report could not tell a stale entry from a lost card."""
    service, apps = steam_install
    _install(apps)
    unformatted = tmp_path / "private-card"
    unformatted.mkdir()
    _write_index(apps, f'"0" {{ "path" "{apps.parent}" }} "1" {{ "path" "/run/media/private-user/private-label" '
                 f'"apps" {{ "{APPID}" "1" "954740" "1" }} }} "2" {{ "path" "{unformatted}" "apps" {{ }} }}')

    libraries = service.report()["steam_libraries"]
    assert libraries["offline"] == [
        {"reason": "missing", "removable": True, "mounted": False, "games_listed": 2, "games_only_here": 1},
        {"reason": "no_steamapps", "removable": False, "mounted": False, "games_listed": 0, "games_only_here": 0},
    ]
    assert "private" not in json.dumps(libraries)


def test_a_game_is_not_running_because_its_name_starts_another(tmp_path):
    common = tmp_path / "steamapps/common"
    process = tmp_path / "proc/7"
    process.mkdir(parents=True)
    for command, running in (
        (f"{common}/Portal 2/portal2.sh", False),
        ("Z:" + f"{common}/Portal 2/portal2.exe".replace("/", "\\"), False),
        (f"{common}/Portal/hl2.sh", True),
        ("Z:" + f"{common}/Portal/hl2.exe".replace("/", "\\"), True),
        (f"reaper\0{common}/Portal\0", True),
    ):
        (process / "cmdline").write_text(command)
        assert games.running_under(common / "Portal", str(tmp_path / "proc")) is running, command


def test_a_game_moved_to_its_windows_build_stops_being_a_linux_one(steam_install):
    from upscalers import games

    _, steamapps = steam_install
    root = steamapps / "common" / "Moved Game"
    (root / "bin").mkdir(parents=True)
    linux = root / "bin" / "game"
    linux.write_bytes(b"\x7fELF" + bytes(64))
    linux.chmod(0o755)
    stamp = root.stat()

    def state(depot):
        (steamapps / "appmanifest_4242.acf").write_text(
            '"AppState" { "appid" "4242" "name" "Moved Game" "installdir" "Moved Game" "StateFlags" "4" "buildid" "7" '
            f'"InstalledDepots" {{ "{depot}" {{ "manifest" "1" }} }} }}')
        return games._manifest_game(steamapps.parent, "4242")[1].native

    assert state("4244") is True
    linux.unlink()
    (root / "bin" / "game.exe").write_bytes(b"MZ" + bytes(64))
    os.utime(root, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    assert state("4243") is False


def test_a_windows_game_is_recognised_without_opening_the_files_beside_its_exe(tmp_path, monkeypatch):
    for number in range(20):
        (tmp_path / f"data{number}.pak").write_bytes(b"x")
    (tmp_path / "game.exe").write_bytes(b"MZ")
    opened = []
    monkeypatch.setattr(games, "_is_elf", lambda path: opened.append(path) or False)

    assert games.linux_build(tmp_path) is False
    assert opened == []


def test_a_listing_cut_short_still_counts_the_library_that_hides_games(tmp_path, steam_install, monkeypatch):
    from upscalers import games

    service, apps = steam_install
    _install(apps)
    second = tmp_path / "second"
    _install(second / "steamapps")
    _write_index(apps, f'"0" {{ "path" "{tmp_path / "card"}" "apps" {{ "954740" "1" }} }} "1" {{ "path" "{second}" }}'
                       f' "2" {{ "path" "{tmp_path / "old"}" "apps" {{ }} }} "3" {{ "path" "{tmp_path / "older"}" "apps" {{ }} }}')
    scandir, scanned = games.os.scandir, []

    def scan(path):
        scanned.append(Path(path))
        return scandir(path)

    monkeypatch.setattr(games.os, "scandir", scan)
    monkeypatch.setattr(games.time, "monotonic", lambda: 100.0 if second / "steamapps" in scanned else 0.0)
    inventory = games.selector_installs(service.home)
    assert (inventory["complete"], inventory["unavailable_libraries"]) == (False, 1)
