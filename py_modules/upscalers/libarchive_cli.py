"""bsdtar's `-tf`, `-tvf` and `-xf` for systems that ship libarchive but not its command line tools.

Run with the system's own Python, never imported by the backend: Decky's bundled libraries would be loaded in place
of the ones the system's libarchive was built against."""

import ctypes
import ctypes.util
import os
import stat
import sys

EOF, OK, WARN = 1, 0, -20
BLOCK = 1024 * 1024


class ArchiveError(Exception):
    pass


def load():
    lib = ctypes.CDLL(ctypes.util.find_library("archive") or "libarchive.so.13")
    pointer, text, number = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int
    for name, result, arguments in (
        ("archive_read_new", pointer, []),
        ("archive_read_support_filter_all", number, [pointer]),
        ("archive_read_support_format_rar", number, [pointer]),
        ("archive_read_support_format_rar5", number, [pointer]),
        ("archive_read_open_filename", number, [pointer, text, ctypes.c_size_t]),
        ("archive_read_next_header", number, [pointer, ctypes.POINTER(pointer)]),
        ("archive_read_data", ctypes.c_ssize_t, [pointer, pointer, ctypes.c_size_t]),
        ("archive_read_free", number, [pointer]),
        ("archive_error_string", text, [pointer]),
        ("archive_entry_pathname_utf8", text, [pointer]),
        ("archive_entry_filetype", ctypes.c_uint, [pointer]),
        ("archive_entry_size", ctypes.c_int64, [pointer]),
        ("archive_entry_symlink_utf8", text, [pointer]),
        ("archive_entry_hardlink_utf8", text, [pointer]),
    ):
        function = getattr(lib, name)
        function.restype, function.argtypes = result, arguments
    return lib


def entries(lib, path):
    """(name, kind, size, read) for each member; `read` yields its bytes."""
    archive = lib.archive_read_new()

    def check(code):
        if code < WARN:
            raise ArchiveError((lib.archive_error_string(archive) or b"unreadable archive").decode("utf-8", "replace"))
        return code

    try:
        lib.archive_read_support_filter_all(archive)
        check(lib.archive_read_support_format_rar(archive))
        check(lib.archive_read_support_format_rar5(archive))
        check(lib.archive_read_open_filename(archive, os.fsencode(path), BLOCK))
        entry = ctypes.c_void_p()
        buffer = ctypes.create_string_buffer(BLOCK)

        def read():
            while count := lib.archive_read_data(archive, buffer, BLOCK):
                if count < 0:
                    check(min(count, WARN - 1))
                yield buffer.raw[:count]

        while check(lib.archive_read_next_header(archive, ctypes.byref(entry))) != EOF:
            raw = lib.archive_entry_pathname_utf8(entry)
            if raw is None or b"\n" in raw:
                raise ArchiveError("unreadable member name")
            mode = lib.archive_entry_filetype(entry)
            if lib.archive_entry_symlink_utf8(entry) or lib.archive_entry_hardlink_utf8(entry):
                kind = "l"
            else:
                kind = "-" if stat.S_ISREG(mode) else "d" if stat.S_ISDIR(mode) else "?"
            yield raw.decode("utf-8"), kind, lib.archive_entry_size(entry), read
    finally:
        lib.archive_read_free(archive)


def extract(lib, path, destination, wanted):
    missing = set(wanted)
    for name, kind, _, read in entries(lib, path):
        if kind == "d" or wanted and name not in wanted:
            continue
        if kind != "-" or name.startswith("/") or ".." in name.split("/"):
            raise ArchiveError("unsafe member")
        target = os.path.join(destination, name)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "xb") as output:
            for block in read():
                output.write(block)
        missing.discard(name)
    if missing:
        raise ArchiveError("member not found")


def main(arguments):
    sys.stdout.reconfigure(encoding="utf-8")
    lib = load()
    if not arguments:
        return
    action, path, *rest = arguments
    if action == "-xf":
        extract(lib, path, rest[1], rest[3:])
        return
    for name, kind, size, _ in entries(lib, path):
        if action == "-tvf":
            print(f"{kind}rw-r--r-- 0 0 0 {size} Jan 1 1970 {name}")
        else:
            print(name.rstrip("/") + "/" if kind == "d" else name)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (ArchiveError, OSError, AttributeError) as error:
        sys.exit(str(error))
