import base64
import json
from contextlib import contextmanager

from jeepney.low_level import HeaderFields

import pytest

from accessories.jsaux_eink import bluez, protocol
from accessories.jsaux_eink.prefs import Prefs
from accessories.jsaux_eink.runtime import Runtime
from accessories.jsaux_eink.service import EInkService, frame_digest
from accessories.jsaux_eink.session import LinkError, Session

# Captured from the panel on a Steam Machine.
ADVERT = bytes.fromhex("710720 38c1a4 91000100028801e0006c5a19".replace(" ", ""))
INFO_REPLY = bytes.fromhex("91000100028801e0006c5a19")


def info_reply(battery: int = 90) -> bytes:
    """The answer to an info query, with the charge the panel claims over the link."""
    raw = bytearray(INFO_REPLY)
    raw[-2] = battery
    return bytes(raw)
DEVICE = "/org/bluez/hci0/dev_A4_C1_38_20_07_71"
FRAME = bytes(protocol.FRAME_BYTES)


def test_the_advert_carries_geometry_and_battery_without_connecting():
    info = protocol.info_from_advert(ADVERT)
    assert (info.width, info.height, info.packet_size, info.battery, info.dual) == (648, 480, 108, 90, False)
    assert info.is_panel()


@pytest.mark.parametrize("frame", [
    bytes([0xAC, 0x04, 0x00, 0xCA]),          # chip firmware OTA
    bytes([0xAC, 0x01, 0xCA]),
    bytes([0x00, 0x02, 0x00, 0xCA]),
    bytes([0xAC, 0x00, 0x02, 0x00]),
])
def test_only_the_two_documented_commands_reach_the_radio(frame):
    with pytest.raises(protocol.ProtocolError):
        protocol.check_outgoing(frame)


class FakeGatt:
    def __init__(self, info=INFO_REPLY, acks=None, on_query=None):
        self.writes: list[tuple[bytes, bool]] = []
        self.queue: list[bytes] = []
        self.info, self.acks = info, acks
        # What happens on the machine while the panel is being asked about itself.
        self.on_query = on_query

    def write(self, data, response):
        self.writes.append((bytes(data), response))
        if data[1] == protocol.CMD_QUERY_INFO and self.info is not None:
            if self.on_query is not None:
                self.on_query(self)
            self.queue.append(self.info)
        elif data[1] == protocol.CMD_SEND_DATA and self.acks is not None:
            self.queue.append(self.acks)

    def notification(self, timeout):
        return self.queue.pop(0) if self.queue else None

    def drain(self):
        self.queue.clear()


def test_fast_transfer_queries_first_then_syncs_every_twenty_packets():
    gatt = FakeGatt()
    sent = Session(gatt, clock=lambda: 0.0).send_frame(FRAME, fast=True)
    assert gatt.writes[0] == (protocol.query_info_command(), True)
    data = gatt.writes[1:]
    assert sent.packets == len(data) == 360
    assert [i for i, (_, response) in enumerate(data) if response] == [*range(19, 360, 20)]
    assert all(len(packet) == 4 + 108 + 1 and packet[2:4] == bytes([i >> 8, i & 0xFF]) for i, (packet, _) in enumerate(data))


def test_safe_transfer_falls_back_to_write_responses_when_the_panel_sends_no_acks():
    gatt = FakeGatt()
    Session(gatt, clock=lambda: 0.0).send_frame(FRAME, fast=False)
    assert all(response for _, response in gatt.writes)


def test_a_rejected_packet_stops_the_transfer():
    gatt = FakeGatt(acks=bytes([0x91, 0x02, 0x01, 0x19]))
    with pytest.raises(LinkError) as error:
        Session(gatt).send_frame(FRAME, fast=False)
    assert error.value.stage == "rejected"


def test_another_jsaux_product_is_never_drawn_on():
    gatt = FakeGatt(info=bytes.fromhex("9100010001900190006c5a19"))  # 400x400
    with pytest.raises(LinkError) as error:
        Session(gatt).send_frame(FRAME)
    assert error.value.stage == "geometry"
    assert len(gatt.writes) == 1


def _gatt_tree():
    nus, ota = DEVICE + "/service000f", DEVICE + "/service0017"
    char = lambda uuid: {"org.bluez.GattCharacteristic1": {"UUID": ("s", uuid)}}  # noqa: E731
    return {
        DEVICE: {"org.bluez.Device1": {"Name": ("s", "JSAUX E-INK"), "Address": ("s", "A4:C1:38:20:07:71")}},
        ota: {"org.bluez.GattService1": {"UUID": ("s", "00010203-0405-0607-0809-0a0b0c0d1919")}},
        ota + "/char0018": char("00010203-0405-0607-0809-0a0b0c0d2b12"),
        nus: {"org.bluez.GattService1": {"UUID": ("s", protocol.SERVICE_UUID.upper())}},
        nus + "/char0010": char(protocol.NOTIFY_UUID),
        nus + "/char0014": char(protocol.WRITE_UUID),
    }


class FakeBus:
    def __init__(self):
        self.calls = []
        self.conn = type("Conn", (), {"close": lambda self: None})()

    def call(self, path, interface, method, signature=None, body=(), timeout=None):
        self.calls.append((path, method))
        if method == "AcquireNotify":
            return (type("Fd", (), {"to_raw_fd": lambda self: -1})(), 247)
        return ()

    def objects(self):
        return _gatt_tree()

    def prop(self, path, interface, name):
        return True


def test_the_link_writes_only_to_the_uart_rx_characteristic_never_the_telink_ota_one():
    bus = FakeBus()
    link = bluez.GattLink(bus, DEVICE, sleep=lambda s: None, clock=lambda: 0.0)
    link.write(protocol.query_info_command(), True)
    with pytest.raises(protocol.ProtocolError):
        link.write(bytes([0xAC, 0x04, 0x00, 0xCA]), True)
    writes = [path for path, method in bus.calls if method == "WriteValue"]
    assert writes == [DEVICE + "/service000f/char0014"]


def test_bluez_snapshot_reads_battery_from_the_cached_advert():
    objects = {
        "/org/bluez/hci0": {"org.bluez.Adapter1": {"Powered": ("b", True)}},
        DEVICE: {"org.bluez.Device1": {
            "Name": ("s", "JSAUX E-INK"), "Address": ("s", "A4:C1:38:20:07:71"), "RSSI": ("n", -45),
            "ManufacturerData": ("a{qv}", {protocol.MANUFACTURER_ID: ("ay", ADVERT)})}},
        "/org/bluez/hci0/dev_DC_23": {"org.bluez.Device1": {"Name": ("s", "MX Master 4"), "Address": ("s", "DC:23")}},
    }
    snap = bluez._snapshot(objects)
    assert snap.powered and [a.address for a in snap.adverts] == ["A4:C1:38:20:07:71"]
    assert snap.adverts[0].info.battery == 90 and snap.adverts[0].rssi == -45


