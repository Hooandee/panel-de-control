"""Designs the user composes for the e-ink faceplate: a few blocks on a 24 x 20 grid.

The panel is 648 x 480, so a cell measures 27 x 24 px. Everything here is checked hard: these files
are written by the UI, but what reads them is a renderer that must never be handed a shape it cannot
draw, and the panel is slow enough that a wasted refresh is noticeable.
"""

import json
import math
import re
import threading
import uuid
from pathlib import Path

from json_store import atomic_json_save

COLUMNS = 24
ROWS = 20
MAX_DESIGNS = 12
MAX_BLOCKS = 24
MAX_NAME = 40
MAX_TEXT = 120
# What this Panel writes into every design. A file may also hold designs written by a newer Panel
# (a higher version, or shapes this one cannot read): those are kept exactly as they are.
VERSION = 1
MAX_FOREIGN = 12

_ID = re.compile(r"^[a-f0-9]{8}$")

# The three faces of the paper look, then the signature face of each of the other looks.
FONTS = ("serif", "display", "sans", "round", "heavy", "grotesk", "condensed", "elegant", "pixel",
         "terminal", "soft")
SIZES = ("s", "m", "l", "xl", "fit")
ALIGNS = ("left", "center", "right")
DATE_FORMATS = ("long", "short")
PHOTO_SOURCES = ("last", "rotate")

_BOOL = "bool"
_TEXT = "text"

# Every kind of block with the options it takes and what they default to. A block carries its place
# on the grid and exactly these options: anything else is refused instead of quietly dropped, so a
# design this Panel cannot draw never reaches the panel.
BLOCKS: dict[str, dict[str, tuple[object, object]]] = {
    "text": {"text": (_TEXT, ""), "font": (FONTS, "serif"), "size": (SIZES, "m"),
             "align": (ALIGNS, "left"), "italic": (_BOOL, False)},
    "clock": {},
    "date": {"format": (DATE_FORMATS, "long")},
    "weather": {},
    "cover": {},
    "title": {},
    "stats": {},
    "photo": {"source": (PHOTO_SOURCES, "last")},
    "bonsai": {},
    "friends": {},
    "fortnight": {},
    "forgotten": {},
    "line": {},
    "frame": {},
}


def _whole(value, field: str) -> int:
    # Whole numbers only: the UI decides how a half cell rounds, and rounding again here would move
    # a piece one cell away from where the user left it.
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value != int(value):
        raise ValueError(f"{field} must be a whole number of cells")
    return int(value)


def _option(kind: str, name: str, allowed, given):
    if allowed is _BOOL:
        if not isinstance(given, bool):
            raise ValueError(f"{kind}.{name} must be true or false")
        return given
    if allowed is _TEXT:
        if not isinstance(given, str):
            raise ValueError(f"{kind}.{name} must be text")
        return given[:MAX_TEXT]
    if given not in allowed:
        raise ValueError(f"{kind}.{name} must be one of {', '.join(allowed)}")
    return given


def clean_block(value) -> dict:
    if not isinstance(value, dict):
        raise ValueError("a block must be an object")
    kind = value.get("type")
    spec = BLOCKS.get(kind) if isinstance(kind, str) else None
    if spec is None:
        raise ValueError(f"unknown block type: {kind!r}")
    unknown = sorted(set(value) - {"type", "x", "y", "w", "h"} - set(spec))
    # A block of a kind this Panel knows must not carry options it does not: the design would be
    # drawn without them and saved back without them, losing what another Panel put there.
    if unknown:
        raise ValueError(f"a {kind} block has no option {unknown[0]!r}")
    # The size is settled first: it decides how far the top left corner can go and still fit.
    w = min(COLUMNS, max(1, _whole(value.get("w", 1), "w")))
    h = min(ROWS, max(1, _whole(value.get("h", 1), "h")))
    block = {
        "type": kind,
        "x": min(COLUMNS - w, max(0, _whole(value.get("x", 0), "x"))),
        "y": min(ROWS - h, max(0, _whole(value.get("y", 0), "y"))),
        "w": w,
        "h": h,
    }
    for name, (allowed, default) in spec.items():
        block[name] = default if name not in value else _option(kind, name, allowed, value[name])
    return block


