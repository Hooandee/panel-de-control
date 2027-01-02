from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

_MAP_PATH = Path(__file__).resolve().parent.parent / "data" / "steam-classes" / "map.json"
_IDENT_CHAR = re.compile(r"[A-Za-z0-9_-]")
_AT_RULE = re.compile(r"^(?:\s|/\*.*?\*/)*@([A-Za-z-]+)", re.DOTALL)
_TRANSLATED_AT_RULES = frozenset({"scope"})
_CLASS_ATTR = re.compile(
    r"""^\s*class\s*(\*=|\^=|\$=|~=|\|=|=)\s*(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)'|([^\s"'\]]+))\s*(?:[iIsS]\s*)?$""",
    re.DOTALL,
)
_MIN_SUBSTRING = 8
# Vite's names: eleven characters and a trailing dash, with a leading digit escaped.
_BETA_CLASS = re.compile(r"\.(_?(?:\\3[0-9] |[A-Za-z0-9_-])[A-Za-z0-9_-]{10}-)(?![A-Za-z0-9_-])")
_CLASS_TOKEN = re.compile(r"\.(-?[A-Za-z_][A-Za-z0-9_-]*)")
# Changing how selectors are written must re-translate installed themes, like a new map does.
_OUTPUT_FORMAT = b"selector-per-build"
_VITE_CLASS = re.compile(r"_?[A-Za-z0-9_-]{11}-")
_CLASSIC_CLASS = re.compile(r"_?[A-Za-z0-9_-]{18,22}")

_cache: dict[str, Any] = {}


def load_map(path: Path | None = None) -> dict[str, Any]:
    key = str(path or _MAP_PATH)
    cached = _cache.get(key)
    if cached is not None:
        return cached
    try:
        raw = (path or _MAP_PATH).read_bytes()
        data = json.loads(raw)
        table = data["map"]
        if data.get("schemaVersion") != 1 or not isinstance(table, dict):
            raise ValueError("unsupported class map")
        aliases = data.get("aliases") or {}
        if not isinstance(aliases, dict):
            raise ValueError("invalid aliases")
        loaded = {
            "data": data,
            "table": {str(k): str(v) for k, v in {**aliases, **table}.items()},
            "stable": dict(data.get("stable") or {}),
            "beta": dict(data.get("beta") or {}),
            "keys": {str(k): str(v) for k, v in table.items()},
            "substring": {},
            "fingerprint": hashlib.sha256(raw + _OUTPUT_FORMAT).hexdigest(),
        }
    except (OSError, ValueError, KeyError, TypeError):
        loaded = {"data": None, "table": {}, "stable": {}, "beta": {}, "keys": {}, "substring": {}, "fingerprint": None}
    _cache[key] = loaded
    return loaded


def fingerprint(path: Path | None = None) -> str | None:
    return load_map(path)["fingerprint"]


def raw(path: Path | None = None) -> dict[str, Any] | None:
    return load_map(path)["data"]


def describe(path: Path | None = None) -> dict[str, Any]:
    loaded = load_map(path)
    return {
        "loaded": bool(loaded["table"]),
        "entries": len((loaded["data"] or {}).get("map", {})),
        "aliases": len((loaded["data"] or {}).get("aliases", {})),
        "stable_clstamp": loaded["stable"].get("clstamp"),
        "beta_clstamp": loaded["beta"].get("clstamp"),
        "fingerprint": (loaded["fingerprint"] or "")[:16] or None,
    }


def classic_names(css_loader_table: Path | None = None, path: Path | None = None) -> dict[str, str]:
    """Every known spelling of a class to the name webpack builds of Steam use for it.

    CSS Loader's own table fills in the classes the shipped map lacks: each entry lists a class from oldest to newest.
    """
    names: dict[str, str] = {}
    try:
        published = json.loads(css_loader_table.read_text(encoding="utf-8")) if css_loader_table else {}
    except (OSError, ValueError):
        published = {}
    for spellings in published.values() if isinstance(published, dict) else ():
        if not isinstance(spellings, list) or not all(isinstance(name, str) for name in spellings):
            continue
        classic = [name for name in spellings if not _VITE_CLASS.fullmatch(name)]
        if classic and _CLASSIC_CLASS.fullmatch(classic[-1]):
            names.update(dict.fromkeys(classic, classic[-1]))
    loaded = load_map(path)
    by_beta: dict[str, str] = {}
    for stable, beta in loaded["keys"].items():
        by_beta.setdefault(beta, stable)
    for name, beta in loaded["table"].items():
        if name in loaded["keys"]:
            names[name] = name
        elif beta in by_beta:
            names[name] = by_beta[beta]
    return names


