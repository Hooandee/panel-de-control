# Jingle packs contract

Linux reference: `py_modules/ambient/core/jingles.py` (pure) and `py_modules/ambient/adapters/jingle_repos.py`.
Windows must pass the same fixtures (`slug-cases.json`, `packs-cases.json`, `lookup-cases.json`).

## Settings

- `parse_slug(input)`: `owner/repo` (exactly two segments) or a `github.com` URL (http/https, optional `www.`,
  any deeper path, `.git` stripped). Owner `[A-Za-z0-9-]`, 1-39, no leading/trailing `-`; repo `[A-Za-z0-9._-]`,
  1-100, not `.`/`..`. Otherwise `null`. Case is preserved.
- `normalize_packs(value)`: `null` or a non-list → `[{slug: COMMUNITY_PACK, enabled: true}]`; `[]` stays `[]`.
  Items are `{slug, enabled}` or a string; invalid slugs dropped, duplicates (case-insensitive) keep the first,
  non-boolean `enabled` → `true`, at most 8.
- `COMMUNITY_PACK = "Flapperultra02/Cocoon-Community-Jingles"`.

## Download

- `https://raw.githubusercontent.com/{slug}/{branch}/index.json`, branch `main` then `master` (the cached
  branch first). Body ≤ 16 MiB, UTF-8 (BOM allowed).
- Cached copy is loaded first; no request while it is < 24 h old; afterwards `If-None-Match` with the stored ETag.
  `304` only renews the timestamp.
- Errors keep the previous copy in memory and on disk: both branches `404` → `missing`; too big, bad JSON
  (including too deep), or no usable entry → `invalid`; anything else → `network`.
- `status(slug)` → `{slug, name, count, updated, error}`: `name` string (index `name`, else repo name; `''` if
  never loaded), `count` unique entries, `updated` epoch seconds of the last successful check (`0` if none),
  `error` `null | "missing" | "invalid" | "network"`.

## Index formats

- Either `{"name": "...", "entries": [{"game": "...", "file": "..."}]}` or lists keyed by platform
  (`{"name": "...", "pc steam & multiplat": [...], "snes": [...]}`). A plain list also works.
  The `regex` field is ignored.
- Entry title: `game`, else `name`, else the file stem; cut to 200 chars; leading and trailing `(...)` groups
  removed (`(Wii) X (Official) (creator)` → `X`). A `(19xx|20xx)` group in the title or file stem is kept as
  ` (YYYY)` at the end.
- Creator: `creator`/`author`, else the last trailing `(...)` of the file stem, else the parent folder.
- `file` must be relative, `/`-separated, no empty/`.`/`..` segments, no `\`, no control chars, ≤ 512 chars and
  end in `.ogg .mp3 .wav .flac .m4a .opus`. Duplicated `file` values count once.
- URL: `https://raw.githubusercontent.com/{slug}/{branch}/` + the file percent-encoded per RFC 3986 keeping `/`
  (only `A-Z a-z 0-9 - . _ ~` stay literal; UTF-8 bytes).
- Platform is PC when its key has a word `pc steam windows linux win multiplat multiplatform`.

## Title keys

1. Remove `™ ® © ℠`, then NFKD, drop combining marks and apostrophes (`' ’ ‘ ʼ \` ´`), casefold, `&` → ` and `.
2. Words = runs of letters/digits (Unicode). Roman numerals `ii..xx` → digits, except single `i`, `v`, `x`.
   Leading `the` dropped when more words follow.
3. Exact key = words joined by one space.
4. Edition key = same words without a trailing ` (YYYY)` year, then repeatedly strip trailing edition suffixes
   (longest first, never the whole title): see `_EDITION_SUFFIXES` (`goty`, `definitive edition`, `deluxe`,
   `remastered`, `hd`, `plus`, `pc`, `linux`, …).
5. Query: store (Steam) names as they are, cut to 200 chars. Non-store names are ROMs/shortcuts: drop a known ROM
   extension, every `(...)`/`[...]` group, and move `, The|A|An` at the end of the part before ` - ` to the front.

## Lookup

`lookup(slugs, appid, name, store)` reads memory only. Tier `exact` (exact keys equal), else tier `edition`
(edition keys equal). For store names with a trailing `(YYYY)`, entries with a different year are discarded in
both tiers (remakes); yearless entries stay. Within the first tier with candidates, from every listed pack: if `store`, keep PC entries
when any exist; sort by URL (ordinal); pick `crc32(utf8(appid or name)) mod n` (IEEE CRC-32, as zlib).
Result `{url, game, creator, pack, tier}` or `null`.
