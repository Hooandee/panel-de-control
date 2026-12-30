from dataclasses import dataclass

WIDTH, HEIGHT = 620, 540
GRID_X, GRID_Y, GRID_W, GRID_H, GAP = 14, 160, 592, 364, 9

AREAS = {
    "perf": (0, 0, 2, 2), "fps": (2, 0, 1, 1), "fan": (3, 0, 1, 1), "bri": (4, 0, 1, 2), "vol": (5, 0, 1, 2),
    "rgb": (2, 1, 2, 1), "hz": (0, 2, 1, 1), "turbo": (1, 2, 1, 1), "shot": (2, 2, 1, 1), "kbd": (3, 2, 1, 1),
    "qam": (4, 2, 1, 1), "off": (5, 2, 1, 1),
}


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    w: float
    h: float

    def contains(self, x: float, y: float) -> bool:
        return self.x <= x <= self.x + self.w and self.y <= y <= self.y + self.h


def grid_rects() -> dict[str, Rect]:
    col = (GRID_W - 5 * GAP) / 6
    row = (GRID_H - 2 * GAP) / 3
    return {
        name: Rect(GRID_X + c * (col + GAP), GRID_Y + r * (row + GAP), w * col + (w - 1) * GAP, h * row + (h - 1) * GAP)
        for name, (c, r, w, h) in AREAS.items()
    }


# How a portrait panel is mounted, as Armada's ARMADA_PANEL_ORIENTATION names it:
# "right" is a quarter turn clockwise (Thor), "left" a quarter turn counter-clockwise (Pocket DS).
# Armada declares it for the main screen: a bottom panel that is already landscape
# (Retroid Pocket Duo) is not turned, whatever the main one needs.
RIGHT, LEFT, NORMAL = "right", "left", "normal"


def panel_orientation(value: str | None, panel_w: int, panel_h: int) -> str:
    if panel_w > panel_h:
        return NORMAL
    return LEFT if value == LEFT else RIGHT


def canvas_size(panel_w: int, panel_h: int, orientation: str) -> tuple[int, int]:
    """Upright size of the deck in panel pixels."""
    if orientation != NORMAL:
        return panel_h, panel_w
    scale = min(panel_w / WIDTH, panel_h / HEIGHT)
    return round(WIDTH * scale), round(HEIGHT * scale)


def _centred(panel_w: int, panel_h: int) -> tuple[int, int, int, int]:
    width, height = canvas_size(panel_w, panel_h, NORMAL)
    return width, height, (panel_w - width) // 2, (panel_h - height) // 2


def logical_point(panel_x: float, panel_y: float, panel_w: int, panel_h: int, orientation: str = RIGHT) -> tuple[float, float]:
    if orientation == NORMAL:
        width, height, left, top = _centred(panel_w, panel_h)
        return (panel_x - left) * WIDTH / width, (panel_y - top) * HEIGHT / height
    if orientation == LEFT:
        return (panel_h - panel_y) * WIDTH / panel_h, panel_x * HEIGHT / panel_w
    return panel_y * WIDTH / panel_h, (panel_w - panel_x) * HEIGHT / panel_w


def rotation(panel_w: int, panel_h: int, orientation: str = RIGHT) -> tuple[float, float, float, float, float, float]:
    if orientation == NORMAL:
        width, height, left, top = _centred(panel_w, panel_h)
        return (width / WIDTH, 0.0, 0.0, height / HEIGHT, float(left), float(top))
    if orientation == LEFT:
        return (0.0, -panel_h / WIDTH, panel_w / HEIGHT, 0.0, 0.0, float(panel_h))
    return (0.0, panel_h / WIDTH, -panel_w / HEIGHT, 0.0, float(panel_w), 0.0)