def clean_design(value, design_id: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError("a design must be an object")
    version = value.get("v", VERSION)
    if not isinstance(version, int) or isinstance(version, bool) or version > VERSION:
        raise ValueError("that design was written by a newer Panel de Control")
    blocks = value.get("blocks")
    if not isinstance(blocks, list):
        raise ValueError("a design needs a list of blocks")
    if len(blocks) > MAX_BLOCKS:
        raise ValueError(f"a design holds at most {MAX_BLOCKS} pieces")
    name = value.get("name")
    if name is not None and not isinstance(name, str):
        raise ValueError("the name must be text")
    return {"id": design_id, "name": (name or "").strip()[:MAX_NAME],
            "blocks": [clean_block(block) for block in blocks]}


class Designs:
    """The user's designs, all in one small file: a dozen of them at most.

    Nothing is held in memory until it is on disk: a design the user was told was saved has to be
    there after a reboot, so a failed write is an error the UI hears about, not a silent loss.
    """

    def __init__(self, path: Path, new_id=lambda: uuid.uuid4().hex[:8]):
        self._path = Path(path)
        self._new_id = new_id
        self._lock = threading.Lock()
        self._items, self._foreign = self._read()

    def _read(self) -> tuple[list[dict], list]:
        try:
            stored = json.loads(self._path.read_text())
        except (OSError, ValueError):
            return [], []
        items: list[dict] = []
        raw: list = []
        foreign: list = []
        seen: set[str] = set()
        for entry in stored if isinstance(stored, list) else []:
            design_id = entry.get("id") if isinstance(entry, dict) else None
            if not isinstance(design_id, str) or not _ID.match(design_id) or design_id in seen:
                # Not something this Panel could have written: kept as it is, out of sight.
                foreign.append(entry)
                continue
            seen.add(design_id)
            try:
                items.append(clean_design(entry, design_id))
                raw.append(entry)
            except ValueError:
                foreign.append(entry)
        # More designs than this Panel shows: the rest wait on disk instead of being thrown away.
        foreign = raw[MAX_DESIGNS:] + foreign
        return items[:MAX_DESIGNS], foreign[:MAX_FOREIGN]

    def _write(self, items: list[dict]) -> None:
        """Writes the whole file, keeping what a newer Panel left in it untouched."""
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            atomic_json_save(str(self._path), [{**item, "v": VERSION} for item in items] + self._foreign)
        except OSError as error:
            # The only channel the RPC has back to the user, and losing a design quietly is worse.
            raise ValueError("the designs could not be written to disk") from error

    def _copy(self, value):
        return json.loads(json.dumps(value))

    def list(self) -> list[dict]:
        with self._lock:
            return self._copy(self._items)

    def get(self, design_id: str) -> dict | None:
        with self._lock:
            found = next((item for item in self._items if item["id"] == design_id), None)
            return self._copy(found) if found else None

    def save(self, design) -> str:
        if not isinstance(design, dict):
            raise ValueError("a design must be an object")
        given = design.get("id")
        with self._lock:
            if given:
                if not isinstance(given, str) or not _ID.match(given):
                    raise ValueError("invalid design id")
                at = next((i for i, item in enumerate(self._items) if item["id"] == given), None)
                if at is None:
                    raise ValueError("that design is no longer there")
                items = [*self._items]
                items[at] = clean_design(design, given)
            else:
                if len(self._items) >= MAX_DESIGNS:
                    raise ValueError(f"there is room for {MAX_DESIGNS} designs")
                taken = {item["id"] for item in self._items}
                # A handful of tries, never forever: a generator that cannot give a free id is a bug,
                # not something to spin on while the UI waits.
                given = next((candidate for candidate in (self._new_id() for _ in range(8)) if candidate not in taken), None)
                if given is None:
                    raise ValueError("could not name the new design")
                items = [*self._items, clean_design(design, given)]
            self._write(items)
            self._items = items
        return given

    def delete(self, design_id: str) -> bool:
        with self._lock:
            left = [item for item in self._items if item["id"] != design_id]
            if len(left) == len(self._items):
                return False
            self._write(left)
            self._items = left
        return True
