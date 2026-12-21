"""Overlay design settings: the one normalizer every load and save goes through."""

import math
import re

from input_shortcut import valid_shortcut

VERSION = 1
EXPERIENCES = (
    "esencial", "fluidez", "estado", "marcador", "discreto", "termico", "analisis", "cuadro", "linea",
    "autonomia", "sesion",
)
GALLERY = EXPERIENCES + (
    "nitido", "punto", "cinta", "cristal", "arena", "salpicadero",
    "sector", "horizonte", "traza", "fosforo", "neon", "orbita",
    "nixie", "segmentos", "hifi", "estudio", "tactico", "mecha",
    "bolsillo", "suizo", "gala", "caramelo", "revista", "holo",
    "letrero", "synthwave", "visor", "radar", "vintage", "retro", "vapor", "lofi",
    "cupertino", "material",
)

# Templates that were renamed or replaced, kept so a saved choice lands on its closest successor.
LEGACY_GALLERY = {
    "margen": "nitido", "cabina": "horizonte", "boxes": "sector",
    "tacometro": "salpicadero", "osciloscopio": "traza",
}
METRICS = (
    "fps", "low1", "frametime", "cpu_load", "gpu_load", "cpu_temp", "gpu_temp", "battery_temp", "tdp", "power",
    "battery", "battery_time", "battery_power", "battery_compact", "fps_per_watt", "margin_30", "margin_40", "margin_60", "ram", "vram", "fan", "clock", "date", "session", "playtime", "fg_mult", "fg_base",
)
METRIC_SHAPES = ("text", "pill", "ring", "bar", "graph", "gauge", "tape", "blocks", "dial")
TEXT_SHAPES = ("text", "pill")
ANCHORS = ("tl", "tr", "bl", "br", "tc", "bc")
FONTS = (
    "inter", "space", "orbitron", "pixel", "mono", "b612", "barlow", "michroma",
    "seg7", "dots", "silk", "chakra", "fredoka", "bodoni", "poster", "stencil", "nixie",
)
SHADOWS = ("none", "soft", "glow")
FINISHES = ("glass", "crt", "lcd", "vfd", "nixie", "brushed", "paper", "enamel", "holo", "hazard", "tube", "bevel")
FRAMES = ("brackets", "chamfer")
DEFAULT_GAP = 0.8
MAX_LAYOUTS = 30
MAX_PIECES = 40
MAX_STOPS = 6
MAX_TEXT = 60

DEFAULTS = {
    "version": VERSION,
    "enabled": False,
    "mode": "classic",
    "active": "gallery:nitido",
    "rateHz": 2,
    "layouts": {},
}

_HEX = re.compile(r"^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$")


def _number(value, low, high, default):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return default
    return min(high, max(low, value))


def _choice(value, options, default):
    return value if value in options else default


def _color(value):
    return value.lower() if isinstance(value, str) and _HEX.match(value) else None


def _text(value, limit):
    return value[:limit] if isinstance(value, str) else None


def _style(raw) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    style = {
        "font": _choice(raw.get("font"), FONTS, "inter"),
        "size": _number(raw.get("size"), 1, 20, 3),
        "color": _color(raw.get("color")) or "#ffffff",
        "opacity": _number(raw.get("opacity"), 0, 1, 1),
        "radius": _number(raw.get("radius"), 0, 100, 0),
        "shadow": _choice(raw.get("shadow"), SHADOWS, "none"),
        "label": raw.get("label") if isinstance(raw.get("label"), bool) else True,
        "unit": raw.get("unit") if isinstance(raw.get("unit"), bool) else True,
    }
    for key in ("bg", "border", "accent", "tag"):
        color = _color(raw.get(key))
        if color:
            style[key] = color
    skew = _number(raw.get("skew"), -45, 45, 0)
    if skew:
        style["skew"] = skew
    if raw.get("grid") == "graticule":
        style["grid"] = "graticule"
    if raw.get("scrim") is True:
        style["scrim"] = True
    if raw.get("lower") is True:
        style["lower"] = True
    if raw.get("finish") in FINISHES:
        style["finish"] = raw["finish"]
    if raw.get("frame") in FRAMES:
        style["frame"] = raw["frame"]
    if raw.get("labelAbove") is True:
        style["labelAbove"] = True
    rule = raw.get("colorRule")
    stops = rule.get("stops") if isinstance(rule, dict) else None
    if isinstance(stops, list):
        clean = [
            {"at": stop["at"], "color": _color(stop.get("color"))}
            for stop in stops
            if isinstance(stop, dict) and _number(stop.get("at"), float("-inf"), float("inf"), None) is not None
            and _color(stop.get("color"))
        ][:MAX_STOPS]
        if clean:
            style["colorRule"] = {"stops": sorted(clean, key=lambda stop: stop["at"])}
    return style


