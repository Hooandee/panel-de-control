"""What Panel gives back and what it takes from Steam when a reading, a file or another order gets in the way."""
import asyncio
import contextlib
import dataclasses
import io
import json
import types

import pytest

import tdp_profiles
from tdp.firmware_attr import FirmwareAttrBackend
from tdp.intel_rapl import IntelRaplBackend
from tdp.runtime_lock import RuntimeSafetyLock
from tdp.ryzenadj import RyzenadjBackend
from tdp.types import TdpLimits, TdpResult
from test_steam_tdp_sync import GoS
from test_tdp_firmware_attr import FALLBACK, _mk_full, _mk_profile
from test_tdp_intel_rapl import _FALLBACK, _LEGACY, _MMIO, _mk_rapl, _read_uw
from test_tdp_leaves_machine_alone import Asus, _flat, _settle
from test_tdp_seed import make_plugin  # noqa: F401

FOUND = {"pl1": 18, "pl2": 22, "pl3": 28}


def _saved(tmp_path, **profiles):
    (tmp_path / "tdp_profiles.json").write_text(json.dumps(profiles))


async def _meanwhile(monkeypatch, order, other, waits=1):
    """Runs `other` whole while `order` is held at the end of one of its waits."""
    held, resume, real, seen = asyncio.Event(), asyncio.Event(), asyncio.to_thread, 0

    async def to_thread(*args, **kwargs):
        nonlocal seen
        result = await real(*args, **kwargs)
        if asyncio.current_task() is task:
            seen += 1
            if seen == waits:
                held.set()
                await resume.wait()
        return result

    monkeypatch.setattr(asyncio, "to_thread", to_thread)
    task = asyncio.create_task(order)
    await asyncio.wait_for(held.wait(), 3)
    await other()
    resume.set()
    return await task


def test_a_power_chosen_after_the_return_is_done_stays(make_plugin):  # noqa: F811
    plugin, backend = make_plugin(_flat(17), backend_cls=GoS)
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    asyncio.run(plugin.prepare_steam_tdp_release(40, 12))
    backend.rails.update(_flat(40))
    asyncio.run(plugin.restore_tdp_after_steam_sync(False, 40))
    assert backend.rails == _flat(17)
    backend.rails.update(_flat(33))
    asyncio.run(plugin.restore_tdp_after_steam_sync(False, 40))
    assert backend.rails == _flat(33)


def test_an_edit_in_steam_does_not_undo_a_later_choice_in_panel(make_plugin, monkeypatch):  # noqa: F811
    plugin, backend = make_plugin(_flat(17), backend_cls=GoS)
    asyncio.run(plugin.set_tdp_watts(17, "global"))
    asyncio.run(_meanwhile(
        monkeypatch, plugin.adopt_steam_tdp(11, None, False), lambda: plugin.set_tdp_watts(14, "global"),
    ))
    assert backend.rails == _flat(14)
    assert plugin._tdp_profiles.effective(None)["pl1"] == 14


@pytest.mark.parametrize("machine", ["ANOTHER/MACHINE/BOARD", None])
def test_only_a_record_of_this_machine_is_given_back(make_plugin, tmp_path, machine):  # noqa: F811
    plugin, _ = make_plugin(FOUND, backend_cls=Asus)
    store = tdp_profiles.ProfileStore(
        str(tmp_path / "tdp_profiles.json"), 15, machine=plugin._tdp_profiles._machine if machine is None else machine,
    )
    store.set_pl1("global", 12)
    store.lend("charger", own=[18, 22, 28])
    plugin, backend = make_plugin(_flat(30), backend_cls=Asus)
    _settle(plugin)
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert ((18, 22, 28) in backend.writes) == (machine is None)


def test_a_game_without_valid_watts_takes_the_global_ones(make_plugin, tmp_path):  # noqa: F811
    _saved(tmp_path, **{"global": {"pl1": 18}, "games": {"42": {"pl1": None, "mode": "auto"}}})
    plugin, backend = make_plugin(_flat(30), backend_cls=Asus)
    plugin._set_current_appid("42")
    _settle(plugin)
    assert backend.rails["pl1"] == 18


