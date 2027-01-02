"""RPC-level tests for the Pantalla color controls.

Same Plugin bootstrap as test_cpu_rpc: fake decky + fake TDP backend so _init never
touches live hardware, plus a fake gamescope color backend so no real X display is
needed and we can assert what got applied.
"""
import asyncio
import copy
import dataclasses
import importlib
import sys
import threading
import types

import pytest


class _FakeColorBackend:
    def __init__(self, supported=True):
        self.supported = supported
        self.probe_detail = "fake"
        self.applied = []

    def apply(self, state):
        if not self.supported:
            return False
        self.applied.append(dict(state))
        return True


def _make_plugin(tmp_path, monkeypatch, color=None):
    fake_decky = types.ModuleType("decky")
    fake_decky.DECKY_PLUGIN_SETTINGS_DIR = str(tmp_path)
    fake_decky.DECKY_USER = "deck"
    fake_decky.logger = types.SimpleNamespace(
        info=lambda *a, **k: None, warning=lambda *a, **k: None, error=lambda *a, **k: None
    )
    monkeypatch.setitem(sys.modules, "decky", fake_decky)

    import tdp.factory as factory
    from tdp.types import TdpLimits, TdpResult

    class _FakeBackend:
        supported = True
        supports_levels = False
        name = "fake"

        def get_limits(self):
            return TdpLimits(min_w=5, default_w=15, max_w=20, max_ac_w=60)

        def level_limits(self):
            return {}

        def set_tdp(self, w, ac):
            return TdpResult(w, w, True, "")

        def set_levels(self, pl1, pl2, pl3, ac):
            return TdpResult(pl1, pl1, True, "")

        def read_applied(self):
            return 15

    monkeypatch.setattr(factory, "select_backend", lambda device, **kw: _FakeBackend())

    import lifecycle
    monkeypatch.setattr(lifecycle, "read_on_ac", lambda root="/": True)

    main = importlib.reload(importlib.import_module("main"))
    monkeypatch.setattr(main, "read_on_ac", lambda root="/": True, raising=False)

    fake_color = color if color is not None else _FakeColorBackend()
    monkeypatch.setattr(main, "GamescopeColorBackend", lambda *a, **k: fake_color)
    return main.Plugin(), fake_color


def test_get_color_state_shape(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.get_color_state())
    assert st["supported"] is True
    for f in ("saturation", "temperature", "contrast", "gamma", "hue",
              "gain_r", "gain_g", "gain_b", "vibrance"):
        assert f in st
    assert st["saturation"] == 100  # native by default
    assert st["gamma"] == 0 and st["gain_r"] == 100 and st["vibrance"] == 0
    assert "native" in st["presets"] and st["active_preset"] == "native"
    assert "oled_look" in st and "appid" in st and "has_game_profile" in st


def test_set_saturation_global_applies(tmp_path, monkeypatch):
    p, color = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.set_saturation(150, "global", None))
    assert st["saturation"] == 150
    assert color.applied[-1]["saturation"] == 150  # pushed to hardware


def test_saturation_per_game(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_saturation(120, "global", None))
    asyncio.run(p.set_current_game("42"))
    st = asyncio.run(p.set_saturation(170, "game", "42"))
    assert st["saturation"] == 170 and st["has_game_profile"] is True
    # global untouched
    asyncio.run(p.set_current_game(None))
    assert asyncio.run(p.get_color_state())["saturation"] == 120


def test_set_calibration_is_global(tmp_path, monkeypatch):
    p, color = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.set_calibration({"temperature": -40, "contrast": 25}))
    assert st["temperature"] == -40 and st["contrast"] == 25
    assert color.applied[-1]["contrast"] == 25
    assert st["preview"] is False  # confirmed → not pending


def test_set_calibration_advanced_fields(tmp_path, monkeypatch):
    p, color = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.set_calibration(
        {"gamma": 30, "hue": -20, "gain_r": 120, "gain_g": 90, "gain_b": 110, "vibrance": 50}))
    assert st["gamma"] == 30 and st["hue"] == -20 and st["vibrance"] == 50
    assert st["gain_r"] == 120 and st["gain_g"] == 90 and st["gain_b"] == 110
    assert color.applied[-1]["gamma"] == 30  # pushed to hardware
    p2, _ = _make_plugin(tmp_path, monkeypatch)
    assert asyncio.run(p2.get_color_state())["gamma"] == 30  # persisted


