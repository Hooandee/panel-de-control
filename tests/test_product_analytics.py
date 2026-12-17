import asyncio
import json
import sys
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

import product_analytics as analytics
from settings_store import SettingsStore


@pytest.mark.parametrize("version", [{"label": "private"}, "0.1.1-private", "9" * 100])
def test_invalid_version_never_reaches_profile_or_event(tmp_path, version):
    send = AsyncMock()
    client = analytics.Analytics(tmp_path, send, running_version=version)
    asyncio.run(client.deliver([["section_viewed", "home", 0]], 1700000000))
    props = send.await_args.args[0][0]["properties"]
    assert props["app_version"] == props["$set"]["app_version"] == "unknown"


def test_system_context_uses_only_known_distro_and_numeric_release(tmp_path, monkeypatch):
    import osinfo

    release = {"ID": "steamos", "VERSION_ID": "3.8.16", "BUILD_ID": "20260716.1", "PRETTY_NAME": "private"}
    monkeypatch.setattr(osinfo, "_parse_os_release", lambda: release)
    send = AsyncMock()
    for known in (True, False):
        client = analytics.Analytics(tmp_path, send, device="legion_go_s")
        asyncio.run(client.deliver([["game_context", "entered", 0], ["game_context", "private", 0]], 1700000000))
        batch = send.await_args.args[0]
        assert len(batch) == 1 and "private" not in json.dumps(batch)
        p = batch[0]["properties"]
        for data in (p, p["$set"]):
            assert data["os_name"] == ("SteamOS" if known else "Linux")
            assert data["os_version"] == ("3.8.16" if known else None)
            assert data["os_build"] == ("20260716.1" if known else None)
        release.update(ID="private", VERSION_ID="private", BUILD_ID="private")


@pytest.mark.parametrize("saved", [None, "{}", "{broken"])
def test_clean_start_requires_absent_settings_and_no_existing_identity(tmp_path, saved):
    path = tmp_path / "state.json"
    if saved is not None:
        path.write_text(saved)
    store = SettingsStore(path)
    store.load({})
    analytics.report_reference(str(tmp_path))
    send = AsyncMock()
    for attempt in range(2):
        client = analytics.Analytics(tmp_path, send, first_start=store.missing_at_load)
        asyncio.run(client.deliver([["section_viewed", "home", 0]], 1700000000))
        properties = send.await_args.args[0][0]["properties"]
        if saved is None and attempt == 0:
            assert properties["install_kind"] == "clean_start"
            assert properties["install_month"] == "2023-11"
            asyncio.run(client.deliver([["section_viewed", "power", 0]], 1700001800))
            assert "install_kind" not in send.await_args.args[0][0]["properties"]
        else:
            assert "install_kind" not in properties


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


def test_feature_results_and_dialogs_never_export_free_text(tmp_path):
    send = AsyncMock()
    client = analytics.Analytics(tmp_path, send)
    asyncio.run(client.deliver([
        ["dialog_opened", "auto_tdp_notice", 0], ["dialog_opened", "private", 0],
        ["feature_result", "set_auto_tdp:enable_confirmed", 0], ["feature_result", "set_active_cores:mismatch", 0],
        ["feature_result", "fsr4_fg:ge_conflict", 0], ["feature_result", "fsr4_fg:private", 0],
        ["feature_result", "private:confirmed", 0], ["feature_result", "set_current_game:returned", 0],
    ], 1700000000))
    dialog, *results = [e["properties"] for e in send.await_args.args[0]]
    assert dialog["dialog"] == "auto_tdp_notice"
    assert [(p["feature"], p["outcome"]) for p in results] == [
        ("set_auto_tdp", "enable_confirmed"), ("set_active_cores", "mismatch"), ("fsr4_fg", "ge_conflict"),
    ]


def test_diagnostics_export_only_bounded_details(tmp_path):
    send = AsyncMock()
    client = analytics.Analytics(tmp_path, send)
    asyncio.run(client.deliver([
        ["product_issue", "frontend:type_error", 0],
        ["slow_operation", "themes:reset:late:15s", 0],
        ["product_issue", "frontend:private", 0],
        ["slow_operation", "themes:private:late:15s", 0],
        ["section_viewed", "home:type_error", 0],
    ], 1700000000))
    issue, slow = [e["properties"] for e in send.await_args.args[0]]
    assert (issue["issue_area"], issue["issue_code"]) == ("frontend", "type_error")
    assert (slow["issue_area"], slow["operation"], slow["outcome"], slow["duration_bucket"]) == (
        "themes", "reset", "late", "15s"
    )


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


def test_lab_cannot_overwrite_production_profile_but_reports_keep_the_same_reference(tmp_path, monkeypatch):
    send = AsyncMock()
    for mode in ("1", "0", "1"):
        monkeypatch.setenv("PDC_ANALYTICS_TEST", mode)
        client = analytics.Analytics(tmp_path, send)
        asyncio.run(client.deliver([["section_viewed", "home", 0]], 1700000000))
    lab, production, again = [call.args[0][0]["properties"] for call in send.await_args_list]
    assert lab["distinct_id"] == again["distinct_id"] != production["distinct_id"]
    assert lab["support_ref"] == production["support_ref"] == analytics.report_reference(str(tmp_path))


def test_staged_files_are_not_an_observed_upgrade_until_restart(tmp_path, monkeypatch):
    send = AsyncMock()
    monkeypatch.setattr(analytics, "read_version", lambda: "0.111.1")
    for running in ("0.111.0", "0.111.1"):
        client = analytics.Analytics(tmp_path, send, running_version=running)
        asyncio.run(client.deliver([["section_viewed", "home", 0]], 1700000000))
    before, after = [call.args[0][0]["properties"] for call in send.await_args_list]
    assert before["app_version"] == "0.111.0" and after["app_version"] == "0.111.1"
    assert before["support_ref"] == after["support_ref"]


def test_navigation_counts_transitions_across_batches_not_remounts(tmp_path):
    send = AsyncMock()
    client = analytics.Analytics(tmp_path, send)
    home = ["section_viewed", "home", 0]
    asyncio.run(client.deliver([home, home], 1700000000))
    asyncio.run(client.deliver([home], 1700000030))
    send.assert_awaited_once()
    asyncio.run(client.deliver([["health_signal", "loop_recovered", 0], home,
                                ["section_viewed", "power", 0], home, ["section_viewed", "themes", 0]], 1700000040))
    assert [e["properties"]["section"] for call in send.await_args_list for e in call.args[0]
            if e["event"] == "section_viewed"] == ["home", "power", "home", "themes"]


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


def test_stalled_dns_is_cancelled_with_delivery_without_executor(monkeypatch, tmp_path):
    async def exercise():
        accepted = asyncio.Event()
        closed = asyncio.Event()

        async def stall(reader, writer):
            await reader.readuntil(b"\0")
            accepted.set()
            await reader.read()
            writer.close()
            closed.set()

        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(analytics, "RESOLVE_SOCKET", "dns.sock")
        server = await asyncio.start_unix_server(stall, path="dns.sock")
        async with server:
            client = analytics.start(str(tmp_path), "phc_test")
            loop = asyncio.get_running_loop()
            monkeypatch.setattr(loop, "getaddrinfo", AsyncMock(side_effect=AssertionError("blocking DNS")))
            delivery = asyncio.create_task(client.deliver([["section_viewed", "power", 0]], 1700000000))
            await asyncio.wait_for(accepted.wait(), 1)
            delivery.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(delivery, 1)
            await asyncio.wait_for(closed.wait(), 1)

    asyncio.run(exercise())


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