# Service ---------------------------------------------------------------------------------------


def _advert(address="A4:C1:38:20:07:71", connected=False, battery=90):
    raw = bytearray(ADVERT)
    raw[-2] = battery
    return bluez.Advert(address=address, path=DEVICE, name="JSAUX E-INK", rssi=-45, connected=connected,
                        info=protocol.info_from_advert(bytes(raw)))


class FakeRadio:
    """BlueZ's cache and a scan are two different answers: `found` is what only a scan turns up."""

    def __init__(self, adverts=None, powered=True, fail=None, found=None, link_battery=75, on_query=None):
        self.adverts = [_advert()] if adverts is None else adverts
        self.found = list(found or [])
        self.powered, self.fail = powered, fail
        self.link_battery = link_battery
        self.on_query = on_query
        self.links: list[FakeGatt] = []
        self.scans = self.opens = 0

    def snapshot(self):
        return bluez.Snapshot("/org/bluez/hci0", self.powered, tuple(self.adverts))

    def discover(self, seconds, done):
        self.scans += 1
        # What a scan turns up is in BlueZ's cache from then on, as it is on the machine.
        self.adverts = list(self.adverts) + self.found
        self.found = []
        return self.snapshot()

    def open(self, advert):
        self.opens += 1
        if self.fail:
            # A stage on its own, or a stage with what D-Bus said about it.
            raise LinkError(*(self.fail if isinstance(self.fail, tuple) else (self.fail,)))
        link = FakeGatt(info=info_reply(self.link_battery), on_query=self.on_query)
        link.close = lambda: None
        self.links.append(link)
        return link


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


@contextmanager
def free_lease():
    yield "absent"


def make(tmp_path, radio=None, official=False, lease=free_lease):
    clock = Clock()
    logs = []
    svc = EInkService(store_path=tmp_path / "jsaux_eink.json", radio=radio or FakeRadio(), log=lambda *a, **k: logs.append((a, k)),
                      official_active=lambda: official, lease=lease, clock=clock, monotonic=clock)
    return svc, clock, logs


def frame(n):
    return bytes([n]) * protocol.FRAME_BYTES


def test_a_user_frame_is_shown_and_the_panel_battery_and_address_are_remembered(tmp_path):
    radio = FakeRadio()
    svc, clock, _ = make(tmp_path, radio)
    assert svc.push(frame(1), "user", "clock").outcome == "queued"
    svc.tick()
    state = svc.state()
    assert state["last_push"]["ok"] and state["battery"] == 75 and state["battery_source"] == "panel"
    assert state["remembered"] and state["pending"] is None and len(radio.links) == 1
    assert svc.push(frame(1), "scheduled").outcome == "duplicate"
    again, _, _ = make(tmp_path, FakeRadio(adverts=[_advert(address="11:22:33:44:55:66")]))
    again.tick()
    assert again.state()["detected"] is False, "a neighbour's panel is never picked once one is remembered"


def test_scheduled_frames_wait_for_the_battery_budget_and_only_the_latest_is_kept(tmp_path):
    radio = FakeRadio()
    svc, clock, _ = make(tmp_path, radio)
    svc.push(frame(1), "scheduled")
    svc.tick()
    svc.push(frame(2), "scheduled")
    first = svc.push(frame(2), "scheduled")
    svc.push(frame(3), "scheduled")
    clock.t += 5
    svc.tick()
    assert len(radio.links) == 1 and first.outcome == "superseded"
    clock.t += 60
    svc.tick()
    assert len(radio.links) == 2 and svc.state()["pending"] is None


def test_a_scheduled_frame_never_replaces_one_the_user_asked_for(tmp_path):
    svc, _, _ = make(tmp_path, FakeRadio(adverts=[]))
    svc.push(frame(1), "user")
    assert svc.push(frame(2), "scheduled").outcome == "superseded"
    assert svc.state()["pending"] == "user"


def test_a_failed_transfer_backs_off_and_retries_in_safe_mode(tmp_path):
    radio = FakeRadio(fail="write")
    svc, clock, logs = make(tmp_path, radio)
    svc.push(frame(1), "user")
    svc.tick()
    assert svc.state()["probe"] == "failed" and svc.state()["pending"] == "user"
    radio.fail = None
    clock.t += 5
    svc.tick()
    assert not radio.links, "waits out the backoff"
    clock.t += 10
    svc.tick()
    assert svc.state()["last_push"]["ok"] and svc.state()["last_push"]["fast"] is False
    assert any(a[1] == "eink_push_failed" for a, _ in logs)


@pytest.mark.parametrize("setup", ["official", "lease", "connected_elsewhere"])
def test_never_competes_with_the_vendor_app_or_another_connection(tmp_path, setup):
    @contextmanager
    def held():
        yield "busy"

    radio = FakeRadio(adverts=[_advert(connected=setup == "connected_elsewhere")])
    svc, _, _ = make(tmp_path, radio, official=setup == "official", lease=held if setup == "lease" else free_lease)
    svc.push(frame(1), "user")
    svc.tick()
    assert not radio.links
    assert svc.state()["probe"] == "busy" and svc.state()["pending"] == "user"


def test_bluetooth_off_is_reported_and_nothing_is_scanned(tmp_path):
    radio = FakeRadio(powered=False)
    svc, _, _ = make(tmp_path, radio)
    svc.tick()
    assert svc.state()["bluetooth"] == "off" and svc.state()["probe"] == "bluetooth_off"
    assert radio.scans == 0


def test_the_sleep_picture_survives_a_restart_and_goes_up_on_suspend(tmp_path):
    svc, _, _ = make(tmp_path)
    svc.set_sleep_frame(frame(7))
    radio = FakeRadio()
    svc, _, _ = make(tmp_path, radio)
    assert svc.state()["sleep_frame"]
    pending = svc.push(frame(7), "restore", "sleep")
    svc.tick()
    assert pending.outcome == "shown" and radio.links


def test_runtime_rejects_malformed_frames_and_stays_off_elsewhere(tmp_path):
    rt = Runtime(settings_dir=tmp_path, device_key="steam_machine", log=lambda *a, **k: None, radio=FakeRadio(),
                 run=lambda argv, env: 3, sleep_delay=None)
    with pytest.raises(ValueError):
        rt.push(base64.b64encode(b"short").decode(), "user", None)
    assert rt.push(base64.b64encode(frame(1)).decode(), "user", "clock") == {"outcome": "queued"}
    off = Runtime(settings_dir=tmp_path, device_key="rog_ally", log=lambda *a, **k: None, sleep_delay=None)
    assert off.push(base64.b64encode(frame(1)).decode(), "user", None) == {"outcome": "unsupported"}
    assert off.state()["supported"] is False