def test_preview_calibration_applies_live_but_does_not_persist(tmp_path, monkeypatch):
    p, color = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.preview_calibration({"temperature": -30, "contrast": 40}))
    assert st["preview"] is True  # pending confirmation
    assert st["temperature"] == -30 and st["contrast"] == 40
    assert color.applied[-1]["contrast"] == 40  # applied live to hardware
    # NOT persisted: a fresh instance sees native calibration
    p2, _ = _make_plugin(tmp_path, monkeypatch)
    assert asyncio.run(p2.get_color_state())["contrast"] == 0


def test_contextual_preview_includes_saturation_without_persisting(tmp_path, monkeypatch):
    p, color = _make_plugin(tmp_path, monkeypatch)

    st = asyncio.run(p.preview_calibration(
        {"saturation": 145, "contrast": 20}, "global", None, None
    ))

    assert st["preview"] is True
    assert st["saturation"] == 145 and st["contrast"] == 20
    assert color.applied[-1]["saturation"] == 145
    restored, _ = _make_plugin(tmp_path, monkeypatch)
    assert asyncio.run(restored.get_color_state())["saturation"] == 100


def test_contextual_saturation_rpc_keeps_legacy_direct_save(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)

    st = asyncio.run(p.set_saturation(145, "global", None, None))

    assert st["preview"] is False and st["saturation"] == 145
    restored, _ = _make_plugin(tmp_path, monkeypatch)
    assert asyncio.run(restored.get_color_state())["saturation"] == 145


def test_contextual_apply_preset_rpc_keeps_legacy_direct_save(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)

    st = asyncio.run(p.apply_color_preset("cine", "global", None, None))

    assert st["preview"] is False and st["active_preset"] == "cine"
    restored, _ = _make_plugin(tmp_path, monkeypatch)
    assert asyncio.run(restored.get_color_state())["active_preset"] == "cine"


def test_preview_calibration_honors_safety_floor(tmp_path, monkeypatch):
    # A LIVE preview must be clamped to the same safe range as a saved value, so a
    # mis-drag can't push the panel past the -60 contrast floor before confirming.
    p, color = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.preview_calibration({"contrast": -100}))
    assert st["contrast"] == -60
    assert color.applied[-1]["contrast"] == -60


def test_preview_empty_payload_does_not_arm_confirm(tmp_path, monkeypatch):
    # A payload with no known calibration fields must not raise a confirm bar with
    # nothing to confirm (nor arm a revert timer).
    p, _ = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.preview_calibration({"saturation": 150}))  # saturation isn't calibration
    assert st["preview"] is False


def test_empty_preview_payload_restores_an_existing_preview(tmp_path, monkeypatch):
    p, color = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_calibration({"contrast": 20}))
    asyncio.run(p.preview_calibration({"contrast": 60}))
    color.applied.clear()

    st = asyncio.run(p.preview_calibration({"saturation": 150}))

    assert st["preview"] is False and st["contrast"] == 20
    assert color.applied[-1]["contrast"] == 20


def test_confirm_after_preview_persists(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.preview_calibration({"temperature": -30, "contrast": 40}))
    asyncio.run(p.set_calibration({"temperature": -30, "contrast": 40}))
    p2, _ = _make_plugin(tmp_path, monkeypatch)
    assert asyncio.run(p2.get_color_state())["contrast"] == 40  # saved


