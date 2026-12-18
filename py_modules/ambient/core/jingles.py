from __future__ import annotations

import re
import unicodedata
from typing import Any, Optional

COMMUNITY_PACK = "Flapperultra02/Cocoon-Community-Jingles"
MAX_PACKS = 8

_OWNER = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_REPO = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_GITHUB = re.compile(r"^(?:https?://)?(?:www\.)?github\.com/", re.IGNORECASE)


def parse_slug(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    text = value.strip()
    github = _GITHUB.match(text)
    if github:
        path = text[github.end():].partition("?")[0].partition("#")[0].strip("/")
        text = "/".join(path.split("/", 2)[:2])
    owner, _, repo = text.partition("/")
    if repo.lower().endswith(".git"):
        repo = repo[:-4]
    if not _OWNER.fullmatch(owner) or not _REPO.fullmatch(repo) or repo in (".", ".."):
        return None
    return f"{owner}/{repo}"


def normalize_packs(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return [{"slug": COMMUNITY_PACK, "enabled": True}]
    packs: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in value:
        raw, enabled = (item.get("slug"), item.get("enabled", True)) if isinstance(item, dict) else (item, True)
        slug = parse_slug(raw)
        if slug is None or slug.lower() in seen:
            continue
        seen.add(slug.lower())
        packs.append({"slug": slug, "enabled": enabled if isinstance(enabled, bool) else True})
        if len(packs) == MAX_PACKS:
            break
    return packs


# Single letters i/v/x stay as words: "Mega Man X" is not "Mega Man 10" and "I Am Bread" is not "1 Am Bread".
_ROMAN = {"ii": "2", "iii": "3", "iv": "4", "vi": "6", "vii": "7", "viii": "8", "ix": "9", "xi": "11",
          "xii": "12", "xiii": "13", "xiv": "14", "xv": "15", "xvi": "16", "xvii": "17", "xviii": "18",
          "xix": "19", "xx": "20"}
_APOSTROPHES = "'’‘ʼ`´"
# Removed before NFKD, which would otherwise turn "™" into the letters "TM".
_MARKS = "™®©℠"
MAX_TITLE = 200
_EDITION_SUFFIXES = sorted((
    "game of the year edition", "game of the year", "goty edition", "goty", "definitive edition",
    "deluxe edition", "complete edition", "special edition", "enhanced edition", "anniversary edition",
    "ultimate edition", "gold edition", "standard edition", "digital deluxe edition", "directors cut",
    "final cut", "hd remaster", "remastered", "remaster", "hd", "deluxe", "complete", "edition", "plus", "pc",
    "linux",
), key=len, reverse=True)
_ROM_EXTENSIONS = frozenset((
    "zip 7z rar iso cso chd cue bin img gcm gcz rvz wbfs wua wud nsp xci nso nro 3ds cia cci nds gba gbc gb "
    "sfc smc nes fds n64 z64 v64 md gen smd sms gg 32x pce sgx a26 a78 lnx ngp ngc ws wsc pbp vb elf rpx m3u "
    "gdi cdi pkg vpk p8"
).split())


def _strip_brackets(text: str) -> str:
    out, depth = [], 0
    for ch in text:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(ch)
    return "".join(out)


def _groups(text: str) -> tuple[str, list[str]]:
    """Title without leading/trailing "(...)" groups, plus those groups: "(Wii) Title (alt) (creator)"."""
    text, found = text.strip(), []
    while text.startswith("(") and ")" in text:
        found.append(text[1: text.find(")")].strip())
        text = text[text.find(")") + 1:].lstrip()
    while text.endswith(")") and "(" in text:
        found.append(text[text.rfind("(") + 1:-1].strip())
        text = text[: text.rfind("(")].rstrip()
    return text, found


def _year(group: str) -> Optional[str]:
    return group if len(group) == 4 and group.isdigit() and group[:2] in ("19", "20") else None


def _split_year(title: str) -> tuple[str, Optional[str]]:
    head, _, tail = title.rstrip().rpartition("(")
    year = _year(tail[:-1].strip()) if head and tail.endswith(")") else None
    return (head.rstrip(), year) if year else (title, None)


def tokens(title: str) -> list[str]:
    text = unicodedata.normalize("NFKD", "".join(ch for ch in title if ch not in _MARKS))
    text = "".join(ch for ch in text if not unicodedata.combining(ch) and ch not in _APOSTROPHES)
    text = text.casefold().replace("&", " and ")
    words = [_ROMAN.get(w, w) for w in re.findall(r"[^\W_]+", text)]
    if len(words) > 1 and words[0] == "the":
        words = words[1:]
    return words


def rom_title(name: str) -> str:
    text = name.strip()
    head, dot, ext = text.rpartition(".")
    if dot and head and ext.lower() in _ROM_EXTENSIONS:
        text = head
    text = " ".join(_strip_brackets(text).split())
    head, sep, rest = text.partition(" - ")
    for article in ("The", "A", "An"):
        suffix = f", {article}"
        if head.lower().endswith(suffix.lower()):
            head = f"{article} {head[: -len(suffix)]}"
            break
    return head + sep + rest


def title_keys(title: str) -> tuple[str, str]:
    base, year = _split_year(title)
    exact = " ".join(tokens(title))
    edition = " ".join(tokens(base)) if year else exact
    while edition:
        for suffix in _EDITION_SUFFIXES:
            if edition.endswith(" " + suffix):
                edition = edition[:-(len(suffix) + 1)]
                break
        else:
            break
    return exact, edition


def query_keys(name: str, store: bool) -> tuple[str, str]:
    name = name[:MAX_TITLE]
    return title_keys(name if store else rom_title(name))


def title_year(title: str) -> Optional[str]:
    return _split_year(title)[1]


def entry_title(raw: str, stem: str) -> str:
    title, groups = _groups(raw[:MAX_TITLE])
    year = next((y for y in map(_year, groups + _groups(stem[:MAX_TITLE])[1]) if y), None)
    return f"{title} ({year})" if year and _split_year(title)[1] is None else title


def is_pc_platform(key: str) -> bool:
    words = tokens(key)
    return any(w in ("pc", "steam", "windows", "linux", "win", "multiplat", "multiplatform") for w in words)
