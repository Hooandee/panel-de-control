"""Shared base for the per-game scoped profile stores (TDP, CPU, color, fan curve).

Each store holds ``{"global": <profile>, "games": {appid: <profile + follow_global>}}``
and shares the same scope contract: a game applies the global profile until it has its
own with ``follow_global`` unset (editing a value activates its own; switching to follow
global keeps the stored values, never deletes). Subclasses supply only their profile
shape (``_clean_global``) and their domain accessors/setters; everything about scopes,
following-global and persistence lives here.

RemapStore (controllers) is intentionally NOT built on this: it nests the per-game
profile one level deeper (``{"overrides": {...}, "follow_global": ...}``) with a bare
global dict, so it keeps its own implementation.
"""
import copy
import json

from json_store import atomic_json_save
from power_scenarios import BATTERY, CHARGER, LOW_BATTERY, RulingScenario, everyone_viewed, viewing


class ScopedProfileStore:
    def __init__(self, path):
        self._path = path
        self._data = self._load()

    def _clean_global(self, raw):
        """Sanitize a raw profile dict into this store's canonical shape (no
        follow_global). Must never raise."""
        raise NotImplementedError

    def _clean_game(self, raw, glob):
        """Sanitize a raw per-game entry. Default = the global shape plus a preserved
        follow_global flag. `glob` is the already-cleaned global (some stores seed from
        it on load). Override for bespoke per-game migration."""
        prof = self._clean_global(raw)
        if isinstance(raw, dict) and raw.get("follow_global"):
            prof["follow_global"] = True
        return prof

    def _read(self):
        try:
            with open(self._path) as f:
                raw = json.load(f)
        except (OSError, ValueError):
            raw = {}
        return raw if isinstance(raw, dict) else {}

    def _load(self):
        raw = self._read()
        glob = self._clean_global(raw.get("global"))
        games_raw = raw.get("games")
        if not isinstance(games_raw, dict):
            games_raw = {}
        games = {str(a): self._clean_game(p, glob) for a, p in games_raw.items()}
        return {"global": glob, "games": games}

    def _save(self):
        atomic_json_save(self._path, self._data)

    def _layer(self):
        return self._data

    def reset(self):
        self._data = {"global": self._clean_global(None), "games": {}}
        self._save()

    def is_following_global(self, appid):
        """True when this game applies the global profile: no own profile, or its own is
        toggled to follow global. Own values are never deleted — following just deactivates."""
        g = self._layer()["games"].get(str(appid)) if appid is not None else None
        return g is None or bool(g.get("follow_global"))

    def set_follow_global(self, appid, follow):
        g = self._layer()["games"].get(str(appid))
        if g is not None:
            g["follow_global"] = bool(follow)
            self._save()

    def _effective_prof(self, appid):
        """The profile dict a game applies: global when it follows global, else its own."""
        if everyone_viewed() or self.is_following_global(appid):
            return self._layer()["global"]
        return self._layer()["games"].get(str(appid), self._layer()["global"])

    def has_game(self, appid):
        return str(appid) in self._layer()["games"]

    def list_games(self):
        return list(self._layer()["games"].keys())

    def _new_game_from_global(self):
        """A fresh per-game profile seeded from the current global (global carries no
        follow_global, so the new game entry starts as its own = not following)."""
        return {k: v for k, v in self._layer()["global"].items() if k != "follow_global"}

    def create_game_from_global(self, appid):
        self._layer()["games"][str(appid)] = self._new_game_from_global()
        self._save()

    def game_profile(self, appid):
        """The game's OWN stored profile (what it applies when not following global), or
        None if it has no entry. follow_global is stripped — it's a scope flag, not a
        setting."""
        g = self._layer()["games"].get(str(appid))
        if g is None:
            return None
        return {k: v for k, v in g.items() if k != "follow_global"}

    def differs_from_global(self, appid):
        """Whether the game has an own stored profile whose values actually differ from
        global. A bare scope-toggle copies global (follow_global=False, same values), so
        it reads as no difference → the overview won't list it as 'configured'."""
        own = self.game_profile(appid)
        if own is None:
            return False
        return own != {k: v for k, v in self._layer()["global"].items() if k != "follow_global"}

    def forget_game(self, appid):
        """Delete the game's stored profile entirely so it reverts to global. No-op when
        it has none. (The scope tab only DEACTIVATES via follow_global; this is the
        explicit 'reset this game to global' from the overview.)"""
        if str(appid) in self._layer()["games"]:
            del self._layer()["games"][str(appid)]
            self._save()

    def _target(self, scope, appid):
        """The profile dict to mutate in place for a scope. Editing a game value seeds it
        from global on first touch and activates its own profile (follow_global=False)."""
        if scope == "global":
            return self._layer()["global"]
        if scope == "game":
            if appid is None:
                raise ValueError("appid required for game scope")
            prof = self._layer()["games"].setdefault(str(appid), self._new_game_from_global())
            prof["follow_global"] = False
            return prof
        raise ValueError(f"unknown scope: {scope}")

    def _set_profile(self, scope, appid, profile):
        """Replace a scope's whole profile (for stores whose setters rebuild it). A game
        set drops any follow_global key → its own profile is active."""
        if scope == "global":
            self._layer()["global"] = profile
        elif scope == "game":
            if appid is None:
                raise ValueError("appid required for game scope")
            self._layer()["games"][str(appid)] = profile
        else:
            raise ValueError(f"unknown scope: {scope}")
        self._save()


