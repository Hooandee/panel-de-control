"""bsdtar's `-tf`, `-tvf` and `-xf` for systems that ship libarchive but not its command line tools.

Run with the system's own Python, never imported by the backend: Decky's bundled libraries would be loaded in place
of the ones the system's libarchive was built against."""

import argparse
import ctypes
import ctypes.util
import os
import stat
import sys
import unicodedata

EOF, OK, WARN = 1, 0, -20
BLOCK = 1024 * 1024
TOO_LARGE = "member too large"


class ArchiveError(Exception):
    pass


def check_name(name):
    # The caller reads the listing line by line: a name must not be able to break or shift one.
    if not name or name[0].isspace() or any(unicodedata.category(c) in ("Cc", "Cs", "Zl", "Zp") for c in name):
        raise ArchiveError("unreadable member name")
    return name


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
        ("archive_entry_size_is_set", number, [pointer]),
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
            total = 0
            while count := lib.archive_read_data(archive, buffer, BLOCK):
                if count < 0:
                    check(min(count, WARN - 1))
                total += count
                yield buffer.raw[:count]
            # libarchive ends a member cut short as if it were whole.
            if lib.archive_entry_size_is_set(entry) and total != lib.archive_entry_size(entry):
                raise ArchiveError("member size mismatch")

        while check(lib.archive_read_next_header(archive, ctypes.byref(entry))) != EOF:
            raw = lib.archive_entry_pathname_utf8(entry)
            mode = lib.archive_entry_filetype(entry)
            if lib.archive_entry_symlink_utf8(entry) or lib.archive_entry_hardlink_utf8(entry):
                kind = "l"
            else:
                kind = "-" if stat.S_ISREG(mode) else "d" if stat.S_ISDIR(mode) else "?"
            name = check_name((raw or b"").decode("utf-8", "surrogateescape"))
            if kind == "-" and name.endswith("/"):
                raise ArchiveError("unreadable member name")
            yield name, kind, lib.archive_entry_size(entry), read
    finally:
        lib.archive_read_free(archive)


def extract(lib, path, destination, wanted, max_member, max_total):
    root = os.path.realpath(destination)
    missing = set(wanted)
    written = []
    total = 0
    try:
        for name, kind, size, read in entries(lib, path):
            if name not in wanted:
                continue
            target = os.path.join(root, name)
            folder = os.path.dirname(target)
            if kind != "-" or name.startswith("/") or ".." in name.split("/") or os.path.realpath(folder) != os.path.normpath(folder):
                raise ArchiveError("unsafe member")
            if size > max_member or total + size > max_total:
                raise ArchiveError(TOO_LARGE)
            os.makedirs(folder, exist_ok=True)
            with open(target, "xb") as output:
                written.append(target)
                count = 0
                for block in read():
                    count += len(block)
                    total += len(block)
                    if count > max_member or total > max_total:
                        raise ArchiveError(TOO_LARGE)
                    output.write(block)
            missing.discard(name)
        if missing:
            raise ArchiveError("member not found")
    except BaseException:
        for target in written:
            os.unlink(target)
        raise


def main(arguments):
    sys.stdout.reconfigure(encoding="utf-8")
    lib = load()
    if not arguments:
        return
    parser = argparse.ArgumentParser()
    action = parser.add_mutually_exclusive_group(required=True)
    for flag in ("-tf", "-tvf", "-xf"):
        action.add_argument(flag, metavar="ARCHIVE")
    parser.add_argument("-C", dest="destination")
    parser.add_argument("--max-member", type=int)
    parser.add_argument("--max-total", type=int)
    parser.add_argument("members", nargs="*")
    options = parser.parse_args(arguments)
    if options.xf:
        if None in (options.destination, options.max_member, options.max_total):
            parser.error("-xf needs -C, --max-member and --max-total")
        extract(lib, options.xf, options.destination, set(options.members), options.max_member, options.max_total)
        return
    for name, kind, size, _ in entries(lib, options.tvf or options.tf):
        if options.tvf:
            print(f"{kind}rw-r--r-- 0 0 0 {size} Jan 1 1970 {name}")
        elif kind in "-d":
            print(name.rstrip("/") + "/" if kind == "d" else name)
        else:
            raise ArchiveError("unsafe member")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (ArchiveError, OSError, AttributeError) as error:
        sys.exit(str(error))
