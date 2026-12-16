import asyncio
import json
import sys
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

import product_analytics as analytics


def test_disabled_without_both_opt_in_and_project_token(monkeypatch, tmp_path):
    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", "phc_test")
    monkeypatch.delenv("PDC_ANALYTICS_OPT_IN", raising=False)
    assert analytics.start(str(tmp_path)) is None
    monkeypatch.setenv("PDC_ANALYTICS_OPT_IN", "1")
    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", "phx_personal")
    assert analytics.start(str(tmp_path)) is None
    assert not list(tmp_path.iterdir())


def test_export_contract_and_install_identity(tmp_path):
    send = AsyncMock()
    identities = []
    sessions = []
    for _ in range(2):
        client = analytics.Analytics(tmp_path, send)
        asyncio.run(client.deliver([
            ["section_viewed", "view:private", 0], ["theme_viewed", "hooandee-private", 0],
            ["theme_viewed", "hooandee-duo", "private"], ["private", "home", 0], [None, {}],
            ["section_viewed", "themes", 2000], ["theme_viewed", "hooandee-duo", 1000],
        ], 1700000000))
        batch = send.await_args.args[0]
        assert [event["event"] for event in batch] == ["section_viewed", "theme_viewed"]
        assert "private" not in json.dumps(batch)
        assert len({event["uuid"] for event in batch}) == 2
        assert batch[0]["timestamp"] < batch[1]["timestamp"]
        first, second = [event["properties"] for event in batch]
        assert first["distinct_id"] == second["distinct_id"]
        assert first["$session_id"] == second["$session_id"]
        assert first["$process_person_profile"] is False
        assert first["$geoip_disable"] is True
        identities.append(uuid.UUID(first["distinct_id"]))
        sessions.append(uuid.UUID(first["$session_id"]))
        asyncio.run(client.deliver([["section_viewed", "power", 0]], 1700001800))
        assert send.await_args.args[0][0]["properties"]["$session_id"] != first["$session_id"]
    assert identities[0] == identities[1] and identities[0].version == 4
    assert sessions[0] != sessions[1] and sessions[0].version == 7


def test_transport_posts_json_to_eu_and_rejects_redirects(monkeypatch, tmp_path):
    http = MagicMock()
    session = http.ClientSession.return_value.__aenter__.return_value
    session.post = MagicMock()
    session.post.return_value.__aenter__.return_value.status = 307
    monkeypatch.setitem(sys.modules, "aiohttp", http)
    monkeypatch.setattr(analytics, "ssl_context", lambda: None)
    monkeypatch.setenv("PDC_ANALYTICS_OPT_IN", "1")
    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", "phc_test")
    client = analytics.start(str(tmp_path))
    with pytest.raises(OSError):
        asyncio.run(client.deliver([["section_viewed", "power", 0]], 1700000000))
    assert session.post.call_args.args == ("https://eu.i.posthog.com/batch/",)
    assert session.post.call_args.kwargs["allow_redirects"] is False
    assert session.post.call_args.kwargs["json"]["batch"][0]["properties"]["section"] == "power"
