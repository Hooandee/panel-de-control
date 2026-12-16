"""Private InputPlumber profile for Steam Deck. Never replace Steam's controller."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

PADDLES = {"LeftPaddle1": "L4", "LeftPaddle2": "L5", "RightPaddle1": "R4", "RightPaddle2": "R5"}
SCREENSHOT = {"gamepad": "Screenshot"}


def documents(overrides):
    mapping = []
    for button, (action,) in overrides.items():
        target = {"dbus": "ui_screenshot"} if action == SCREENSHOT else {"keyboard": action["key"]}
        mapping.append({"name": button, "source_event": {"gamepad": {"button": button}},
                        "target_events": [target]})
    device = {
        "version": 1, "kind": "CompositeDevice", "name": "Panel rear buttons",
        "matches": [{"dmi_data": {"product_name": name, "sys_vendor": "Valve"}}
                    for name in ("Galileo", "Jupiter")],
        "source_devices": [{
            "group": "gamepad", "passthrough": True,
            "hidraw": {"vendor_id": 0x28de, "product_id": 0x1205, "interface_num": 2},
            "events": {"include": [f"Gamepad:Button:{button}" for button in overrides]},
        }],
        "options": {"auto_manage": True},
        "target_devices": ["keyboard"] if any("key" in a for a, in overrides.values()) else [],
    }
    return device, {"version": 1, "kind": "DeviceProfile", "name": "Panel paddles", "mapping": mapping}


def run(folder, overrides):
    # This file runs under system Python as the session user, on a private bus.
    import dbus
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from gamescope_perf import take_screenshot

    device, profile = documents(overrides)
    args = ["/usr/bin/bwrap", "--die-with-parent", "--ro-bind", "/", "/",
            "--dev-bind", "/dev", "/dev", "--proc", "/proc", "--chdir", str(folder)]
    if Path("/etc/inputplumber").exists():
        args.extend(["--tmpfs", "/etc/inputplumber"])
    for name, data in (("devices", device), ("profiles", profile)):
        path = folder / name
        path.mkdir()
        (path / "default.yaml").write_text(json.dumps(data))
        args.extend(["--ro-bind", str(path), f"/usr/share/inputplumber/{name}"])

    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    system = dbus.SystemBus()
    loop = GLib.MainLoop()
    service = "org.shadowblip.InputPlumber"
    root = "/org/shadowblip/InputPlumber"
    system.watch_name_owner(service, lambda name: loop.quit() if name else None)
    if system.name_has_owner(service):
        raise RuntimeError("resident_manager_active")
    os.environ["DBUS_SYSTEM_BUS_ADDRESS"] = os.environ["DBUS_SESSION_BUS_ADDRESS"]

    def event(action, value):
        if action == "ui_screenshot" and value == 1:
            # Steam consumes this file. Bound leftovers if the gallery is unavailable.
            for old in sorted(folder.glob("capture-*.png"))[:-2]:
                old.unlink(missing_ok=True)
            path = folder / f"capture-{time.time_ns()}.png"
            print("captured" if take_screenshot(str(path)) else "capture_failed", flush=True)

    bus.add_signal_receiver(event, "InputEvent", "org.shadowblip.Input.DBusDevice",
                            path=root + "/devices/target/dbus0")
    GLib.io_add_watch(sys.stdin, GLib.IO_HUP | GLib.IO_ERR, lambda *_: loop.quit())
    with subprocess.Popen([*args, "/usr/bin/inputplumber", "run"], stdout=subprocess.DEVNULL,
                          stdin=subprocess.DEVNULL) as child:
        try:
            expected = set(device["source_devices"][0]["events"]["include"])
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline and child.poll() is None:
                try:
                    obj = bus.get_object(service, root + "/CompositeDevice0", introspect=False)
                    props = dbus.Interface(obj, "org.freedesktop.DBus.Properties")
                    filters = props.Get("org.shadowblip.Input.CompositeDevice", "FilterableEvents", timeout=0.4)
                    keyboard_ready = not device["target_devices"] or any(
                        name.read_text().strip() == "InputPlumber Keyboard"
                        for name in Path("/sys/class/input").glob("event*/device/name")
                    )
                    if keyboard_ready and len(filters) == 1 and set(next(iter(filters.values()))) == expected:
                        break
                except (dbus.DBusException, OSError):
                    pass
                time.sleep(0.05)
            else:
                raise RuntimeError("paddle_filter_unavailable")
            bus.watch_name_owner(service, lambda name: None if name else loop.quit())
            print("ready", flush=True)
            loop.run()
        finally:
            child.terminate()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="pdc-paddles-") as directory:
        run(Path(directory), json.loads(sys.argv[1]))