def test_contextual_confirm_persists_the_full_preview(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    profile = {"saturation": 145, "temperature": 10, "contrast": 20}
    asyncio.run(p.preview_calibration(profile, "global", None, None))

    st = asyncio.run(p.set_calibration(profile, "global", None, None))

    assert st["preview"] is False
    restored, _ = _make_plugin(tmp_path, monkeypatch)
    saved = asyncio.run(restored.get_color_state())
    assert saved["saturation"] == 145 and saved["contrast"] == 20


def test_contextual_game_confirm_keeps_global_untouched(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_saturation(120, "global", None))
    asyncio.run(p.set_current_game("42"))
    profile = {"saturation": 165, "temperature": 10, "contrast": 20}
    asyncio.run(p.preview_calibration(profile, "game", "42", "42"))

    st = asyncio.run(p.set_calibration(profile, "game", "42", "42"))

    assert st["preview"] is False and st["saturation"] == 165
    asyncio.run(p.set_current_game(None))
    global_state = asyncio.run(p.get_color_state())
    assert global_state["saturation"] == 120 and global_state["contrast"] == 0


def test_auto_revert_drops_preview_and_reapplies_saved(tmp_path, monkeypatch):
    p, color = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_calibration({"temperature": 0, "contrast": 20}))       # saved baseline
    asyncio.run(p.preview_calibration({"temperature": 0, "contrast": 60}))   # unconfirmed preview
    assert asyncio.run(p.get_color_state())["contrast"] == 60
    p._do_color_revert()                         # timer fires
    st = asyncio.run(p.get_color_state())
    assert st["preview"] is False and st["contrast"] == 20  # back to saved
    assert color.applied[-1]["contrast"] == 20


def test_auto_revert_restores_saved_saturation(tmp_path, monkeypatch):
    p, color = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_saturation(120, "global", None))
    asyncio.run(p.preview_calibration(
        {"saturation": 180}, "global", None, None
    ))

    p._do_color_revert()

    st = asyncio.run(p.get_color_state())
    assert st["preview"] is False and st["saturation"] == 120
    assert color.applied[-1]["saturation"] == 120


def test_discard_preview_reapplies_saved_immediately(tmp_path, monkeypatch):
    p, color = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_calibration({"contrast": 20}))
    asyncio.run(p.preview_calibration({"contrast": 60}))

    st = asyncio.run(p.discard_calibration())

    assert st["preview"] is False and st["contrast"] == 20
    assert color.applied[-1]["contrast"] == 20


def test_preview_state_exposes_its_target_and_remaining_window(tmp_path, monkeypatch):
    p, _color = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_current_game("42"))

    st = asyncio.run(p.preview_calibration(
        {"contrast": 20}, "game", "42", "42"
    ))

    assert st["preview_scope"] == "game"
    assert st["preview_appid"] == "42"
    assert 1 <= st["revert_remaining"] <= st["revert_seconds"]


def test_preview_cannot_be_confirmed_into_a_different_scope(tmp_path, monkeypatch):
    p, _color = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_current_game("42"))
    asyncio.run(p.preview_calibration(
        {"contrast": 40}, "game", "42", "42"
    ))

    st = asyncio.run(p.set_calibration(
        {"contrast": 40}, "global", None, "42"
    ))

    assert st["preview"] is True
    assert p._color.effective(None)["contrast"] == 0


def test_legacy_preview_can_still_be_confirmed_for_a_game(tmp_path, monkeypatch):
    p, _color = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_current_game("42"))
    asyncio.run(p.preview_calibration({"contrast": 40}))

    st = asyncio.run(p.set_calibration({"contrast": 40}, "game", "42"))

    assert st["preview"] is False
    assert p._color.effective("42")["contrast"] == 40
    assert p._color.effective(None)["contrast"] == 0


def test_active_preview_cannot_move_to_a_different_scope(tmp_path, monkeypatch):
    p, _color = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_current_game("42"))
    asyncio.run(p.preview_calibration(
        {"contrast": 40}, "game", "42", "42"
    ))

    st = asyncio.run(p.preview_calibration(
        {"contrast": -20}, "global", None, "42"
    ))

    assert st["preview_scope"] == "game"
    assert st["preview_appid"] == "42"
    assert st["contrast"] == 40


def test_stale_game_preview_cannot_leak_into_the_next_context(tmp_path, monkeypatch):
    p, color = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_current_game("42"))
    asyncio.run(p.set_current_game("99"))
    color.applied.clear()

    st = asyncio.run(p.preview_calibration(
        {"contrast": 40}, "game", "42", "42"
    ))

    assert st["appid"] == "99" and st["preview"] is False
    assert color.applied == []