def test_nothing_is_written_while_no_limit_can_be_read(make_plugin):  # noqa: F811
    plugin, backend = make_plugin(FOUND, backend_cls=Asus)
    observe = backend.observe
    backend.observe = lambda: dataclasses.replace(observe(), readable=False, surfaces={backend.name: {}})
    asyncio.run(plugin.set_tdp_watts(10, "global"))
    assert backend.writes == []
    backend.observe = observe
    _settle(plugin)
    assert backend.rails["pl1"] == 10
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == FOUND


class Chip:
    """What ryzenadj reads and writes. `trouble`: how its reading fails, if it does."""

    LABELS = {"STAPM LIMIT": "stapm", "PPT LIMIT FAST": "fast", "PPT LIMIT SLOW": "slow"}
    trouble = None

    def __init__(self):
        self.watts = {"stapm": 18, "slow": 22, "fast": 28}

    def run(self, argv, **_kwargs):
        if "-i" in argv and self.trouble == "busy":
            return types.SimpleNamespace(returncode=1, stdout="", stderr="busy")
        for rail in self.watts:
            if f"--{rail}-limit" in argv:
                self.watts[rail] = int(argv[argv.index(f"--{rail}-limit") + 1]) // 1000
        table = "".join(f"| {label} | {self.watts[rail]}.000 | x |\n" for label, rail in self.LABELS.items())
        return types.SimpleNamespace(returncode=0, stdout="" if self.trouble == "empty" else table, stderr="")


@pytest.fixture
def chip(make_plugin):  # noqa: F811
    chip = Chip()
    chip.plugin, _ = make_plugin(_flat(28), on_ac=True)
    chip.plugin._tdp_backend = RyzenadjBackend(TdpLimits(4, 15, 35, 35), resolve=lambda: "ryzenadj", runner=chip.run)
    chip.plugin._tdp_backend.probe()
    return chip


def test_ryzenadj_waits_for_a_reading_that_failed_before_its_first_write(chip):
    chip.trouble = "busy"
    asyncio.run(chip.plugin.set_tdp_watts(10, "global"))
    assert chip.watts["stapm"] == 18
    chip.trouble = None
    _settle(chip.plugin)
    assert chip.watts["stapm"] == 10


def test_a_return_nobody_could_read_is_still_owed(chip):
    asyncio.run(chip.plugin.set_tdp_watts(10, "global"))
    chip.trouble = "empty"
    asyncio.run(chip.plugin.set_tdp_control_enabled(False))
    assert chip.plugin._tdp_profiles.power_borrowed


def test_ryzenadj_never_gives_back_more_than_the_machine_takes(chip):
    assert chip.plugin._tdp_backend.give_back_targets({"pl1": 98, "pl2": 150, "pl3": 53}, True).ok
    assert [*chip.watts.values()] == [70, 70, 53]


def test_ryzenadj_gives_back_once_it_answers_again(chip, monkeypatch):
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    asyncio.run(chip.plugin.set_tdp_watts(10, "global"))
    silent = types.SimpleNamespace(returncode=0, stdout="", stderr="")
    with monkeypatch.context() as patch:
        patch.setattr(chip.plugin._tdp_backend, "_runner", lambda *_args, **_kwargs: silent)
        asyncio.run(chip.plugin.set_tdp_control_enabled(False))
        for _ in range(40):
            now += 2
            chip.plugin._tdp_guard_tick(now)
    for _ in range(40):
        now += 2
        chip.plugin._tdp_guard_tick(now)
    assert chip.watts == {"stapm": 18, "slow": 22, "fast": 28}


def test_a_list_without_the_main_limit_is_a_failed_reading(chip, monkeypatch):
    monkeypatch.setattr(chip, "LABELS", {"PPT LIMIT FAST": "fast", "PPT LIMIT SLOW": "slow"})
    chip.plugin._seed_tdp_from_hardware()
    asyncio.run(chip.plugin.set_tdp_watts(10, "global"))
    assert chip.watts["stapm"] == 18


def test_a_chip_that_stops_answering_for_good_is_let_go(chip, monkeypatch):
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    asyncio.run(chip.plugin.set_tdp_watts(10, "global"))
    chip.trouble = "empty"
    asyncio.run(chip.plugin.set_tdp_control_enabled(False))
    for _ in range(4):
        now += 40
        chip.plugin._tdp_guard_tick(now)
    chip.watts.update(stapm=13, slow=13, fast=13)
    for _ in range(4):
        now += 40
        chip.plugin._tdp_guard_tick(now)
    assert set(chip.watts.values()) == {13}