# Review findings -------------------------------------------------------------------------------


def test_the_sleep_signal_is_caught_although_logind_sends_it_from_its_unique_name():
    from jeepney import DBusAddress, new_signal
    from jeepney.low_level import HeaderFields

    from accessories.core.sleep_delay import BUS_RULE, LOCAL_RULE

    signal = new_signal(DBusAddress("/org/freedesktop/login1", interface="org.freedesktop.login1.Manager"),
                        "PrepareForSleep", "b", (True,))
    signal.header.fields[HeaderFields.sender] = ":1.42"
    assert LOCAL_RULE.matches(signal)
    assert not BUS_RULE.matches(signal), "kept only for AddMatch, where the bus resolves the name"


def test_asking_for_the_frame_already_shown_drops_what_was_queued_behind_it(tmp_path):
    svc, _, _ = make(tmp_path, FakeRadio(adverts=[]))
    shown = frame(1)
    svc._governor.record(frame_digest(shown), ok=True, kind="user")
    queued = svc.push(frame(2), "scheduled")
    assert svc.push(shown, "user").outcome == "duplicate"
    assert queued.outcome == "superseded" and svc.state()["pending"] is None


def test_push_returns_its_request_even_if_the_worker_settles_it_at_once(tmp_path):
    svc, _, _ = make(tmp_path)
    svc.bind_wake(svc.tick)
    request = svc.push(frame(1), "user")
    assert request is not None and request.outcome == "shown"


def test_a_scheduled_request_for_the_queued_user_frame_does_not_downgrade_it(tmp_path):
    svc, _, _ = make(tmp_path, FakeRadio(adverts=[]))
    first = svc.push(frame(1), "scheduled")
    assert svc.push(frame(1), "user") is first and first.kind == "user"


def test_a_sleep_picture_that_missed_the_suspend_is_dropped_on_wake(tmp_path):
    svc, _, _ = make(tmp_path, FakeRadio(adverts=[]))
    request = svc.push(frame(7), "restore", "sleep")
    svc.resume()
    assert request.outcome == "expired" and svc.state()["pending"] is None


def test_a_frame_replaced_while_connecting_is_never_written(tmp_path):
    radio = FakeRadio()
    svc, _, _ = make(tmp_path, radio)
    old = svc.push(frame(1), "user")
    real_open = radio.open

    def open_and_get_overtaken(advert):
        link = real_open(advert)
        svc.push(frame(2), "user")
        return link

    radio.open = open_and_get_overtaken
    svc.tick()
    assert old.outcome == "superseded"
    assert not [w for w, _ in radio.links[0].writes if w[1] == protocol.CMD_SEND_DATA]
    radio.open = real_open
    svc.tick()
    assert svc.state()["last_push"]["ok"] and len(radio.links) == 1, "the new frame reuses the open link"


def test_only_a_device_named_like_the_faceplate_is_picked_and_the_closest_wins(tmp_path):
    generic = bluez.Advert("00:11", DEVICE, "Nordic_UART", -30, False, None)
    far = bluez.Advert("AA:AA", DEVICE, "JSAUX E-INK", -80, False, None)
    near = bluez.Advert("BB:BB", DEVICE, "JSAUX_E-INK", -40, False, None)
    svc, _, _ = make(tmp_path, FakeRadio(adverts=[generic, far, near]))
    svc.tick()
    assert svc.state()["rssi"] == -40


def test_forgetting_the_panel_cancels_what_was_on_its_way(tmp_path):
    svc, _, _ = make(tmp_path, FakeRadio(adverts=[]))
    request = svc.push(frame(1), "user")
    svc.forget()
    assert request.outcome == "forgotten" and svc.state()["pending"] is None


def test_bluetooth_coming_back_clears_the_off_state(tmp_path):
    radio = FakeRadio(powered=False)
    svc, clock, _ = make(tmp_path, radio)
    svc.tick()
    radio.powered = True
    clock.t += 31
    svc.tick()
    assert svc.state()["bluetooth"] == "on" and svc.state()["probe"] == "ready"


def test_an_unexpected_error_while_opening_backs_off_instead_of_retrying_every_second(tmp_path):
    radio = FakeRadio()
    attempts = []

    def explode(advert):
        attempts.append(advert)
        raise RuntimeError("dbus went away")

    radio.open = explode
    svc, clock, _ = make(tmp_path, radio)
    svc.push(frame(1), "user")
    svc.tick()
    assert svc.state()["probe"] == "failed" and svc.state()["last_push"]["stage"] == "RuntimeError"
    clock.t += 1.0
    svc.tick()
    assert len(attempts) == 1, "a second attempt waits out the backoff"


def test_a_corrupt_store_does_not_stop_the_service(tmp_path):
    (tmp_path / "jsaux_eink.json").write_text('{"battery_log": [1, [2], [3, "x"], [4, 50]], "address": 5}')
    svc, _, _ = make(tmp_path)
    assert svc.state()["remembered"] is False


class FakeLogind:
    """Just enough of a jeepney connection: replies to AddMatch/Inhibit and plays back signals."""

    def __init__(self, signals, events):
        from collections import deque
        from types import SimpleNamespace

        from jeepney.low_level import MessageType

        self.signals, self.events, self.deque = list(signals), events, deque
        self.reply = lambda body: SimpleNamespace(header=SimpleNamespace(message_type=MessageType.method_return), body=body)

    def send_and_get_reply(self, message, timeout=None):
        if message.header.fields.get(HeaderFields.member) == "Inhibit":
            self.events.append("inhibit")
            return self.reply((type("Fd", (), {"close": lambda _: self.events.append("release")})(),))
        return self.reply(())

    @contextmanager
    def filter(self, rule):
        queue = self.deque()
        self.rule = rule
        yield queue

    def recv_until_filtered(self, queue, timeout=None):
        while self.signals:
            signal = self.signals.pop(0)
            if self.rule.matches(signal):
                return signal
        self.stop.set()
        raise TimeoutError

    def close(self):
        self.events.append("closed")


def _sleep_signal(going_to_sleep: bool):
    from jeepney import DBusAddress, new_signal
    from jeepney.low_level import HeaderFields

    signal = new_signal(DBusAddress("/org/freedesktop/login1", interface="org.freedesktop.login1.Manager"),
                        "PrepareForSleep", "b", (going_to_sleep,))
    signal.header.fields[HeaderFields.sender] = ":1.7"
    return signal


