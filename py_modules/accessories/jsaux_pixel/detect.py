"""Find the panel's CH340 bridge and anything else holding it open."""

import os
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

_VENDOR = "1a86"
_PRODUCT = "7523"
# USB root ports the official app treats as able to feed the panel's full current (Steam
# Machine). Anything else, hubs included, gets the weak-supply brightness ceiling.
STRONG_SUPPLY_PORTS = frozenset({"7-1", "5-1", "1-2"})
_BOOT_ID = Path("/proc/sys/kernel/random/boot_id")


@dataclass(frozen=True)
class PanelPort:
    dev: str
    bus_port: str
    strong_supply: bool
    # Bus and device number change on every plug-in or power loss, when the panel restarts on its
    # firmware animation instead of the last GIF. A cold boot can hand out the same numbers again,
    # so the boot id is part of it too.
    session: str | None = None


@dataclass(frozen=True)
class UsbPresence:
    """The bridge as USB sees it, whether or not a serial driver exposed a tty for it."""
    bus_port: str
    interfaces: tuple[str, ...]
    driver: str | None
    tty: str | None
    session: str | None = None


def find_panel(sys_root: Path = Path("/sys")) -> PanelPort | None:
    root = Path(sys_root)
    for links in (root / "bus/usb-serial/devices", None):
        for name, node in _serial_nodes(root, links):
            try:
                usb_device = node.resolve().parent.parent
                vendor = (usb_device / "idVendor").read_text().strip()
                product = (usb_device / "idProduct").read_text().strip()
            except OSError:
                continue
            if (vendor, product) == (_VENDOR, _PRODUCT):
                bus_port = usb_device.name
                return PanelPort(f"/dev/{name}", bus_port, bus_port in STRONG_SUPPLY_PORTS, _session(usb_device))
    presence = next((p for p in find_usb(root) if p.tty is not None), None)
    if presence is not None:
        return PanelPort(f"/dev/{presence.tty}", presence.bus_port, presence.bus_port in STRONG_SUPPLY_PORTS,
                         presence.session)
    return None


def find_usb(sys_root: Path = Path("/sys")) -> list[UsbPresence]:
    """Every bridge USB lists, ordered by bus and port numbers rather than by text."""
    try:
        devices = list((Path(sys_root) / "bus/usb/devices").iterdir())
    except OSError:
        return []
    found = []
    for device in sorted(devices, key=lambda d: _port_order(d.name)):
        if ":" in device.name:
            continue
        try:
            if ((device / "idVendor").read_text().strip(), (device / "idProduct").read_text().strip()) != (_VENDOR, _PRODUCT):
                continue
            interfaces = sorted(entry for entry in device.iterdir() if ":" in entry.name and entry.is_dir())
        except OSError:
            continue
        driver = next((name for name in map(_driver_name, interfaces) if name), None)
        tty = next((name for name in map(_tty_name, interfaces) if name), None)
        found.append(UsbPresence(device.name, tuple(i.name for i in interfaces), driver, tty, _session(device)))
    return found


def _port_order(name: str) -> tuple:
    return tuple(int(part) if part.isdigit() else -1 for part in name.replace("-", ".").split("."))


def _driver_name(interface: Path) -> str | None:
    try:
        return os.readlink(interface / "driver").rsplit("/", 1)[-1]
    except OSError:
        return None


def _tty_name(interface: Path) -> str | None:
    try:
        for parent in (interface, interface / "tty"):
            for child in sorted(parent.iterdir()):
                if child.name.startswith(("ttyUSB", "ttyACM")):
                    return child.name
    except OSError:
        return None
    return None


def rebind_driver(presence: UsbPresence, sys_root: Path = Path("/sys"),
                  run: Callable[..., object] = subprocess.run) -> str | None:
    """Hands an unbound interface to ch341; returns the error text, or None when it is bound."""
    if not presence.interfaces:
        return "no interface"
    root = Path(sys_root)
    drivers = root / "bus/usb/drivers/ch341"
    try:
        if not drivers.is_dir():
            run(["modprobe", "ch341"], timeout=10, check=True, capture_output=True)
        if _driver_name(root / "bus/usb/devices" / presence.bus_port / presence.interfaces[0]):
            return None
        (drivers / "bind").write_text(presence.interfaces[0])
    except (OSError, subprocess.SubprocessError) as error:
        return str(error) or type(error).__name__
    return None


def _serial_nodes(root: Path, links: Path | None) -> list[tuple[str, Path]]:
    """usb-serial bindings first; the ttyUSB* `device` links resolve to the same port node."""
    try:
        if links is not None:
            return [(link.name, link) for link in sorted(links.iterdir())]
        return [(tty.name, tty / "device") for tty in sorted((root / "class/tty").glob("ttyUSB*"))]
    except OSError:
        return []


def _session(usb_device: Path) -> str | None:
    try:
        bus = (usb_device / "busnum").read_text().strip()
        number = (usb_device / "devnum").read_text().strip()
    except OSError:
        return None
    try:
        boot = _BOOT_ID.read_text().strip()
    except OSError:
        boot = "?"
    return f"{usb_device.name}:{bus}:{number}:{boot}"


def port_holders(dev: str, proc_root: Path = Path("/proc"), own_pid: int | None = None) -> list[tuple[int, str]]:
    own = os.getpid() if own_pid is None else own_pid
    holders = []
    try:
        entries = list(Path(proc_root).iterdir())
    except OSError:
        return holders
    for entry in entries:
        if not entry.name.isdigit() or int(entry.name) == own:
            continue
        try:
            fds = list((entry / "fd").iterdir())
        except OSError:
            continue
        if any(_points_to(fd, dev) for fd in fds) and not _frozen(entry):
            try:
                comm = (entry / "comm").read_text().strip()
            except OSError:
                comm = ""
            holders.append((int(entry.name), comm))
    return sorted(holders)


def _frozen(entry: Path) -> bool:
    """A stopped process, such as a copy of Panel that Decky lost, keeps the port open but never uses it."""
    try:
        return (entry / "stat").read_text(errors="replace").rpartition(")")[2].split()[:1] == ["T"]
    except OSError:
        return False


def _points_to(fd: Path, dev: str) -> bool:
    try:
        return os.readlink(fd) == dev
    except OSError:
        return False
