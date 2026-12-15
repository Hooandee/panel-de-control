"""Frame transfer over an open GATT link, independent of the Bluetooth stack."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from . import protocol

_INFO_TIMEOUT_S = 5.0
_FIRST_ACK_S = 0.5
_ACK_S = 5.0
SYNC_EVERY = 20
# A slow BlueZ answers each write within its own timeout; the whole frame still has to end.
TRANSFER_DEADLINE_S = 30.0


class LinkError(Exception):
    def __init__(self, stage: str, detail: str = ""):
        super().__init__(f"{stage}: {detail}" if detail else stage)
        self.stage = stage


class Gatt(Protocol):
    def write(self, data: bytes, response: bool) -> None: ...
    def notification(self, timeout: float) -> bytes | None: ...
    def drain(self) -> None: ...


@dataclass(frozen=True)
class Sent:
    packets: int
    seconds: float
    fast: bool
    info: protocol.DeviceInfo


class Session:
    def __init__(self, gatt: Gatt, clock: Callable[[], float] = time.monotonic):
        self._gatt, self._clock = gatt, clock
        self._notify_acks: bool | None = None

    def _write(self, data: bytes, response: bool) -> None:
        self._gatt.write(protocol.check_outgoing(data), response)

    def _wait(self, accept: Callable[[bytes], bool], timeout: float) -> bytes | None:
        end = self._clock() + timeout
        while (left := end - self._clock()) > 0:
            data = self._gatt.notification(left)
            if data is None:
                return None
            if accept(data):
                return data
        return None

    def query_info(self) -> protocol.DeviceInfo:
        self._gatt.drain()
        self._write(protocol.query_info_command(), True)
        reply = self._wait(lambda d: protocol.parse_response(d, protocol.CMD_QUERY_INFO) is not None, _INFO_TIMEOUT_S)
        info = protocol.parse_info(protocol.parse_response(reply, protocol.CMD_QUERY_INFO))
        if info is None:
            raise LinkError("info", "no answer" if reply is None else bytes(reply).hex())
        return info

    def send_frame(self, frame: bytes, fast: bool = True, info: protocol.DeviceInfo | None = None) -> Sent:
        """Fast mode writes without response and syncs every SYNC_EVERY packets; safe mode waits on
        every packet, which some firmware acknowledges by notification instead.

        The caller may pass the answer to its own info query, to look at what the panel said about
        itself before deciding to spend its battery on a frame.
        """
        if len(frame) != protocol.FRAME_BYTES:
            raise LinkError("frame", f"{len(frame)} bytes")
        # The firmware only draws a frame that follows an info query.
        info = info if info is not None else self.query_info()
        if not info.is_panel():
            raise LinkError("geometry", f"{info.width}x{info.height} mode {info.color_mode}")
        size = info.packet_size
        total = (len(frame) + size - 1) // size
        started = self._clock()
        self._gatt.drain()
        for index in range(total):
            if self._clock() - started > TRANSFER_DEADLINE_S:
                raise LinkError("timeout", f"packet {index + 1}/{total}")
            packet = protocol.data_packet(index, frame[index * size:(index + 1) * size], size)
            last = index == total - 1
            if fast:
                self._write(packet, (index + 1) % SYNC_EVERY == 0 or last)
                continue
            self._write(packet, True)
            if self._notify_acks is False:
                continue
            reply = self._wait(lambda d: protocol.data_ack(d) is not None,
                               _FIRST_ACK_S if self._notify_acks is None else _ACK_S)
            status = protocol.data_ack(reply)
            if status == "ok":
                self._notify_acks = True
            elif status is None:
                if self._notify_acks:
                    raise LinkError("ack", f"packet {index + 1}/{total}")
                self._notify_acks = False
            else:
                raise LinkError(status, f"packet {index + 1}/{total}")
        return Sent(packets=total, seconds=self._clock() - started, fast=fast, info=info)