def test_the_sleep_delay_writes_before_sleeping_releases_logind_and_rearms_on_wake():
    from accessories.core.sleep_delay import SleepDelay

    events: list[str] = []
    bus = FakeLogind([_sleep_signal(True), _sleep_signal(False)], events)
    delay = SleepDelay("Panel", "test", before_sleep=lambda: events.append("picture"),
                       after_wake=lambda: events.append("woke"), log=lambda *a, **k: None, bus_factory=lambda: bus)
    bus.stop = delay._stop
    delay._run()
    assert events == ["inhibit", "picture", "release", "inhibit", "woke", "release", "closed"]


def test_a_transfer_that_drags_on_is_cut_by_the_overall_deadline():
    ticks = iter(range(0, 10_000, 1))
    gatt = FakeGatt()
    with pytest.raises(LinkError) as error:
        Session(gatt, clock=lambda: next(ticks) * 0.5).send_frame(FRAME)
    assert error.value.stage == "timeout"


def test_stopping_settles_the_queue(tmp_path):
    svc, _, _ = make(tmp_path, FakeRadio(adverts=[]))
    waiting = svc.push(frame(2), "user")
    svc.stop()
    assert waiting.outcome == "stopped"


def test_errors_reaching_the_journal_never_carry_the_panel_mac():
    from accessories.core.scrub import scrub

    assert "A4" not in scrub("org.bluez.Error.Failed: /org/bluez/hci0/dev_A4_C1_38_20_07_71 gone (a4:c1:38:20:07:71)")


def test_the_panel_stays_detected_after_bluez_forgets_it_and_is_looked_up_again_to_send(tmp_path):
    radio = FakeRadio()
    svc, clock, logs = make(tmp_path, radio)
    svc.tick()
    radio.adverts = []
    clock.t += 31
    svc.tick()
    assert svc.state()["detected"], "an unpaired device leaves BlueZ's cache ~30 s after the last scan"
    assert not any(a[1] == "eink_lost" for a, _ in logs)
    svc.push(frame(1), "user")
    svc.tick()
    assert radio.scans == 1 and not radio.links, "a stale advert is never connected to"
    radio.adverts = [_advert()]
    clock.t += 31
    svc.tick()
    assert svc.state()["last_push"]["ok"]
    radio.adverts = []
    clock.t += 901
    svc.tick()
    assert not svc.state()["detected"]


def test_asking_for_the_shown_frame_while_another_is_on_its_way_puts_it_back_afterwards(tmp_path):
    radio = FakeRadio()
    svc, clock, _ = make(tmp_path, radio)
    svc.push(frame(1), "user")
    svc.tick()
    real_open = radio.open

    def open_and_ask_for_the_old_one(advert):
        link = real_open(advert)
        original = link.write

        def write(data, response):
            if data[1] == protocol.CMD_SEND_DATA and data[2:4] == b"\x00\x05" and not getattr(link, "asked", False):
                link.asked = True
                assert svc.push(frame(1), "user").outcome == "queued"
            original(data, response)

        link.write = write
        return link

    radio.open = open_and_ask_for_the_old_one
    clock.t += 30
    svc.push(frame(2), "user")
    svc.tick()
    assert svc.state()["pending"] == "user"
    svc.tick()
    assert svc.state()["shown"] == frame_digest(frame(1))


def test_forgetting_during_a_transfer_does_not_bring_the_old_panel_back(tmp_path):
    radio = FakeRadio()
    svc, _, _ = make(tmp_path, radio)
    real_open = radio.open

    def open_then_forget(advert):
        link = real_open(advert)
        svc.forget()
        svc.push(frame(1), "user")
        return link

    radio.open = open_then_forget
    svc.push(frame(1), "user")
    svc.tick()
    assert svc.state()["remembered"] is False


def test_a_link_to_one_panel_is_never_reused_for_another(tmp_path):
    a, b = _advert("AA:AA:AA:AA:AA:AA"), _advert("BB:BB:BB:BB:BB:BB")
    radio = FakeRadio(adverts=[a])
    svc, clock, _ = make(tmp_path, radio)
    svc.push(frame(1), "user")
    svc.tick()
    svc.forget()
    radio.adverts = [b]
    svc.push(frame(2), "user")
    svc.tick()
    assert len(radio.links) == 2


def test_stopping_while_a_link_lingers_closes_it_at_once(tmp_path):
    radio = FakeRadio()
    svc, _, _ = make(tmp_path, radio)
    svc.push(frame(1), "user")
    svc.tick()
    closed = []
    svc._link.close = lambda: closed.append(True)
    svc.stop()
    assert closed


def test_an_explicit_search_that_finds_nothing_says_so(tmp_path):
    radio = FakeRadio()
    svc, clock, _ = make(tmp_path, radio)
    svc.tick()
    radio.adverts = []
    svc.search()
    svc.tick()
    assert svc.state()["detected"] is False and svc.state()["probe"] == "not_found"


def test_a_request_replaced_meanwhile_does_not_impose_its_wait_on_the_new_one(tmp_path):
    radio = FakeRadio()
    svc, clock, _ = make(tmp_path, radio)
    svc.push(frame(1), "scheduled")
    svc.tick()
    clock.t += 5
    stale = svc.push(frame(2), "scheduled")
    real_snapshot = radio.snapshot

    def snapshot_and_get_overtaken():
        svc.push(frame(3), "user")
        return real_snapshot()

    radio.snapshot = snapshot_and_get_overtaken
    svc._next_look = 0
    svc.tick()
    assert stale.outcome == "superseded"
    radio.snapshot = real_snapshot
    svc.tick()
    assert svc.state()["shown"] == frame_digest(frame(3))


def test_a_link_too_slow_for_fast_mode_is_not_retried_in_the_slower_safe_mode(tmp_path):
    radio = FakeRadio(fail="timeout")
    svc, clock, _ = make(tmp_path, radio)
    svc.push(frame(1), "user")
    svc.tick()
    radio.fail = None
    clock.t += 11
    svc.tick()
    assert svc.state()["last_push"]["ok"] and svc.state()["last_push"]["fast"] is True


def test_suspend_only_sends_what_can_finish_before_the_machine_sleeps(tmp_path):
    radio = FakeRadio()
    svc, _, _ = make(tmp_path, radio)
    svc.set_sleep_frame(frame(7))
    svc.tick()
    assert svc.suspend(4.0) == "no_time", "a cold link needs ~3 s to connect: it would be cut halfway"
    assert svc.state()["pending"] is None
    svc.push(frame(1), "user")
    svc.tick()
    assert svc._link is not None, "a user frame keeps the link for a while"
    request = svc.push(frame(7), "restore", "sleep")
    svc.tick()
    assert request.outcome == "shown"


