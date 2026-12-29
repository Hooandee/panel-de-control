import contextlib
import json
import os
import threading
import time

from json_store import SpareCopy, atomic_json_save, record_check
from power_scenarios import BATTERY, CHARGER, LOW_BATTERY, SCENARIOS, edited_tab, stays_in_tab, viewing
from scoped_store import ScenarioProfileStore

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
SPARE_PATH = "/run/panel-de-control/tdp-profiles.json"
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


def _same_machine(known, now):
    """A field that could not be read this time says nothing."""
    fields = known.split("/"), now.split("/")
    return known == now or (any(fields[1]) and len(fields[0]) == len(fields[1]) and all(
        before == read or not before or not read for before, read in zip(*fields)
    ))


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


class ProfileStore(ScenarioProfileStore):
    """Global TDP profile + per-appid overrides. See ScopedProfileStore for the per-game
    scope contract (follow_global).

    A profile is {pl1, mode, off2, off3}: pl1 is sustained watts; mode picks how the
    boost rails (SPPT/FPPT) relate to pl1 — estable (flat, the default), auto (managed
    1.2x/1.4x headroom) or custom (explicit off2/off3 margins). It also carries per-scope
    auto_tdp + gpu clock. Migrates the old {"watts": w}, flat {pl1,pl2,pl3} and
    off2/off3-shape profiles; the old silent derived-boost default migrates to ESTABLE so
    a stale install stops over-drawing on the next apply."""

    def __init__(self, path, default_watts, *, legacy_auto_key=None, machine="", on_late_read=None, ruling=None):
        self._path = path
        self._machine = machine
        self._on_late_read = on_late_read
        self._spare = SpareCopy(SPARE_PATH)
        self._saving_together = False
        self._legacy_auto_key = legacy_auto_key
        self._default = int(default_watts)
        self._sanitize_pending = False
        # The guard records the machine's power from a worker while RPCs edit profiles.
        self._lock = threading.RLock()
        self._ruling_scenario = ruling
        self._start_equal_from = None
        # What the maximum on the charger is worth; None while the machine has not said.
        self.turbo_watts = lambda: None
        self._open()

    def _open(self):
        spare, self._unread = self._spare.read(), False
        try:
            self._stored, fresh_install = (spare, False) if spare else _read_stored(self._path)
        except OSError:
            self._stored, fresh_install, self._unread = {}, True, True
        super().__init__(self._path, ruling=self._ruling_scenario)
        stored = self._stored
        waiting = stored.get("seed_pending_on")
        # The power sources for which nobody has chosen the global power yet.
        self._seed_pending = {
            source for source in (BATTERY, CHARGER)
            if fresh_install or (source in waiting if isinstance(waiting, list) else stored.get("seed_pending") is True)
        }
        record, whole = stored.get("power"), "power" in stored and stored.get("power_check") == record_check(stored["power"])
        # A version that kept no record may have left its own watts in the chip.
        self._power_tracked = bool(self._seed_pending) or whole
        self._loans, self._seen = {}, {}
        if whole and _same_machine(record["machine"], self._machine):
            self._loans, self._seen = record["loans"], record["seen"]
        elif whole:
            self._power_tracked = False
        self._unsaved = bool(spare)
        self._chosen_at = stored.get("chosen_at")
        games = stored.get("steam_games")
        made_on = stored.get("steam_games_on")
        made_on = made_on if isinstance(made_on, dict) else {}
        # Which power sources got the game's profile from Steam; the others are the user's own.
        self._steam_games = {
            str(appid): [source for source in (BATTERY, CHARGER) if source in (made_on.get(str(appid)) or (BATTERY, CHARGER))]
            for appid in (games if isinstance(games, list) else [])
        }
        apart = stored.get("apart")
        self._apart = {str(appid) for appid in apart} if isinstance(apart, list) else set()

    def _read(self):
        return self._stored

    def readable(self):
        """What the user chose and what Panel owes are in a file the disk may take a while to read."""
        with self._lock:
            if self._unread:
                self._open()
                if not self._unread and self._on_late_read:
                    self._on_late_read()
            return not self._unread

    @property
    def seed_pending(self):
        """Until someone chooses the global power, its profile only mirrors the machine's."""
        return self._source() in self._seed_pending

    def _source(self):
        return CHARGER if self.view() == CHARGER else BATTERY

    @property
    def power_known(self):
        """The profile holds a power really read from the machine, not the model's default."""
        return self.seed_pending and bool(self._seen)

    @property
    def power_tracked(self):
        """Whether Panel can tell its own watts from the machine's."""
        return self._power_tracked

    def mirrors_machine(self, appid):
        profile = self._effective_prof(appid)
        return not profile.get("turbo") and any(profile is self._layer(source)["global"] for source in self._seed_pending)

    def loan(self, source):
        """What Panel took from a power source, or None:
        `own` and `mode`: the rails and the firmware's named mode it had;
        `in_custom`: with a named mode, the rails its custom one held;
        `panel`: what the chip showed with Panel's watts in it, None while that can still change;
        `giving`: the return has begun, so the chip may hold some limits of each;
        `back_at`: returned, but SteamOS may still answer its own limit going off, with `steam_max`;
        `doubted_boot`: the reading may not be the machine's own, and is replaced after another boot;
        `panel_mode`: the firmware mode Panel put."""
        return self._loans.get(source)

    def owes(self, source):
        loan = self._loans.get(source)
        return loan is not None and loan.get("back_at") is None

    @property
    def power_borrowed(self):
        """Panel changed the machine's power and owes it back."""
        return any(self.owes(source) for source in self._loans)

    @property
    def loans(self):
        return dict(self._loans)

    def lend(self, source, needed=False, **facts):
        with self._lock:
            self._keep({**self._loans, source: {**self._loans.get(source, {}), **facts}}, needed)

    def give_back(self, source, own, mode, boot, steam_max=None):
        """Panel owes it no more, but SteamOS may still answer its own limit going off."""
        with self._lock:
            in_custom = self._loans.get(source, {}).get("in_custom")
            returned = {"own": list(own), "mode": mode, "back_at": [boot, time.monotonic()], "steam_max": steam_max}
            self._keep({**self._loans, source: {**returned, **({"in_custom": in_custom} if in_custom else {})}})

    def settle(self, *sources):
        """Nothing is owed to those power sources any more; without any, to none."""
        with self._lock:
            gone = sources or tuple(self._loans)
            self._keep({source: loan for source, loan in self._loans.items() if source not in gone})

    def forget_returned(self):
        with self._lock:
            self._keep({source: loan for source, loan in self._loans.items() if self.owes(source)})

    def _keep(self, loans, needed=False):
        """`needed`: Panel is about to write over that power, so nothing counts until the disk has it. The rest
        tells what has already happened, and counts even while the disk takes nothing."""
        if loans == self._loans and self._power_tracked and not (needed and self._unsaved):
            return
        if needed:
            self._save(loans=loans)
        self._loans, self._power_tracked = loans, True
        if not needed:
            self._unsaved = True
            self.save_pending()

    def save_pending(self):
        with self._lock:
            if self._unsaved:
                with contextlib.suppress(OSError):
                    self._save()

    def seen(self, source):
        """The last rails the machine had there by itself."""
        rails = self._seen.get(source)
        return tuple(rails) if rails else None

    def see(self, source, rails):
        with self._lock:
            self._seen = {**self._seen, source: [int(watts) for watts in rails]}

    def note_chosen_at(self, boot, *moments):
        """Saved with the choice itself: an edit made in Steam before it may arrive after a restart."""
        self._chosen_at = [boot, *([[profile, at] for profile, at in kind.items()] for kind in moments)]

    def chosen_at(self, boot):
        try:
            noted, chosen, own_since = self._chosen_at
            if noted == boot:
                return {profile: float(at) for profile, at in chosen}, {profile: float(at) for profile, at in own_since}
        except (TypeError, ValueError):
            pass
        return {}, {}

    def holds_power(self, source):
        """The power to give back on this source is in the file and none of it has gone back yet."""
        return self.owes(source) and not self._unsaved and not self._loans[source].get("giving")

    def machine_power(self, source):
        """The rails the mirrored profile stands for."""
        profile = self.effective(None)
        return self.seen(source) or tuple(int(profile[rail]) for rail in ("pl1", "pl2", "pl3"))

    def _target(self, scope, appid):
        """Low battery starts from the battery's, without the boost while that is still the firmware's own."""
        layer = self._layer()
        if self.view() != LOW_BATTERY or layer["global"] is not None or BATTERY not in self._seed_pending:
            return super()._target(scope, appid)
        with viewing(BATTERY):
            mirrored = scope == "global" or self.is_following_global(appid)
        starts = scope == "global" or self.is_following_global(appid)
        profile = super()._target(scope, appid)
        if starts and mirrored:
            profile.update(mode=_DEFAULT_MODE, off2=0, off3=0)
        return profile

    def _choose_power(self, scope, *, watts=False):
        if scope != "global":
            return
        with self._lock:
            if self.view() == LOW_BATTERY:
                return
            if self.seed_pending and watts:
                # The mirrored boost was the firmware's: chosen watts are what it draws.
                self._layer()["global"].update(mode=_DEFAULT_MODE, off2=0, off3=0)
            if edited_tab() or len(self._seed_pending) < 2:
                # Picked inside a tab, it is that tab's alone.
                self._seed_pending.discard(self.view())
            else:
                self._start_equal_from, self._seed_pending = self.view(), set()

    def _spread_first_choice(self):
        """The first power anyone picks counts on battery and on the charger; from then on each goes its own way."""
        source, self._start_equal_from = self._start_equal_from, None
        if source is not None:
            chosen = {key: value for key, value in self._layer(source)["global"].items() if key != "turbo"}
            self._layer(CHARGER if source == BATTERY else BATTERY)["global"] = chosen
        # With nothing chosen for every game, the other source would give this one the machine's own power.
        battery, charger = self._layer(BATTERY)["games"], self._layer(CHARGER)["games"]
        for own, other, source in ((battery, charger, CHARGER), (charger, battery, BATTERY)):
            for appid, profile in own.items() if source in self._seed_pending else ():
                if appid not in other and edited_tab():
                    self._apart.add(appid)
                if appid not in self._apart and not profile.get("follow_global"):
                    other.setdefault(appid, {key: value for key, value in profile.items() if key != "turbo"})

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

    def _record(self, loans):
        return {"machine": self._machine, "loans": loans, "seen": self._seen}

    def _save(self, loans=None):
        with self._lock:
            if self._saving_together:
                return
            if self._unread:
                raise OSError("profiles not read yet")
            self._spread_first_choice()
            flags = {}
            if self._seed_pending:
                # What an older version reads, which only knows the battery's power.
                flags["seed_pending"] = BATTERY in self._seed_pending
                flags["seed_pending_on"] = sorted(self._seed_pending)
            if self._power_tracked or loans is not None:
                flags["power"] = self._record(self._loans if loans is None else loans)
                flags["power_check"] = record_check(flags["power"])
            if self._chosen_at:
                flags["chosen_at"] = self._chosen_at
            if self._steam_games:
                flags["steam_games"] = sorted(self._steam_games)
                flags["steam_games_on"] = self._steam_games
            if self._apart and self._seed_pending:
                flags["apart"] = sorted(self._apart)
            contents = {**self._data, **flags}
            try:
                atomic_json_save(self._path, contents)
            except OSError:
                if loans is None:
                    self._unsaved = True
                    self._spare.write(contents)
                raise
            self._unsaved = False
            self._spare.clear()

    def set_follow_global(self, appid, follow):
        with self._lock:
            left = [source for source in self._steam_games.pop(str(appid), []) if source != self.view()]
            if left:
                self._steam_games[str(appid)] = left
            super().set_follow_global(appid, follow)

    def enter_steams_game_profile(self, appid):
        """The user edits the game's own profile in Steam: the game gets its own here too."""
        with self._lock:
            if self._steam_following(appid):
                # Steam keeps a single profile per game, whatever powers the machine.
                made = set(self._steam_games.get(str(appid), []))
                edited = self._source()
                for scenario in (BATTERY, CHARGER):
                    with viewing(scenario):
                        # Values paused for the other source wait there: nobody asked to replace them.
                        if self.is_following_global(appid) and (scenario == edited or not self.has_game(appid)):
                            self._target("game", appid)
                            made.add(scenario)
                self._steam_games[str(appid)] = [source for source in (BATTERY, CHARGER) if source in made]
                self._save()

    def _steam_following(self, appid):
        """Steam has no low battery profile: there the battery's answers for it."""
        with viewing(BATTERY if self.view() == LOW_BATTERY else self.view()):
            return self.is_following_global(appid)

    def steams_game_profile(self, appid):
        """What the profile this game got from Steam holds, or None when it is Panel's."""
        source = BATTERY if self.view() == LOW_BATTERY else self.view()
        if source not in self._steam_games.get(str(appid), []):
            return None
        with viewing(source):
            return self.game_profile(appid)

    def leave_steams_game_profile(self, appid, keep=()):
        """Switched off in Steam. A profile made in Panel stays, and so do those of the sources to `keep`, from now on
        Panel's. Returns whether any was left."""
        if str(appid) not in self._steam_games:
            return False
        left = False
        with self._lock:
            for scenario in self._steam_games.pop(str(appid)):
                left = left or scenario not in keep
                with viewing(scenario):
                    self.set_follow_global(appid, scenario not in keep)
        return left

    def forget_game(self, appid):
        with self._lock:
            self._steam_games.pop(str(appid), None)
            self._apart.discard(str(appid))
            super().forget_game(appid)

    def reset(self):
        with self._lock:
            self._steam_games, self._apart = {}, set()
            super().reset()

    def mirror_machine_power(self, pl1, pl2, pl3):
        pl1 = int(pl1)
        pl2 = max(pl1, int(pl2))
        pl3 = max(pl2, int(pl3))
        off2, off3 = pl2 - pl1, pl3 - pl2
        rails = {
            "pl1": pl1, "mode": "custom" if off2 or off3 else "estable",
            "off2": off2, "off3": off3,
        }
        with self._lock:
            if not self.readable() or not self.seed_pending:
                return False
            profile = self._layer(self._source())["global"]
            if all(profile.get(key) == value for key, value in rails.items()):
                return False
            if profile.get("auto_initial_tdp") == profile.get("pl1"):
                rails["auto_initial_tdp"] = pl1
            for source in self._seed_pending:
                self._layer(source)["global"].update(rails)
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
            if raw.get("turbo") is True:
                base["turbo"] = True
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

        dirty = False
        for profile in self._every_profile():
            dirty = fix(profile) or dirty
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
        return self._auto_on(self._effective_prof(appid))

    def _auto_on(self, prof):
        return bool(prof.get("auto_tdp", False)) and not self._turbo_of(prof)

    def _turbo_of(self, prof):
        """The watts of the maximum on the charger while this profile asks for it."""
        return self.turbo_watts() if prof.get("turbo") and self.view() == CHARGER else None

    def turbo(self, appid):
        return self._turbo_of(self._effective_prof(appid)) is not None

    @stays_in_tab
    def set_turbo(self, scope, enabled, appid=None):
        """The slider and Auto-TDP keep what they had for when it is switched off."""
        self._choose_power(scope, watts=True)
        prof = self._target(scope, appid)
        if enabled:
            prof["turbo"] = True
        else:
            prof.pop("turbo", None)
        self._save()

    def _battery_ceiling(self, appid):
        """Low battery never gives more than the battery scenario does; None when that one has no limit of its own."""
        if self.view() != LOW_BATTERY or self._own_low(appid) is None:
            return None
        with viewing(BATTERY):
            config = self.auto_config(appid)
            if not config["enabled"]:
                return self.effective(appid)
            maximum = config["max_tdp"]
            return dict.fromkeys(("pl1", "pl2", "pl3", "watts"), maximum) if maximum is not None else None

    def auto_config(self, appid):
        prof, ceiling = self._effective_prof(appid), self._battery_ceiling(appid)
        initial = _auto_initial_tdp(prof.get("auto_initial_tdp"), prof["pl1"])
        minimum, maximum = prof.get("auto_min_tdp"), prof.get("auto_max_tdp")
        if ceiling is not None:
            maximum = min(maximum or ceiling["pl1"], ceiling["pl1"])
            minimum = minimum and min(minimum, maximum)
            initial = min(initial, maximum)
        return {
            "enabled": self._auto_on(prof),
            "target_fps": _auto_target_fps(prof.get("auto_target_fps")),
            "initial_tdp": initial,
            "min_tdp": minimum,
            "max_tdp": maximum,
        }

    @stays_in_tab
    def set_auto_tdp(self, scope, enabled, appid=None):
        prof = self._target(scope, appid)
        prof["auto_tdp"] = bool(enabled)
        prof.pop("turbo", None)
        self._save()

    @stays_in_tab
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
        prof = self._effective_prof(appid)
        level = None if self._turbo_of(prof) else _gpu_level(prof.get("gpu_level"))
        ceiling = self.gpu_ceiling(appid)
        if ceiling is None:
            return level
        if level is None:
            return None if self.effective(appid)["pl1"] <= ceiling else ceiling
        return min(level, ceiling)

    def gpu_ceiling(self, appid):
        """What the battery gives the ARM GPU, which low battery never goes above; None outside low battery."""
        ceiling = self._battery_ceiling(appid)
        if ceiling is None:
            return None
        with viewing(BATTERY):
            allowed = self.gpu_level(appid)
        return ceiling["pl1"] if allowed is None else allowed

    @stays_in_tab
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
        gpu_level = _gpu_level(self._general().get("gpu_level"))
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
        changed = False
        for profile in self._every_profile():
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
        turbo = self._turbo_of(prof)
        if turbo:
            return {"pl1": turbo, "pl2": turbo, "pl3": turbo, "watts": turbo, "mode": "estable"}
        power, ceiling = self._effective_from_profile(prof, prof["pl1"]), self._battery_ceiling(appid)
        if ceiling is not None:
            power.update({rail: min(power[rail], ceiling[rail]) for rail in ("pl1", "pl2", "pl3", "watts")})
        return power

    def known_watts(self):
        """Every power Panel can have left in the chip, None when it was changing it by itself."""
        watts = set()
        for scenario in SCENARIOS:
            with viewing(scenario):
                for appid in (None, *self.list_games()):
                    if self.auto_tdp(appid):
                        return None
                    watts.update(self.effective(appid)[rail] for rail in ("pl1", "pl2", "pl3"))
        return watts

    def effective_at(self, appid, pl1):
        return self._effective_from_profile(self._effective_prof(appid), pl1)

    @staticmethod
    def _take_watts(prof, pl1):
        prof["pl1"] = int(pl1)
        if prof.pop("turbo", None):
            prof["auto_tdp"] = False  # it only waited behind the maximum, and the user picked watts instead
        return prof

    @stays_in_tab
    def set_pl1(self, scope, pl1, appid=None):
        """Set sustained watts, keeping the boost mode + margins intact.

        For a game scope that has no profile yet, creates a fresh estable profile
        rather than copying global — the caller controls the mode separately.
        """
        self._choose_power(scope, watts=True)
        if scope == "game" and appid is not None and self.is_following_global(appid):
            self._layer()["games"][str(appid)] = self._fresh_game(pl1)
        else:
            self._take_watts(self._target(scope, appid), pl1)
        self._save()

    @stays_in_tab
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
        for profile in self._every_profile():
            if profile.get("mode") != "estable":
                profile["mode"] = "estable"
                changed = True
        if changed:
            self._save()
        return changed

    @stays_in_tab
    def set_offsets(self, scope, off2, off3, appid=None):
        """Switch to custom mode with explicit boost margins."""
        self._choose_power(scope)
        prof = self._target(scope, appid)
        prof["mode"] = "custom"
        prof["off2"] = max(0, int(off2))
        prof["off3"] = max(0, int(off3))
        self._save()

    @stays_in_tab
    def apply_preset(self, scope, pl1, boost, appid=None):
        """Apply a power preset: sustained pl1 plus optional boost, in a SINGLE save so a
        crash between writes can't strand a half-applied preset (pl1 saved, boost not).
        boost=None (or an unknown mode) leaves the boost mode/margins untouched. Keeps the
        mode model here rather than leaking mode names into the RPC layer; margins coerced
        so a malformed payload can't raise. Mirrors set_pl1's fresh-estable seed for a game
        with no profile yet."""
        self._choose_power(scope, watts=True)
        if scope == "game" and appid is not None and self.is_following_global(appid):
            prof = self._layer()["games"][str(appid)] = self._fresh_game(int(pl1))
        else:
            prof = self._take_watts(self._target(scope, appid), pl1)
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
