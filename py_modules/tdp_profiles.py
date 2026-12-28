import contextlib
import json
import os
import threading

from json_store import atomic_json_save, record_check
from scoped_store import ScopedProfileStore

# Boost derivation for the "auto" mode (single source of truth): moderate managed
# headroom above PL1, clamped later to each rail's firmware max. SPPT = 1.2x, FPPT = 1.4x.
_AUTO_PL2_RATIO = 1.2
_AUTO_PL3_RATIO = 1.4

# Boost behaviour modes:
#   estable  — SPPT = FPPT = PL1 (flat: "what you set is what it draws"). The DEFAULT.
#   auto     — managed headroom derived from PL1 (see ratios above).
#   custom   — explicit additive margins off2/off3 stacked above PL1.
_MODES = ("estable", "auto", "custom")
_DEFAULT_MODE = "estable"
_DEFAULT_AUTO_TARGET_FPS = 40
_MIN_AUTO_TARGET_FPS = 20
_MAX_AUTO_TARGET_FPS = 240
AUTO_RANGE_UNSET = object()


def _derive(pl1):
    return round(pl1 * _AUTO_PL2_RATIO), round(pl1 * _AUTO_PL3_RATIO)


def _norm_mode(mode):
    return mode if mode in _MODES else _DEFAULT_MODE


def _int0(v):
    try:
        return int(v)
    except (TypeError, ValueError, OverflowError):
        return 0


def _auto_target_fps(value):
    parsed = _int0(value)
    if parsed <= 0:
        return _DEFAULT_AUTO_TARGET_FPS
    return max(_MIN_AUTO_TARGET_FPS, min(parsed, _MAX_AUTO_TARGET_FPS))


def _auto_initial_tdp(value, fallback):
    parsed = _int0(value)
    return parsed if parsed > 0 else int(fallback)


def _holds_watts(profile):
    return isinstance(profile, dict) and _int0(profile.get("pl1", profile.get("watts"))) > 0


def _read_stored(path):
    """The file's contents, and whether the global power starts over as if nothing had been chosen:
    the model's default is not what the user chose."""
    raw = None
    try:
        with open(path) as f:
            raw = json.load(f)
    except FileNotFoundError:
        return {}, True
    except ValueError:
        pass
    if isinstance(raw, dict) and (raw.get("seed_pending") is True or _holds_watts(raw.get("global"))):
        return raw, False
    kept = {**raw, "global": None, "seed_pending": True} if isinstance(raw, dict) else {}
    with contextlib.suppress(OSError):
        os.replace(path, f"{path}.damaged")
        if kept:
            atomic_json_save(path, kept)
    return kept, True


def _gpu_level(value):
    parsed = _int0(value)
    return parsed if parsed > 0 else None


def _auto_range(minimum, maximum):
    minimum = _int0(minimum)
    maximum = _int0(maximum)
    minimum = minimum if minimum > 0 else None
    maximum = maximum if maximum > 0 else None
    if minimum is not None and maximum is not None and minimum > maximum:
        minimum, maximum = maximum, minimum
    return minimum, maximum


