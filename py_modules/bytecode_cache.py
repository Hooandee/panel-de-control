"""Stores the compiled main.py next to it, where Decky's loader looks before compiling it again."""
import contextlib
import importlib.util
import marshal
import os
import sys
import tempfile


def keep_main(code, path: str) -> bool:
    """Python stores every module Panel imports, but Decky had already compiled main.py before Panel could ask for it."""
    if not getattr(sys, "frozen", False):
        return False
    target = importlib.util.cache_from_source(path)
    try:
        source = os.stat(path)
        # PEP 552: magic number, flags, then the source's time and size, so an edited file is compiled again.
        fields = (0, int(source.st_mtime), source.st_size)
        header = importlib.util.MAGIC_NUMBER + b"".join((field & 0xFFFFFFFF).to_bytes(4, "little") for field in fields)
        with contextlib.suppress(OSError), open(target, "rb") as stored:
            if stored.read(len(header)) == header:
                return False
        os.makedirs(os.path.dirname(target), exist_ok=True)
        handle, partial = tempfile.mkstemp(dir=os.path.dirname(target))
        try:
            with os.fdopen(handle, "wb") as out:
                out.write(header + marshal.dumps(code))
            os.chmod(partial, 0o644)
            os.replace(partial, target)
        except BaseException:
            os.unlink(partial)
            raise
    except (OSError, ValueError):
        return False
    return True