def test_the_link_waits_a_while_after_any_frame_so_a_suspend_can_still_draw(tmp_path):
    """Connecting takes longer than logind waits; a link already open does not."""
    radio = FakeRadio()
    svc, clock, _ = make(tmp_path, radio)
    svc.set_sleep_frame(frame(7))
    svc.push(frame(1), "scheduled")
    svc.tick()
    assert svc.state()["last_push"]["ok"]
    assert svc.suspend(0.0) == "queued", "the picture for the night goes out over the open link"

    svc._close_link()
    assert svc.suspend(0.0) == "no_time", "and is not even started when there is no link to use"


def test_a_failed_transfer_makes_the_panel_content_unknown_so_it_is_drawn_again(tmp_path):
    radio = FakeRadio()
    svc, clock, _ = make(tmp_path, radio)
    svc.push(frame(1), "user")
    svc.tick()
    shown = svc.state()["shown"]
    radio.fail = "write"
    svc._close_link()
    svc.push(frame(2), "scheduled")
    clock.t += 60
    svc.tick()
    assert shown and svc.state()["shown"] is None


def test_the_service_works_again_after_a_plugin_reload(tmp_path):
    radio = FakeRadio()
    svc, _, _ = make(tmp_path, radio)
    svc.stop()
    svc.start()
    svc.push(frame(1), "user")
    svc.tick()
    assert svc.state()["last_push"]["ok"]


def test_the_link_is_not_kept_while_we_hold_the_vendor_apps_lock(tmp_path):
    @contextmanager
    def held_by_us():
        yield "held"

    radio = FakeRadio()
    svc, _, _ = make(tmp_path, radio, lease=held_by_us)
    svc.push(frame(1), "user")
    svc.tick()
    assert svc.state()["last_push"]["ok"] and svc._link is None


def test_a_lock_file_planted_by_another_account_is_ignored(tmp_path):
    import os

    from accessories.jsaux_eink.service import vendor_lease

    path = tmp_path / "jsaux-ble-adapter.lock"
    path.write_text("")
    with vendor_lease(path, owners=frozenset({os.getuid()})) as mine:
        assert mine == "held"
    with vendor_lease(path, owners=frozenset({os.getuid() + 12345})) as planted:
        assert planted == "absent"
    with vendor_lease(tmp_path / "missing.lock") as none:
        assert none == "absent"


def test_prefs_keep_one_tree_per_machine_and_reject_what_the_ui_cannot_mean(tmp_path):
    from accessories.jsaux_eink.prefs import Prefs

    first = Prefs(tmp_path / "p.json", clock=lambda: 1000.0, seed=lambda: 42).get()
    again = Prefs(tmp_path / "p.json", clock=lambda: 9999.0, seed=lambda: 7).get()
    assert first["bonsai"] == again["bonsai"] == {"seed": 42, "planted_at": 1000.0, "base_minutes": None}
    prefs = Prefs(tmp_path / "p.json")
    value = prefs.update({"mode": "nope", "rotation": ["bonsai", "game", "x"], "rotate_minutes": 1,
                          "city": {"name": "Madrid", "lat": 40.4, "lon": -3.7}, "bonsai": {"seed": 1, "base_minutes": 500}})
    assert value["mode"] == "auto" and value["rotation"] == ["bonsai"] and value["rotate_minutes"] == 5
    assert value["city"]["name"] == "Madrid" and value["bonsai"]["seed"] == 42 and value["bonsai"]["base_minutes"] == 500
    assert prefs.update({"bonsai": {"base_minutes": 1}})["bonsai"]["base_minutes"] == 500, "planted once"
    assert prefs.update({"city": {"lat": 999, "lon": 0}})["city"] is None


def test_prefs_keep_the_look_of_every_page_and_refuse_one_that_cannot_be_painted(tmp_path):
    from accessories.jsaux_eink.prefs import Prefs

    prefs = Prefs(tmp_path / "p.json")
    assert prefs.get()["style"] == "surprise" and prefs.get()["styles"] == {} and prefs.get()["standby_face"] == "round"
    value = prefs.update({"style": "swiss", "standby_face": "segments",
                          "styles": {"clock": "retro", "weather": "nope", "nothing": "retro"}})
    assert value["style"] == "swiss" and value["standby_face"] == "segments"
    assert value["styles"] == {"clock": "retro"}, "only a page this Panel draws, in a look it knows"
    assert Prefs(tmp_path / "p.json").get()["style"] == "swiss", "and it survives a restart"
    # As with every other setting here, what the UI cannot have meant falls back to the default.
    back = prefs.update({"style": "nope", "standby_face": 7, "styles": "no"})
    assert back["style"] == "surprise" and back["standby_face"] == "round" and back["styles"] == {}


def test_weather_follows_the_city_chosen_for_the_faceplate(tmp_path):
    class Source:
        def current(self, city):
            return {"temp": 8.0, "code": 2, "day": False, "high": 12.0, "low": 3.0, "for": city["name"]}

        def pending(self, city):
            return False

    rt = Runtime(settings_dir=tmp_path, device_key="steam_machine", log=lambda *a, **k: None, radio=FakeRadio(),
                 run=lambda argv, env: 3, sleep_delay=None, weather=Source())
    assert rt.weather() == {"reading": None, "pending": False}
    rt.set_prefs({"city": {"name": "Madrid", "lat": 40.4, "lon": -3.7}})
    assert rt.weather()["reading"]["for"] == "Madrid"


def test_prefs_reject_infinite_and_boolean_numbers(tmp_path):
    from accessories.jsaux_eink.prefs import Prefs

    (tmp_path / "p.json").write_text('{"city": {"lat": Infinity, "lon": 1}, "bonsai": {"seed": true, "planted_at": Infinity}}')
    value = Prefs(tmp_path / "p.json", clock=lambda: 5.0, seed=lambda: 9).get()
    assert value["city"] is None and value["bonsai"]["seed"] == 9 and value["bonsai"]["planted_at"] == 5.0


def test_a_disabled_faceplate_gets_nothing_on_suspend(tmp_path):
    rt = Runtime(settings_dir=tmp_path, device_key="steam_machine", log=lambda *a, **k: None, radio=FakeRadio(),
                 run=lambda argv, env: 3, sleep_delay=None)
    rt.service.set_sleep_frame(frame(7))
    rt.set_prefs({"enabled": False})
    rt.suspend()
    assert rt.service.state()["pending"] is None


def designs_store(tmp_path, **kwargs):
    from accessories.jsaux_eink.designs import Designs

    return Designs(tmp_path / "designs.json", **kwargs)