class ProfileStore(ScopedProfileStore):
    """Global TDP profile + per-appid overrides. See ScopedProfileStore for the per-game
    scope contract (follow_global).

    A profile is {pl1, mode, off2, off3}: pl1 is sustained watts; mode picks how the
    boost rails (SPPT/FPPT) relate to pl1 — estable (flat, the default), auto (managed
    1.2x/1.4x headroom) or custom (explicit off2/off3 margins). It also carries per-scope
    auto_tdp + gpu clock. Migrates the old {"watts": w}, flat {pl1,pl2,pl3} and
    off2/off3-shape profiles; the old silent derived-boost default migrates to ESTABLE so
    a stale install stops over-drawing on the next apply."""

    def __init__(self, path, default_watts, *, legacy_auto_key=None, machine=""):
        self._path = path
        self._machine = machine
        self._saving_together = False
        self._legacy_auto_key = legacy_auto_key
        self._default = int(default_watts)
        self._sanitize_pending = False
        # The guard records the machine's power from a worker while RPCs edit profiles.
        self._lock = threading.RLock()
        self._open()

    def _open(self):
        try:
            self._stored, fresh_install = _read_stored(self._path)
            self._unread = False
        except OSError:
            self._stored, fresh_install, self._unread = {}, True, True
        super().__init__(self._path)
        stored = self._stored
        self._seed_pending = fresh_install or stored.get("seed_pending") is True
        power = [stored.get(key) for key in ("power_found", "power_read", "power_returning")]
        whole = stored.get("power_check") == record_check(power)
        found, read, returning = power if whole else (None, None, None)
        self._power_read = read if self._seed_pending else None
        self._power_known = self._seed_pending and whole and stored.get("power_known") is True
        # A version that kept no record may have left its own watts in the chip.
        self._power_tracked = self._seed_pending or whole
        self._power_found = found
        if found and found["machine"] != self._machine:
            self._power_found, self._power_tracked = None, False
        self._power_returning = returning
        self._unsaved = False
        self._chosen_at = stored.get("chosen_at")
        games = stored.get("steam_games")
        self._steam_games = {str(appid) for appid in games} if isinstance(games, list) else set()

    def _read(self):
        return self._stored

    def readable(self):
        """What the user chose and what Panel owes are in a file the disk may take a while to read."""
        with self._lock:
            if self._unread:
                self._open()
            return not self._unread

    @property
    def seed_pending(self):
        """Until someone chooses the global power, its profile only mirrors the machine's."""
        return self._seed_pending

    @property
    def power_borrowed(self):
        """Panel changed the machine's power and owes it back."""
        return self._power_found is not None

    @property
    def power_settled(self):
        """Known to have gone back, whatever other copies say."""
        return self._power_tracked and self._power_found is None

    @property
    def power_known(self):
        """The profile holds a power really read from the machine, not the model's default."""
        return self._power_known

    @property
    def _power_doubtful(self):
        """The watts in the chip may be Panel's own."""
        return not self._power_tracked or self._power_found is not None

    def mirrors_machine(self, appid):
        return self._seed_pending and self.is_following_global(appid)

    def found_power(self):
        """The rails the machine had before Panel's first write, or None when unknown."""
        rails = (self._power_found or {}).get("rails")
        return tuple(rails) if rails else None

    def found_firmware_profile(self):
        """The firmware's named mode Panel left, which sets those rails by itself."""
        return (self._power_found or {}).get("firmware_profile")

    def remember_firmware_profile(self, name):
        with self._lock:
            if self._power_found is not None and "firmware_profile" not in self._power_found:
                self._keep_found({**self._power_found, "firmware_profile": name}, needed=True)

    def _keep_found(self, found, needed=False):
        """`needed`: Panel is about to write over that power, so nothing counts until the disk has it. The rest
        tells what has already happened, and counts even while the disk takes nothing."""
        if needed:
            self._save(found=found)
        self._power_found, self._power_tracked = found, True
        if not needed:
            self._unsaved = True
            self.save_pending()

    def save_pending(self):
        with self._lock:
            if self._unsaved:
                with contextlib.suppress(OSError):
                    self._save()

    @property
    def returning(self):
        """What Panel gave back while SteamOS still has to answer its own limit going off."""
        return self._power_returning

    def note_returning(self, power):
        with self._lock:
            if power != self._power_returning:
                self._power_returning, self._unsaved = power, True
                self.save_pending()

    def note_chosen_at(self, boot, moments):
        """Saved with the choice itself: an edit made in Steam before it may arrive after a restart."""
        self._chosen_at = [boot, [[profile, at] for profile, at in moments.items()]]

    def chosen_at(self, boot):
        try:
            noted, moments = self._chosen_at
            return {profile: float(at) for profile, at in moments} if noted == boot else {}
        except (TypeError, ValueError):
            return {}

    def found_note(self, key):
        return (self._power_found or {}).get(key)

    def holds_power(self, source):
        """The power to give back on this source is in the file and none of it has gone back yet."""
        return (
            self._power_found is not None and not self._unsaved and self.found_note("source") in (None, source)
            and not self.found_note("unwritten") and self.found_note("done") is None
        )

    def note_found_power(self, needed=False, **notes):
        """Facts about the hand-back that have to outlive a restart, dropped with it."""
        with self._lock:
            changed = any(self.found_note(key) != value for key, value in notes.items())
            if self._power_found is not None and (changed or (needed and self._unsaved)):
                self._keep_found({**self._power_found, **notes}, needed)

    def needs_power_reading(self, boot):
        """A doubtful reading is replaced once the machine has started again by itself."""
        if self._power_found is None or self._power_found.get("unwritten"):
            return True
        doubted = self._power_found.get("doubted_boot")
        return bool(doubted and boot and doubted != boot)

    def machine_power(self):
        """The rails the mirrored profile stands for."""
        profile = self.effective(None)
        return tuple(self._power_read or (int(profile[rail]) for rail in ("pl1", "pl2", "pl3")))

    def borrow_power(self, rails=None, boot=None, trusted=True, outlives_boots=False, needed=True, **notes):
        with self._lock:
            if self._seed_pending:
                rails = rails or self.machine_power()
                sure = self._power_known
            else:
                if self._power_doubtful and rails and (
                    outlives_boots or rails[0] == self.effective(None)["pl1"]
                ):
                    rails = None  # Panel's own watts, written again at boot by whoever showed them
                sure = bool(rails) and trusted and self._power_tracked
            self._keep_found({
                "machine": self._machine, "rails": list(rails) if rails else None,
                "doubted_boot": None if sure else boot, **notes,
            }, needed)

    def return_power(self):
        with self._lock:
            if self._power_found is not None:
                self._keep_found(None)

    def _choose_power(self, scope, *, watts=False):
        if scope != "global":
            return
        with self._lock:
            if self._seed_pending and self._power_known and self._power_found is None:
                self.borrow_power(unwritten=True)
            if self._seed_pending and watts:
                # The mirrored boost was the firmware's: chosen watts are what it draws.
                self._data["global"].update(mode=_DEFAULT_MODE, off2=0, off3=0)
            self._seed_pending = False

    @contextlib.contextmanager
    def saved_together(self):
        """Changes that mean nothing apart reach the file in one write."""
        with self._lock:
            self._saving_together = True
            try:
                yield
            finally:
                self._saving_together = False
            self._save()

    def _save(self, **power):
        with self._lock:
            if self._saving_together:
                return
            if self._unread:
                raise OSError("profiles not read yet")
            found = power.get("found", self._power_found)
            flags = {}
            if self._seed_pending:
                flags["seed_pending"] = True
            read = self._power_read if self._seed_pending else None
            if self._power_tracked or power:
                flags.update(
                    power_found=found, power_read=read, power_returning=self._power_returning,
                    power_check=record_check([found, read, self._power_returning]),
                )
            if self._seed_pending and self._power_known:
                flags["power_known"] = True
            if self._chosen_at:
                flags["chosen_at"] = self._chosen_at
            if self._steam_games:
                flags["steam_games"] = sorted(self._steam_games)
            atomic_json_save(self._path, {**self._data, **flags})
            self._unsaved = False

    def set_follow_global(self, appid, follow):
        with self._lock:
            self._steam_games.discard(str(appid))
            super().set_follow_global(appid, follow)

    def enter_steams_game_profile(self, appid):
        """The user edits the game's own profile in Steam: the game gets its own here too."""
        with self._lock:
            if self.is_following_global(appid):
                self._target("game", appid)
                self._steam_games.add(str(appid))
                self._save()

    def steams_game_profile(self, appid):
        """What the profile this game got from Steam holds, or None when it is Panel's."""
        return self.game_profile(appid) if str(appid) in self._steam_games else None

    def leave_steams_game_profile(self, appid, keep=False):
        """Switched off in Steam. A profile made in Panel stays, and so does one to `keep`, from now on Panel's."""
        if str(appid) not in self._steam_games:
            return False
        self.set_follow_global(appid, not keep)
        return not keep

    def forget_game(self, appid):
        with self._lock:
            self._steam_games.discard(str(appid))
            super().forget_game(appid)

    def reset(self):
        with self._lock:
            self._steam_games = set()
            super().reset()

    def mirror_machine_power(self, pl1, pl2, pl3, trusted=True, read=None):
        """`read`: the same rails before Panel's own limits, which is what goes back."""
        read = [int(watts) for watts in read or (pl1, pl2, pl3)]
        pl1 = int(pl1)
        pl2 = max(pl1, int(pl2))
        pl3 = max(pl2, int(pl3))
        off2, off3 = pl2 - pl1, pl3 - pl2
        rails = {
            "pl1": pl1, "mode": "custom" if off2 or off3 else "estable",
            "off2": off2, "off3": off3,
        }
        with self._lock:
            if not self.readable():
                return False
            profile = self._data["global"]
            if not self._seed_pending or (self.power_borrowed and self.found_note("done") is None):
                return False
            before = self._power_known, self._power_read
            self._power_known, self._power_read = trusted, read
            if all(profile.get(key) == value for key, value in rails.items()):
                if before != (trusted, read):
                    self._save()
                return False
            if profile.get("auto_initial_tdp") == profile.get("pl1"):
                rails["auto_initial_tdp"] = pl1
            profile.update(rails)
            self._save()
        return True

    def _profile_dict(self, pl1, mode=_DEFAULT_MODE, off2=0, off3=0):
        # off2/off3 coerced None-safe: _clean is the shape-validator and must never
        # raise on a malformed/partial persisted profile (a raise here bricks the panel).
        pl1 = _int0(pl1)
        pl1 = pl1 if pl1 > 0 else self._default
        return {
            "pl1": pl1,
            "mode": _norm_mode(mode),
            "off2": max(0, _int0(off2)),
            "off3": max(0, _int0(off3)),
            "auto_target_fps": _DEFAULT_AUTO_TARGET_FPS,
            "auto_initial_tdp": pl1,
            "auto_min_tdp": None,
            "auto_max_tdp": None,
        }

    def _clean_global(self, raw):
        base = self._clean_values(raw)
        if isinstance(raw, dict):
            enabled = raw.get(self._legacy_auto_key, raw.get("auto_tdp"))
            if enabled:
                base["auto_tdp"] = True
            base["auto_target_fps"] = _auto_target_fps(
                raw.get("auto_target_fps")
            )
            base["auto_initial_tdp"] = _auto_initial_tdp(
                raw.get("auto_initial_tdp"),
                base["pl1"],
            )
            base["auto_min_tdp"], base["auto_max_tdp"] = _auto_range(
                raw.get("auto_min_tdp"), raw.get("auto_max_tdp")
            )
            gpu_level = _gpu_level(raw.get("gpu_level"))
            if gpu_level is not None:
                base["gpu_level"] = gpu_level
            g = raw.get("gpu")
            if isinstance(g, dict):
                base["gpu"] = {"manual": bool(g.get("manual")),
                               "min": g.get("min"), "max": g.get("max")}
        else:
            base["auto_target_fps"] = _DEFAULT_AUTO_TARGET_FPS
            base["auto_initial_tdp"] = base["pl1"]
        return base

    def _clean_game(self, raw, glob):
        profile = super()._clean_game(raw, glob)
        if not _holds_watts(raw):
            # Nobody chose watts for this game: the model's default must not pass for a choice.
            profile.update({key: glob[key] for key in ("pl1", "mode", "off2", "off3")}, follow_global=True)
        return profile

    def _clean_values(self, raw):
        if not isinstance(raw, dict):
            return self._profile_dict(self._default)
        if "mode" in raw:  # current shape (_profile_dict normalizes the mode)
            return self._profile_dict(raw.get("pl1", self._default), raw.get("mode"),
                                      raw.get("off2", 0), raw.get("off3", 0))
        if "off2" in raw or "off3" in raw:  # previous shape (None=old auto default)
            pl1 = _int0(raw.get("pl1", self._default))
            o2, o3 = raw.get("off2"), raw.get("off3")
            if o2 is None or o3 is None:
                # Old auto (silent default derived boost) → migrate to flat.
                return self._profile_dict(pl1, "estable")
            return self._profile_dict(pl1, "custom", o2, o3)
        if "pl1" in raw and "pl2" in raw:  # old absolute shape
            pl1 = _int0(raw["pl1"])
            o2 = max(0, _int0(raw.get("pl2", pl1)) - pl1)
            o3 = max(0, _int0(raw.get("pl3", pl1)) - _int0(raw.get("pl2", pl1)))
            if o2 == 0 and o3 == 0:
                return self._profile_dict(pl1, "estable")  # truly flat → estable
            return self._profile_dict(pl1, "custom", o2, o3)
        if "pl1" in raw:
            return self._profile_dict(_int0(raw["pl1"]))
        if "watts" in raw:  # oldest shape → flat
            return self._profile_dict(_int0(raw["watts"]))
        return self._profile_dict(self._default)

    def sanitize(self, min_w, max_w):
        """Correct any stored TDP value outside the device's real range and rewrite the
        store once if anything changed (returns True when it did). An older version could
        persist a bogus firmware-max (e.g. 150 W) — this self-heals it on load so a stale
        value can never be applied, not merely clamped on read. Clamps PL1 into
        [min_w, max_w] and the boost offsets into [0, max_w] across global + every game."""
        min_w, max_w = int(min_w), int(max_w)

        def fix(prof):
            changed = False
            pl1 = int(prof.get("pl1", min_w))
            capped = max(min_w, min(pl1, max_w))
            if capped != pl1:
                prof["pl1"] = capped
                changed = True
            for k in ("off2", "off3"):
                v = int(prof.get(k, 0) or 0)
                cv = max(0, min(v, max_w))
                if cv != v:
                    prof[k] = cv
                    changed = True
            initial = _auto_initial_tdp(
                prof.get("auto_initial_tdp"),
                prof["pl1"],
            )
            capped_initial = max(min_w, min(initial, max_w))
            if capped_initial != prof.get("auto_initial_tdp"):
                prof["auto_initial_tdp"] = capped_initial
                changed = True
            for key in ("auto_min_tdp", "auto_max_tdp", "gpu_level"):
                value = prof.get(key)
                if value is not None:
                    capped = max(min_w, min(value, max_w))
                    if capped != value:
                        prof[key] = capped
                        changed = True
            return changed

        dirty = fix(self._data["global"])
        for g in self._data["games"].values():
            dirty = fix(g) or dirty
        if dirty or self._sanitize_pending:
            try:
                self._save()
            except OSError:
                self._sanitize_pending = True
                raise
            self._sanitize_pending = False
        return dirty

    # Auto-TDP and GPU-clock are part of the Potencia profile: per-scope, gated by the
    # same follow_global as the TDP value (one tab governs the whole section).
    def auto_tdp(self, appid):
        return bool(self._effective_prof(appid).get("auto_tdp", False))

    def auto_config(self, appid):
        prof = self._effective_prof(appid)
        return {
            "enabled": bool(prof.get("auto_tdp", False)),
            "target_fps": _auto_target_fps(prof.get("auto_target_fps")),
            "initial_tdp": _auto_initial_tdp(
                prof.get("auto_initial_tdp"),
                prof["pl1"],
            ),
            "min_tdp": prof.get("auto_min_tdp"),
            "max_tdp": prof.get("auto_max_tdp"),
        }

    def set_auto_tdp(self, scope, enabled, appid=None):
        self._target(scope, appid)["auto_tdp"] = bool(enabled)
        self._save()

    def set_auto_config(
        self, scope, target_fps, initial_tdp, appid=None,
        min_tdp=AUTO_RANGE_UNSET, max_tdp=AUTO_RANGE_UNSET,
    ):
        prof = self._target(scope, appid)
        prof["auto_target_fps"] = _auto_target_fps(target_fps)
        prof["auto_initial_tdp"] = _auto_initial_tdp(
            initial_tdp,
            prof["pl1"],
        )
        prof["auto_min_tdp"], prof["auto_max_tdp"] = _auto_range(
            prof.get("auto_min_tdp") if min_tdp is AUTO_RANGE_UNSET else min_tdp,
            prof.get("auto_max_tdp") if max_tdp is AUTO_RANGE_UNSET else max_tdp,
        )
        self._save()

    def gpu_level(self, appid):
        """ARM GPU level set apart from the CPU level; None while the two are linked."""
        return _gpu_level(self._effective_prof(appid).get("gpu_level"))

    def set_gpu_level(self, scope, level, appid=None):
        self._choose_power(scope)
        prof = self._target(scope, appid)
        if level is None:
            prof.pop("gpu_level", None)
        else:
            prof["gpu_level"] = int(level)
        self._save()

    def _fresh_game(self, pl1):
        prof = self._profile_dict(pl1)
        gpu_level = _gpu_level(self._data["global"].get("gpu_level"))
        if gpu_level is not None:
            prof["gpu_level"] = gpu_level
        return prof

    def gpu_clock(self, appid):
        g = self._effective_prof(appid).get("gpu")
        return dict(g) if g else {"manual": False, "min": None, "max": None}

    def set_gpu_clock(self, scope, manual, gmin, gmax, appid=None):
        self._target(scope, appid)["gpu"] = {"manual": bool(manual),
                                              "min": int(gmin), "max": int(gmax)}
        self._save()

    def drop_legacy_gpu_clocks(self):
        changed = self._data["global"].pop("gpu", None) is not None
        for profile in self._data["games"].values():
            changed = (profile.pop("gpu", None) is not None) or changed
        if changed:
            self._save()

    def _effective_from_profile(self, prof, pl1):
        pl1 = int(pl1)
        mode = prof.get("mode", _DEFAULT_MODE)
        if mode == "auto":
            pl2, pl3 = _derive(pl1)
        elif mode == "custom":
            pl2 = pl1 + prof["off2"]
            pl3 = pl2 + prof["off3"]
        else:  # estable (flat)
            pl2 = pl3 = pl1
        return {"pl1": pl1, "pl2": pl2, "pl3": pl3, "watts": pl1, "mode": mode}

    def effective(self, appid):
        prof = self._effective_prof(appid)
        return self._effective_from_profile(prof, prof["pl1"])

    def effective_at(self, appid, pl1):
        return self._effective_from_profile(self._effective_prof(appid), pl1)

    def set_pl1(self, scope, pl1, appid=None):
        """Set sustained watts, keeping the boost mode + margins intact.

        For a game scope that has no profile yet, creates a fresh estable profile
        rather than copying global — the caller controls the mode separately.
        """
        self._choose_power(scope, watts=True)
        if scope == "game" and appid is not None and str(appid) not in self._data["games"]:
            self._data["games"][str(appid)] = self._fresh_game(pl1)
        else:
            self._target(scope, appid)["pl1"] = int(pl1)
        self._save()

    def set_boost_mode(self, scope, mode, appid=None):
        """Set the boost mode (estable/auto/custom). Unknown modes fall back to estable.
        Keeps pl1. When entering custom from auto with no stored margins, seed the
        editable offsets from auto's derived rails so switching doesn't silently drop
        the headroom that was showing (estable has none to preserve → stays flat).
        Stored non-zero custom margins are never overwritten (mode switches round-trip)."""
        self._choose_power(scope)
        prof = self._target(scope, appid)
        mode = _norm_mode(mode)
        if (mode == "custom" and prof["mode"] == "auto"
                and prof["off2"] == 0 and prof["off3"] == 0):
            pl2, pl3 = _derive(prof["pl1"])
            prof["off2"], prof["off3"] = pl2 - prof["pl1"], pl3 - pl2
        prof["mode"] = mode
        self._save()

    def migrate_deck_ppt_stable(self):
        changed = False
        profiles = [self._data["global"], *self._data["games"].values()]
        for profile in profiles:
            if profile.get("mode") != "estable":
                profile["mode"] = "estable"
                changed = True
        if changed:
            self._save()
        return changed

    def set_offsets(self, scope, off2, off3, appid=None):
        """Switch to custom mode with explicit boost margins."""
        self._choose_power(scope)
        prof = self._target(scope, appid)
        prof["mode"] = "custom"
        prof["off2"] = max(0, int(off2))
        prof["off3"] = max(0, int(off3))
        self._save()

    def apply_preset(self, scope, pl1, boost, appid=None):
        """Apply a power preset: sustained pl1 plus optional boost, in a SINGLE save so a
        crash between writes can't strand a half-applied preset (pl1 saved, boost not).
        boost=None (or an unknown mode) leaves the boost mode/margins untouched. Keeps the
        mode model here rather than leaking mode names into the RPC layer; margins coerced
        so a malformed payload can't raise. Mirrors set_pl1's fresh-estable seed for a game
        with no profile yet."""
        self._choose_power(scope, watts=True)
        if scope == "game" and appid is not None and str(appid) not in self._data["games"]:
            prof = self._data["games"][str(appid)] = self._fresh_game(int(pl1))
        else:
            prof = self._target(scope, appid)
            prof["pl1"] = int(pl1)
        if isinstance(boost, dict) and boost.get("mode") in _MODES:
            prof["mode"] = boost["mode"]
            if boost["mode"] == "custom":
                prof["off2"] = max(0, _int0(boost.get("off2")))
                prof["off3"] = max(0, _int0(boost.get("off3")))
        self._save()

    def set_levels(self, scope, pl1, pl2, pl3, appid=None):
        """Absolute API (back-compat / game copy): converts absolute (pl1, pl2, pl3) to
        explicit margins (off2=pl2-pl1, off3=pl3-pl2) and stores as custom mode."""
        self._choose_power(scope)
        prof = self._target(scope, appid)
        prof["pl1"] = int(pl1)
        prof["mode"] = "custom"
        prof["off2"] = max(0, int(pl2) - int(pl1))
        prof["off3"] = max(0, int(pl3) - int(pl2))
        self._save()
