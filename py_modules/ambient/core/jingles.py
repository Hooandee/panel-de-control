"""Jingle packs: which GitHub repositories Ambiente reads jingles from and how titles are compared.

Pure logic shared with the Windows port through shared/contracts/ambient/jingles.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Optional

COMMUNITY_PACK = "Flapperultra02/Cocoon-Community-Jingles"
MAX_PACKS = 8

_OWNER = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_REPO = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_GITHUB_HOSTS = ("github.com/", "www.github.com/")


def parse_slug(value: Any) -> Optional[str]:
    """`owner/repo` from `owner/repo` or a github.com URL (any page inside the repo); None if invalid."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    for scheme in ("https://", "http://"):
        if text.lower().startswith(scheme):
            text = text[len(scheme):]
            break
    is_url = False
    for host in _GITHUB_HOSTS:
        if text.lower().startswith(host):
            text, is_url = text[len(host):], True
            break
    if not is_url:
        if text != value.strip() or ":" in text:
            return None  # A URL on another host.
        parts = text.split("/")
        if len(parts) != 2:
            return None
    else:
        parts = text.split("?", 1)[0].split("#", 1)[0].strip("/").split("/")
        if len(parts) < 2:
            return None
    owner, repo = parts[0], parts[1]
    if repo.lower().endswith(".git"):
        repo = repo[:-4]
    if not _OWNER.match(owner) or not _REPO.match(repo) or repo in (".", ".."):
        return None
    return f"{owner}/{repo}"


def normalize_packs(value: Any) -> list[dict[str, Any]]:
    """Saved pack list: None means the community pack enabled; [] stays empty. Deduplicated, at most 8."""
    if value is None or not isinstance(value, list):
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
# Trailing words that name an edition of the same game, never a different one. Longest first.
_EDITION_SUFFIXES = tuple(tuple(s.split()) for s in sorted((
    "game of the year edition", "game of the year", "goty edition", "goty", "definitive edition",
    "deluxe edition", "complete edition", "special edition", "enhanced edition", "anniversary edition",
    "ultimate edition", "gold edition", "standard edition", "digital deluxe edition", "directors cut",
    "final cut", "hd remaster", "remastered", "remaster", "hd", "deluxe", "complete", "edition", "plus", "pc",
    "linux",
), key=lambda s: -len(s.split())))
_ROM_EXTENSIONS = frozenset((
    "zip 7z rar iso cso chd cue bin img gcm gcz rvz wbfs wua wud nsp xci nso nro 3ds cia cci nds gba gbc gb "
    "sfc smc nes fds n64 z64 v64 md gen smd sms gg 32x pce sgx a26 a78 lnx ngp ngc ws wsc pbp vb elf rpx m3u "
    "gdi cdi pkg vpk p8"
).split())


def _strip_brackets(text: str) -> str:
    """Drop every (...) and [...] group, as in No-Intro and Redump ROM names."""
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
    """("DOOM", "1993") for "DOOM (1993)"; the year tells remakes apart."""
    head, _, tail = title.rstrip().rpartition("(")
    year = _year(tail[:-1].strip()) if head and tail.endswith(")") else None
    return (head.rstrip(), year) if year else (title, None)


def tokens(title: str) -> list[str]:
    """Words of a title, case, accents, trademark marks and punctuation removed; roman numerals as digits."""
    text = unicodedata.normalize("NFKD", "".join(ch for ch in title if ch not in _MARKS))
    text = "".join(ch for ch in text if not unicodedata.combining(ch) and ch not in _APOSTROPHES)
    text = text.casefold().replace("&", " and ")
    words, current = [], []
    for ch in text:
        if ch.isalnum():
            current.append(ch)
        elif current:
            words.append("".join(current))
            current = []
    if current:
        words.append("".join(current))
    words = [_ROMAN.get(w, w) for w in words]
    if len(words) > 1 and words[0] == "the":
        words = words[1:]
    return words


def _strip_editions(words: list[str]) -> list[str]:
    changed = True
    while changed and words:
        changed = False
        for suffix in _EDITION_SUFFIXES:
            n = len(suffix)
            if len(words) > n and tuple(words[-n:]) == suffix:
                words, changed = words[:-n], True
                break
    return words


def rom_title(name: str) -> str:
    """Game title from a ROM or shortcut name: no extension, region tags or "Title, The" inversion."""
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
    """(exact key, edition key) used to compare a game with jingle titles; empty when nothing remains.

    A "(1993)" year stays in the exact key and is dropped, with edition words, from the edition key.
    """
    base, _ = _split_year(title)
    return " ".join(tokens(title)), " ".join(_strip_editions(tokens(base)))


def query_keys(name: str, store: bool) -> tuple[str, str]:
    """Keys for the running game: store names keep "(1993)" style years, ROM names lose all tags."""
    name = name[:MAX_TITLE]
    return title_keys(name if store else rom_title(name))


def title_year(title: str) -> Optional[str]:
    """Release year in a trailing "(1993)"; two different years are two different games."""
    return _split_year(title)[1]


def entry_title(raw: str, stem: str) -> str:
    """Display title of a jingle from the index's game/name (or the file stem): no platform prefix,
    creator or version tags, but keeping a release year such as "DOOM (2016)"."""
    title, groups = _groups(raw[:MAX_TITLE])
    year = next((y for y in map(_year, groups + _groups(stem[:MAX_TITLE])[1]) if y), None)
    return f"{title} ({year})" if year and _split_year(title)[1] is None else title


def is_pc_platform(key: str) -> bool:
    words = tokens(key)
    return any(w in ("pc", "steam", "windows", "linux", "win", "multiplat", "multiplatform") for w in words)
