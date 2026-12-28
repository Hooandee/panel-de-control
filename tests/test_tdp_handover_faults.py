"""What Panel gives back and what it takes from Steam when a reading, a file or another order gets in the way."""
import asyncio
import contextlib
import dataclasses
import json
import types

import pytest

import tdp_profiles
from tdp.ryzenadj import RyzenadjBackend
from tdp.types import TdpLimits
from test_steam_tdp_sync import GoS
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


@pytest.mark.parametrize("found", [
    {"rails": [125, 253, 4096]},
    {"rails": [18, 22, 28], "machine": "ANOTHER/MACHINE/BOARD"},
    {"rails": [18, 22, 28], "source": ["charger"]},
])
def test_a_record_that_is_not_of_this_machine_is_never_written(make_plugin, tmp_path, found):  # noqa: F811
    _saved(tmp_path, **{"global": {"pl1": 12}, "power_found": found})
    plugin, backend = make_plugin(_flat(30), backend_cls=Asus)
    _settle(plugin)
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == _flat(30)
    assert (18, 22, 28) not in backend.writes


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


def test_a_power_this_machine_cannot_hold_is_not_given_back(make_plugin, tmp_path):  # noqa: F811
    plugin, _ = make_plugin(_flat(30), backend_cls=Asus)
    asyncio.run(plugin.set_tdp_watts(12, "global"))
    path = tmp_path / "tdp_profiles.json"
    saved = json.loads(path.read_text())
    saved["power_found"]["rails"] = [125, 253, 4096]
    path.write_text(json.dumps(saved))
    plugin, backend = make_plugin(_flat(30), backend_cls=Asus)
    _settle(plugin)
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == _flat(30)


def test_what_an_older_panel_noted_is_given_back(make_plugin, tmp_path):  # noqa: F811
    _saved(tmp_path, **{"global": {"pl1": 10}, "power_found": {"rails": [*FOUND.values()]}})
    plugin, backend = make_plugin(_flat(10), backend_cls=Asus)
    _settle(plugin)
    asyncio.run(plugin.set_tdp_control_enabled(False))
    assert backend.rails == FOUND


def test_a_power_chosen_elsewhere_stays_when_steams_answer_cannot_be_read(make_plugin, monkeypatch):  # noqa: F811
    plugin, backend = make_plugin(_flat(17), backend_cls=GoS)
    asyncio.run(plugin.set_tdp_watts(10, "global"))
    asyncio.run(plugin.set_tdp_control_enabled(False))
    asyncio.run(plugin.prepare_steam_tdp_release(40, 10))
    backend.rails.update(_flat(13))
    with monkeypatch.context() as patch:
        _losing(backend, patch, "all")
        asyncio.run(plugin.restore_tdp_after_steam_sync(False, 40))
    for _ in range(4):
        _settle(plugin)
    assert backend.rails == _flat(13)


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
    built._tdp_given_back = None
    # The interface asks before Panel's first write: SteamOS would write 8 W through the slider.
    assert not asyncio.run(built.get_steam_tdp_sync())["active"]
    asyncio.run(built.set_tdp_watts(8, "global"))
    assert asyncio.run(built.get_steam_tdp_sync())["watts"] == 8
    asyncio.run(built.set_ui_module("power", True))
    assert backend.rails["pl1"] == 13
