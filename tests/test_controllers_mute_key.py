import asyncio
import struct
import threading

from controllers import mute_key
from test_fan_control_rpc import _make_plugin_fixture


def _key(code, value):
    return struct.pack("llHHi", 0, 0, 1, code, value) + struct.pack("llHHi", 0, 0, 0, 0, 0)


def test_each_press_of_mute_toggles_once_and_volume_is_left_to_steam():
    pressed = []
    watch = mute_key.MuteKey(lambda: pressed.append(1))
    chord = mute_key._MuteChord()
    for frame in (_key(113, 1), _key(113, 2), _key(113, 0), _key(115, 1), _key(115, 0), _key(113, 1), _key(113, 0),
                  _key(42, 1), _key(113, 1), _key(113, 0), _key(42, 0)):  # another button held as Shift
        watch._consume(chord, 1, frame)
    assert len(pressed) == 3


def test_only_game_mode_needs_help(tmp_path, monkeypatch):
    ran, stop = [], threading.Event()
    monkeypatch.setattr(mute_key, "find_session", lambda: (1000, str(tmp_path), "deck"))
    monkeypatch.setattr(mute_key, "session_command", lambda session, argv: (argv, {}, {}))
    monkeypatch.setattr(mute_key, "_loginctl", lambda *_: "")
    monkeypatch.setattr(mute_key.subprocess, "run", lambda argv, **_: ran.append(argv))
    mute_key.toggle_mute(stop)
    (tmp_path / "gamescope-0").touch()
    mute_key.toggle_mute(stop)
    (tmp_path / "wayland-0").touch()  # a game in gamescope on the desktop
    mute_key.toggle_mute(stop)
    assert ran == [["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"]]


def test_a_press_still_looking_up_the_session_is_dropped_when_mute_is_unassigned(monkeypatch):
    ran = []
    watch = mute_key.MuteKey()
    monkeypatch.setattr(mute_key, "find_session", lambda: (1000, "/run", "deck"))
    monkeypatch.setattr(mute_key, "session_command", lambda session, argv: (argv, {}, {}))
    monkeypatch.setattr(mute_key, "in_game_mode", lambda *_: watch.stop.set() or True)
    monkeypatch.setattr(mute_key.subprocess, "run", lambda argv, **_: ran.append(argv))
    watch.notify()
    assert ran == []


def test_the_keyboard_is_read_only_while_a_button_is_set_to_mute(tmp_path, monkeypatch):
    plugin = _make_plugin_fixture(tmp_path, monkeypatch)()
    plugin._init()
    overrides = {"LeftPaddle2": [{"key": "KeyMute"}]}
    monkeypatch.setattr(plugin._controller_backend, "effective_overrides", lambda appid: overrides)
    monkeypatch.setattr(mute_key.MuteKey, "start", lambda self: None)
    plugin._sync_mute_key()
    watch = plugin._mute_key
    plugin._sync_mute_key()
    assert watch is not None and plugin._mute_key is watch

    overrides = {"LeftPaddle2": [{"key": "KeyVolumeUp"}, {"gamepad": "South"}]}
    asyncio.run(plugin.reset_controller("global"))
    assert plugin._mute_key is None and watch.stop.is_set()


def test_turning_controllers_off_stops_listening_and_on_resumes(tmp_path, monkeypatch):
    plugin = _make_plugin_fixture(tmp_path, monkeypatch)()
    plugin._init()
    monkeypatch.setattr(plugin._controller_backend, "effective_overrides",
                        lambda appid: {"LeftPaddle2": [{"key": "KeyMute"}]})
    monkeypatch.setattr(mute_key.MuteKey, "start", lambda self: None)
    plugin._sync_mute_key()
    watch = plugin._mute_key

    asyncio.run(plugin.set_ui_module("mandos", True))
    assert plugin._mute_key is None and watch.stop.is_set()

    asyncio.run(plugin.set_ui_module("mandos", False))
    assert plugin._mute_key not in (None, watch) and not plugin._mute_key.stop.is_set()


def test_mute_stops_before_the_shutdown_waits_for_the_hardware(tmp_path, monkeypatch):
    plugin = _make_plugin_fixture(tmp_path, monkeypatch)()
    plugin._init()
    monkeypatch.setattr(plugin._controller_backend, "effective_overrides",
                        lambda appid: {"LeftPaddle2": [{"key": "KeyMute"}]})
    monkeypatch.setattr(mute_key.MuteKey, "start", lambda self: None)
    plugin._sync_mute_key()
    watch, stopped = plugin._mute_key, []
    drain = plugin._drain_offloaded_sync
    monkeypatch.setattr(plugin, "_drain_offloaded_sync",
                        lambda timeout: stopped.append(watch.stop.is_set()) or drain(timeout))
    plugin._shutdown_hardware("unload")
    assert stopped == [True]


def _session(monkeypatch, shown):
    def run(argv, **_):
        text = "1\n" if argv[1] == "show-user" else shown
        return mute_key.subprocess.CompletedProcess(argv, 0, stdout=text)
    monkeypatch.setattr(mute_key.subprocess, "run", run)


def test_the_login_session_tells_game_mode_from_a_desktop(tmp_path, monkeypatch):
    runtime = str(tmp_path)
    (tmp_path / "gamescope-0").touch()
    for shown, expected in (
        ("Type=wayland\nDesktop=gamescope\n", True),
        ("Type=wayland\nDesktop=gamescope-session-steam\n", True),
        ("Type=x11\nDesktop=KDE\n", False),  # a game in gamescope on the desktop, or its leftover socket
        ("Type=wayland\nDesktop=KDE\n", False),
        ("Type=x11\nDesktop=\n", False),
        ("Type=wayland\nDesktop=\n", True),
    ):
        _session(monkeypatch, shown)
        assert mute_key.in_game_mode(1000, runtime) is expected, shown


def test_without_a_named_session_the_wayland_sockets_decide(tmp_path, monkeypatch):
    runtime = str(tmp_path)
    _session(monkeypatch, "")
    assert mute_key.in_game_mode(1000, runtime) is False
    (tmp_path / "gamescope-0").touch()
    (tmp_path / "wayland-0.lock").touch()
    assert mute_key.in_game_mode(1000, runtime) is True
    (tmp_path / "wayland-0").touch()
    assert mute_key.in_game_mode(1000, runtime) is False
