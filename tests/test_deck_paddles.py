import json
from types import SimpleNamespace

from controllers import factory
from controllers.store import RemapStore


def test_galileo_without_resident_manager_exposes_only_selective_actions(tmp_path, monkeypatch):
    # PDC-TEDG: SteamOS, Galileo, InputPlumber installed but no active manager.
    from controllers import deck_session
    monkeypatch.setattr(deck_session.os, "access", lambda *_: True)
    monkeypatch.setattr(deck_session.glob, "glob", lambda path: [] if "hidraw" in path else [path])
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


def test_saved_shortcuts_recover_when_hidraw_appears_after_boot_retries(tmp_path, monkeypatch):
    from controllers import deck_session
    store = RemapStore(str(tmp_path / "remap.json"))
    shortcuts = {"LeftPaddle1": [{"gamepad": "Screenshot"}]}
    store.replace("global", None, shortcuts)
    backend = factory.DeckBackend(store, "steam_deck_oled")
    pending = []
    monkeypatch.setattr(factory.threading.Timer, "start", lambda timer: pending.append(timer.function))
    monkeypatch.setattr(deck_session, "manager_free", lambda: True)
    monkeypatch.setattr(deck_session, "controller_present", lambda: False)
    backend.sync(None, True)
    for _ in range(3):
        pending.pop()()
    applied = []
    monkeypatch.setattr(backend.session, "apply", lambda data: applied.append(data) or True)
    pending.pop()()
    assert applied == [shortcuts]
    assert not pending


def test_manager_timeout_keeps_only_an_already_running_profile(monkeypatch):
    from controllers import deck_session

    session = deck_session.PaddleSession(None)
    capture = {"LeftPaddle1": [{"gamepad": "Screenshot"}]}
    monkeypatch.setattr(deck_session.detect, "_run", lambda *args, **kwargs: "")
    assert not session.apply(capture)
    session.proc = SimpleNamespace(poll=lambda: None, stdin=SimpleNamespace(close=lambda: None), wait=lambda **kw: 0)
    session.applied = capture
    assert session.apply(capture)
    assert session.running()
    monkeypatch.setattr(deck_session.detect, "_run", lambda *args, **kwargs: "inactive\nactive\n")
    assert not session.apply(capture)
    assert not session.running()


def test_game_profile_survives_global_reset_and_rejected_switch(tmp_path, monkeypatch):
    store = RemapStore(str(tmp_path / "remap.json"))
    backend = factory.DeckBackend(store, "steam_deck_oled")
    applied = []
    monkeypatch.setattr(backend.session, "apply", lambda data: applied.append(data) or True)
    capture = [{"gamepad": "Screenshot"}]
    backend.edit(None, "global", None, "LeftPaddle1", capture)
    backend.edit(None, "global", None, None, [])
    assert store.effective_overrides(None) == {"LeftPaddle1": capture}
    backend.follow("588650", False)
    backend.edit("588650", "global", None, reset=True)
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
