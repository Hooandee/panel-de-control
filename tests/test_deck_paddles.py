import json
from types import SimpleNamespace

from controllers import factory
from controllers.store import RemapStore


def test_galileo_without_resident_manager_exposes_only_selective_actions(tmp_path, monkeypatch):
    # PDC-TEDG: SteamOS, Galileo, InputPlumber installed but no active manager.
    monkeypatch.setattr(factory.DeckBackend, "available", staticmethod(lambda: True))
    backend = factory.select_controller_backend(
        {"manager": "none", "version": None}, RemapStore(str(tmp_path / "remap.json")),
        None, SimpleNamespace(key="steam_deck_oled"),
    )
    config = backend.get_config()
    assert [b["label"] for b in config["buttons"]] == ["L4", "L5", "R4", "R5"]
    assert config["gamepad_targets"] == ["Screenshot"]
    assert not backend.effective_overrides(None)
    for manager in ("inputplumber", "hhd"):
        resident = factory.select_controller_backend(
            {"manager": manager}, None, None, SimpleNamespace(key="steam_deck_oled"))
        assert not resident.get_config()["supported"]
        assert resident.manager == manager


def test_game_profile_survives_global_reset_and_rejected_switch(tmp_path, monkeypatch):
    store = RemapStore(str(tmp_path / "remap.json"))
    backend = factory.DeckBackend(store, "steam_deck_oled")
    applied = []
    monkeypatch.setattr(backend.session, "apply", lambda data: applied.append(data) or True)
    capture = [{"gamepad": "Screenshot"}]
    backend.edit(None, "global", None, "LeftPaddle1", capture)
    backend.follow("588650", False)
    backend.edit("588650", "global", None)
    assert applied[-1] == {"LeftPaddle1": capture}
    assert not store.effective_overrides(None)
    backend.edit("588650", "game", "999", "LeftPaddle1", [])
    assert not store.has_game("999")
    monkeypatch.setattr(backend.session, "apply", lambda data: False)
    result = backend.follow("588650", True)
    assert not result["follows_global"] and result["apply_failed"]
    assert store.effective_overrides("588650") == {"LeftPaddle1": capture}
    backend.close()


def test_l4_capture_does_not_replace_the_gamepad_or_forward_other_buttons():
    from controllers.deck_paddles import documents

    device, profile = documents({"LeftPaddle1": [{"gamepad": "Screenshot"}]})
    source, = device["source_devices"]
    assert source["passthrough"] and source["events"]["include"] == ["Gamepad:Button:LeftPaddle1"]
    assert device["target_devices"] == []
    assert profile["mapping"][0]["target_events"] == [{"dbus": "ui_screenshot"}]
    assert "RightPaddle" not in json.dumps(profile)