def css_escape_ident(value: str) -> str:
    out: list[str] = []
    for index, char in enumerate(value):
        code = ord(char)
        if code == 0:
            out.append("�")
        elif (
            0x1 <= code <= 0x1F
            or code == 0x7F
            or (index == 0 and char.isdigit() and code < 0x80)
            or (index == 1 and "0" <= char <= "9" and value[0] == "-")
        ):
            out.append(f"\\{code:x} ")
        elif index == 0 and len(value) == 1 and char == "-":
            out.append("\\-")
        elif code >= 0x80 or char in "-_" or char.isalnum():
            out.append(char)
        else:
            out.append(f"\\{char}")
    return "".join(out)


def _skip_string(text: str, index: int) -> int:
    quote = text[index]
    index += 1
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if char == quote or char == "\n":
            return index + 1
        index += 1
    return len(text)


def _skip_comment(text: str, index: int) -> int:
    end = text.find("*/", index + 2)
    return len(text) if end < 0 else end + 2


def _starts_url(text: str, index: int) -> bool:
    if text[index:index + 4].lower() != "url(":
        return False
    return index == 0 or not (_IDENT_CHAR.match(text[index - 1]) or text[index - 1] == "\\")


def _skip_url(text: str, index: int) -> int:
    cursor = index + 4
    while cursor < len(text) and text[cursor] in " \t\r\n\f":
        cursor += 1
    if cursor < len(text) and text[cursor] in "\"'":
        return cursor
    while cursor < len(text):
        if text[cursor] == "\\":
            cursor += 2
            continue
        if text[cursor] == ")":
            return cursor + 1
        cursor += 1
    return len(text)


def _attribute_beta(operator: str, value: str, loaded: dict[str, Any]) -> str | None:
    table = loaded["table"]
    if value in table:
        return table[value]
    if operator != "*=" or len(value) < _MIN_SUBSTRING:
        return None
    memo = loaded["substring"]
    if value not in memo:
        hits = [beta for key, beta in loaded["keys"].items() if value in key]
        memo[value] = hits[0] if len(hits) == 1 else None
    return memo[value]


# CSS Loader renames every class it knows to its newest spelling, which webpack builds of Steam do not have. It only
# reads `.name` and double-quoted attributes, so the classic names travel in single-quoted ones.
def _classic_selector(token: str, beta: str | None, classic: dict[str, str]) -> str | None:
    name = classic.get(token)
    if name is None:
        return None
    options = [f"[class~='{option}']" for option in dict.fromkeys((name, token))]
    if beta is not None and beta != token:
        options.append(f".{css_escape_ident(beta)}")
    return f":is({','.join(options)})"


def _attribute_match(text: str) -> tuple[str, str] | None:
    match = _CLASS_ATTR.match(text[1:-1]) if text.endswith("]") else None
    return (match.group(1), next(group for group in match.groups()[1:] if group is not None)) if match else None


def _classic_attribute(text: str, loaded: dict[str, Any], classic: dict[str, str]) -> str | None:
    found = _attribute_match(text)
    if not found or found[1] not in classic:
        return None
    operator, value = found
    options = [f"[class{operator}'{option}']" for option in dict.fromkeys((classic[value], value))]
    beta = _attribute_beta(operator, value, loaded)
    if beta is not None and beta != value:
        options.append(f'[class*="{beta}"]')
    return f":is({','.join(options)})"


def _translate_attribute(text: str, loaded: dict[str, Any]) -> str | None:
    found = _attribute_match(text)
    if not found:
        return None
    operator, value = found
    beta = _attribute_beta(operator, value, loaded)
    if beta is None or beta == value:
        return None
    escaped = beta.replace("\\", "\\\\").replace('"', '\\"')
    return f'[class*="{escaped}"]'