def test_stale_game_color_mutations_cannot_change_an_inactive_profile(
    tmp_path, monkeypatch
):
    p, color = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_current_game("42"))
    asyncio.run(p.set_current_game("99"))
    color.applied.clear()

    asyncio.run(p.set_saturation(180, "game", "42", "42"))
    asyncio.run(p.set_calibration(
        {"contrast": 40}, "game", "42", "42"
    ))
    asyncio.run(p.apply_color_preset("vivo", "game", "42", "42"))
    asyncio.run(p.apply_oled_look("game", "42", "42"))
    asyncio.run(p.set_color_follow_global(False, "42", "42"))

    assert p._color.has_game("42") is False
    assert color.applied == []


def test_stale_color_reset_cannot_clear_the_active_profiles(tmp_path, monkeypatch):
    p, color = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_calibration({"contrast": 20}))
    asyncio.run(p.set_current_game("42"))
    asyncio.run(p.set_current_game("99"))
    color.applied.clear()

    st = asyncio.run(p.reset_color("42"))

    assert st["contrast"] == 20
    assert color.applied == []


def test_legacy_contextual_reset_still_saves_directly(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_calibration({"contrast": 20}))
    asyncio.run(p.set_current_game("42"))

    st = asyncio.run(p.reset_color("42"))

    assert st["preview"] is False and st["contrast"] == 0
    restored, _ = _make_plugin(tmp_path, monkeypatch)
    assert asyncio.run(restored.get_color_state())["contrast"] == 0


def test_apply_oled_look_applies_a_vibrancy_boost(tmp_path, monkeypatch):
    p, color = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.apply_oled_look())
    assert st["saturation"] > 100  # the generic look boosts vibrancy
    assert color.applied[-1]["saturation"] == st["saturation"]


def test_apply_color_preset_sets_full_look(tmp_path, monkeypatch):
    p, color = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.apply_color_preset("cine"))
    assert st["active_preset"] == "cine"
    assert st["saturation"] != 100 and st["contrast"] != 0   # a full look, not just saturation
    assert color.applied[-1]["saturation"] == st["saturation"]


def test_apply_native_preset_resets(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.apply_color_preset("vivo"))
    st = asyncio.run(p.apply_color_preset("native"))
    assert st["active_preset"] == "native"
    assert st["saturation"] == 100 and st["contrast"] == 0


def test_editing_after_preset_clears_active(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.apply_color_preset("cine"))
    st = asyncio.run(p.set_calibration({"contrast": 3}))  # nudge off the preset
    assert st["active_preset"] is None


def test_native_preset_keeps_per_game_saturation(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_current_game("42"))
    asyncio.run(p.set_saturation(170, "game", "42"))
    asyncio.run(p.apply_color_preset("native"))          # a casual look tap
    assert asyncio.run(p.get_color_state())["has_game_profile"] is True  # not wiped
    asyncio.run(p.set_current_game(None))
    assert asyncio.run(p.get_color_state())["saturation"] == 100  # global reset to native


def test_active_preset_is_honest_under_game_override(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.apply_color_preset("cine"))            # global look
    asyncio.run(p.set_current_game("42"))
    asyncio.run(p.set_saturation(200, "game", "42"))     # override hides the look's sat
    st = asyncio.run(p.get_color_state())
    assert st["active_preset"] is None  # the screen isn't showing cine → don't claim it


def test_reset_color_back_to_native(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_calibration({"temperature": 40, "contrast": 20}))
    asyncio.run(p.set_saturation(180, "global", None))
    st = asyncio.run(p.reset_color())
    assert st["saturation"] == 100 and st["contrast"] == 0 and st["temperature"] == 0


