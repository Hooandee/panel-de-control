import pytest
from device_profiles import DEVICE_TABLE
from tdp.factory import select_backend
from test_steam_tdp_sync import GoS, _guard, run
from test_tdp_firmware_attr import _mk_attr, _mk_legacy, _mk_profile
from test_tdp_leaves_machine_alone import lenovo  # noqa: F401
from test_tdp_seed import make_plugin  # noqa: F401
from test_tdp_xbox_ally_x_kernel_pending import _mk_amdgpu_ppt, _rc73ya, _select


def test_an_ally_with_its_boost_limits_in_the_older_interface_takes_a_choice(make_plugin, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr("time.monotonic", lambda: 4990.)
    root = str(tmp_path / "root")
    _mk_attr(root, "asus-armoury", "ppt_pl1_spl", 20, 7, 35)
    _mk_legacy(root, pl1="20", pl2="24", fppt="28")
    device = next(d for d in DEVICE_TABLE if d.key == "rog_ally")
    backend = select_backend(device, root=root, ryzenadj_resolve=lambda: None, os_id="steamos")
    assert backend.name == "firmware-attr:asus-armoury"
    plugin, _ = make_plugin({}, on_ac=True, backend_cls=lambda _: backend)
    plugin._device = device
    assert run(plugin._probe_tdp_backend(force=True))
    plugin._seed_tdp_from_hardware()
    result = run(plugin.set_tdp_watts(16, "global"))
    for now in range(5000, 5080, 2):
        monkeypatch.setattr("time.monotonic", lambda: now)
        plugin._tdp_guard_tick(now)
    assert backend.read_applied() == 16, result


def test_updating_keeps_a_machine_power_that_only_shares_its_first_limit_with_panels(make_plugin, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr("time.monotonic", lambda: 4990.)
    root = str(tmp_path / "root")
    before = (15, 20, 25)
    attrs = ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt")
    for attr, watts in zip(attrs, before):
        _mk_attr(root, "lenovo-wmi-other-0", attr, watts, 5, 40)
    _mk_profile(root, cur="custom")
    device = next(d for d in DEVICE_TABLE if d.key == "legion_go")
    backend = select_backend(device, root=root, ryzenadj_resolve=lambda: None, os_id="bazzite")
    (tmp_path / "tdp_profiles.json").write_text(
        '{"global":{"pl1":15,"mode":"estable","off2":0,"off3":0},"games":{}}'
    )
    plugin, _ = make_plugin({}, on_ac=True, backend_cls=lambda _: backend)
    plugin._device = device
    assert run(plugin._probe_tdp_backend(force=True))
    plugin._seed_tdp_from_hardware()
    assert run(plugin._apply_tdp_now("lifecycle")).ok
    for now in range(5000, 5020, 2):
        monkeypatch.setattr("time.monotonic", lambda: now)
        plugin._tdp_guard_tick(now)
    assert run(plugin.set_tdp_watts(10, "global"))["ok"]
    assert backend.read_applied() == 10
    for now in range(5020, 5040, 2):
        monkeypatch.setattr("time.monotonic", lambda: now)
        plugin._tdp_guard_tick(now)
    run(plugin.set_tdp_control_enabled(False))
    for now in range(5040, 5100, 2):
        monkeypatch.setattr("time.monotonic", lambda: now)
        plugin._tdp_guard_tick(now)
    assert tuple(backend._read_int(backend._attr(a)) for a in attrs) == before


def test_a_legion_gets_its_custom_watts_back_from_a_mode_that_shows_the_same(lenovo, monkeypatch):  # noqa: F811
    monkeypatch.setattr("time.monotonic", lambda: 1000.)
    plugin, chip = lenovo("custom", custom=(8, 8, 8))
    plugin._seed_tdp_from_hardware()
    run(plugin.set_tdp_watts(21, "global"))
    assert chip.state() == ("custom", (21, 21, 21))
    _guard(plugin, monkeypatch, *range(1002, 1012, 2))
    run(plugin.set_tdp_firmware_mode("low-power"))
    assert chip.state() == ("low-power", (8, 8, 8))
    _guard(plugin, monkeypatch, *range(1012, 1022, 2))
    run(plugin.set_tdp_control_enabled(False))
    _guard(plugin, monkeypatch, *range(1022, 1042, 2))
    chip.set_profile("custom")
    assert chip.state() == ("custom", (8, 8, 8))


@pytest.mark.parametrize(("in_steam", "then_in_panel", "left"), [
    ((13,), None, ("custom", (13, 13, 13))),
    ((13,), 11, ("custom", (13, 13, 13))),
    ((13, None), None, ("custom", (30, 30, 30))),
    ((), 11, ("performance", (30, 32, 35))),
])
def test_watts_picked_on_steams_slider_outlast_the_mode_a_legion_was_in(
    lenovo, monkeypatch, in_steam, then_in_panel, left,  # noqa: F811
):
    monkeypatch.setattr("time.monotonic", lambda: 1000.)
    plugin, chip = lenovo("performance", custom=(20, 20, 20))
    plugin._seed_tdp_from_hardware()
    run(plugin.set_tdp_watts(11, "global"))
    _guard(plugin, monkeypatch, *range(1002, 1012, 2))
    for watts in in_steam:
        assert run(plugin.adopt_steam_tdp(watts, None, False, 0.0))["scope"] == "global"
    if then_in_panel:
        run(plugin.set_tdp_watts(then_in_panel, "global"))
    _guard(plugin, monkeypatch, *range(1012, 1022, 2))
    run(plugin.set_tdp_control_enabled(False))
    _guard(plugin, monkeypatch, *range(1022, 1042, 2))
    assert chip.state() == left


def test_steams_own_limit_stays_after_letting_go_on_battery(make_plugin, monkeypatch):  # noqa: F811
    monkeypatch.setattr("time.monotonic", lambda: 1000.0)
    plugin, chip = make_plugin(dict(pl1=17, pl2=17, pl3=20), backend_cls=GoS, on_ac=False)
    plugin._seed_tdp_from_hardware()
    run(plugin.set_tdp_watts(10, "global"))
    _guard(plugin, monkeypatch, *range(1002, 1012, 2))
    chip.rails.update(pl1=33, pl2=33, pl3=33)
    assert run(plugin.adopt_steam_tdp(33, None, False, 0.6))["scope"] == "global"
    _guard(plugin, monkeypatch, *range(1012, 1022, 2))
    assert chip.read_applied() == 33
    run(plugin.set_tdp_watts(12, "global"))
    _guard(plugin, monkeypatch, *range(1022, 1042, 2))
    assert run(plugin.get_steam_tdp_sync())["watts"] == 12
    run(plugin.set_tdp_control_enabled(False))
    assert run(plugin.get_steam_tdp_sync())["release"]
    run(plugin.prepare_steam_tdp_release(40, 12))
    chip.rails.update(pl1=33, pl2=33, pl3=33)
    monkeypatch.setattr("time.monotonic", lambda: 1041.)
    run(plugin.restore_tdp_after_steam_sync(True, 40))
    assert chip.read_applied() == 33
    _guard(plugin, monkeypatch, *range(1042, 1102, 2))
    assert chip.read_applied() == 33


def test_an_xbox_ally_reaches_the_manual_range_it_offers(make_plugin, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr("time.monotonic", lambda: 4990.)
    root = str(tmp_path / "root")
    _rc73ya(root)
    caps = _mk_amdgpu_ppt(root)
    backend = _select(root, "rog_xbox_ally")
    plugin, _ = make_plugin({}, on_ac=True, backend_cls=lambda _: backend)
    plugin._device = next(d for d in DEVICE_TABLE if d.key == "rog_xbox_ally")
    plugin._seed_tdp_from_hardware()
    assert run(plugin.get_tdp_state())["manual_max_ac"] == 29
    assert run(plugin.set_tdp_watts(25, "global"))["ok"]
    _guard(plugin, monkeypatch, *range(5000, 5080, 2))
    assert run(plugin.get_tdp_state())["watts"] == 25
    assert caps() == (25, 25)
