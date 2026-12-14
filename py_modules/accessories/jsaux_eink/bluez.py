"""BlueZ over D-Bus (jeepney): passive discovery from BlueZ's cache, bounded LE scans and one GATT link.

The panel is never paired. Reading BlueZ's object tree costs the panel nothing; a scan only listens
for advertisements; a link is opened for a transfer and closed after it.
"""

import os
import select
import time
from collections.abc import Callable
from dataclasses import dataclass

from jeepney import DBusAddress, new_method_call
from jeepney.io.blocking import DBusConnection, open_dbus_connection
from jeepney.wrappers import DBusErrorResponse, unwrap_msg

from . import protocol
from .session import LinkError

BLUEZ = "org.bluez"
_CALL_TIMEOUT_S = 10.0
_CONNECT_TIMEOUT_S = 25.0
_RESOLVE_TIMEOUT_S = 10.0


@dataclass(frozen=True)
class Advert:
    address: str
    path: str
    name: str | None
    rssi: int | None
    connected: bool
    info: protocol.DeviceInfo | None


@dataclass(frozen=True)
class Snapshot:
    adapter: str | None
    powered: bool
    adverts: tuple[Advert, ...]


def _system_bus() -> DBusConnection:
    return open_dbus_connection(bus="SYSTEM", enable_fds=True)


def _value(props: dict, name: str):
    item = props.get(name)
    return item[1] if isinstance(item, tuple) and len(item) == 2 else None


class _Bus:
    def __init__(self, conn: DBusConnection):
        self.conn = conn

    def call(self, path: str, interface: str, method: str, signature: str | None = None, body: tuple = (),
             timeout: float = _CALL_TIMEOUT_S) -> tuple:
        message = new_method_call(DBusAddress(path, bus_name=BLUEZ, interface=interface), method, signature, body)
        return unwrap_msg(self.conn.send_and_get_reply(message, timeout=timeout))

    def objects(self) -> dict:
        return self.call("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")[0]

    def prop(self, path: str, interface: str, name: str):
        return self.call(path, "org.freedesktop.DBus.Properties", "Get", "ss", (interface, name))[0][1]


def _snapshot(objects: dict) -> Snapshot:
    adapter, powered = None, False
    for path, interfaces in sorted(objects.items()):
        props = interfaces.get("org.bluez.Adapter1")
        if props is not None:
            adapter, powered = path, bool(_value(props, "Powered"))
            break
    adverts = []
    for path, interfaces in objects.items():
        props = interfaces.get("org.bluez.Device1")
        if props is None:
            continue
        name = _value(props, "Name") or _value(props, "Alias")
        uuids = [str(u).lower() for u in _value(props, "UUIDs") or []]
        if not protocol.is_display_name(name) and protocol.SERVICE_UUID not in uuids:
            continue
        maker = _value(props, "ManufacturerData") or {}
        raw = maker.get(protocol.MANUFACTURER_ID)
        rssi = _value(props, "RSSI")
        adverts.append(Advert(
            address=str(_value(props, "Address") or ""),
            path=path,
            name=name if isinstance(name, str) else None,
            rssi=int(rssi) if isinstance(rssi, int) else None,
            connected=bool(_value(props, "Connected")),
            info=protocol.info_from_advert(raw[1] if isinstance(raw, tuple) else None),
        ))
    return Snapshot(adapter=adapter, powered=powered, adverts=tuple(sorted(adverts, key=lambda a: a.address)))


