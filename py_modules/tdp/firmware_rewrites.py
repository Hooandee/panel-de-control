"""Laptops whose firmware writes its own limits over ours when the charger comes or goes."""

from lifecycle import read_mains_state


class FirmwareRewrites:
    """What was written, and on which power source. After a change of source, limits that are
    no longer those are the machine's own: the ones to give back."""

    def __init__(self, root: str = "/", source=None) -> None:
        self._source = source or (lambda: read_mains_state(root))
        self._written = None
        self._written_on = None

    def note(self, rails: dict | None) -> None:
        self._written = rails
        self._written_on = self._source() if rails else None

    @property
    def held(self) -> bool:
        return self._written is not None

    def replaced(self, live: dict | None, tolerance: int = 0) -> bool:
        return bool(self._written and live) and self._source() is not self._written_on and any(
            abs(live[rail] - value) > tolerance for rail, value in self._written.items() if rail in live)
