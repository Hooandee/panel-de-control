"""Wire protocol of the JSAUX E-INK faceplate (BLE, Nordic UART service).

Commands are `AC <cmd> ... CA` written to the RX characteristic; the panel answers with
`91 <cmd> ... 19` notifications. Only the two commands of the vendor's open host app are allowed:
the panel also exposes a Telink OTA service, and 0x04 is chip firmware flashing.
"""

from dataclasses import dataclass

SERVICE_UUID = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
WRITE_UUID = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
NOTIFY_UUID = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"
ADVERTISED_NAME = "JSAUX E-INK"
MANUFACTURER_ID = 0x05B9

WIDTH, HEIGHT = 648, 480
STRIDE = WIDTH // 8
FRAME_BYTES = STRIDE * HEIGHT

HEADER_CMD, FOOTER_CMD = 0xAC, 0xCA
HEADER_RSP, FOOTER_RSP = 0x91, 0x19
CMD_QUERY_INFO = 0x00
CMD_SEND_DATA = 0x02
ALLOWED_COMMANDS = frozenset({CMD_QUERY_INFO, CMD_SEND_DATA})
DISPLAY_AB = 0x02


class ProtocolError(Exception):
    pass


@dataclass(frozen=True)
class DeviceInfo:
    dual: bool
    color_mode: int
    width: int
    height: int
    packet_size: int
    battery: int

    def is_panel(self) -> bool:
        """The geometry this driver renders for; anything else is another JSAUX product."""
        return (not self.dual and self.color_mode == 0 and self.width == WIDTH and self.height == HEIGHT
                and 0 < self.packet_size <= 512)


def is_display_name(name: object) -> bool:
    if not isinstance(name, str):
        return False
    return " ".join(name.strip().upper().replace("_", " ").split()) == ADVERTISED_NAME


def check_outgoing(frame: bytes) -> bytes:
    """Last gate before the radio: a well-formed command whose code is on the allow list."""
    if len(frame) < 3 or frame[0] != HEADER_CMD or frame[-1] != FOOTER_CMD or frame[1] not in ALLOWED_COMMANDS:
        raise ProtocolError(f"refusing to send {bytes(frame[:4]).hex()}")
    return frame


def query_info_command() -> bytes:
    return bytes([HEADER_CMD, CMD_QUERY_INFO, DISPLAY_AB, FOOTER_CMD])


def data_packet(index: int, chunk: bytes, size: int) -> bytes:
    if not 0 <= index <= 0xFFFF or not 0 < len(chunk) <= size:
        raise ProtocolError("packet out of range")
    return bytes([HEADER_CMD, CMD_SEND_DATA, index >> 8, index & 0xFF]) + chunk.ljust(size, b"\x00") + bytes([FOOTER_CMD])


def parse_response(frame: bytes | None, command: int) -> bytes | None:
    if not frame or len(frame) < 4 or frame[0] != HEADER_RSP or frame[1] != command or frame[-1] != FOOTER_RSP:
        return None
    return bytes(frame[2:-1])


def parse_info(payload: bytes | None) -> DeviceInfo | None:
    if payload is None or len(payload) != 9:
        return None
    return DeviceInfo(
        dual=payload[0] == 0x00,
        color_mode=payload[1],
        width=payload[2] << 8 | payload[3],
        height=payload[4] << 8 | payload[5],
        packet_size=payload[6] << 8 | payload[7],
        battery=max(0, min(100, payload[8])),
    )


def info_from_advert(data: bytes | None) -> DeviceInfo | None:
    """The manufacturer data carries the reversed MAC followed by a complete info frame."""
    raw = bytes(data or b"")
    start = raw.find(bytes([HEADER_RSP, CMD_QUERY_INFO]))
    while start >= 0:
        info = parse_info(parse_response(raw[start:start + 12], CMD_QUERY_INFO))
        if info is not None:
            return info
        start = raw.find(bytes([HEADER_RSP, CMD_QUERY_INFO]), start + 1)
    return None


def data_ack(frame: bytes | None) -> str | None:
    """`ok`, `rejected` or `invalid` for a data-packet notification; None when it is not one."""
    if not frame or len(frame) < 2 or frame[0] != HEADER_RSP or frame[1] != CMD_SEND_DATA:
        return None
    payload = parse_response(frame, CMD_SEND_DATA)
    if payload == b"\x00":
        return "ok"
    if payload == b"\x01":
        return "rejected"
    return "invalid"