def _losing(backend, monkeypatch, lost):
    """Its readings come without `lost`: one limit, all of them, or not even the list."""
    observe = backend.observe

    def observed():
        seen = observe()
        if lost == "list":
            return dataclasses.replace(seen, surfaces={}, readable=False)
        for rail in FOUND if lost == "all" else (lost,):
            seen.surfaces[backend.name].pop(rail)
        return seen

    monkeypatch.setattr(backend, "observe", observed)


@pytest.mark.parametrize("lost", ["pl1", "pl3", "all", "list"])
def test_however_long_a_limit_goes_unread_nothing_is_written_over_it(make_plugin, monkeypatch, lost):  # noqa: F811
    plugin, backend = make_plugin(_flat(20), backend_cls=Asus)
    plugin._seed_tdp_from_hardware()
    backend.rails.update(FOUND)  # moved elsewhere since Panel last read it
    with monkeypatch.context() as patch:
        _losing(backend, patch, lost)
        asyncio.run(plugin.set_tdp_watts(10, "global"))
        for _ in range(6):
            _settle(plugin)
        assert backend.rails == FOUND and not asyncio.run(plugin.get_steam_tdp_sync())["active"]
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == FOUND


def test_nothing_is_written_while_what_to_give_back_cannot_be_saved(make_plugin, monkeypatch):  # noqa: F811
    plugin, backend = make_plugin(FOUND, backend_cls=Asus)

    def full(*_args):
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(tdp_profiles, "atomic_json_save", full)
        with contextlib.suppress(OSError):
            asyncio.run(plugin.set_tdp_watts(12, "global"))
        _settle(plugin)
        assert backend.rails == FOUND and not asyncio.run(plugin.get_steam_tdp_sync())["active"]


@pytest.mark.parametrize("control", [True, False])
@pytest.mark.parametrize("damage", [{"own": [31, 22, 28]}, {"own": [18]}, {"giving": 7}, {"panel": {"charger": 7}}])
def test_a_record_that_is_not_as_panel_wrote_it_is_never_used(make_plugin, tmp_path, control, damage):  # noqa: F811
    plugin, _ = make_plugin(FOUND, backend_cls=Asus)
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    path = tmp_path / "tdp_profiles.json"
    saved = json.loads(path.read_text())
    saved["power"]["loans"]["charger"].update(damage)
    path.write_text(json.dumps(saved))
    plugin, backend = make_plugin(_flat(30), backend_cls=Asus)
    if control:
        _settle(plugin)
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == _flat(30)