def test_contextual_reset_previews_native_without_clearing_saved_profiles(
    tmp_path, monkeypatch
):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.apply_color_preset("vivo"))
    asyncio.run(p.set_saturation(170, "game", "42"))

    st = asyncio.run(p.reset_color("global", None, None))

    assert st["preview"] is True and st["active_preset"] == "native"
    restored, _ = _make_plugin(tmp_path, monkeypatch)
    assert asyncio.run(restored.get_color_state())["active_preset"] == "vivo"
    assert restored._color.has_game("42") is True


def test_contextual_game_reset_only_changes_that_game_after_confirm(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_saturation(120, "global", None))
    asyncio.run(p.set_saturation(170, "game", "42"))
    asyncio.run(p.set_saturation(180, "game", "99"))
    asyncio.run(p.set_current_game("42"))

    preview = asyncio.run(p.reset_color("game", "42", "42"))
    assert preview["preview"] is True and preview["saturation"] == 100
    fields = (
        "saturation", "temperature", "contrast", "gamma", "hue",
        "black", "gain_r", "gain_g", "gain_b", "vibrance",
    )
    profile = {field: preview[field] for field in fields}
    asyncio.run(p.set_calibration(profile, "game", "42", "42"))

    assert p._color.effective("42")["saturation"] == 100
    assert p._color.effective("99")["saturation"] == 180
    assert p._color.effective(None)["saturation"] == 120


@pytest.mark.parametrize("change", [
    lambda p: p.apply_color_preset("native"),
    lambda p: p.set_calibration({"contrast": 40}, "global", None, None),
    lambda p: p.reset_color(),
])
def test_a_calibration_can_still_be_undone_when_the_disk_fails(tmp_path, monkeypatch, change):
    p, color = _make_plugin(tmp_path, monkeypatch)

    def full(*args):
        raise OSError("no space left")

    async def run():
        await p.preview_calibration({"contrast": 40}, "global", None, None)
        with monkeypatch.context() as disk:
            disk.setattr("scoped_store.atomic_json_save", full)
            with pytest.raises(OSError):
                await change(p)
        failed = await p.get_color_state()
        return failed, await p.discard_calibration(None)

    failed, discarded = asyncio.run(run())
    assert failed["preview"] is True and failed["revert_remaining"] > 0
    assert discarded["contrast"] == 0
    assert color.applied[-1]["contrast"] == 0


def test_a_look_waits_for_the_hdr_profile_being_saved(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    import scoped_store
    save = scoped_store.atomic_json_save
    started, release = threading.Event(), threading.Event()

    def slow(path, data):
        content = copy.deepcopy(data)
        if not started.is_set():
            started.set()
            assert release.wait(5)
        save(path, content)

    async def run():
        await p.get_color_state()
        monkeypatch.setattr(scoped_store, "atomic_json_save", slow)
        hdr = asyncio.create_task(p.set_hdr({"enabled": True}))
        while not started.is_set():
            await asyncio.sleep(0)
        look = asyncio.create_task(p.set_saturation(145, "global"))
        await asyncio.sleep(0.05)
        release.set()
        await asyncio.gather(hdr, look)

    asyncio.run(run())
    restored, _ = _make_plugin(tmp_path, monkeypatch)
    assert asyncio.run(restored.get_color_state())["saturation"] == 145


def test_night_mode_manual_overlay_applies_but_does_not_leak(tmp_path, monkeypatch):
    p, color = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_calibration({"temperature": 10}))     # the user's own temperature
    st = asyncio.run(p.set_night({"enabled": True, "schedule_enabled": False, "warmth": 50}))
    assert st["active"] is True and st["warmth"] == 50
    assert color.applied[-1]["temperature"] == 60           # 10 + 50 pushed to hardware
    # the warm shift must NOT leak into the reported calibration (slider keeps user's 10)
    assert asyncio.run(p.get_color_state())["temperature"] == 10


def test_night_mode_off_applies_no_overlay(tmp_path, monkeypatch):
    p, color = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_calibration({"temperature": 10}))
    st = asyncio.run(p.set_night({"enabled": False}))
    assert st["active"] is False
    assert color.applied[-1]["temperature"] == 10           # no shift when off


