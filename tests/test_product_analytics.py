import asyncio
import json
import time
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


def test_feature_measurements_are_bounded_and_keep_repeated_changes(tmp_path):
    send = AsyncMock()
    client = analytics.Analytics(tmp_path, send)
    sample = {"previous": 12, "requested": 15, "observed": 14, "duration_ms": 8, "tdp_reason": "stale-generation"}
    asyncio.run(client.deliver([
        ["feature_result", "set_tdp_watts:mismatch", 5, sample],
        ["feature_result", "set_tdp_watts:mismatch", 0, sample],
        ["feature_result", "set_tdp_watts:confirmed", 0,
         {"previous": True, "observed": 151, "requested": "private", "duration_ms": -1, "tdp_reason": "private"}],
        ["feature_result", "set_cpu_boost:enable_confirmed", 0,
         {"requested": True, "previous": False, "observed": 1, "path": "private"}],
        ["feature_result", "set_audio_profile:returned", 0, {"previous": 1, "observed": 3}],
        ["feature_result", "fsr4_fg:ge_conflict", 0, {"observed": 12, "duration_ms": 15}],
    ], 1700000000))
    changes = [e["properties"] for e in send.await_args.args[0]]
    filtered = [{k: p[k] for k in sample if k in p} for p in changes]
    assert filtered == [sample, sample, {}, {"requested": True, "previous": False}, {"duration_ms": 15}]
    assert "private" not in json.dumps(changes)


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
            delivery = asyncio.create_task(client.sender.send([{"event": "telemetry_batch"}]))
            await asyncio.wait_for(accepted.wait(), 1)
            delivery.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(delivery, 1)
            await asyncio.wait_for(closed.wait(), 1)

    asyncio.run(exercise())


@pytest.mark.parametrize("status", [307, 400, 401, 403, 413, 422, 429, 500, 503])
def test_transport_quarantines_only_payload_rejections(monkeypatch, tmp_path, status):
    http = MagicMock()
    session = http.ClientSession.return_value.__aenter__.return_value
    session.post = MagicMock()
    session.post.return_value.__aenter__.return_value.status = status
    monkeypatch.setitem(sys.modules, "aiohttp", http)
    monkeypatch.setattr(analytics, "ssl_context", lambda: None)
    client = analytics.start(str(tmp_path), "phc_test")
    with pytest.raises(OSError) as error:
        asyncio.run(client.sender.send([{"event": "telemetry_batch"}]))
    assert isinstance(error.value, analytics.BatchRejected) == (status in {400, 413, 422})
    assert session.post.call_args.args == ("https://eu.i.posthog.com/batch/",)
    assert session.post.call_args.kwargs["allow_redirects"] is False
    assert session.post.call_args.kwargs["headers"]["Content-Type"] == "application/json"
    assert json.loads(session.post.call_args.kwargs["data"])["batch"][0]["event"] == "telemetry_batch"


def test_slow_preparation_does_not_block_loop(tmp_path, monkeypatch):
    import threading

    async def exercise():
        loop = asyncio.get_running_loop()
        client = analytics.Analytics(tmp_path, AsyncMock())
        prepare = client._prepare
        entered = asyncio.Event()
        release = threading.Event()

        def delayed(*args):
            loop.call_soon_threadsafe(entered.set)
            assert release.wait(2)
            return prepare(*args)

        monkeypatch.setattr(client, "_prepare", delayed)
        task = asyncio.create_task(client.deliver([["section_viewed", "home", 0]], 1700000000))
        try:
            await asyncio.wait_for(entered.wait(), 1)
            assert not task.done()
        finally:
            release.set()
        await task

    asyncio.run(exercise())


@pytest.mark.parametrize("target,key,value", [
    (None, None, None),
    ("batch", "extra", "private"),
    ("batch", "timestamp", "private"),
    ("common", "extra", "private"),
    ("common", "distinct_id", "private"),
    ("common", "support_ref", "private"),
    ("common", "$session_id", "private"),
    ("common", "$geoip_disable", 1),
    ("common", "$process_person_profile", False),
    ("common", "$ip", "private"),
    ("common", "os_build", "private"),
    ("common", "active_theme_versions", ["hooandee-bubble@private"]),
    ("profile", "extra", "private"),
    ("profile", "name", "private"),
    ("profile", "app_version", "9.8.7"),
    ("action", "extra", "private"),
    ("action", "event", "private"),
    ("feature", "feature", "private"),
    ("feature", "requested", True),
    ("feature", "duration_ms", 120001),
    ("feature", "install_month", "2023-13"),
    ("feature", "themes_observed_at", "2023-02-31T12:00:00+00:00"),
    ("slow", "operation", "private"),
    ("issue", "issue_code", "private"),
    ("issue", "extra", "private"),
])
def test_recover_sealed_contract_after_upgrade(tmp_path, monkeypatch, target, key, value):
    import time

    now = time.time()
    client = analytics.start(str(tmp_path), "", themes=tmp_path, running_version="1.2.3", first_start=True)
    monkeypatch.setattr(client.sender, "wake", MagicMock())
    asyncio.run(client.deliver([["feature_result", "set_tdp_watts:confirmed", 0, {"requested": 15}]], now))
    asyncio.run(client.deliver([
        ["slow_operation", "themes:reset:late:15s", 0],
        ["product_issue", "frontend:type_error", 0],
    ], now))
    client.close()
    path, = client.sender.queue.path.glob("*.jsonl")
    header, action, slow, issue = map(json.loads, path.read_text().splitlines())
    batch = header["batch"]
    common = batch["properties"]
    if target:
        fields = {"batch": batch, "common": common, "profile": common["$set"], "action": action,
                  "feature": action["properties"], "slow": slow["properties"], "issue": issue["properties"]}
        fields[target][key] = value
        path.write_text("".join(json.dumps(line) + "\n" for line in (header, action, slow, issue)))

    resumed = analytics.start(str(tmp_path), "", running_version="2.0.0")
    recovered = resumed.sender.queue.peek(now + 1)
    if target:
        assert recovered is None
        assert not path.exists()
    else:
        common["timeline"] = [action, slow, issue]
        assert recovered == batch
    resumed.close()


