import struct

EVENT = struct.Struct("llHHi")


def supports_key(path, code):
    words = (path / "device/capabilities/key").read_text().split()
    word, bit = divmod(code, 64)
    return word < len(words) and bool(int(words[-1 - word], 16) & (1 << bit))


def events(reader, fd, data):
    for _, _, kind, code, value in EVENT.iter_unpack(data):
        if kind == 0 and code == 3:  # SYN_DROPPED invalidates the stream through the next SYN_REPORT.
            reader.dropped = True
        elif reader.dropped:
            if kind == 0 and code == 0:
                reader.sync(fd)
                reader.dropped = False
        else:
            yield kind, code, value
