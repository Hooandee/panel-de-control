import pathlib
import shutil
import socket
import tempfile
import struct
import sys
import threading
import time

import pytest

import gamescope_perf as gp


@pytest.fixture
def short_root():
    # AF_UNIX paths are capped near 104 bytes on macOS; pytest's tmp_path is longer.
    root = tempfile.mkdtemp(prefix="gp", dir="/tmp")
    yield pathlib.Path(root)
    shutil.rmtree(root, ignore_errors=True)


def _event(obj, opcode, payload=b""):
    return struct.pack("<IHH", obj, opcode, 8 + len(payload)) + payload


class FakeGamescope:
    """Speaks just enough wl_display/wl_registry/gamescope_control for the reader."""

    def __init__(self, path, connector="DSI-2", version=7, frametimes_ns=(16_666_667,), app_id=4242):
        self.connector = connector
        self.version = version
        self.frametimes = list(frametimes_ns)
        self.app_id = app_id
        self.requests = []
        self.screenshots = []
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(path)
        self.server.listen(4)
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            threading.Thread(target=self._client, args=(conn,), daemon=True).start()

    def _client(self, conn):
        buffer = b""
        sent = 0
        try:
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    return
                buffer += chunk
                while len(buffer) >= 8:
                    obj, opcode, size = struct.unpack_from("<IHH", buffer)
                    data, buffer = buffer[8:size], buffer[size:]
                    if obj == 1 and opcode == 1:
                        registry = struct.unpack_from("<I", data)[0]
                        conn.sendall(_event(registry, 0, struct.pack("<I", 11) + gp._wl_string("gamescope_control") + struct.pack("<I", self.version)))
                    elif obj == 1 and opcode == 0:
                        conn.sendall(_event(struct.unpack_from("<I", data)[0], 0, struct.pack("<I", 0)))
                    elif obj == 2 and opcode == 0:
                        new_id = struct.unpack_from("<I", data, len(data) - 4)[0]
                        conn.sendall(_event(new_id, gp._EVT_ACTIVE_DISPLAY_INFO, gp._wl_string(self.connector) + gp._wl_string("x") * 2 + struct.pack("<I", 0) + struct.pack("<I", 0)))
                    elif obj == gp._CONTROL_ID and opcode == gp._REQ_TAKE_SCREENSHOT:
                        size = struct.unpack_from("<I", data)[0]
                        path = data[4:4 + size - 1].decode()
                        self.screenshots.append(path)
                        conn.sendall(_event(gp._CONTROL_ID, gp._EVT_SCREENSHOT_TAKEN, gp._wl_string(path)))
                    elif obj == gp._CONTROL_ID and opcode == gp._REQ_APP_PERF_STATS:
                        app = struct.unpack_from("<I", data)[0]
                        self.requests.append(app)
                        if app == self.app_id and sent < len(self.frametimes):
                            ft = self.frametimes[sent]
                            sent += 1
                            conn.sendall(_event(gp._CONTROL_ID, gp._EVT_APP_PERF_STATS, struct.pack("<III", app, ft & 0xFFFFFFFF, ft >> 32)))
        except OSError:
            return

    def close(self):
        self.server.close()


MODES = pytest.mark.parametrize("python", [sys.executable, ""], ids=["helper-process", "in-plugin-thread"])


def _socket_dir(tmp_path):
    run = tmp_path / "run/user/1000"
    run.mkdir(parents=True)
    return run


def test_frame_rate_is_frames_over_their_duration():
    # Uneven frames: ~12 fps really drawn, while a mean of 1/frametime would say 36.
    frames = [20_000_000, 150_000_000, 20_000_000, 140_000_000, 30_000_000, 140_000_000]
    assert round(gp.frame_rate(frames), 1) == 12.0
    assert gp.frame_rate([]) is None


@MODES
def test_keeps_asking_for_the_focused_app(short_root, python):
    run = _socket_dir(short_root)
    fake = FakeGamescope(str(run / "gamescope-0"), frametimes_ns=[71_428_571] * 10)
    perf = gp.GamescopePerf(app_id=lambda: 4242, root=str(short_root), python=python)
    perf.start()
    try:
        deadline = time.monotonic() + 3
        while (fake.requests.count(4242) < 4 or perf.fps() is None) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert fake.requests.count(4242) >= 4
        assert round(perf.fps()) == 14
    finally:
        perf.stop()
        fake.close()


@MODES
def test_skips_the_bottom_screen_compositor(short_root, python):
    run = _socket_dir(short_root)
    bottom = FakeGamescope(str(run / "gamescope-0"), connector="DSI-1")
    main = FakeGamescope(str(run / "gamescope-1"), connector="DSI-2", frametimes_ns=[8_333_333] * 20)
    perf = gp.GamescopePerf(app_id=lambda: 4242, skip_connectors=lambda: {"DSI-1"}, root=str(short_root), python=python)
    perf.start()
    try:
        deadline = time.monotonic() + 3
        while perf.fps() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert round(perf.fps()) == 120
        assert bottom.requests == []
    finally:
        perf.stop()
        bottom.close()
        main.close()


