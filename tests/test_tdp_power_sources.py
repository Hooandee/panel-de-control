"""asus-armoury keeps one power for the charger and another for the battery: each gets back its own."""
import asyncio
import os
import types

import pytest

from tdp.firmware_attr import FirmwareAttrBackend
from tdp.types import TdpLimits
from test_tdp_firmware_attr import _mk_attr
from test_tdp_seed import make_plugin  # noqa: F401

ATTRIBUTES = ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt")
TOPS = {True: (30, 43, 53), False: (25, 30, 35)}


@pytest.fixture
def ally(make_plugin, tmp_path, monkeypatch):  # noqa: F811
    root = str(tmp_path / "root")
    for attribute, top in zip(ATTRIBUTES, TOPS[True]):
        _mk_attr(root, "asus-armoury", attribute, top, 7, top)
    plugin, _backend = make_plugin({"pl1": 30, "pl2": 30, "pl3": 30}, on_ac=True)
    backend = plugin._tdp_backend = FirmwareAttrBackend(
        "asus-armoury", TdpLimits(7, 17, 25, 30), root=root, safety_lock_path=str(tmp_path / "lock"),
    )
    kept, clock = dict(TOPS), {"now": 1000.0, "charger": True}

    def rails():
        return tuple(backend._read_int(backend._attr(attribute)) for attribute in ATTRIBUTES)

    def write(watts):
        for attribute, value in zip(ATTRIBUTES, watts):
            with open(backend._attr(attribute), "w") as node:
                node.write(str(value))

    def tick(times=3):
        for _ in range(times):
            clock["now"] += 2.0
            monkeypatch.setattr("time.monotonic", lambda now=clock["now"]: now)
            plugin._tdp_guard_tick(clock["now"])

    def charger(connected):
        kept[clock["charger"]] = rails()
        clock["charger"] = connected
        monkeypatch.setattr("main.read_on_ac", lambda root="/": connected)
        for attribute, top in zip(ATTRIBUTES, TOPS[connected]):
            with open(os.path.join(os.path.dirname(backend._attr(attribute)), "max_value"), "w") as node:
                node.write(str(top))
        write(kept[connected])
        tick()

    def play(watts):
        plugin._current_appid = "1" if watts else None
        if watts:
            plugin._tdp_profiles.set_pl1("game", watts, appid="1")
        asyncio.run(plugin._apply_tdp_now("lifecycle"))
        tick()

    plugin._seed_tdp_from_hardware()
    play(None)
    return types.SimpleNamespace(plugin=plugin, rails=rails, write=write, charger=charger, play=play, tick=tick)


@pytest.mark.parametrize("starts, ends", [(True, False), (False, True)])
@pytest.mark.parametrize("how", ["game", "off"])
def test_a_game_played_on_both_leaves_nothing_behind(ally, starts, ends, how):
    ally.charger(starts)
    ally.play(10)
    ally.charger(ends)
    assert ally.rails() == (10, 10, 10)
    if how == "off":
        asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    ally.play(None)
    ally.charger(starts)
    ally.charger(True)
    assert ally.rails() == TOPS[True]
    ally.charger(False)
    assert ally.rails()[0] == 25
    assert not ally.plugin._tdp_profiles.power_borrowed


def test_a_power_chosen_in_between_is_the_one_that_goes_back(ally):
    ally.play(10)
    ally.charger(False)
    ally.play(None)
    ally.write((12, 12, 12))
    ally.tick()
    assert ally.rails() == (12, 12, 12) and ally.plugin._tdp_profiles.effective(None)["pl1"] == 12
    ally.charger(True)
    assert ally.rails() == (12, 12, 12)


def test_a_power_the_firmware_trims_is_not_defended(ally):
    ally.charger(False)
    ally.play(8)
    ally.play(None)
    asyncio.run(ally.plugin.restore_tdp_after_steam_sync(False))
    ally.tick(6)
    ally.write((12, 12, 12))
    ally.tick(6)
    assert ally.rails() == (12, 12, 12)


def test_steams_limit_for_a_game_stays_with_the_control_off(ally):
    ally.play(10)
    ally.charger(False)
    asyncio.run(ally.plugin.set_tdp_control_enabled(False))
    ally.write((8, 8, 8))
    ally.plugin._restore_power_handoff()
    ally.tick()
    assert ally.rails() == (8, 8, 8)
