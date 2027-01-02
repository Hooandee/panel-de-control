"""How many times Panel itself has written a platform profile or thermal policy.

asus-wmi drops the fan curve on every such write, so the fan side needs to tell Panel's own
changes from those of another program."""

_count = 0


def note() -> None:
    global _count
    _count += 1


def count() -> int:
    return _count