def test_tampered_active_context_never_reused(tmp_path, monkeypatch):
    import time

    client = analytics.start(str(tmp_path), "")
    monkeypatch.setattr(client.sender, "wake", MagicMock())
    now = time.time()
    asyncio.run(client.deliver([["section_viewed", "home", 0]], now))
    path = client.sender.queue.active
    header, action = map(json.loads, path.read_text().splitlines())
    header["batch"]["properties"]["$set"]["extra"] = "private"
    path.write_text(json.dumps(header) + "\n" + json.dumps(action) + "\n")
    asyncio.run(client.deliver([["section_viewed", "power", 0]], now + 1))
    recovered = client.sender.queue.peek(now + 901)
    assert recovered["properties"]["event_count"] == 1
    assert recovered["properties"]["timeline"][0]["properties"] == {"section": "power"}
    assert "$set" not in recovered["properties"]
    client.close()


def test_first_events_after_start_share_one_batch_with_the_active_theme(tmp_path, monkeypatch):
    themes = {"installed_themes": ["hooandee-duo"], "active_themes": ["hooandee-duo"],
              "active_theme_versions": ["hooandee-duo@0.10.0"], "themes_observed_at": "2026-12-24T17:57:05+00:00"}
    monkeypatch.setattr(analytics, "_theme_context", lambda *_: dict(themes))

    async def exercise():
        now = time.time()
        client = analytics.start(str(tmp_path), "", tmp_path)
        client.sender.send = AsyncMock()
        await client.deliver([["theme_area_used", "duo:home", 9000], ["theme_area_used", "duo:friends", 0]], now)
        await client.sender.task
        client.sender.send.assert_not_awaited()
        batch, _ = client.sender.queue.next_delivery(now + 901)
        assert batch["properties"]["active_theme_versions"] == ["hooandee-duo@0.10.0"]
        assert [a["properties"]["theme_area"] for a in batch["properties"]["timeline"]] == ["duo:home", "duo:friends"]
        client.close()

    asyncio.run(exercise())


def test_buffered_delivery_is_filtered_and_recovers_after_restart(tmp_path, monkeypatch):
    import analytics_queue

    async def exercise():
        now = 1700000000
        clock = MagicMock()
        clock.time.return_value = now
        monkeypatch.setattr(analytics_queue, "time", clock)
        client = analytics.start(str(tmp_path), "")
        client.sender.send = AsyncMock()
        await client.deliver([["section_viewed", "power", 0], ["section_viewed", "private", 0]], now)
        await client.sender.task
        client.sender.send.assert_not_awaited()
        assert client.last_delivery is None
        client.close()

        clock.time.return_value += 901
        resumed = analytics.start(str(tmp_path), "")
        resumed.sender.send = AsyncMock(side_effect=OSError())
        resumed.sender.wake()
        await resumed.sender.task
        failed = resumed.sender.send.await_args.args[0]
        assert resumed.last_delivery is None
        clock.time.return_value += 61
        resumed.sender.send = AsyncMock()
        resumed.sender.wake()
        await resumed.sender.task
        resumed.sender.send.assert_awaited_once_with(failed)
        assert resumed.last_delivery is not None
        props = failed[0]["properties"]
        assert props["event_count"] == 1
        assert props["timeline"][0]["properties"]["section"] == "power"
        assert resumed.sender.queue.peek(clock.time()) is None
        resumed.close()

    asyncio.run(exercise())


@pytest.mark.parametrize("key", ("generic", "generic_arm", "desktop_pc"))
def test_unknown_machines_are_counted_by_kind_instead_of_as_other(tmp_path, key):
    client = analytics.Analytics(tmp_path, None, device=key)
    assert client._properties["device_profile"] == key
