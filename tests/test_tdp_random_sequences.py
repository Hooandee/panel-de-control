"""Whatever the order of events: the last power someone chose is the one in the chip, and Panel leaves the machine's own."""
import asyncio
import dataclasses
import itertools
import random

import pytest

from tdp.types import TdpLimits, TdpResult
from test_tdp_seed import ReadableBackend, make_plugin  # noqa: F401

RAILS = ("pl1", "pl2", "pl3")
GAMES = (None, "42", "43")


class Killed(BaseException):
    """The plugin's process ends in the middle of something."""


class Machine(ReadableBackend):
    """Keeps one power for each source when `power_per_source`, and can refuse writes or stop answering reads."""

    tops = {True: 40, False: 33}
    refuses = blind = half_blind = False
    # What happens halfway through the next write, and after how many limits.
    halfway = None

    def __init__(self, rails, *, per_source, on_ac, other):
        super().__init__(rails)
        self.power_per_source, self.on_ac = per_source, on_ac
        self.other = dict(other)

    def get_limits(self):
        return TdpLimits(min_w=5, default_w=15, max_w=self.tops[False], max_ac_w=self.tops[True])

    def level_limits(self):
        return {rail: {"min": 5, "max": 40} for rail in RAILS}

    def observe(self):
        seen = super().observe()
        if self.half_blind:
            seen.surfaces[self.name].pop("pl3")
        return dataclasses.replace(seen, readable=False, surfaces={self.name: {}}) if self.blind else seen

    def set_levels(self, pl1, pl2, pl3, ac):
        if self.refuses:
            return TdpResult(pl1, None, False, "refused")
        source = self.on_ac
        for done, (rail, watts) in enumerate(reversed([*zip(RAILS, (pl1, pl2, pl3))])):  # as the Ally does
            if self.halfway and self.halfway[1] == done:
                event, self.halfway = self.halfway[0], None
                if event == "killed":
                    raise Killed
                self.plug(not self.on_ac)
                self.crossed()
            self.rails[rail] = watts  # the one on its way lands wherever the charger is by then
            if self.power_per_source and self.on_ac != source:
                return TdpResult(pl1, None, False, "power source changed")
        return super().set_levels(pl1, pl2, pl3, ac)

    def plug(self, connected):
        if self.power_per_source and connected != self.on_ac:
            self.rails, self.other = self.other, self.rails
        self.on_ac = connected

    @property
    def power(self):
        return tuple(self.rails[rail] for rail in RAILS)