class GattLink:
    """An open connection to one panel. Writes only ever reach the Nordic UART RX characteristic."""

    def __init__(self, bus: _Bus, device: str, sleep: Callable[[float], None], clock: Callable[[], float]):
        self._bus, self._device = bus, device
        self._fd: int | None = None
        self._write_path: str | None = None
        self._connected = False
        try:
            self._open(sleep, clock)
        except (DBusErrorResponse, TimeoutError, OSError) as error:
            self.close()
            raise LinkError("connect" if not self._connected else "services", _describe(error)) from None
        except LinkError:
            self.close()
            raise

    def _open(self, sleep, clock) -> None:
        self._bus.call(self._device, "org.bluez.Device1", "Connect", timeout=_CONNECT_TIMEOUT_S)
        self._connected = True
        end = clock() + _RESOLVE_TIMEOUT_S
        while not self._bus.prop(self._device, "org.bluez.Device1", "ServicesResolved"):
            if clock() >= end:
                raise LinkError("services", "not resolved")
            sleep(0.1)
        objects = self._bus.objects()
        service = next((path for path, ifs in objects.items() if path.startswith(self._device + "/")
                        and str(_value(ifs.get("org.bluez.GattService1", {}), "UUID")).lower() == protocol.SERVICE_UUID),
                       None)
        if service is None:
            raise LinkError("services", "no uart service")
        chars = {str(_value(ifs["org.bluez.GattCharacteristic1"], "UUID")).lower(): path
                 for path, ifs in objects.items()
                 if path.startswith(service + "/") and "org.bluez.GattCharacteristic1" in ifs}
        self._write_path, notify = chars.get(protocol.WRITE_UUID), chars.get(protocol.NOTIFY_UUID)
        if self._write_path is None or notify is None:
            raise LinkError("services", "uart characteristics missing")
        try:
            handle, _mtu = self._bus.call(notify, "org.bluez.GattCharacteristic1", "AcquireNotify", "a{sv}", ({},))
        except DBusErrorResponse as error:
            raise LinkError("notify", _describe(error)) from None
        self._fd = handle.to_raw_fd()

    def write(self, data: bytes, response: bool) -> None:
        protocol.check_outgoing(data)
        try:
            self._bus.call(self._write_path, "org.bluez.GattCharacteristic1", "WriteValue", "aya{sv}",
                           (bytes(data), {"type": ("s", "request" if response else "command")}))
        except (DBusErrorResponse, TimeoutError, OSError) as error:
            raise LinkError("write", _describe(error)) from None

    def notification(self, timeout: float) -> bytes | None:
        if self._fd is None:
            raise LinkError("notify", "closed")
        if not select.select([self._fd], [], [], max(0.0, timeout))[0]:
            return None
        try:
            data = os.read(self._fd, 512)
        except OSError as error:
            raise LinkError("notify", str(error)) from None
        if not data:
            raise LinkError("disconnected")
        return data

    def drain(self) -> None:
        while self.notification(0) is not None:
            pass

    def close(self) -> None:
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None
        if self._connected:
            self._connected = False
            try:
                self._bus.call(self._device, "org.bluez.Device1", "Disconnect")
            except (DBusErrorResponse, TimeoutError, OSError):
                pass
        self._bus.conn.close()


def _describe(error: Exception) -> str:
    if isinstance(error, DBusErrorResponse):
        detail = error.data[0] if error.data and isinstance(error.data[0], str) else ""
        return f"{error.name}: {detail}" if detail else str(error.name)
    return type(error).__name__


class BlueZ:
    def __init__(self, bus_factory: Callable[[], DBusConnection] = _system_bus,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic):
        self._bus_factory, self._sleep, self._clock = bus_factory, sleep, clock

    def snapshot(self) -> Snapshot:
        conn = self._bus_factory()
        try:
            return _snapshot(_Bus(conn).objects())
        finally:
            conn.close()

    def discover(self, seconds: float, done: Callable[[Snapshot], bool]) -> Snapshot:
        """Listen for LE advertisements until `done` or the time runs out. BlueZ ends the scan if we
        drop the connection, so the scan never outlives this call."""
        conn = self._bus_factory()
        bus = _Bus(conn)
        try:
            snap = _snapshot(bus.objects())
            if snap.adapter is None or not snap.powered or done(snap):
                return snap
            bus.call(snap.adapter, "org.bluez.Adapter1", "SetDiscoveryFilter", "a{sv}",
                     ({"Transport": ("s", "le"), "DuplicateData": ("b", False)},))
            try:
                bus.call(snap.adapter, "org.bluez.Adapter1", "StartDiscovery")
            except DBusErrorResponse as error:
                if error.name != "org.bluez.Error.InProgress":
                    raise
            end = self._clock() + seconds
            try:
                while self._clock() < end:
                    self._sleep(0.5)
                    snap = _snapshot(bus.objects())
                    if done(snap):
                        break
            finally:
                try:
                    bus.call(snap.adapter, "org.bluez.Adapter1", "StopDiscovery")
                except DBusErrorResponse:
                    pass
            return snap
        except (DBusErrorResponse, TimeoutError, OSError) as error:
            raise LinkError("scan", _describe(error)) from None
        finally:
            conn.close()

    def open(self, advert: Advert) -> GattLink:
        """A failed open has already disconnected and closed its bus connection."""
        try:
            conn = self._bus_factory()
        except OSError as error:
            raise LinkError("bus", str(error)) from None
        return GattLink(_Bus(conn), advert.path, self._sleep, self._clock)
