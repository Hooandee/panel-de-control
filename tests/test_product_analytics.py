import json
import queue
import threading
import uuid
from pathlib import Path
from unittest.mock import Mock

import pytest
import product_analytics as analytics
from product_analytics import Analytics


def test_disabled_without_both_opt_in_and_project_token(monkeypatch, tmp_path):
    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", "phc_test")
    monkeypatch.delenv("PDC_ANALYTICS_OPT_IN", raising=False)
    assert analytics.start(str(tmp_path)) is None
    monkeypatch.setenv("PDC_ANALYTICS_OPT_IN", "1")
    monkeypatch.setenv("PDC_POSTHOG_PROJECT_TOKEN", "phx_personal")
    assert analytics.start(str(tmp_path)) is None
    assert not list(tmp_path.iterdir())


def test_export_contract_and_install_identity(tmp_path):
    contract = json.loads((Path(__file__).parents[1] / "shared/contracts/analytics/v1.json").read_text())
    batches = queue.Queue()
    identities = []
    sessions = []
    for _ in range(2):
        client = Analytics(tmp_path, "phc_test", batches.put, interval=0.01)
        try:
            client.record([
                ["section_viewed", "view:private"], ["theme_viewed", "hooandee-private"],
                ["theme_viewed", "hooandee-duo", "private"], ["private", "home"], [None, {}],
                ["section_viewed", "themes"], ["theme_viewed", "hooandee-duo"],
            ])
            batch = batches.get(timeout=2)["batch"]
            assert [event["event"] for event in batch] == ["section_viewed", "theme_viewed"]
            assert "private" not in json.dumps(batch)
            assert len({event["uuid"] for event in batch}) == 2
            first, second = [event["properties"] for event in batch]
            assert first["distinct_id"] == second["distinct_id"]
            assert first["$session_id"] == second["$session_id"]
            assert first["$process_person_profile"] is False
            assert first["$geoip_disable"] is True
            assert first["schema_version"] == contract["schema_version"]
            identities.append(uuid.UUID(first["distinct_id"]))
            sessions.append(uuid.UUID(first["$session_id"]))
        finally:
            client.close()
    assert identities[0] == identities[1] and identities[0].version == 4
    assert sessions[0] != sessions[1] and sessions[0].version == 7


def test_transport_posts_json_to_eu_and_rejects_redirects(monkeypatch):
    connection = Mock()
    connection.getresponse.return_value.status = 307
    connect = Mock(return_value=connection)
    monkeypatch.setattr(analytics.http.client, "HTTPSConnection", connect)
    monkeypatch.setattr(analytics, "ssl_context", lambda: None)
    payload = {"api_key": "phc_test", "batch": [{"event": "section_viewed"}]}
    with pytest.raises(OSError):
        analytics._send(payload)
    assert connect.call_args.args == ("eu.i.posthog.com",)
    method, route, body, headers = connection.request.call_args.args
    assert (method, route) == ("POST", "/batch/")
    assert headers["Content-Type"] == "application/json"
    assert json.loads(body) == payload
    connection.close.assert_called_once()


def test_close_drops_pending_batch(tmp_path):
    sent = threading.Event()
    client = Analytics(tmp_path, "phc_test", lambda _: sent.set(), interval=0.05)
    client.record([["section_viewed", "themes"]])
    client.close()
    assert not sent.wait(0.15)


def test_stalled_transport_never_blocks_producer_or_shutdown(tmp_path):
    entered = threading.Event()
    release = threading.Event()
    done = threading.Event()

    def blocked(payload):
        entered.set()
        release.wait(5)

    client = Analytics(tmp_path, "phc_test", blocked, interval=0)
    client.record([["section_viewed", "power"]])
    assert entered.wait(2)

    def interact():
        for _ in range(500):
            client.record([["section_viewed", "fans"]])
        client.close()
        done.set()

    try:
        threading.Thread(target=interact, daemon=True).start()
        assert done.wait(1)
    finally:
        release.set()
