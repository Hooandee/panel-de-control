import asyncio
import json
import sys

import pytest

from test_tdp_guard_rpc import plugin
from test_upscalers import APPID, _service, steam, fake_catalog, proc
from upscalers import mako
from upscalers.service import UpscalerError


class FakeMako:
    def record_games(self, owners):
        pass
    def status(self, **_):
        return {"installed": True, "ready": True}

    def install(self, cache):
        return self.status()

    def set_game(self, appid, name, config, exe=None, *, flatpak=False, live=None, masked=False):
        self.flatpak = flatpak
        self.masked = masked
        return {"env": {"MAKO": "private-command"}, "wrappers": ["private-wrapper"], "profile": config}

    def profile_line(self, appid):
        return None

    def line_version(self, line):
        return None

    def runtime(self, appid):
        return {"observed": False, "active": False}

    def report(self):
        return {"installed": True, "profiles": {}, "runtime": {}}

    def launcher_summary(self):
        return {"valid": 0, "legacy": 0, "edited": 0, "missing": 0}

    def hdr_summary(self):
        return {"profiles_hdr": 0, "configured_on_hdr_screen": 0}


def test_service_mako_result_and_report_are_separate(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    service.mako = FakeMako()
    assert service.mako_status()["ready"]
    assert service.mako_install()["installed"]
    assert service.mako_game(APPID, {"multiplier": 3})["profile"] == {"multiplier": 3}
    assert service.mako_runtime(APPID) == {"observed": False, "active": False, "engine": 4, "version": None}
    service.set_launch_receipt(APPID, "mako", {"version": 1,
        "env": [{"name": "CUSTOM", "before": "private-secret", "applied": "private-command"}],
        "wrappers": {"before": [], "applied": ["private-wrapper"], "added": ["private-wrapper"]}})
    report = service.report()
    assert report["mako"] == service.mako.report()
    assert "private-" not in json.dumps(report)
    assert service.get_launch_receipt(APPID, "mako")["env"][0]["before"] == "private-secret"


def test_spatial_only_mako5_profile_reports_line_five(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    class Five(FakeMako):
        def profile_line(self, appid):
            return 5

        def line_version(self, line):
            return "5.5.0" if line == 5 else "4.0.0"

        def runtime(self, appid):
            return {"observed": True, "active": True, "applied": {"scaling_enabled": True}}
    service.mako = Five()
    runtime = service.mako_runtime(APPID)
    assert runtime["engine"] == 5 and runtime["version"] == "5.5.0"


def test_mako_errors_are_stable_without_details(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    class Failed(FakeMako):
        def set_game(self, *args, **kwargs):
            raise mako.MakoError("mako_dll_incompatible")
    service.mako = Failed()
    with pytest.raises(UpscalerError, match="mako_dll_incompatible"):
        service.mako_game(APPID, {})
    with pytest.raises(UpscalerError, match="not_installed"):
        service.mako_game("missing", {})


def test_mako_rpc_tracks_safe_actions_and_never_receipt_values(plugin, monkeypatch):
    class Service(FakeMako):
        def __init__(self):
            self.events = []
        def record_action(self, *args):
            self.events.append(args)
        mako_game = FakeMako.set_game
        def set_launch_receipt(self, *args):
            return True
    service = Service()
    service.mako_game = lambda appid, config: {"env": {"SECRET": "private"}, "wrappers": [], "profile": config}
    monkeypatch.setattr(plugin, "_init", lambda: None)
    monkeypatch.setattr(plugin, "_upscalers", lambda: service)
    events = []
    monkeypatch.setattr(sys.modules["main"], "_upscalers_journal", lambda *args, **kw: events.append(kw))
    asyncio.run(plugin.set_mako_game("42", {"multiplier": 3, "env": "secret-command"}))
    assert service.events == [("42", "mako_game", "started", {"multiplier": 3}),
                              ("42", "mako_game", "done", {"multiplier": 3})]
    asyncio.run(plugin.set_upscaler_launch_receipt("42", "mako", {"secret": "private"}))
    assert len(service.events) == 2
    assert "secret" not in json.dumps(events)
    assert "private" not in json.dumps(events)


def test_mako_requested_and_applied_are_distinct_from_runtime(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    class Configured(FakeMako):
        def record_games(self, owners):
            pass
        def status(self, **_):
            return {"profiles": {APPID: {"mode": "fixed", "multiplier": 2, "target_fps": 60, "max_multiplier": 3}}}
    service.mako = Configured()
    requested = {"mode": "adaptive", "target_fps": 90, "max_multiplier": 4, "env": "private-command"}
    service.record_action(APPID, "mako_game", "started", requested)
    event = service.report()["games"][0]["actions"][-1]
    assert event["requested"] == {"mode": "adaptive", "target_fps": 90, "max_multiplier": 4}
    assert event["applied_mako"] == {"enabled": True, "mode": "fixed", "multiplier": 2, "target_fps": 60, "max_multiplier": 3}
    assert service.mako_runtime(APPID)["active"] is False
    assert "private-command" not in json.dumps(service.report())


def test_support_state_has_applied_mako_without_runtime_scan(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    class Configured(FakeMako):
        def record_games(self, owners):
            pass
        def status(self, **_):
            return {"installed": True, "ready": False, "reason": "mako_unchecked",
                    "profiles": {APPID: {"enabled": True, "mode": "fixed", "multiplier": 3}},
                    "extra": "private-command"}
        def runtime(self, appid):
            raise AssertionError("support state must not scan processes")
        def report(self):
            raise AssertionError("support state must not generate a report")
    service.mako = Configured()
    snapshot = service.support_state()
    assert snapshot["mako"] == {"installed": True, "ready": False, "reason": "mako_unchecked",
                                "profiles": {APPID: {"enabled": True, "mode": "fixed", "multiplier": 3}},
                                "launcher_conf": {"valid": 0, "legacy": 0, "edited": 0, "missing": 0},
                                "hdr_option": {"profiles_hdr": 0, "configured_on_hdr_screen": 0}}
    assert "private-command" not in json.dumps(snapshot)


class StoredMako(FakeMako):
    def __init__(self):
        self.profiles = {}
    def record_games(self, owners):
        pass
    def status(self, **_):
        return {"profiles": dict(self.profiles)}
    def set_game(self, appid, name, config, exe=None, *, flatpak=False, live=None, masked=False):
        self.profiles[appid] = config
        return {"profile": config}
    def runtime(self, appid):
        return {"requested": self.profiles.get(appid), "active": False}


def test_shortcut_identity_survives_alias_but_isolates_paths(steam, fake_catalog, proc, monkeypatch, tmp_path):
    from upscalers.games import Installed
    service = _service(steam, fake_catalog, proc)
    service.mako = StoredMako()
    installed = {"111": Installed("111", "Same name", tmp_path / "one", 4, "game.exe", True, True)}
    monkeypatch.setattr(service, "_find", installed.get)
    receipt = {"version": 1, "env": [], "wrappers": {"before": [], "applied": [], "added": []}}
    service.mako_game("111", {"multiplier": 3})
    service.set_launch_receipt("111", "mako", receipt)
    key = next(iter(service.mako.profiles))
    assert key.isdecimal() and len(key) <= 20
    assert key != "111"
    installed.clear()
    installed["222"] = Installed("222", "Renamed", tmp_path / "one", 4, "game.exe", True, True)
    assert service.mako_status("222")["profiles"] == {"222": {"multiplier": 3}}
    status = service.mako.status
    monkeypatch.setattr(service.mako, "status", lambda **kwargs: {**status(**kwargs), "lossless_blocked": [key, "42"]})
    assert service.mako_status("222")["lossless_blocked"] == ["222", "42"]
    assert service.mako_runtime("222")["requested"] == {"multiplier": 3}
    assert service.get_launch_receipt("222", "mako") == receipt
    installed["333"] = Installed("333", "Renamed", tmp_path / "two", 4, "game.exe", True, True)
    assert service.mako_runtime("333")["requested"] is None
    assert service.get_launch_receipt("333", "mako") is None
    assert not service.state["games"].get("222", {}).get("launch_identity")
    service.mako_game("222", {"multiplier": 3})
    service.record_action("222", "mako_game", "done")
    assert service.state["games"]["222"]["actions"][-1]["applied_mako"]["multiplier"] == 3
    assert service._load()["games"]["222"]["launch_identity"]


def test_shortcuts_sharing_one_emulator_keep_separate_profiles(steam, fake_catalog, proc, monkeypatch, tmp_path):
    from upscalers.games import Installed
    service = _service(steam, fake_catalog, proc)
    service.mako = StoredMako()
    installed = {key: Installed(key, name, tmp_path, 4, "yuzu.exe", True, True)
                 for key, name in (("111", "Breath of the Wild"), ("222", "Tears of the Kingdom"))}
    monkeypatch.setattr(service, "_find", installed.get)
    monkeypatch.setattr("upscalers.games.find_installed", lambda home, appid, lookup=None, steam_library=None: installed.get(appid))
    receipt = {"version": 1, "env": [], "wrappers": {"before": [], "applied": [], "added": []}}
    service.mako_game("111", {"multiplier": 3})
    first = next(iter(service.mako.profiles))
    assert first != "111"
    status = service.mako_status("222")
    assert "reason" not in status and "222" not in status["profiles"]
    assert service.mako_runtime("222")["requested"] is None
    service.mako_game("222", {"multiplier": 2})
    service.set_launch_receipt("222", "mako", receipt)
    assert service.mako.profiles == {first: {"multiplier": 3}, "222": {"multiplier": 2}}
    assert service.mako_runtime("111")["requested"] == {"multiplier": 3}
    assert service.mako_runtime("222")["requested"] == {"multiplier": 2}
    assert service.get_launch_receipt("222", "mako") == receipt
    assert service.get_launch_receipt("111", "mako") is None
    installed.pop("111")
    assert service.mako_runtime("222")["requested"] == {"multiplier": 2}
    assert service._load()["games"]["222"]["launch_identity_shared"]


def test_steam_and_unresolved_receipt_keys_stay_unchanged(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    service.mako = StoredMako()
    service.mako_game(APPID, {"multiplier": 2})
    assert service.mako_status(APPID)["profiles"] == {APPID: {"multiplier": 2}}
    assert service._launch_owner(APPID) == APPID
    assert service._launch_owner("missing") == "missing"


def test_a_re_added_shortcut_keeps_its_profile_when_only_a_hint_remains(steam, fake_catalog, proc, monkeypatch, tmp_path):
    from upscalers import games
    from upscalers.games import Installed
    service = _service(steam, fake_catalog, proc)
    service.mako = StoredMako()
    live = {"111": Installed("111", "Game", tmp_path, 4, "game.exe", True, True)}
    monkeypatch.setattr(games, "find_installed", lambda home, appid, lookup=None, steam_library=None: live.get(appid))
    service.mako_game("111", {"multiplier": 3})
    key = next(iter(service.mako.profiles))
    live.clear()
    live["222"] = Installed("222", "Game", tmp_path, 4, "game.exe", True, True)
    monkeypatch.setattr(games, "from_hint", lambda appid, hint, home="": Installed("111", "Game", tmp_path, 4, "game.exe", True, True) if appid == "111" else None)
    assert service.mako_runtime("222")["requested"] == {"multiplier": 3}
    service.mako_game("222", {"multiplier": 4})
    assert service.mako.profiles == {key: {"multiplier": 4}}
    assert "launch_identity_shared" not in service.state["games"]["222"]


def test_session_runtime_carries_the_console_state_only_for_a_panel_profile(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    class Profiled(FakeMako):
        def profile_line(self, appid):
            return 4
        def console_state(self, since):
            return {"swapchain_mode": "sdr-8-bit", "hdr_exposure": "disabled", "since": since}
    service.mako = Profiled()
    assert "swapchain_mode" not in service.session_mako_runtime(APPID)
    service.session_started(APPID)
    runtime = service.session_mako_runtime(APPID)
    assert runtime["swapchain_mode"] == "sdr-8-bit" and runtime["hdr_exposure"] == "disabled"
    service.mako = FakeMako()
    assert "swapchain_mode" not in service.session_mako_runtime(APPID)


def test_relaunch_keeps_the_start_of_the_session_that_is_finishing(steam, fake_catalog, proc):
    service = _service(steam, fake_catalog, proc)
    seen = []
    class Profiled(FakeMako):
        def profile_line(self, appid):
            return 4
        def console_state(self, since):
            seen.append(since)
            return {}
    service.mako = Profiled()
    clock = iter([100.0, 200.0])
    import upscalers.service as module
    original = module.time.time
    module.time.time = lambda: next(clock)
    try:
        service.session_started(APPID)
        service.session_started(APPID)
    finally:
        module.time.time = original
    service.session_mako_runtime(APPID)
    service.session_mako_runtime(APPID)
    assert seen == [100.0, 200.0]


def test_a_shortcut_moved_from_lossless_to_mako_keeps_its_cover_label(steam, fake_catalog, proc, monkeypatch, tmp_path):
    # PDC-4NK2 (#1937): the cover is matched by the shortcut's own id, but Mako keys the profile by launch identity.
    from upscalers.games import Installed
    service = _service(steam, fake_catalog, proc)
    live = "3675722964"
    game = Installed(live, "Assassin's Creed Syndicate", tmp_path / "acs", 4, "ACS.exe", True, True)
    monkeypatch.setattr(service, "_find", lambda appid: game if appid == live else None)
    monkeypatch.setattr(service.lsfg, "status", lambda: {"profiles": {live: {"multiplier": 2}}})
    assert service.overview()["engines"] == {live: {"lossless": {"multiplier": 2}}}

    monkeypatch.setattr(service.lsfg, "status", lambda: {"profiles": {}})
    key = service._launch_owner(live, mako_profile=True)
    assert key != live
    saved = {"enabled": True, "engine": 5, "lsfg4": True, "mode": "adaptive", "multiplier": 2, "live": live}
    service.mako.manifest_path.parent.mkdir(parents=True, exist_ok=True)
    service.mako.manifest_path.write_text(json.dumps({"schema": 1, "files": {}, "profiles": {key: saved}}))
    assert service.overview()["engines"] == {live: {"lossless": {"multiplier": None, "generation": 4}}}


@pytest.mark.parametrize("mode,shown", [("fixed", 4), ("adaptive", None)])
def test_the_fixed_multiplier_is_not_announced_when_mako_follows_a_target_fps(steam, fake_catalog, proc, mode, shown):
    # PDC-3KJE (#1986): ×4 left over from fixed mode, ×3 as the ceiling and ×2 really running.
    service = _service(steam, fake_catalog, proc)
    saved = {"enabled": True, "engine": 5, "lsfg4": False, "mode": mode, "multiplier": 4, "target_fps": 120,
             "max_multiplier": 3, "live": APPID}
    service.mako.manifest_path.parent.mkdir(parents=True, exist_ok=True)
    service.mako.manifest_path.write_text(json.dumps({"schema": 1, "files": {}, "profiles": {APPID: saved}}))
    assert service.overview()["engines"][APPID]["mako"]["multiplier"] == shown


def test_a_shortcut_whose_game_moved_keeps_its_profile_and_receipt(steam, fake_catalog, proc, monkeypatch, tmp_path):
    from upscalers import games
    from upscalers.games import Installed
    service = _service(steam, fake_catalog, proc)
    service.mako = StoredMako()
    installed = {"111": Installed("111", "Game", tmp_path / "A", 4, "game.exe", True, True)}
    monkeypatch.setattr(service, "_find", installed.get)
    monkeypatch.setattr(games, "find_installed", lambda home, appid, lookup=None, steam_library=None: installed.get(appid))
    receipt = {"version": 1, "env": [], "wrappers": {"before": [], "applied": [], "added": []}}
    service.mako_game("111", {"multiplier": 3})
    service.set_launch_receipt("111", "generator", receipt)
    installed["111"] = Installed("111", "Game", tmp_path / "B", 4, "game.exe", True, True)
    assert service.mako_runtime("111")["requested"] == {"multiplier": 3}
    assert service.get_launch_receipt("111", "generator") == receipt
    service.mako_game("111", {"multiplier": 4})
    assert list(service.mako.profiles.values()) == [{"multiplier": 4}]
    # Another shortcut now where the first one was has its own.
    installed["222"] = Installed("222", "Other", tmp_path / "A", 4, "game.exe", True, True)
    assert service.mako_runtime("222")["requested"] is None and service.get_launch_receipt("222", "generator") is None


def test_shortcuts_on_one_launcher_stay_apart_when_it_moves(steam, fake_catalog, proc, monkeypatch, tmp_path):
    from upscalers import games
    from upscalers.games import Installed
    service = _service(steam, fake_catalog, proc)
    service.mako = StoredMako()
    installed = {}
    monkeypatch.setattr(service, "_find", installed.get)
    monkeypatch.setattr(games, "find_installed", lambda home, appid, lookup=None, steam_library=None: installed.get(appid))
    for folder in ("A", "B"):
        for appid in ("111", "222", "333"):
            installed[appid] = Installed(appid, appid, tmp_path / folder, 4, "emulator", True, True)
        if folder == "A":
            for multiplier, appid in enumerate(installed, 2):
                service.mako_game(appid, {"multiplier": multiplier})
    service.mako_game("111", {"multiplier": 2})
    assert [service.mako_runtime(appid)["requested"] for appid in installed] == [{"multiplier": 2}, {"multiplier": 3}, {"multiplier": 4}]


def test_mako5_launch_options_follow_whether_mesa_disguises_the_gpu(steam, fake_catalog, proc, monkeypatch):
    service = _service(steam, fake_catalog, proc)
    exe = service._mako_exe(APPID, service._find(APPID))[0].replace("\\", "/").rpartition("/")[2].casefold()
    service.mako = FakeMako()
    service.mako.unbridged = lambda: []
    service.mako.generating5 = lambda: [APPID]
    written = {"MAKO_PROFILE": f"pdc-{APPID}"}
    monkeypatch.setattr(service, "_launch_receipt", lambda appid, owner: ({}, written))
    monkeypatch.setattr(mako, "masked_games", lambda: frozenset({exe}))
    status = {"broken": [], "profile_games": {APPID: APPID}}
    service.gpu = "rdna3"
    assert service._mako_broken(status) == []
    service.gpu, service._mesa_masked = "intel", None
    # Until Steam has the option, saving the profile is not enough.
    service.mako_game(APPID, {"multiplier": 2})
    assert service.mako.masked is True and service._mako_broken(status) == [APPID]
    written["force_vk_vendor"] = "-1"
    assert service._mako_broken(status) == []
    # Mesa no longer hides it from any game.
    service._mesa_masked = frozenset()
    service.mako_game(APPID, {"multiplier": 2})
    assert service._mako_broken(status) == [APPID]


def test_an_executable_chosen_while_mako_is_checked_does_not_keep_the_other_answer(steam, fake_catalog, proc, monkeypatch):
    service = _service(steam, fake_catalog, proc)
    service.gpu, service.mako = "intel", FakeMako()
    service.mako.unbridged = lambda: []
    service.mako.generating5 = lambda: [APPID]
    monkeypatch.setattr(service, "_launch_receipt", lambda appid, owner: ({}, {"MAKO_PROFILE": f"pdc-{APPID}"}))
    entry = service._game_state(APPID)

    def chosen_meanwhile(appid, installed):
        masked = entry.get("exe") is None
        entry["exe"] = "other.exe"
        return "", masked

    monkeypatch.setattr(service, "_mako_exe", chosen_meanwhile)
    status = {"broken": [], "profile_games": {APPID: APPID}}
    service._mako_broken(status)
    assert service._mako_broken(status) == []