@pytest.mark.parametrize("block", [
    {"type": "hologram", "x": 0, "y": 0, "w": 2, "h": 2},
    {"type": "text", "x": 0, "y": 0, "w": 2, "h": 2, "colour": "red"},
    {"type": "clock", "x": 0, "y": 0, "w": 2, "h": 2, "size": "l"},
    {"type": "text", "x": True, "y": 0, "w": 2, "h": 2},
    {"type": "text", "x": float("inf"), "y": 0, "w": 2, "h": 2},
    {"type": "text", "x": "2", "y": 0, "w": 2, "h": 2},
    {"type": "text", "x": 0, "y": 0, "w": 2, "h": 2, "italic": "yes"},
    {"type": "text", "x": 0, "y": 0, "w": 2, "h": 2, "font": "comic"},
    {"type": "date", "x": 0, "y": 0, "w": 2, "h": 2, "format": "iso"},
    {"type": "photo", "x": 0, "y": 0, "w": 2, "h": 2, "source": "webcam"},
    {"type": "text", "x": 0, "y": 0, "w": 2, "h": 2, "text": 7},
])
def test_a_block_the_renderer_could_not_draw_is_refused(block):
    from accessories.jsaux_eink.designs import clean_block

    with pytest.raises(ValueError):
        clean_block(block)


def test_a_block_is_pulled_back_onto_the_grid_and_gets_its_defaults():
    from accessories.jsaux_eink.designs import clean_block

    wide = clean_block({"type": "cover", "x": 40, "y": -3, "w": 99, "h": 0})
    assert wide == {"type": "cover", "x": 0, "y": 0, "w": 24, "h": 1}
    small = clean_block({"type": "text", "x": 23, "y": 19, "w": 4, "h": 4})
    assert (small["x"], small["y"]) == (20, 16), "a piece never hangs off the panel"
    assert small["font"] == "serif" and small["size"] == "m" and small["align"] == "left"
    assert small["italic"] is False and small["text"] == ""
    assert clean_block({"type": "line", "x": 2.0, "y": 3.0, "w": 6.0, "h": 1.0})["x"] == 2


def test_long_names_and_texts_are_cut_and_the_design_keeps_its_place(tmp_path):
    store = designs_store(tmp_path, new_id=lambda: "a1b2c3d4")
    design_id = store.save({"name": "n" * 60, "blocks": [{"type": "text", "x": 1, "y": 1, "w": 8, "h": 3, "text": "t" * 300}]})
    saved = store.get(design_id)
    assert design_id == "a1b2c3d4" and len(saved["name"]) == 40 and len(saved["blocks"][0]["text"]) == 120
    assert designs_store(tmp_path).list() == [saved], "what is on disk is what comes back"


def test_there_is_room_for_twelve_designs_of_twenty_four_pieces(tmp_path):
    ids = iter(f"{n:08x}" for n in range(1, 40))
    store = designs_store(tmp_path, new_id=lambda: next(ids))
    for _ in range(12):
        store.save({"name": "one", "blocks": []})
    with pytest.raises(ValueError):
        store.save({"name": "thirteen", "blocks": []})
    assert len(store.list()) == 12
    crowded = [{"type": "frame", "x": 0, "y": 0, "w": 1, "h": 1}] * 25
    with pytest.raises(ValueError):
        store.save({"id": store.list()[0]["id"], "name": "one", "blocks": crowded})
    with pytest.raises(ValueError):
        store.save({"id": "ffffffff", "name": "gone", "blocks": []})
    assert store.save({"id": store.list()[0]["id"], "name": "renamed", "blocks": []}) == store.list()[0]["id"]
    assert store.get(store.list()[0]["id"])["name"] == "renamed", "saving over one does not take a new slot"


def test_a_file_written_by_another_panel_keeps_what_this_one_cannot_draw(tmp_path):
    strangers = [
        {"id": "00000002", "v": 9, "name": "future", "blocks": []},
        {"id": "00000003", "name": "unknown piece", "blocks": [{"type": "lava lamp", "x": 0, "y": 0, "w": 2, "h": 2}]},
        {"id": "nope", "name": "bad id", "blocks": []},
        "not a design",
    ]
    path = tmp_path / "designs.json"
    path.write_text(json.dumps([
        {"id": "00000001", "name": "good", "blocks": [{"type": "clock", "x": 0, "y": 0, "w": 6, "h": 3}]},
        *strangers,
    ]))
    store = designs_store(tmp_path, new_id=lambda: "a1b2c3d4")
    assert [item["id"] for item in store.list()] == ["00000001"], "only what it can draw is shown"
    store.save({"name": "mine", "blocks": []})
    kept = json.loads(path.read_text())
    assert kept[len(kept) - len(strangers):] == strangers, "a newer Panel keeps its designs"
    assert [entry["id"] for entry in kept[:2]] == ["00000001", "a1b2c3d4"]
    assert all(entry["v"] == 1 for entry in kept[:2]), "every design says which Panel wrote it"


def test_a_design_that_fails_to_reach_the_disk_is_not_reported_as_saved(tmp_path):
    ids = iter(f"{n:08x}" for n in range(1, 9))
    store = designs_store(tmp_path, new_id=lambda: next(ids))
    first = store.save({"name": "first", "blocks": []})
    # The settings directory can be read-only or full; nothing of that is the user's fault to guess.
    (tmp_path / "designs.json").chmod(0o400)
    tmp_path.chmod(0o500)
    try:
        with pytest.raises(ValueError):
            store.save({"name": "second", "blocks": []})
        with pytest.raises(ValueError):
            store.delete(first)
    finally:
        tmp_path.chmod(0o700)
    assert [item["name"] for item in store.list()] == ["first"], "memory never got ahead of the disk"
    assert [item["name"] for item in designs_store(tmp_path).list()] == ["first"]


def test_what_the_editor_can_save_comes_back_exactly_as_it_went_in(tmp_path):
    from accessories.jsaux_eink.designs import ALIGNS, BLOCKS, DATE_FORMATS, FONTS, PHOTO_SOURCES, SIZES, clean_design

    options = {"text": "Hola", "font": FONTS[-1], "size": SIZES[-1], "align": ALIGNS[-1], "italic": True,
               "format": DATE_FORMATS[-1], "source": PHOTO_SOURCES[-1]}
    blocks = [{"type": kind, "x": i % 20, "y": i % 18, "w": 3, "h": 2,
               **{name: options[name] for name in spec}} for i, (kind, spec) in enumerate(BLOCKS.items())]
    store = designs_store(tmp_path, new_id=lambda: "a1b2c3d4")
    design_id = store.save({"name": "every piece", "blocks": blocks})
    saved = store.get(design_id)
    assert [block["type"] for block in saved["blocks"]] == list(BLOCKS)
    assert saved["blocks"] == blocks or saved["blocks"] == [{**block} for block in blocks]
    assert clean_design(saved, design_id) == saved, "validating again changes nothing"
    assert store.save(saved) == design_id
    assert designs_store(tmp_path).list() == [saved], "a restart finds the same design"


