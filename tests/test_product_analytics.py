import asyncio
import json
import sys
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

import product_analytics as analytics


def test_health_signals_distinguish_runtime_evidence_from_user_visible_outcomes():
    from upscalers.game_session import runtime_signal

    record = {"start": "launch", "ended_by": "game_stopped", "outcome": "normal",
              "injections": {"mako": {"spatial": False, "fg": True}},
              "mako_runtime": {"observed": False, "active": None, "rejections": {"writer_unlocked": 1},
                               "last_run": {"active": True, "error": False, "writer_lock": "released"}}}
    assert runtime_signal(record) == "mako_unobserved"
    assert runtime_signal({**record, "ended_by": "plugin_unload"}) is None
    assert runtime_signal({**record, "injections": {}}) is None
    assert runtime_signal({**record, "mako_runtime": {"observed": True, "active": True}}) == "mako_active"
    short = {**record, "outcome": "short", "process": [{"names": ["game"]}]}
    assert runtime_signal(short) == "scaler_short_session"
    assert runtime_signal({**short, "mako_runtime": {"observed": True, "error": "mako_runtime_error"}}) == "mako_error"
    assert runtime_signal({**record, "injections": {"lossless": {"multiplier": 2}},
                           "lsfg_log": {"status": "observed", "profile_selected": False}}) == "lsfg_profile_unseen"


def test_gpu_clock_needs_two_loaded_samples_from_same_game():
    from journal_context import StateWatcher

    state = StateWatcher()
    sample = {"game": "1", "tdp_w": 20, "set_w": 20, "control": "in_sync", "w": 24, "gpu_busy": 100}
    assert state.gpu_signal(sample) is None
    assert state.gpu_signal(dict(sample, gpu_mhz=400)) is None
    loaded = dict(sample, game="2", gpu_mhz=400)
    assert state.gpu_signal(loaded) is None
    assert state.gpu_signal(loaded) == "gpu_low_clock_busy"
    assert state.gpu_signal(loaded) is None
    assert state.gpu_signal(dict(loaded, gpu_busy=10)) is None
    assert state.gpu_signal(dict(loaded, gpu_mhz=1200)) == "gpu_clock_recovered"


@pytest.mark.parametrize("partial", ["", '"abc123', "00000000-0000-0000-0000-000000000000"])
def test_recovers_interrupted_identity_without_following_symlinks(tmp_path, partial):
    path = tmp_path / "analytics-id"
    path.write_text(partial)
    identity = analytics._identity(tmp_path)
    assert uuid.UUID(identity).version == 4
    assert analytics._identity(tmp_path) == identity
    path.rename(tmp_path / "saved")
    path.symlink_to(tmp_path / "saved")
    with pytest.raises(OSError):
        analytics._identity(tmp_path)


def test_export_contract(tmp_path):
    send = AsyncMock()
    client = analytics.Analytics(tmp_path, send)
    asyncio.run(client.deliver([
        ["section_viewed", "view:private", 0], ["theme_viewed", "hooandee-private", 0],
        ["theme_viewed", "hooandee-duo", "private"], ["private", "home", 0], [None, {}],
        ["theme_viewed", "power", 0], ["section_viewed", "hooandee-duo", 0],
        ["section_viewed", "themes", 2000], ["theme_viewed", "hooandee-duo", 1000],
    ], 1700000000))
    batch = send.await_args.args[0]
    assert [event["event"] for event in batch] == ["section_viewed", "theme_viewed"]
    assert "private" not in json.dumps(batch)
    assert batch[0]["uuid"] != batch[1]["uuid"]
    assert batch[0]["timestamp"] < batch[1]["timestamp"]
    first, second = [event["properties"] for event in batch]
    assert first["section"] == "themes" and second["theme"] == "hooandee-duo"
    assert first["distinct_id"] == second["distinct_id"]
    assert first["$session_id"] == second["$session_id"]
    assert first["$process_person_profile"] is True
    assert second["$set"]["support_ref"] == client.support_ref
    assert second["$set"]["name"] == f"Linux · {client.support_ref[4:12]}"
    assert "section" not in second["$set"]
    assert first["$geoip_disable"] is True


def test_staged_files_are_not_an_observed_upgrade_until_restart(tmp_path, monkeypatch):
    send = AsyncMock()
    monkeypatch.setattr(analytics, "read_version", lambda: "0.111.1")
    for running in ("0.111.0", "0.111.1"):
        client = analytics.Analytics(tmp_path, send, running_version=running)
        asyncio.run(client.deliver([["section_viewed", "home", 0]], 1700000000))
    before, after = [call.args[0][0]["properties"] for call in send.await_args_list]
    assert before["app_version"] == "0.111.0" and after["app_version"] == "0.111.1"
    assert before["support_ref"] == after["support_ref"]


def test_installation_survives_idle_and_restart_but_sessions_rotate(tmp_path):
    send = AsyncMock()
    client = analytics.Analytics(tmp_path, send)
    events = [["section_viewed", "power", 0]]
    asyncio.run(client.deliver(events, 1700000000))
    asyncio.run(client.deliver(events, 1700001800))
    asyncio.run(analytics.Analytics(tmp_path, send).deliver(events, 1700001801))
    properties = [call.args[0][0]["properties"] for call in send.await_args_list]
    assert len({item["distinct_id"] for item in properties}) == 1
    sessions = {uuid.UUID(item["$session_id"]) for item in properties}
    assert len(sessions) == 3 and all(session.version == 7 for session in sessions)


def test_transport_posts_json_to_eu_and_rejects_redirects(monkeypatch, tmp_path):
    http = MagicMock()
    session = http.ClientSession.return_value.__aenter__.return_value
    session.post = MagicMock()
    session.post.return_value.__aenter__.return_value.status = 307
    monkeypatch.setitem(sys.modules, "aiohttp", http)
    monkeypatch.setattr(analytics, "ssl_context", lambda: None)
    client = analytics.start(str(tmp_path), "phc_test")
    with pytest.raises(OSError):
        asyncio.run(client.deliver([["section_viewed", "power", 0]], 1700000000))
    assert session.post.call_args.args == ("https://eu.i.posthog.com/batch/",)
    assert session.post.call_args.kwargs["allow_redirects"] is False
    assert session.post.call_args.kwargs["json"]["batch"][0]["properties"]["section"] == "power"