class ScenarioProfileStore(ScopedProfileStore):
    """A scoped store whose profiles also change with the power scenario.

    The battery ones stay where they always were (``global`` and ``games``), so an older version still reads them. The
    others live under ``scenarios`` with the same shape. A file without them starts with the charger equal to the
    battery. The low battery scenario only holds what it changes: the rest is the battery's."""

    def __init__(self, path, *args, ruling=None, **kwargs):
        self._ruling = ruling or RulingScenario()
        super().__init__(path, *args, **kwargs)

    def _load(self):
        raw = self._read()
        data = self._load_layer(raw)
        stored = raw.get("scenarios")
        stored = stored if isinstance(stored, dict) else {}
        charger = stored.get(CHARGER)
        low = stored.get(LOW_BATTERY)
        self._charger_stored = isinstance(charger, dict)
        data["scenarios"] = {
            CHARGER: self._load_layer(charger) if self._charger_stored else self._as_battery(data),
            LOW_BATTERY: self._load_layer(low if isinstance(low, dict) else {}, sparse=True),
        }
        return data

    def _load_layer(self, raw, sparse=False):
        glob = self._clean_global(raw.get("global"))
        games = raw.get("games")
        games = {str(a): self._clean_game(p, glob) for a, p in games.items()} if isinstance(games, dict) else {}
        return {"global": None if sparse and not isinstance(raw.get("global"), dict) else glob, "games": games}

    @staticmethod
    def _as_battery(data):
        return copy.deepcopy({"global": data["global"], "games": data["games"]})

    def reset(self):
        self._data = {"global": self._clean_global(None), "games": {}}
        self._data["scenarios"] = {CHARGER: self._as_battery(self._data), LOW_BATTERY: {"global": None, "games": {}}}
        self._save()

    def start_equal(self):
        """What the battery has now is also the charger's, unless the charger already had its own."""
        if self._charger_stored:
            return
        self._data["scenarios"][CHARGER] = self._as_battery(self._data)
        self._save()

    def view(self):
        return self._ruling.viewed()

    def _layer(self, scenario=None):
        scenario = scenario or self.view()
        return self._data if scenario == BATTERY else self._data["scenarios"][scenario]

    def _layers(self):
        return [self._data, *self._data["scenarios"].values()]

    def _every_profile(self):
        for layer in self._layers():
            if layer["global"] is not None:
                yield layer["global"]
            yield from layer["games"].values()

    def _general(self):
        """The profile every game applies in this scenario."""
        return self._layer()["global"] or self._data["global"]

    def _own_low(self, appid):
        """The profile the low battery scenario really has for this game, or None while it is the battery's."""
        low = self._layer(LOW_BATTERY)
        return low["global"] if everyone_viewed() or super().is_following_global(appid) else low["games"][str(appid)]

    def _effective_prof(self, appid):
        if self.view() != LOW_BATTERY:
            return super()._effective_prof(appid)
        own = self._own_low(appid)
        if own is not None:
            return own
        with viewing(BATTERY):
            return super()._effective_prof(appid)

    def origin(self, appid):
        """``game`` when the value applied is the game's own, and whether low battery takes it from the battery."""
        if self.view() == LOW_BATTERY and self._own_low(appid) is None:
            with viewing(BATTERY):
                return {**self.origin(appid), "inherited": True}
        return {"game": not (everyone_viewed() or self.is_following_global(appid)), "inherited": False}

    def rules(self, scope, appid):
        """Whether an edit in this scope changes what the game applies now."""
        return scope == "game" or not self.origin(appid)["game"]

    def starting_profile(self, scope, appid):
        """What an edit in this scope starts from."""
        if scope == "global":
            return copy.deepcopy(self._general())
        if self.is_following_global(appid):
            return self._seed_game(appid)
        return self.game_profile(appid)

    def paused(self, appid):
        """The game keeps its own profile here without applying it."""
        return self.has_game(appid) and self.is_following_global(appid)

    def list_games(self):
        return list(dict.fromkeys(appid for layer in self._layers() for appid in layer["games"]))

    def differs_from_global(self, appid):
        return self.shown_profile(appid) is not None

    def own_values(self, appid):
        """The game's own profile in this scenario, or None when it holds what the game would have without it."""
        own = self.game_profile(appid)
        if self.view() == LOW_BATTERY and self._layer()["global"] is None:
            with viewing(BATTERY):
                shared = {key: value for key, value in self._effective_prof(appid).items() if key != "follow_global"}
        else:
            shared = self._general()
        return own if own != shared else None

    def shown_profile(self, appid):
        """The game's own profile for an overview: the ruling scenario's, or the first one that has something."""
        for scenario in dict.fromkeys((self.view(), BATTERY, CHARGER, LOW_BATTERY)):
            with viewing(scenario):
                own = self.own_values(appid)
                if own is not None:
                    return own
        return None

    def forget_game(self, appid):
        for layer in self._layers():
            layer["games"].pop(str(appid), None)
        self._save()

    def inherit(self, scope, appid=None):
        """Nothing of its own any more: a game goes back to everyone's, low battery to the battery's."""
        if scope == "game":
            if self.view() == LOW_BATTERY:
                self._layer()["games"].pop(str(appid), None)
                self._save()
            else:
                self.set_follow_global(appid, True)
        elif self.view() == LOW_BATTERY:
            self._layer()["global"] = None
            self._save()

    def _new_game_from_global(self):
        return copy.deepcopy({k: v for k, v in self._general().items() if k != "follow_global"})

    def _seed_game(self, appid):
        source = self._effective_prof(appid) if self.view() == LOW_BATTERY else self._general()
        return copy.deepcopy({k: v for k, v in source.items() if k != "follow_global"})

    def create_game_from_global(self, appid):
        self._layer()["games"][str(appid)] = self._seed_game(appid)
        self._save()

    def _target(self, scope, appid):
        layer = self._layer()
        if scope == "global" and layer["global"] is None:
            layer["global"] = copy.deepcopy(self._data["global"])
        elif scope == "game" and appid is not None and self.is_following_global(appid):
            # Values the user stopped using come back only when asked for, never with an edit.
            layer["games"][str(appid)] = self._seed_game(appid)
        return super()._target(scope, appid)
