"""Text bound for the journal or a report must not carry a device's hardware address."""

import re

_MAC = re.compile(r"(?i)(?<![0-9a-f])[0-9a-f]{2}(?:[:_][0-9a-f]{2}){5}(?![0-9a-f])")


def scrub(text: object, limit: int = 160) -> str:
    return _MAC.sub("<mac>", str(text))[:limit]