@pytest.mark.parametrize("value", [1.9, 0.5, -0.5, 2.0001])
def test_half_cells_are_refused_so_a_piece_never_moves_on_its_own(value):
    from accessories.jsaux_eink.designs import clean_block

    with pytest.raises(ValueError):
        clean_block({"type": "frame", "x": value, "y": 0, "w": 2, "h": 2})


def test_deleting_the_chosen_design_takes_it_off_the_faceplate(tmp_path):
    rt = Runtime(settings_dir=tmp_path, device_key="steam_machine", log=lambda *a, **k: None, radio=FakeRadio(),
                 run=lambda argv, env: 3, sleep_delay=None)
    design_id = rt.save_design({"name": "mine", "blocks": [{"type": "bonsai", "x": 0, "y": 0, "w": 12, "h": 20}]})["id"]
    rt.set_prefs({"design": design_id, "mode": "composer"})
    assert rt.list_designs()["designs"][0]["name"] == "mine"
    assert rt.state()["prefs"]["design"] == design_id
    assert rt.delete_design("00000000") == {"removed": False}
    assert rt.state()["prefs"]["design"] == design_id, "another design going away changes nothing"
    assert rt.delete_design(design_id) == {"removed": True}
    assert rt.state()["prefs"]["design"] is None and rt.state()["prefs"]["mode"] == "auto"
    assert rt.list_designs()["designs"] == []


def test_the_faceplate_is_never_left_pinned_to_a_page_with_nothing_to_draw(tmp_path):
    rt = Runtime(settings_dir=tmp_path, device_key="steam_machine", log=lambda *a, **k: None, radio=FakeRadio(),
                 run=lambda argv, env: 3, sleep_delay=None)
    kept = rt.save_design({"name": "kept", "blocks": []})["id"]
    other = rt.save_design({"name": "other", "blocks": []})["id"]
    # Pinned to the composer without having chosen one of them.
    rt.set_prefs({"mode": "composer", "design": None})
    rt.delete_design(other)
    assert rt.state()["prefs"]["mode"] == "auto", "nothing was chosen, so nothing was pinned"
    rt.set_prefs({"mode": "composer", "design": kept})
    rt.delete_design("00000000")
    assert rt.state()["prefs"]["mode"] == "composer", "a design that is still there stays up"
    rt.delete_design(kept)
    assert (rt.state()["prefs"]["mode"], rt.state()["prefs"]["design"]) == ("auto", None)


def test_prefs_only_keep_a_design_id_the_store_could_have_written(tmp_path):
    from accessories.jsaux_eink.prefs import Prefs

    prefs = Prefs(tmp_path / "p.json")
    assert prefs.update({"design": "a1b2c3d4"})["design"] == "a1b2c3d4"
    assert prefs.update({"design": "../etc/passwd"})["design"] is None
    assert prefs.update({"design": "a1b2c3d4", "mode": "composer", "rotation": ["composer"]})["mode"] == "composer"
    assert prefs.get()["rotation"] == ["composer"]


def test_a_machine_without_a_faceplate_is_left_untouched(tmp_path):
    """Nothing of the faceplate exists on a handheld that cannot have one: no file, no tree."""
    off = Runtime(settings_dir=tmp_path, device_key="rog_ally", log=lambda *a, **k: None, sleep_delay=None)
    assert off.state()["supported"] is False
    assert not (tmp_path / "accessories" / "jsaux_eink_prefs.json").exists()
    assert off.prefs.get()["bonsai"]["seed"] is None
    for call in (lambda: off.set_prefs({"enabled": False}),
                 lambda: off.save_design({"name": "x", "blocks": []}),
                 lambda: off.delete_design("a1b2c3d4")):
        with pytest.raises(ValueError):
            call()
    assert not (tmp_path / "accessories" / "jsaux_eink_prefs.json").exists()


def test_a_setting_that_could_not_be_written_is_an_error_and_changes_nothing(tmp_path):
    prefs = Prefs(tmp_path / "prefs.json", clock=lambda: 1000.0, seed=lambda: 7)
    prefs.update({"enabled": False})
    (tmp_path / "prefs.json").unlink()
    tmp_path.joinpath("prefs.json").mkdir()
    with pytest.raises(ValueError):
        prefs.update({"enabled": True})
    assert prefs.get()["enabled"] is False, "what could not be written is not what the UI is told"


def test_a_tree_that_could_not_be_planted_is_not_remembered_as_planted(tmp_path):
    (tmp_path / "jsaux_eink_prefs.json").mkdir(parents=True)
    prefs = Prefs(tmp_path / "jsaux_eink_prefs.json", clock=lambda: 1000.0, seed=lambda: 7)
    assert prefs.get()["bonsai"]["seed"] is None


def test_an_old_charge_reading_no_longer_holds_the_budget_down(tmp_path):
    """A panel that said 3 % an hour ago may be on its charger now: the budget stops assuming."""
    radio = FakeRadio(adverts=[_advert(battery=3)])
    svc, clock, _ = make(tmp_path, radio)
    svc.tick()
    assert svc.state()["battery"] == 3
    svc.push(frame(1), "scheduled")
    svc.tick()
    assert svc.state()["last_push"] is None, "nothing automatic goes out on an almost empty panel"

    # An hour later, with nothing newer said about the charge, the reading means nothing and the
    # usual budget is back.
    radio.adverts = [bluez.Advert(address="A4:C1:38:20:07:71", path=DEVICE, name="JSAUX E-INK",
                                  rssi=-45, connected=False, info=None)]
    clock.t += 3700
    svc.push(frame(2), "scheduled")
    svc.tick()
    assert svc.state()["last_push"] is not None and svc.state()["last_push"]["ok"]


def test_a_charge_found_while_looking_is_taken_into_account_before_sending(tmp_path):
    """The budget said yes with nothing known about the charge; the scan found a panel at 3 %."""
    radio = FakeRadio(adverts=[], found=[_advert(battery=3)])
    svc, _, _ = make(tmp_path, radio)
    svc.push(frame(1), "scheduled")
    svc.tick()
    assert radio.scans == 1, "the panel was not in the cache: the charge arrives with the scan"
    assert svc.state()["battery"] == 3
    assert svc.state()["last_push"] is None, "what the scan found is honoured before the transfer"
    assert not radio.links, "no link was even opened"