@pytest.mark.parametrize("failures", [2, 9])
def test_a_file_the_disk_fails_to_read_does_not_choose_a_power(make_plugin, monkeypatch, failures):  # noqa: F811
    plugin, _ = make_plugin(_flat(25), backend_cls=Asus)
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    real, left = open, [None] * failures

    def failing(file, *args, **kwargs):
        if str(file).endswith("tdp_profiles.json") and left:
            left.pop()
            raise OSError("read error")
        return real(file, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr("builtins.open", failing)
        plugin, backend = make_plugin(_flat(23), backend_cls=Asus)
        assert backend.rails == _flat(23)
    _settle(plugin)
    assert backend.rails == _flat(12)


def test_steams_slider_waits_until_the_machines_power_is_on_disk(make_plugin, monkeypatch):  # noqa: F811
    plugin, _ = make_plugin(_flat(17), backend_cls=GoS)
    save, during = tdp_profiles.atomic_json_save, []

    def saving(path, data):
        if data["power"]["loans"] and not during:
            during.append(plugin._steam_tdp_sync_state()["active"])
        save(path, data)

    monkeypatch.setattr(tdp_profiles, "atomic_json_save", saving)
    asyncio.run(plugin.set_tdp_watts(10, "global"))
    assert during == [False] and plugin._steam_tdp_sync_state()["active"]


def test_a_return_the_disk_could_not_note_is_not_repeated(make_plugin, monkeypatch):  # noqa: F811
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    plugin, backend = make_plugin(FOUND, backend_cls=Asus)
    asyncio.run(plugin.set_tdp_watts(10, "global"))
    save = tdp_profiles.atomic_json_save

    def full(path, data):
        if not data["power"]["loans"]:
            raise OSError("disk full")
        save(path, data)

    with monkeypatch.context() as patch:
        patch.setattr(tdp_profiles, "atomic_json_save", full)
        asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == FOUND
    for restart in (False, True):
        backend.rails.update(_flat(13))
        if restart:
            plugin, backend = make_plugin(_flat(13), backend_cls=Asus)
        for _ in range(3):
            now += 40
            plugin._tdp_guard_tick(now)
        assert backend.rails == _flat(13)


@pytest.mark.parametrize("answered", [True, False])
def test_a_restart_while_steam_lifts_its_limit_does_not_leave_its_maximum(make_plugin, monkeypatch, answered):  # noqa: F811
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    plugin, backend = make_plugin(FOUND, backend_cls=GoS)
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    asyncio.run(plugin.prepare_steam_tdp_release(40, 12))
    plugin, backend = make_plugin(_flat(40) if answered else FOUND, backend_cls=GoS)
    for wait in range(20):
        now += 2
        plugin._tdp_guard_tick(now)
        if wait == 0 and not answered:
            backend.rails.update(_flat(40))
    assert backend.rails == FOUND


@pytest.mark.parametrize("since", ["reboot", "stopped", "answered"])
def test_a_maximum_found_long_after_steam_lifted_its_limit_is_someones_choice(make_plugin, monkeypatch, since):  # noqa: F811
    now, boot, real = 1000.0, "one", open
    monkeypatch.setattr("time.monotonic", lambda: now)
    monkeypatch.setattr("builtins.open", lambda file, *args, **kwargs: (
        io.StringIO(boot) if str(file).endswith("boot_id") else real(file, *args, **kwargs)
    ))
    plugin, _ = make_plugin(FOUND, backend_cls=GoS)
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    asyncio.run(plugin.prepare_steam_tdp_release(40, 12))
    if since == "reboot":
        boot = "two"
    elif since == "stopped":
        now += 60
    else:
        now += 6
        plugin._tdp_guard_tick(now)
    plugin, backend = make_plugin(_flat(40), backend_cls=GoS)
    for _ in range(20):
        now += 2
        plugin._tdp_guard_tick(now)
    assert backend.rails == _flat(40)


def test_a_first_reading_with_one_limit_only_is_not_the_whole_power(chip, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(chip, "LABELS", {"STAPM LIMIT": "stapm"})
        asyncio.run(chip.plugin.set_tdp_watts(10, "global"))
    _settle(chip.plugin)
    assert chip.watts["stapm"] == 10
    asyncio.run(chip.plugin.set_tdp_control_enabled(False))
    assert [*chip.watts.values()] == [18, 22, 28]


def test_a_chip_that_only_tells_one_limit_can_still_be_used(chip, monkeypatch):
    monkeypatch.setattr(chip, "LABELS", {"STAPM LIMIT": "stapm"})
    asyncio.run(chip.plugin.set_tdp_watts(10, "global"))
    for _ in range(5):
        _settle(chip.plugin)
    assert chip.watts["stapm"] == 10


def test_a_rapl_surface_that_fails_to_read_is_not_left_out(make_plugin, tmp_path, monkeypatch):  # noqa: F811
    mmio, msr = _mk_rapl(str(tmp_path), _MMIO, pl1_uw=22_000_000), _mk_rapl(str(tmp_path), _LEGACY, pl1_uw=30_000_000)
    plugin, _ = make_plugin(_flat(22), on_ac=True)
    backend = plugin._tdp_backend = IntelRaplBackend(
        _FALLBACK, root=str(tmp_path), sync_surfaces=True, baseline_path=str(tmp_path / "baseline"),
    )
    read = backend._read_int
    with monkeypatch.context() as patch:
        patch.setattr(backend, "_read_int", lambda path: None if path == backend._pl1_path(mmio) else read(path))
        asyncio.run(plugin.set_tdp_watts(12, "global"))
    _settle(plugin)
    assert backend.read_applied() == 12
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert (_read_uw(mmio, 0), _read_uw(msr, 0)) == (22_000_000, 30_000_000)


def test_a_mode_the_firmware_does_not_take_back_yet_is_still_owed(make_plugin, tmp_path, monkeypatch):  # noqa: F811
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    root = str(tmp_path)
    _mk_full(root)
    profile = _mk_profile(root, cur="balanced")
    plugin, _ = make_plugin(_flat(17), on_ac=True)
    backend = plugin._tdp_backend = FirmwareAttrBackend(
        "lenovo-wmi-other", FALLBACK, root=root, profile_name="lenovo-wmi-gamezone", restore_on_release=True,
        relinquish_failed_restore=True, safety_lock_path=str(tmp_path / "lock"), ownership_lock_path=str(tmp_path / "owner"),
    )
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    write = backend._write
    with monkeypatch.context() as patch:
        patch.setattr(backend, "_write", lambda path, value: (path == profile and value == "balanced") or write(path, value))
        asyncio.run(plugin.set_tdp_control_enabled(False))
        now += 40
        plugin._tdp_guard_tick(now)
    assert backend.read_profile() == "custom"
    now += 40
    plugin._tdp_guard_tick(now)
    assert backend.read_profile() == "balanced"


def test_a_power_chosen_elsewhere_stays_when_steams_answer_cannot_be_read(make_plugin, monkeypatch):  # noqa: F811
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    plugin, backend = make_plugin(_flat(17), backend_cls=GoS)
    asyncio.run(plugin.set_tdp_watts(10, "global"))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    asyncio.run(plugin.prepare_steam_tdp_release(40, 10))
    backend.rails.update(_flat(13))
    with monkeypatch.context() as patch:
        _losing(backend, patch, "all")
        asyncio.run(plugin.restore_tdp_after_steam_sync(False, 40))
    for _ in range(20):
        now += 2
        plugin._tdp_guard_tick(now)
    assert backend.rails == _flat(13)


def test_a_refused_return_seen_in_part_is_not_someones_choice(make_plugin, monkeypatch):  # noqa: F811
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    plugin, backend = make_plugin(FOUND, backend_cls=GoS)
    asyncio.run(plugin.set_tdp_watts(10, "global"))
    with monkeypatch.context() as patch:
        patch.setattr(backend, "set_levels", lambda pl1, *_args: TdpResult(pl1, None, False, "refused"))
        asyncio.run(plugin.set_tdp_control_enabled(False))
    backend.rails.update(_flat(40))
    with monkeypatch.context() as patch:
        _losing(backend, patch, "pl3")
        patch.setattr(backend, "set_levels", lambda pl1, *_args: TdpResult(pl1, None, False, "refused"))
        now += 40
        plugin._tdp_guard_tick(now)
    for _ in range(3):
        now += 40
        plugin._tdp_guard_tick(now)
    assert backend.rails == FOUND


def test_the_last_of_two_edits_in_steam_wins(make_plugin, monkeypatch):  # noqa: F811
    plugin, backend = make_plugin(_flat(17), backend_cls=GoS)
    asyncio.run(plugin.set_tdp_watts(17, "global"))
    asyncio.run(_meanwhile(
        monkeypatch, plugin.adopt_steam_tdp(11, None, False), lambda: plugin.adopt_steam_tdp(14, None, False),
    ))
    assert backend.rails == _flat(14)


def test_an_edit_panel_does_not_take_leaves_the_games_profile(make_plugin):  # noqa: F811
    plugin, _ = make_plugin(_flat(17), backend_cls=GoS)
    asyncio.run(plugin.set_tdp_watts(17, "global"))
    plugin._set_current_appid("42")
    asyncio.run(plugin.adopt_steam_tdp(9, "42", True))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert not asyncio.run(plugin.adopt_steam_tdp(11, "42", False))["ok"]
    assert plugin._tdp_profiles.steams_game_profile("42")


def test_a_return_seen_half_done_is_not_finished_by_a_lost_reading():
    backend = RyzenadjBackend(TdpLimits(5, 15, 30, 35), resolve=lambda: "ryzenadj")
    readings = iter([{"stapm": 18, "slow": 10, "fast": 10}, None])
    backend._read_snapshot = lambda **_kwargs: next(readings)
    backend._apply_limits = lambda *_args, **_kwargs: 0
    assert not backend.give_back_targets(FOUND, True).ok


def test_a_game_profile_from_steam_is_never_saved_without_its_watts(make_plugin, monkeypatch):  # noqa: F811
    plugin, _ = make_plugin(_flat(17), backend_cls=GoS)
    asyncio.run(plugin.set_tdp_watts(17, "global"))
    plugin._set_current_appid("42")
    save = tdp_profiles.atomic_json_save

    def cut_short(path, data):
        save(path, data)
        if "42" in data.get("steam_games", []):
            raise InterruptedError

    with monkeypatch.context() as patch:
        patch.setattr(tdp_profiles, "atomic_json_save", cut_short)
        with pytest.raises(InterruptedError):
            asyncio.run(plugin.adopt_steam_tdp(9, "42", True))
    plugin, backend = make_plugin(_flat(9), backend_cls=GoS)
    plugin._set_current_appid("42")
    _settle(plugin)
    assert backend.rails == _flat(9)


def test_watts_from_steam_stay_within_what_is_safe_without_the_cooler(make_plugin, monkeypatch):  # noqa: F811
    plugin, backend = make_plugin(_flat(17), backend_cls=GoS)
    asyncio.run(plugin.set_tdp_watts(17, "global"))
    safe = dataclasses.replace(plugin._safe_limits(), max_w=20, max_ac_w=20)
    monkeypatch.setattr(plugin, "_safe_limits", lambda: safe)
    asyncio.run(plugin.adopt_steam_tdp(30, None, False))
    assert backend.rails["pl1"] == 20


def test_steams_slider_waits_until_the_power_to_give_back_is_noted(make_plugin):  # noqa: F811
    built, backend = make_plugin({"pl1": 13, "pl2": 13, "pl3": 13}, backend_cls=GoS)
    asyncio.run(built.set_tdp_watts(8, "global"))
    asyncio.run(built.set_ui_module("power", True))
    backend.rails.update(pl1=13, pl2=13, pl3=13)
    built._settings[built._MODULE_SETTING["power"]] = True
    built._tdp_profiles.settle()
    # The interface asks before Panel's first write: SteamOS would write 8 W through the slider.
    assert not asyncio.run(built.get_steam_tdp_sync())["active"]
    asyncio.run(built.set_tdp_watts(8, "global"))
    assert asyncio.run(built.get_steam_tdp_sync())["watts"] == 8
    asyncio.run(built.set_ui_module("power", True))
    assert backend.rails["pl1"] == 13


def test_a_damaged_copy_of_the_power_limits_is_not_written(tmp_path):
    root, path = str(tmp_path / "root"), tmp_path / "baseline"
    zone = _mk_rapl(root, _MMIO, pl1_uw=22_000_000)
    _mk_rapl(root, _LEGACY)
    backend = IntelRaplBackend(_FALLBACK, root=root, sync_surfaces=True, baseline_path=str(path))
    assert backend.set_tdp(12, True).ok
    copy = json.loads(path.read_text())
    copy["pl1_uw"] = dict.fromkeys(copy["pl1_uw"], 62_000_000)
    path.write_text(json.dumps(copy))
    backend.release()
    assert _read_uw(zone, 0) != 62_000_000


def test_a_damaged_copy_does_not_lock_the_backend(tmp_path):
    lock = RuntimeSafetyLock(str(tmp_path / "owner"))
    assert lock.persist_payload({"state": "owned", "snapshot": {"pl1": 20}})
    assert lock.load_copy() == {"state": "owned", "snapshot": {"pl1": 20}}
    path = tmp_path / "owner"
    path.write_text(path.read_text().replace("20", "60"))
    assert lock.load_copy() is None and not path.exists()


def test_steams_late_answer_is_undone_without_steam_asking(make_plugin, monkeypatch):  # noqa: F811
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    plugin, backend = make_plugin(FOUND, backend_cls=GoS)
    asyncio.run(plugin.set_tdp_watts(10, "global"))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    asyncio.run(plugin.prepare_steam_tdp_release(30, 10))
    for delay in (1, 2.5):
        now += delay
        asyncio.run(plugin.restore_tdp_after_steam_sync(False, 30))
    now += 0.5
    backend.rails.update(_flat(30))
    plugin._tdp_guard_tick(now)
    assert backend.rails == FOUND


def test_a_choice_in_panel_outlives_a_restart_against_an_older_edit_in_steam(make_plugin, monkeypatch):  # noqa: F811
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    plugin, backend = make_plugin(FOUND, backend_cls=GoS)
    asyncio.run(plugin.set_tdp_watts(19, "global"))
    plugin, backend = make_plugin(backend.rails, backend_cls=GoS)
    now += 5
    asyncio.run(plugin.adopt_steam_tdp(14, None, False, 5.2))
    assert plugin._tdp_profiles.effective(None)["pl1"] == 19
    asyncio.run(plugin.adopt_steam_tdp(14, None, False, 1.0))
    assert plugin._tdp_profiles.effective(None)["pl1"] == 14
