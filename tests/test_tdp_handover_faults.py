"""What Panel gives back and what it takes from Steam when a reading, a file or another order gets in the way."""
import asyncio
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


def test_ryzenadj_waits_for_a_reading_that_failed_before_its_first_write(make_plugin):  # noqa: F811
    chip, busy = {"stapm": 18, "slow": 22, "fast": 28}, False
    labels = {"STAPM LIMIT": "stapm", "PPT LIMIT FAST": "fast", "PPT LIMIT SLOW": "slow"}

    def run(argv, **_kwargs):
        if "-i" in argv:
            if busy:
                return types.SimpleNamespace(returncode=1, stdout="", stderr="busy")
        for rail in chip:
            if f"--{rail}-limit" in argv:
                chip[rail] = int(argv[argv.index(f"--{rail}-limit") + 1]) // 1000
        table = "".join(f"| {label} | {chip[rail]}.000 | x |\n" for label, rail in labels.items())
        return types.SimpleNamespace(returncode=0, stdout=table, stderr="")

    plugin, _ = make_plugin(_flat(28), on_ac=True)
    plugin._tdp_backend = RyzenadjBackend(TdpLimits(4, 15, 35, 35), resolve=lambda: "ryzenadj", runner=run)
    plugin._tdp_backend.probe()
    busy = True
    asyncio.run(plugin.set_tdp_watts(10, "global"))
    assert chip["stapm"] == 18
    busy = False
    _settle(plugin)
    assert chip["stapm"] == 10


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