def _piece(raw) -> dict | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not raw["id"]:
        return None
    kind = raw.get("kind")
    piece = {"id": raw["id"][:40], "kind": kind}
    if kind == "metric":
        if raw.get("metric") not in METRICS or raw.get("shape") not in METRIC_SHAPES:
            return None
        piece["metric"] = raw["metric"]
        label = _text(raw.get("text"), MAX_TEXT)
        if label:
            piece["text"] = label
    elif kind == "text":
        text = _text(raw.get("text"), MAX_TEXT)
        if text is None or raw.get("shape") not in TEXT_SHAPES:
            return None
        piece["text"] = text
    else:
        return None
    piece["shape"] = raw["shape"]
    piece["x"] = float(_number(raw.get("x"), 0, 1, 0))
    piece["y"] = float(_number(raw.get("y"), 0, 1, 0))
    piece["anchor"] = _choice(raw.get("anchor"), ANCHORS, "tl")
    group = _text(raw.get("group"), 20)
    if group:
        piece["group"] = group
    if raw.get("hidden") is True:
        piece["hidden"] = True
    if kind == "metric" and raw.get("fallback") in METRICS:
        piece["fallback"] = raw["fallback"]
    pair_with = _text(raw.get("pairWith"), 40)
    if pair_with:
        piece["pairWith"] = pair_with
    piece["style"] = _style(raw.get("style"))
    return piece


def _layout(key: str, raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    pieces = [piece for piece in map(_piece, raw.get("pieces") or []) if piece][:MAX_PIECES]
    layout = {
        "id": key,
        "name": _text(raw.get("name"), 40) or "HUD",
        "mode": _choice(raw.get("mode"), ("stack", "free"), "free"),
        "pieces": pieces,
    }
    if raw.get("flow") == "column":
        layout["flow"] = "column"
    gap = _number(raw.get("gap"), 0, 10, DEFAULT_GAP)
    if gap != DEFAULT_GAP:
        layout["gap"] = gap
    return layout


def normalize_settings(raw) -> dict:
    if not isinstance(raw, dict) or raw.get("version", VERSION) != VERSION:
        return {**DEFAULTS, "layouts": {}}
    layouts = {}
    source = raw.get("layouts") if isinstance(raw.get("layouts"), dict) else {}
    for key, value in source.items():
        if len(layouts) >= MAX_LAYOUTS:
            break
        if isinstance(key, str) and key and (layout := _layout(key[:40], value)):
            layouts[layout["id"]] = layout
    active = raw.get("active")
    if isinstance(active, str) and active.startswith("gallery:") and active[8:] in LEGACY_GALLERY:
        active = "gallery:" + LEGACY_GALLERY[active[8:]]
    gallery = isinstance(active, str) and active.startswith("gallery:") and active[8:] in GALLERY
    skin = raw.get("skin")
    keep_skin = gallery and active[8:] in EXPERIENCES and isinstance(skin, str) and skin in GALLERY and "gallery:" + skin != active
    return {
        "version": VERSION,
        "enabled": raw.get("enabled") is True,
        "mode": _choice(raw.get("mode"), ("v2", "classic"), "classic"),
        "active": active if gallery or active in layouts else DEFAULTS["active"],
        "rateHz": int(_number(raw.get("rateHz"), 1, 4, 2)),
        "layouts": layouts,
        **({"shortcut": raw["shortcut"]} if valid_shortcut(raw.get("shortcut")) else {}),
        **({"skin": skin} if keep_skin else {}),
    }