def _translate_prelude(prelude: str, loaded: dict[str, Any], classic: dict[str, str] | None = None) -> str:
    """Writes each selector once per Steam build instead of pairing classes in :is().

    Blink cannot index a rule whose subject is :is(.a,.b): it tries it against every element.
    A page only ever carries one build's names, so no selector needs to mix them.
    """
    table = loaded["table"]
    at_rule = _AT_RULE.match(prelude)
    if at_rule and at_rule.group(1).lower() not in _TRANSLATED_AT_RULES:
        return prelude
    selectors: list[str] = []
    stable: list[str] = []
    beta: list[str] = []
    paired = False
    # One entry per open parenthesis: whether it is inside :not(), where splitting would change the meaning.
    negated: list[bool] = []

    def emit(text: str, other: str | None = None) -> None:
        nonlocal paired
        if other is None:
            stable.append(text)
            beta.append(text)
        elif at_rule or (negated and negated[-1]):
            pair = f":is({text},{other})"
            stable.append(pair)
            beta.append(pair)
        else:
            stable.append(text)
            beta.append(other)
            paired = True

    def close() -> None:
        nonlocal paired
        selectors.append("".join(stable))
        if paired:
            selectors.append("".join(beta).lstrip())
        stable.clear()
        beta.clear()
        paired = False

    index = 0
    size = len(prelude)
    while index < size:
        char = prelude[index]
        if char == "/" and prelude.startswith("/*", index):
            end = _skip_comment(prelude, index)
            emit(prelude[index:end])
            index = end
        elif char in "\"'":
            end = _skip_string(prelude, index)
            emit(prelude[index:end])
            index = end
        elif char == "\\":
            emit(prelude[index:index + 2])
            index += 2
        elif char == "[":
            end = index + 1
            while end < size and prelude[end] != "]":
                if prelude[end] in "\"'":
                    end = _skip_string(prelude, end)
                elif prelude[end] == "\\":
                    end += 2
                else:
                    end += 1
            end = min(end + 1, size)
            attribute = prelude[index:end]
            classic_selector = _classic_attribute(attribute, loaded, classic) if classic else None
            if classic_selector is not None:
                emit(classic_selector)
            else:
                emit(attribute, _translate_attribute(attribute, loaded))
            index = end
        elif char == "." and index + 1 < size:
            end = index + 1
            while end < size and (
                _IDENT_CHAR.match(prelude[end]) or prelude[end] == "\\" or ord(prelude[end]) > 0x7F
            ):
                end += 2 if prelude[end] == "\\" else 1
            token = prelude[index + 1:end]
            name = table.get(token)
            classic_selector = _classic_selector(token, name, classic) if classic else None
            if classic_selector is not None:
                emit(classic_selector)
            else:
                emit(prelude[index:end], f".{css_escape_ident(name)}" if name is not None and name != token else None)
            index = end
        elif char == "," and not negated and not at_rule:
            close()
            index += 1
        else:
            if char == "(":
                inherited = bool(negated and negated[-1])
                negated.append(inherited or prelude[max(0, index - 4):index].lower() == ":not")
            elif char == ")" and negated:
                negated.pop()
            emit(char)
            index += 1
    close()
    return ",".join(selectors)


def translate_css(text: str, path: Path | None = None, classic: dict[str, str] | None = None) -> str:
    """`classic` (see `classic_names`) writes the stylesheet for webpack builds of Steam."""
    loaded = load_map(path)
    if not loaded["table"] or not text:
        return text
    out: list[str] = []
    size = len(text)
    index = 0
    start = 0
    while index < size:
        char = text[index]
        if char == "/" and text.startswith("/*", index):
            index = _skip_comment(text, index)
        elif char in "\"'":
            index = _skip_string(text, index)
        elif char == "\\":
            index += 2
        elif char in "uU" and _starts_url(text, index):
            index = _skip_url(text, index)
        elif char in "{;}":
            segment = text[start:index]
            out.append(_translate_prelude(segment, loaded, classic) if char == "{" else segment)
            out.append(char)
            index += 1
            start = index
        else:
            index += 1
    out.append(text[start:])
    return "".join(out)


def looks_translated(text: str, path: Path | None = None) -> bool:
    """True for translated output, even that of an older map: about one renamed class per known one.

    An author may write a renamed class by hand; a few of them do not make a translated sheet.
    """
    if ":is([class~='" in text:
        return True
    table = load_map(path)["table"]
    known = sum(match.group(1) in table for match in _CLASS_TOKEN.finditer(text))
    renamed = sum(match.group(1) not in table for match in _BETA_CLASS.finditer(text))
    return renamed > 0 and renamed * 2 >= known