class Story:
    def __init__(self, build, monkeypatch, seed):
        self.pick, self.monkeypatch, self.steps = random.Random(seed), monkeypatch, []
        self.clock = 5000.0
        monkeypatch.setattr("time.monotonic", lambda: self.clock)
        found = {rail: watts for rail, watts in zip(RAILS, self.pick.choice([(18, 22, 28), (20, 20, 20), (25, 30, 33)]))}
        per_source, on_ac = self.pick.random() < 0.5, self.pick.random() < 0.5
        other = dict(zip(RAILS, self.pick.choice([(16, 19, 24), (30, 32, 33)]))) if per_source else found
        self.machine = Machine(found, per_source=per_source, on_ac=on_ac, other=other)
        self.machine.crossed = self.crossed
        self.build = build
        self.own = {on_ac: {tuple(found.values())}, not on_ac: {tuple(other.values())}}
        self.chosen, self.from_steam, self.control, self.game = {}, set(), True, None
        # The power sources whose own power Panel had no way to read before its watts reached them.
        self.unread = set()
        self.choosing = None
        self.start()

    def start(self):
        self.plugin = self.build(self.machine)
        self.plugin._reapply_all = lambda *_args, **_kwargs: None
        self.plugin._set_current_appid(self.game)
        self.plugin._seed_tdp_from_hardware()
        self.wait(4)

    def crossed(self):
        """Panel cannot read the power source it has moved to before its watts land there. What Panel never read there cannot come back."""
        now = self.machine.on_ac
        store, source = self.plugin._tdp_profiles, "charger" if now else "battery"
        if not store.seen(source) and not (store.loan(source) or {}).get("own"):
            self.unread.add(now)

    def run(self, call):
        try:
            return asyncio.run(call)
        except Killed:
            self.restart()
            # The choice being applied counts from the moment it is in the file.
            for game in (self.game, None):
                if self.choosing and self.chosen.get(game) != self.choosing and self.plugin._tdp_profiles.effective(game)["pl1"] == self.choosing and (
                    game is None or not self.plugin._tdp_profiles.is_following_global(game)
                ):
                    self.chosen[game] = self.choosing
                    if game is None and self.game in self.from_steam and self.plugin._tdp_profiles.is_following_global(self.game):
                        self.from_steam.discard(self.game)
                        self.chosen.pop(self.game, None)
                    if game and self.plugin._tdp_profiles.steams_game_profile(game) is not None:
                        self.from_steam.add(game)
                    break
        finally:
            self.choosing = None

    def wait(self, seconds):
        for _ in range(int(seconds // 2) or 1):
            self.clock += 2
            try:
                self.plugin._tdp_guard_tick(self.clock)
            except Killed:
                self.restart()
            now = self.machine.on_ac
            if self.plugin._tdp_profiles.seen("charger" if now else "battery") in self.own[now]:
                self.unread.discard(now)

    def power_chosen(self):
        return self.chosen.get(self.game, self.chosen.get(None))

    def watts(self):
        # None that a machine has by itself: read once, nobody could tell whose they are.
        return self.pick.choice([w for w in range(8, 32) if w not in (16, 18, 19, 20, 22, 24, 25, 28, 30)])

    # What can happen.

    def choose_in_panel(self):
        self.run(self.panel_choice())

    async def panel_choice(self):
        if not self.control:
            return
        game = self.game if self.game and self.pick.random() < 0.5 else None
        watts = self.watts()
        self.steps.append(("panel", game, watts))
        self.choosing = watts
        await self.plugin.set_tdp_watts(watts, "game" if game else "global", game)
        self.chosen[game] = watts

    def choose_in_steam(self):
        self.run(self.steam_choice())

    async def steam_choice(self, meanwhile=None):
        if not self.control or self.power_chosen() is None or (self.game and meanwhile):
            return
        watts, age = self.watts(), 0.6
        # Steam shows either the game's own settings or the global ones.
        own = bool(self.game) and self.pick.random() < 0.5
        self.steps.append(("steam", self.game if own else None, watts))
        self.choosing = watts
        if not self.machine.refuses:
            self.machine.rails.update(dict.fromkeys(RAILS, watts))  # SteamOS has applied it by the time Panel hears
        panels = self.game in self.chosen and self.game not in self.from_steam
        if meanwhile is None:
            self.clock += age
            await self.plugin.adopt_steam_tdp(watts, self.game, own if self.game else False, age)
            # Kept even if the chip refuses it for now, in the profile that was giving the game its power.
            self.chosen[self.game if own or panels else None] = watts
            if own and not panels:
                self.from_steam.add(self.game)
            elif self.game in self.from_steam:
                # Switched off in Steam: the game goes back to the global power.
                self.from_steam.discard(self.game)
                self.chosen.pop(self.game)
            return
        # Another order arrives and ends while this one waits for a thread.
        real, waits, late = asyncio.to_thread, itertools.count(), self.pick.randrange(4)

        async def slow(*args, **kwargs):
            result = await real(*args, **kwargs)
            if asyncio.current_task() is edit and next(waits) == late:
                waiting.set()
                await resume.wait()
            return result

        waiting, resume = asyncio.Event(), asyncio.Event()
        with self.monkeypatch.context() as patch:
            patch.setattr(asyncio, "to_thread", slow)
            edit = asyncio.create_task(self.plugin.adopt_steam_tdp(watts, None, False, 0.0))
            waited = asyncio.create_task(waiting.wait())
            await asyncio.wait({edit, waited}, return_when=asyncio.FIRST_COMPLETED)
            waited.cancel()
            if self.plugin._tdp_profiles.effective(None)["pl1"] == watts:
                self.chosen[None] = watts
            self.clock += 0.1
            await meanwhile()
            resume.set()
            await edit

    def choose_in_both_at_once(self):
        self.steps.append("at once:")
        self.run(self.steam_choice(self.pick.choice([self.panel_choice, self.let_go])))

    async def let_go(self):
        if not self.control:
            return
        self.steps.append("control off")
        self.control = False
        await self.plugin.set_tdp_control_enabled(False)

    def shown_in_steam(self):
        """Panel moves Steam's slider for watts someone chose, once it knows what to give back."""
        return self.power_chosen() is not None and self.plugin._tdp_profiles.holds_power(self.plugin._kept_source())

    def control_off(self):
        """Steam's limit goes back to off after it: SteamOS answers with its maximum, sooner or later."""
        if not self.control:
            return
        moved = self.shown_in_steam() and self.pick.random() < 0.7
        late = self.pick.random() < 0.3
        self.run(self.let_go())
        if moved and not self.machine.refuses:
            self.steam_lets_go(late)

    def steam_lets_go(self, late):
        self.steps.append(("steam released", "late" if late else "in time"))
        if self.machine.blind or self.machine.half_blind:
            if self.machine.power_per_source and self.machine.power in self.own[self.machine.on_ac]:
                # SteamOS writes over a power that Panel never got to see.
                self.own[self.machine.on_ac] |= {(40,) * 3}
        self.run(self.plugin.prepare_steam_tdp_release(40, None))
        if not late:
            self.machine.rails.update(dict.fromkeys(RAILS, 40))
        self.clock += 1
        self.run(self.plugin.restore_tdp_after_steam_sync(False, 40))
        if late:
            self.machine.rails.update(dict.fromkeys(RAILS, 40))
        elif self.pick.random() < 0.5:
            self.pick.choice([self.choose_elsewhere, self.plug])()
        self.clock += 2.5
        self.run(self.plugin.restore_tdp_after_steam_sync(False, 40))

    def control_on(self):
        if self.control:
            return
        self.steps.append("control on")
        self.control = True
        self.run(self.plugin.set_tdp_control_enabled(True))

    def choose_elsewhere(self):
        if self.machine.refuses or (self.control and self.power_chosen() is not None):
            return
        watts = self.watts()
        # While SteamOS may still answer its limit going off, a maximum could be either's.
        steams = self.machine.power == (40,) * 3 or self.plugin._tdp_profiles.loans
        if not steams and self.pick.random() < 0.5:
            watts = self.machine.tops[self.machine.on_ac]
        if self.plugin._tdp_profiles.power_borrowed and watts in self.chosen.values():
            return  # while something is still owed, those watts would be Panel's
        self.steps.append(("elsewhere", watts))
        self.machine.rails.update(dict.fromkeys(RAILS, watts))
        # Unread, Panel cannot know about it and may still leave what it had left to give back.
        unseen = self.machine.blind and self.plugin._tdp_profiles.power_borrowed
        if not unseen:
            self.unread.discard(self.machine.on_ac)
        self.own[self.machine.on_ac] = {(watts,) * 3} | (self.own[self.machine.on_ac] if unseen else set())
        if not self.machine.power_per_source:
            self.own[not self.machine.on_ac] = {(watts,) * 3}

    def plug(self):
        self.steps.append(("charger", not self.machine.on_ac))
        self.machine.plug(not self.machine.on_ac)
        if self.machine.blind or self.machine.half_blind:
            self.crossed()

    def change_game(self):
        shown = self.shown_in_steam()
        self.game = self.pick.choice([game for game in GAMES if game != self.game])
        self.steps.append(("game", self.game))
        self.plugin._set_current_appid(self.game)
        self.run(self.plugin._apply_tdp_now("lifecycle"))
        if self.control and shown and self.power_chosen() is None and not self.machine.refuses:
            self.steam_lets_go(late=self.pick.random() < 0.3)

    def stop_answering(self):
        for flaw in self.pick.choice([("refuses",), ("blind",), ("half_blind",), ("refuses", "blind")]):
            self.steps.append(flaw)
            setattr(self.machine, flaw, True)

    def cut_the_next_write(self):
        self.machine.halfway = self.pick.choice(["killed", "charger"]), self.pick.randrange(3)
        self.steps.append(self.machine.halfway)

    def restart(self):
        self.steps.append("restart")
        self.start()

    # What has to hold once things calm down.

    def check(self):
        self.machine.refuses = self.machine.blind = self.machine.half_blind = False
        self.machine.halfway = None
        self.steps.append("calm")
        self.wait(80)
        choice = self.power_chosen() if self.control else None
        on_ac = self.machine.on_ac
        own = {(choice,) * 3} if choice is not None else self.own[on_ac]
        if choice is None and on_ac in self.unread:
            own = own | self.own[not on_ac]
        assert self.machine.power in own, self.told(own)

    def told(self, expected):
        return f"{self.machine.power} instead of {expected}: {self.steps}"

    def play(self, length):
        events = [
            self.choose_in_panel, self.choose_in_panel, self.choose_in_steam, self.choose_in_both_at_once, self.control_off,
            self.control_on, self.choose_elsewhere, self.plug, self.change_game, self.stop_answering, self.restart,
            self.cut_the_next_write,
        ]
        for _ in range(length):
            self.pick.choice(events)()
            if self.pick.random() < 0.5:
                self.wait(self.pick.choice([2, 6, 30]))
            if self.pick.random() < 0.4:
                self.check()
        self.check()
        self.plug()
        self.check()


@pytest.fixture
def tell(make_plugin, monkeypatch):  # noqa: F811
    def build(machine):
        plugin, _ = make_plugin({}, backend_cls=lambda _rails: machine)
        monkeypatch.setattr("main.read_on_ac", lambda root="/": machine.on_ac)
        return plugin

    return lambda seed, length=10: Story(build, monkeypatch, seed).play(length)


@pytest.mark.parametrize("seed", [*range(60), 11990, 12619, 13511, 13712, 13861, 13300, 14657, 15981])
def test_no_order_of_events_leaves_the_wrong_power(tell, seed):
    tell(seed)