def test_the_charge_the_panel_gives_over_the_link_is_heard_before_the_packets(tmp_path):
    """The advert said 90 %, but the panel itself says 3 % when asked: that is what counts."""
    radio = FakeRadio(adverts=[_advert(battery=90)], link_battery=3)
    svc, _, _ = make(tmp_path, radio)
    svc.push(frame(1), "scheduled")
    svc.tick()
    assert svc.state()["battery"] == 3, "the link's answer is the charge that is current"
    assert svc.state()["last_push"] is None, "and no automatic frame goes out on it"
    assert radio.links, "the link was opened to ask"
    assert not [w for w, _ in radio.links[0].writes if w[1] == protocol.CMD_SEND_DATA], "no packet was written"

    # What the user asks for still goes out: it is their charge to spend.
    request = svc.push(frame(2), "user")
    svc.tick()
    assert request.outcome == "shown"


def test_a_tree_that_could_not_be_planted_at_startup_is_planted_with_the_next_change(tmp_path):
    path = tmp_path / "prefs.json"
    path.mkdir()
    prefs = Prefs(path, clock=lambda: 1000.0, seed=lambda: 7)
    assert prefs.get()["bonsai"]["seed"] is None

    path.rmdir()
    kept = prefs.update({"enabled": False})
    assert (kept["bonsai"]["seed"], kept["bonsai"]["planted_at"]) == (7, 1000.0)
    assert json.loads(path.read_text())["bonsai"]["seed"] == 7


def test_a_design_that_was_deleted_is_reported_as_deleted_even_if_the_settings_do_not_follow(tmp_path):
    logs = []
    rt = Runtime(settings_dir=tmp_path, device_key="steam_machine", log=lambda *a, **k: logs.append((a, k)),
                 radio=FakeRadio(), sleep_delay=None)
    design_id = rt.save_design({"name": "mine", "blocks": [{"type": "clock", "x": 0, "y": 0, "w": 8, "h": 4}]})["id"]
    rt.set_prefs({"mode": "composer", "design": design_id})

    # The settings cannot be written any more, but the design itself is gone from disk.
    (tmp_path / "accessories" / "jsaux_eink_prefs.json").unlink()
    (tmp_path / "accessories" / "jsaux_eink_prefs.json").mkdir()
    assert rt.delete_design(design_id) == {"removed": True}
    assert rt.list_designs()["designs"] == []
    assert any(args[1] == "eink_settle_failed" for args, _ in logs)


def test_a_panel_running_low_is_let_go_of_as_soon_as_its_frame_is_drawn(tmp_path):
    """An open link costs the panel more than advertising: it is only kept while there is charge."""
    radio = FakeRadio(link_battery=90)
    svc, _, _ = make(tmp_path, radio)
    svc.push(frame(1), "user")
    svc.tick()
    assert svc._link is not None, "a panel with charge keeps its link warm for a suspend"

    radio.link_battery = 15
    svc._close_link()
    svc.push(frame(2), "user")
    svc.tick()
    assert svc.state()["last_push"]["ok"]
    svc.tick()
    assert svc._link is None, "and one running low does not"


def test_a_frame_dropped_while_the_panel_was_being_asked_about_itself_is_never_written(tmp_path):
    """Asking the panel about itself takes a moment: the user may put back what is already up."""
    radio = FakeRadio()
    svc, _, _ = make(tmp_path, radio)
    shown = frame(1)
    svc.push(shown, "user")
    svc.tick()
    assert svc.state()["last_push"]["ok"]
    svc._close_link()

    automatic = svc.push(frame(2), "scheduled")

    # The query the transfer makes is where the user picks the picture that is already up.
    answered = []

    def interrupt(link):
        answered.append(True)
        if len(answered) == 1:
            assert svc.push(shown, "user").outcome == "duplicate"

    radio.on_query = interrupt
    svc.tick()
    assert automatic.outcome == "superseded"
    assert svc.state()["shown"] == frame_digest(shown), "what the user asked for is still up"
    assert not [w for w, _ in radio.links[-1].writes if w[1] == protocol.CMD_SEND_DATA], "no packet was written"


def test_a_panel_bluez_forgot_while_asleep_is_looked_up_again_without_waiting(tmp_path):
    """BlueZ drops the object of an unpaired device while the machine sleeps: the path, not the panel."""
    radio = FakeRadio()
    svc, _, logs = make(tmp_path, radio)
    svc.push(frame(1), "user")
    svc.tick()
    assert svc.state()["last_push"]["ok"]
    svc._close_link()

    # Back from sleep: the advert in hand points at an object that is gone, and connecting says so.
    radio.adverts = []
    radio.found = [_advert()]
    radio.fail = ("connect", 'org.freedesktop.DBus.Error.UnknownObject: Method "Connect" ...')
    request = svc.push(frame(2), "scheduled")
    svc.tick()
    assert svc.state()["last_push"]["ok"] is False
    assert any(fields.get("rediscover") for _, fields in logs), "it says it is looking again"

    # The object is back once BlueZ has seen the panel advertise again. No clock moved: the next
    # tick looks for it and sends, instead of waiting out the ten seconds a failure usually costs.
    radio.fail = None
    svc.tick()
    assert radio.scans == 1, "it looked for the panel again"
    assert request.outcome == "shown"
    assert svc.state()["last_push"]["ok"]


def test_a_panel_that_is_really_gone_still_backs_off(tmp_path):
    radio = FakeRadio(fail=("connect", "org.freedesktop.DBus.Error.UnknownObject: nothing there"))
    svc, clock, _ = make(tmp_path, radio)
    svc.push(frame(1), "user")
    svc.tick()
    assert svc.state()["last_push"]["ok"] is False

    # It looks again once, at once. That attempt fails too, and from there it waits as usual: a
    # panel that is really gone is not worth a scan every second.
    attempts = radio.opens
    svc.tick()
    assert radio.opens == attempts + 1, "the one look it is worth"
    svc.tick()
    svc.tick()
    assert radio.opens == attempts + 1, "and then it waits"
    clock.t += 301
    svc.tick()
    assert radio.opens > attempts + 1, "the usual backoff, once the free look is spent"


def test_a_look_chosen_for_one_page_does_not_lose_the_one_chosen_for_another(tmp_path):
    prefs = Prefs(tmp_path / "prefs.json", clock=lambda: 1000.0, seed=lambda: 7)
    prefs.update({"styles": {"clock": "retro"}})
    # The menu may still be holding the settings as they were before the first choice.
    kept = prefs.update({"styles": {"weather": "poster"}})
    assert kept["styles"] == {"clock": "retro", "weather": "poster"}

    # «Para todas las pantallas» is the one thing that lets go of them all.
    assert prefs.update({"style": "swiss", "styles": {}})["styles"] == {}