@MODES
def test_old_gamescope_without_perf_query_is_left_alone(short_root, python):
    run = _socket_dir(short_root)
    fake = FakeGamescope(str(run / "gamescope-0"), version=5)
    perf = gp.GamescopePerf(app_id=lambda: 4242, root=str(short_root), python=python)
    perf.start()
    try:
        time.sleep(0.5)
        assert perf.fps() is None
        assert fake.requests == []
    finally:
        perf.stop()
        fake.close()


def test_no_frames_means_no_reading(tmp_path):
    now = [100.0]
    perf = gp.GamescopePerf(app_id=lambda: 7, root=str(tmp_path), clock=lambda: now[0])
    perf._record(7, 16_666_667)
    assert round(perf.fps()) == 60
    now[0] += gp.STALE_S + 0.1
    assert perf.fps() is None


def test_screenshot_is_requested_from_gamescope_and_confirmed(short_root):
    fake = FakeGamescope(str(_socket_dir(short_root) / "gamescope-0"))
    try:
        assert gp.take_screenshot("/tmp/gamescope_2026.png", root=str(short_root)) is True
        assert fake.screenshots == ["/tmp/gamescope_2026.png"]
    finally:
        fake.close()


def test_screenshot_reports_failure_without_gamescope(short_root):
    assert gp.take_screenshot("/tmp/x.png", root=str(short_root), timeout=0.5) is False


def test_a_dead_helper_is_reaped_and_replaced_on_the_next_start(short_root):
    run = _socket_dir(short_root)
    fake = FakeGamescope(str(run / "gamescope-0"), frametimes_ns=[71_428_571] * 400)
    perf = gp.GamescopePerf(app_id=lambda: 4242, root=str(short_root), python=sys.executable)
    perf.start()
    try:
        first = perf._process
        first.kill()
        perf._thread.join(timeout=3)
        perf.start()
        assert first.returncode is not None
        assert perf._process is not first and perf._process.poll() is None
        deadline = time.monotonic() + 3
        while perf.fps() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert perf.fps() is not None
    finally:
        perf.stop()
        fake.close()


def test_fps_window_unchanged_when_retaining_longer():
    perf = gp.GamescopePerf(app_id=lambda: 7, clock=lambda: 10.0, python="", retain_s=10.0)
    perf._record(7, 16_666_667, at=2.0)
    perf._record(7, 16_666_667, at=9.9)
    assert round(perf.fps()) == 60
    assert len(perf.frames_since(0.0)[1]) == 2


def test_default_retention_still_drops_old_frames():
    perf = gp.GamescopePerf(app_id=lambda: 7, clock=lambda: 10.0, python="")
    perf._record(7, 16_666_667, at=2.0)
    perf._record(7, 16_666_667, at=9.9)
    assert len(perf.frames_since(0.0)[1]) == 1


def test_frames_since_skips_other_apps_and_splits_batches():
    perf = gp.GamescopePerf(app_id=lambda: 7, clock=lambda: 5.0, python="", retain_s=10.0)
    perf._record(7, 33_333_334, at=4.0, frames=2)
    perf._record(8, 16_666_667, at=4.1)
    perf._record(7, 16_666_667, at=4.2)
    newest, frames = perf.frames_since(3.0)
    assert newest == 4.2
    assert [at for at, _ns in frames] == [4.0, 4.0, 4.2]
    assert [ns for _at, ns in frames] == [16_666_667, 16_666_667, 16_666_667]
    assert perf.frames_since(4.0)[1] == [(4.2, 16_666_667)]


def test_a_hitch_inside_a_bucket_keeps_its_real_length():
    perf = gp.GamescopePerf(app_id=lambda: 7, clock=lambda: 5.0, python="", retain_s=10.0)
    perf._record(7, 150_000_000, at=4.0, frames=4, longest_ns=100_000_000)
    frames = [ns for _at, ns in perf.frames_since(0.0)[1]]
    assert frames[0] == 100_000_000
    assert frames[1:] == [16_666_666] * 3
    assert sum(frames) == 149_999_998


def test_helper_lines_carry_the_longest_frame_and_old_lines_still_parse():
    assert gp.parse_bucket("12.5 7 4 150000000 100000000") == (12.5, 7, 4, 150_000_000, 100_000_000)
    assert gp.parse_bucket("12.5 7 4 150000000") == (12.5, 7, 4, 150_000_000, None)


def test_helper_reports_the_longest_frame_of_each_bucket(monkeypatch, capsys):
    lines = []
    monkeypatch.setattr(gp.sys.stdout, "write", lambda text: lines.append(text))
    monkeypatch.setattr(gp.sys.stdout, "flush", lambda: None)
    emit, flush = gp._bucketer(clock=lambda: 0.0)
    emit(0.0, 7, 16_000_000)
    emit(0.1, 7, 90_000_000)
    emit(0.2, 7, 16_000_000)
    flush(0.3)
    assert lines == ["0.300000 7 3 122000000 90000000\n"]


def test_frame_stats_support_needs_the_v6_protocol(short_root):
    run = _socket_dir(short_root)
    old = FakeGamescope(str(run / "gamescope-0"), version=5)
    try:
        assert gp.supports_perf_stats(str(short_root)) is False
    finally:
        old.close()
    current = FakeGamescope(str(run / "gamescope-1"), version=6)
    try:
        assert gp.supports_perf_stats(str(short_root)) is True
    finally:
        current.close()


def test_no_gamescope_means_no_frame_stats(tmp_path):
    assert gp.supports_perf_stats(str(tmp_path)) is False