def test_night_state_persists(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_night({"schedule_enabled": True, "start": 1320, "end": 420, "warmth": 30}))
    p2, _ = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p2.get_night_state())
    assert st["schedule_enabled"] is True and st["start"] == 1320 and st["warmth"] == 30


def test_pragmata_exit_releases_only_hdr_enabled_by_panel(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    p._init()
    p._device = dataclasses.replace(p._device, hdr=True)
    p._color.set_hdr("global", False)
    p._color.set_hdr("game", True, appid="ns:pragmata")
    output = {"hdr": False}

    def run(args):
        if args[0] == "hdr_enabled":
            output["hdr"] = args[1] == "1"
        return 0, ""

    monkeypatch.setattr(p._hdr_backend, "_run", run)
    monkeypatch.setattr(p._hdr_backend, "feedback", lambda: (192615, output["hdr"]))
    for initial in (False, True):
        output["hdr"] = initial
        asyncio.run(p.set_current_game("ns:pragmata"))
        assert output["hdr"]
        asyncio.run(p.set_current_game(None))
        assert output["hdr"] is initial


def test_exit_rechecks_gamescope_after_transient_loss(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    p._init()
    p._device = dataclasses.replace(p._device, hdr=True)
    p._color.set_hdr("global", False)
    writes = []

    def run(args):
        writes.append(args)
        if fail_write and args == ["hdr_enabled", "0"] and writes.count(args) == 1:
            return 1, ""
        return 0, ""

    monkeypatch.setattr(p._hdr_backend, "_run", run)
    monkeypatch.setattr(p, "_offload", lambda fn, done=None: (fn(), done and done()))

    async def exit_game():
        pending = []
        monkeypatch.setattr(asyncio.get_running_loop(), "call_later", lambda delay, fn: pending.append(fn))
        p._reapply_hdr()
        assert writes.count(["hdr_enabled", "0"]) == int(fail_write)
        pending.pop()()
        assert not pending

    for pid, fail_write in ((192615, False), (456, False), (192615, True), (456, True)):
        writes.clear()
        before = (192615, True) if fail_write else None
        samples = iter([(192615, False), (192615, True), before, (pid, True), (pid, False)])
        monkeypatch.setattr(p._hdr_backend, "feedback", lambda: next(samples))
        assert p._hdr_backend.reconcile(True, temporary=True)
        asyncio.run(exit_game())
        assert writes.count(["hdr_enabled", "0"]) == int(fail_write) + int(pid == 192615)


def test_saved_hdr_profile_waits_for_gamescope_without_writing_blindly(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    p._init()
    p._device = dataclasses.replace(p._device, hdr=True)
    game = "ns:pragmata"
    p._color.set_hdr("game", True, appid=game)
    p._set_current_appid(game)
    samples = iter([None, (192615, False), (192615, True)])
    writes = []
    monkeypatch.setattr(p._hdr_backend, "feedback", lambda: next(samples))
    monkeypatch.setattr(p._hdr_backend, "_run", lambda args: (writes.append(args) or 0, ""))
    monkeypatch.setattr(p, "_offload", lambda fn, done=None: (fn(), done and done()))

    async def launch():
        pending = []
        monkeypatch.setattr(asyncio.get_running_loop(), "call_later", lambda delay, fn: pending.append(fn))
        p._reapply_hdr()
        assert not writes
        pending.pop()()
        assert not pending

    asyncio.run(launch())
    assert ["hdr_enabled", "1"] in writes


def test_missing_gamescope_baseline_keeps_game_hdr_off(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    p._init()
    p._device = dataclasses.replace(p._device, hdr=True)
    asyncio.run(p.set_current_game("ns:pragmata"))
    monkeypatch.setattr(p._hdr_backend, "feedback", lambda: None)
    state = asyncio.run(p.set_hdr({"enabled": True}, "game", "ns:pragmata"))
    assert not state["enabled"]
    assert not p._color.hdr("ns:pragmata")


def test_switching_to_global_during_hdr_confirmation_wins(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    p._init()
    p._device = dataclasses.replace(p._device, hdr=True)
    game = "ns:pragmata"
    started, release = threading.Event(), threading.Event()
    output = []

    def run(args):
        if args[0] == "hdr_enabled":
            output.append(args[1])
            if args[1] == "1":
                started.set()
                assert release.wait(timeout=2)
        return 0, ""

    monkeypatch.setattr(p._hdr_backend, "_run", run)
    monkeypatch.setattr(p._hdr_backend, "feedback", lambda: (192615, output[-1:] == ["1"]))

    async def exercise():
        await p.set_current_game(game)
        await p.set_color_follow_global(False, game)
        enable = asyncio.create_task(p.set_hdr({"enabled": True}, "game", game))
        assert await asyncio.to_thread(started.wait, 1)
        switch = asyncio.create_task(p.set_color_follow_global(True, game))
        await asyncio.sleep(0)
        release.set()
        await asyncio.gather(enable, switch)
        await p._drain_offloaded()

    asyncio.run(exercise())
    assert p._color.is_following_global(game)
    assert output == ["1", "0"]


def test_failed_game_toggle_retries_an_unconfirmed_cancellation(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    p._init()
    p._device = dataclasses.replace(p._device, hdr=True)
    game = "ns:pragmata"
    p._set_current_appid(game)
    samples = iter([(123, False), *([None] * 6), (123, True), (123, False)])
    writes = []
    monkeypatch.setattr(p._hdr_backend, "feedback", lambda: next(samples))
    monkeypatch.setattr(p._hdr_backend, "_run", lambda args: (writes.append(args) or 0, ""))
    monkeypatch.setattr("display.hdr.time.sleep", lambda _: None)

    async def exercise():
        pending = []
        loop = asyncio.get_running_loop()
        later = loop.call_later
        monkeypatch.setattr(loop, "call_later", lambda delay, fn, *args, **kw:
                            pending.append(fn) if delay == 2 else later(delay, fn, *args, **kw))
        state = await p.set_hdr({"enabled": True}, "game", game)
        assert not state["enabled"]
        assert len(pending) == 1
        pending.pop()()
        await p._drain_offloaded()

    asyncio.run(exercise())
    assert [args[1] for args in writes if args[0] == "hdr_enabled"] == ["1", "0"]


def test_failed_game_toggle_cancels_late_hdr_output(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    p._init()
    p._device = dataclasses.replace(p._device, hdr=True)
    asyncio.run(p.set_current_game("ns:pragmata"))
    samples = iter([(123, False), *([None] * 5), (123, True), (123, False)])
    writes = []
    monkeypatch.setattr(p._hdr_backend, "feedback", lambda: next(samples))
    monkeypatch.setattr(p._hdr_backend, "_run", lambda args: (writes.append(args) or 0, ""))
    state = asyncio.run(p.set_hdr({"enabled": True}, "game", "ns:pragmata"))
    assert not state["enabled"]
    assert [args[1] for args in writes if args[0] == "hdr_enabled"] == ["1", "0"]


def test_hdr_state_shape_and_gating(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.get_hdr_state())
    assert "supported" in st and st["enabled"] is False
    # a generic (non-HDR) panel → unsupported even though gamescope is faked-present
    assert st["supported"] is False
    # flip the device to an HDR-capable panel → supported (color backend is faked on)
    p._device = dataclasses.replace(p._device, hdr=True)
    assert asyncio.run(p.get_hdr_state())["supported"] is True


def test_set_hdr_persists(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    st = asyncio.run(p.set_hdr({"enabled": True}))
    assert st["enabled"] is True
    p2, _ = _make_plugin(tmp_path, monkeypatch)
    assert asyncio.run(p2.get_hdr_state())["enabled"] is True


def test_color_look_applies_regardless_of_hdr(tmp_path, monkeypatch):
    # The look colors all composited/SDR content even in HDR mode (only a native-HDR
    # game is out of reach, which needs no special handling), so it's applied either way.
    p, color = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.get_hdr_state())                       # triggers _init
    p._device = dataclasses.replace(p._device, hdr=True)
    asyncio.run(p.apply_color_preset("cine"))            # an SDR look (saturation != 100)
    asyncio.run(p.set_hdr({"enabled": True}))
    assert color.applied[-1]["saturation"] != 100        # still applied with HDR on


def test_unsupported_backend_degrades(tmp_path, monkeypatch):
    color = _FakeColorBackend(supported=False)
    p, _ = _make_plugin(tmp_path, monkeypatch, color=color)
    st = asyncio.run(p.get_color_state())
    assert st["supported"] is False
    # setting still persists + returns state, just no hardware apply
    st2 = asyncio.run(p.set_saturation(150, "global", None))
    assert st2["saturation"] == 150
    assert color.applied == []


def test_color_persists_across_instances(tmp_path, monkeypatch):
    p, _ = _make_plugin(tmp_path, monkeypatch)
    asyncio.run(p.set_saturation(133, "global", None))
    p2, _ = _make_plugin(tmp_path, monkeypatch)
    assert asyncio.run(p2.get_color_state())["saturation"] == 133


class _LateColorBackend:
    """gamescope's Wayland socket comes up AFTER load: `supported` reads False until
    it has been polled `ready_after` times, then True (permanently). apply() records
    what got pushed."""

    def __init__(self, ready_after=2):
        self.ready_after = ready_after
        self._reads = 0
        self.probe_detail = "fake"
        self.force_composite = False
        self.applied = []

    @property
    def supported(self):
        self._reads += 1
        return self._reads > self.ready_after

    def apply(self, state):
        self.applied.append(dict(state))
        return True


def test_display_reapply_waits_for_gamescope_on_cold_boot(tmp_path, monkeypatch):
    # Cold boot: the socket isn't up when the plugin loads, so the startup apply
    # no-ops. The waiter must retry and push the persisted look once it comes up.
    late = _LateColorBackend(ready_after=2)
    p, _ = _make_plugin(tmp_path, monkeypatch, color=late)
    asyncio.run(p.set_saturation(150, "global", None))  # persists regardless
    late.applied.clear()
    asyncio.run(p._await_display_backend(
        attempts=8, interval=0, reasserts=3, reassert_interval=0))
    assert late.applied, "color look was never re-applied once gamescope came up"
    assert late.applied[-1]["saturation"] == 150


def test_display_reapply_reasserts_multiple_times(tmp_path, monkeypatch):
    # gamescope can drop a look loaded during session bringup, so the waiter must
    # re-assert several times, not once.
    late = _LateColorBackend(ready_after=0)
    p, _ = _make_plugin(tmp_path, monkeypatch, color=late)
    asyncio.run(p.set_saturation(150, "global", None))
    late.applied.clear()
    asyncio.run(p._await_display_backend(
        attempts=2, interval=0, reasserts=4, reassert_interval=0))
    assert len(late.applied) == 4


def test_display_reapply_waits_for_each_hardware_apply(tmp_path, monkeypatch):
    late = _LateColorBackend(ready_after=0)
    p, _ = _make_plugin(tmp_path, monkeypatch, color=late)
    asyncio.run(p.set_saturation(150, "global", None))
    asyncio.run(p._drain_offloaded())
    late.applied.clear()
    started = threading.Event()
    release = threading.Event()
    original_apply = late.apply

    def blocked_apply(state):
        started.set()
        release.wait(timeout=2)
        return original_apply(state)

    monkeypatch.setattr(late, "apply", blocked_apply)

    async def exercise():
        task = asyncio.create_task(p._await_display_backend(
            attempts=2, interval=0, reasserts=1, reassert_interval=0))
        try:
            assert await asyncio.to_thread(started.wait, 1)
            assert not task.done()
        finally:
            release.set()
        await task

    asyncio.run(exercise())
    assert len(late.applied) == 1


def test_display_reapply_gives_up_without_gamescope(tmp_path, monkeypatch):
    # No gamescope (desktop): bounded — returns without ever applying (honest no-op).
    never = _LateColorBackend(ready_after=999)
    p, _ = _make_plugin(tmp_path, monkeypatch, color=never)
    asyncio.run(p.set_saturation(150, "global", None))
    never.applied.clear()
    asyncio.run(p._await_display_backend(attempts=3, interval=0))
    assert never.applied == []
