"""What the tabs for battery, charger and low battery read and change.

An edit in the tab that rules goes through the usual call, which also writes the hardware. In any other tab it is only
kept, and the hardware is written again only if what the running game uses changed with it."""
from __future__ import annotations

import asyncio
import os
import time

import decky

from fps_profiles import FpsProfileStore, PowerEventStore
from lifecycle import read_mains_state, read_on_ac, read_usb_pd_power
from power_scenarios import (
    BATTERY,
    CHARGER,
    LOW_BATTERY,
    SCENARIOS,
    TabMovedError,
    clean_event,
    edited_tab,
    editing,
    viewing,
    viewing_everyone,
)
from tdp_profiles import AUTO_RANGE_UNSET

POWER_TABS_EVENT = "pdc_power_tabs"
SCENARIO_CHECK_S = 10.0
# How long the battery has to keep losing charge before a USB-C source stops counting as a charger.
WEAK_SOURCE_S = 30.0
# Below this a full battery is only idling, although the kernel says it discharges (32 mW on a ROG Ally X).
REAL_DRAIN_W = 1.0
# How long a weak source has to give more than the charger's power asks for before it counts again.
STRONG_SOURCE_S = 60.0
# What it has to give over where the power is not in watts.
STRONG_SOURCE_W = 10
KINDS = ("tdp", "cpu", "gpu", "fan", "fps")

# Where each call carries its scope; the appid comes right after.
_EDITS = {
    "set_tdp_watts": ("tdp", 1), "set_tdp_levels": ("tdp", 2), "set_tdp_boost_mode": ("tdp", 1),
    "set_gpu_level": ("tdp", 1), "apply_power_preset": ("tdp", 1), "set_auto_tdp": ("tdp", 1),
    "set_auto_tdp_config": ("tdp", 2),
    "set_smt": ("cpu", 1), "set_cpu_boost": ("cpu", 1), "set_active_cores": ("cpu", 1),
    "set_cpu_frequency": ("cpu", 2), "set_cpu_frequency_auto": ("cpu", 0),
    "set_gpu_clock": ("gpu", 2), "set_gpu_clock_auto": ("gpu", 0),
    "set_fan_preset": ("fan", 1), "set_fan_adaptive": ("fan", 0), "set_fan_adaptive_bias": ("fan", 1),
    "set_fan_split": ("fan", 1), "set_fan_curve_points": ("fan", 1), "set_fan_auto": ("fan", 0),
}


class PowerTabsRpc:
    def _init_power_tabs(self) -> None:
        folder = decky.DECKY_PLUGIN_SETTINGS_DIR
        self._fps_profiles = FpsProfileStore(os.path.join(folder, "fps_profiles.json"), ruling=self._ruling_scenario)
        self._power_events = PowerEventStore(os.path.join(folder, "power_event.json"))
        self._scenario_applied = self._ruling_scenario.current
        self._scenario_task = None
        self._cpu_frequency_edits = {}
        self._scenario_ac = None
        self._has_battery = False
        self._battery_percent = None
        self._forget_usb_source()

    # ---- which tab rules ----------------------------------------------------

    def _forget_usb_source(self) -> None:
        self._usb_charger = self._usb_weak = self._usb_tried_again = False
        self._usb_draining_since = self._usb_strong_since = None

    def _charger_extra_w(self) -> int:
        """What the charger's tab would ask for over the one that rules."""
        if getattr(self._tdp_backend, "unit", "W") != "W":
            return STRONG_SOURCE_W
        appid, on_ac = self._current_appid, read_on_ac()
        ceiling = self._active_max(self._limits(), on_ac)

        def asked(tab):
            """The least and the most it can ask for; the same unless Auto moves it."""
            with viewing(tab):
                if self._tdp_profiles.auto_config(appid)["enabled"]:
                    return self._auto_effective_range(appid, on_ac)
                watts = min(ceiling, int(self._tdp_profiles.effective(appid)["pl1"]))
                return watts, watts
        return max(0, asked(CHARGER)[1] - asked(self._ruling_scenario.current)[0])

    def _read_power_source(self) -> None:
        """Reads what the hot path must not wait for: the battery, and a charger the firmware does not own up to."""
        battery = self._battery.read() or {}
        self._has_battery = self._has_battery or battery.get("present") is True
        self._battery_percent = battery.get("percent")
        if read_mains_state() is True or not (read_on_ac() or read_usb_pd_power()):
            self._forget_usb_source()
            return
        drain, now = battery.get("power_now_w"), time.monotonic()
        draining = battery.get("status") == "Discharging" and (drain is None or abs(drain) >= REAL_DRAIN_W)
        since = self._usb_draining_since = (self._usb_draining_since or now) if draining else None
        if self._usb_weak:
            # It only counts again with power to spare, and once, or the watts would go up and down with it.
            spare = (not self._usb_tried_again and battery.get("status") == "Charging" and drain is not None
                     and abs(drain) >= REAL_DRAIN_W + self._charger_extra_w())
            strong = self._usb_strong_since = (self._usb_strong_since or now) if spare else None
            self._usb_weak = strong is None or now - strong < STRONG_SOURCE_S
            self._usb_tried_again = self._usb_tried_again or not self._usb_weak
        else:
            self._usb_strong_since = None
            self._usb_weak = since is not None and now - since >= WEAK_SOURCE_S
        self._usb_charger = not self._usb_weak and (self._usb_charger or not draining)

    def _refresh_scenario(self, on_ac=None) -> None:
        if getattr(self, "_power_events", None) is None:
            return
        appid, ac = self._current_appid, read_on_ac() if on_ac is None else bool(on_ac)
        weak = self._usb_weak and read_mains_state() is not True
        charger = not weak and (ac or (self._usb_charger and read_usb_pd_power()))
        self._ruling_scenario.update(
            "everyone" if self._power_events.is_following_global(appid) else str(appid),
            self._power_events.event(appid), self._battery_percent, charger, has_battery=self._has_battery,
        )

    def _scenario_was_applied(self, on_ac=None) -> None:
        """Called where everything is written again anyway."""
        if getattr(self, "_power_events", None) is None:
            return
        self._scenario_ac = read_on_ac() if on_ac is None else bool(on_ac)
        changed = self._scenario_applied != self._ruling_scenario.current
        self._scenario_applied = self._ruling_scenario.current
        if changed:
            self._announce_power_tabs()

    async def _follow_scenario(self) -> None:
        def read():
            self._read_power_source()
            on_ac = read_on_ac()
            self._refresh_scenario(on_ac)
            return on_ac
        on_ac = await asyncio.to_thread(read)
        ruling, applied = self._ruling_scenario.current, self._scenario_applied
        if self._scenario_ac not in (None, on_ac):
            # The firmware noticed the charger: that is the lifecycle's, which waits for a failing one to settle. One
            # plugged in while it was starting is not a change for it.
            if self._lifecycle.settled_on(on_ac):
                self._reapply_all(on_ac)
            return
        if ruling == applied:
            return
        with viewing(applied):
            before = self._power_in_use()
        self._scenario_applied = ruling
        decky.logger.info("Power scenario %s -> %s", applied, ruling)
        await self._apply_power_changes(before)
        self._announce_power_tabs()

    async def _scenario_loop(self) -> None:
        while True:
            await asyncio.sleep(SCENARIO_CHECK_S)
            try:
                await self._follow_scenario()
            except Exception:  # noqa: BLE001 - one bad reading must not end the watch
                decky.logger.exception("Power scenario check failed")

    def _know_battery(self) -> None:
        """Before the first write of the session, so it already is the one of the ruling tab."""
        self._read_power_source()

    def _start_scenario_loop(self) -> None:
        if self._scenario_task is None and not self._tdp_shutdown:
            self._scenario_task = asyncio.create_task(self._scenario_loop())

    def _stop_scenario_loop(self) -> None:
        task, self._scenario_task = getattr(self, "_scenario_task", None), None
        if task is not None:
            task.cancel()

    def _announce_power_tabs(self) -> None:
        emit = getattr(decky, "emit", None)
        if emit is None:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        task = loop.create_task(emit(POWER_TABS_EVENT))
        task.add_done_callback(lambda done: done.cancelled() or done.exception())

    # ---- what the running game uses -----------------------------------------

    def _power_in_use(self) -> dict:
        appid, power = self._current_appid, self._tdp_profiles
        return {
            "tdp": (power.effective(appid), power.auto_config(appid), power.gpu_level(appid)),
            "cpu": self._cpu_profiles.effective(appid),
            "gpu": self._gpu_profiles.clock(appid),
            "fan": self._fan_curves.effective(appid),
        }

    async def _apply_power_changes(self, before) -> None:
        after = self._power_in_use()
        if after["tdp"] != before["tdp"]:
            self._reset_auto_session("config_changed")
            if self._current_appid is not None and self._auto_control_active():
                self._ensure_auto_session(observation=self._tdp_observation)
                await (self._apply_auto_ui_floor() if self._ui_active else self._apply_auto_seed("auto-config"))
            else:
                await self._apply_tdp_now("power-tab")
        if after["cpu"] != before["cpu"]:
            self._apply_cpu()
        if after["gpu"] != before["gpu"]:
            self._apply_gpu_clock()
        if after["fan"] != before["fan"]:
            self._last_adaptive_points = None
            self._maybe_drive_adaptive_fan_curve()
            self._reapply_fans()

    def _charger_maximum(self) -> int | None:
        """The highest power the maker allows on the charger; None where Panel does not set watts."""
        if not getattr(self._tdp_backend, "supported", False):
            return None
        return int(self._active_max(self._safe_limits(), self._charger_power(CHARGER)))

    def _charger_maximum_shown(self) -> int | None:
        """The charger's maximum, or the lower one the firmware is admitting on it."""
        maximum = self._charger_maximum()
        if maximum is None or self._ruling_scenario.current != CHARGER or not self._charger_power(CHARGER):
            return maximum
        rail, least = getattr(self._tdp_backend, "primary_rail", "pl1"), self._tdp_backend.get_limits().max_w
        readings = [rails[rail].max_w for rails in self._tdp_observation.surfaces.values() if rail in rails]
        return min([maximum, *(most for most in readings if most is not None and most >= least)])

    def _charger_power(self, tab) -> bool:
        """Whether that tab has the charger's range, which the firmware does not give while it denies the charger."""
        return tab == CHARGER and (
            self._ruling_scenario.current != CHARGER or bool(self._scenario_ac) or read_on_ac()
        )

    def _edits_charger_power(self, on_ac, tab=None) -> bool:
        """The range for watts picked now, or in `tab`, which may no longer be the one that rules."""
        tab = tab or edited_tab()
        return on_ac if tab is None or not self._has_battery else self._charger_power(tab)

    # ---- edits --------------------------------------------------------------

    def _power_edit_allowed(self, kind, scope) -> bool:
        if scope not in ("global", "game"):
            return False
        if kind == "tdp" and not self._tdp_control_on():
            return False
        if kind in ("cpu", "gpu") and not self._module_enabled("system"):
            return False
        return kind not in ("tdp", "gpu") or scope == "global" or self._game_power_write_allowed()

    def _keep_edit(self, tab, method, args) -> None:
        """The same change the call makes, without writing the hardware. Runs while looking at the tab."""
        kind, at = _EDITS[method]
        scope, appid = args[at], args[at + 1] if len(args) > at + 1 else None
        if appid is None:
            scope = "global"
        power, cpu, gpu, fan = self._tdp_profiles, self._cpu_profiles, self._gpu_profiles, self._fan_curves
        maximum = self._active_max(self._limits(), tab == CHARGER) if kind == "tdp" else None
        if method == "set_tdp_watts":
            power.set_pl1(scope, self._clamp_tdp_request(args[0], maximum), appid=appid)
        elif method == "set_tdp_levels":
            power.set_offsets(scope, args[0], args[1], appid=appid)
        elif method == "set_tdp_boost_mode":
            power.set_boost_mode(scope, args[0], appid=appid)
        elif method == "set_gpu_level":
            level = None if args[0] is None else self._clamp_tdp_request(args[0], maximum)
            power.set_gpu_level(scope, level, appid=appid)
        elif method == "apply_power_preset":
            maximum = self._active_max(self._automatic_limits(), tab == CHARGER)
            boost = args[3] if len(args) > 3 else None
            power.apply_preset(scope, self._clamp_tdp_request(args[0], maximum), boost, appid=appid)
        elif method == "set_auto_tdp":
            power.set_auto_tdp(scope, bool(args[0]), appid=appid)
        elif method == "set_auto_tdp_config":
            low = args[5] if len(args) > 5 else AUTO_RANGE_UNSET
            high = args[6] if len(args) > 6 else AUTO_RANGE_UNSET
            self._keep_auto_config(args[0], args[1], scope, appid, low, high)
        elif method == "set_smt":
            cpu.set_smt(scope, bool(args[0]), appid=appid)
        elif method == "set_cpu_boost":
            cpu.set_boost(scope, bool(args[0]), appid=appid)
        elif method == "set_active_cores":
            cpu.set_cores(scope, int(args[0]), appid=appid)
        elif method == "set_cpu_frequency":
            self._note_cpu_frequency_edit(tab, scope, appid)
            cpu.set_frequency(scope, int(args[0]), int(args[1]), appid=appid)
        elif method == "set_cpu_frequency_auto":
            self._note_cpu_frequency_edit(tab, scope, appid)
            cpu.set_frequency_auto(scope, appid=appid)
        elif method == "set_gpu_clock":
            gpu.set_clock(scope, True, args[0], args[1], appid=appid)
        elif method == "set_gpu_clock_auto":
            gpu.set_clock(scope, False, 0, 0, appid=appid)
        elif method == "set_fan_preset":
            self._keep_fan_preset(args[0], scope, appid)
        elif method == "set_fan_adaptive":
            if not self._fan_split_scope(scope, appid):
                fan.set_adaptive(scope, appid)
        elif method == "set_fan_adaptive_bias":
            if not self._fan_split_scope(scope, appid):
                fan.set_adaptive_bias(scope, args[0], appid)
        elif method == "set_fan_split":
            if self._fan_split_available():
                self._keep_fan_split(args[0], scope, appid)
        elif method == "set_fan_curve_points":
            self._keep_fan_points(args[0], scope, appid, args[3] if len(args) > 3 else None)
        elif method == "set_fan_auto":
            self._keep_fan_auto(scope, appid)

    async def edit_power_tab(self, tab, method, args) -> dict:
        self._init()
        if tab not in SCENARIOS or method not in _EDITS:
            raise ValueError("unknown power tab edit")
        kind, at = _EDITS[method]
        scope, appid = args[at], args[at + 1] if len(args) > at + 1 else None
        if not self._power_edit_allowed(kind, scope):
            return {"ok": False}
        ruling = tab == self._ruling_scenario.current and (appid is None or str(appid) == self._current_appid)
        with editing(tab):
            result = None
            if ruling and (kind != "cpu" or self._cpu_profiles.rules(scope, self._current_appid)):
                try:
                    result = await getattr(self, method)(*args)
                except TabMovedError:
                    ruling = False
            if result is None:
                await self._change_power(tab, lambda: self._keep_edit(tab, method, args))
                result = await self.get_power_tab_state(tab, kind, "global" if appid is None else scope)
        self._announce_power_tabs()
        return result

    async def _change_power(self, tab, change) -> None:
        before = self._power_in_use()
        with viewing(tab):
            change()
        await self._apply_power_changes(before)

    def _power_store(self, kind):
        return {
            "tdp": self._tdp_profiles, "cpu": self._cpu_profiles, "gpu": self._gpu_profiles,
            "fan": self._fan_curves, "fps": self._fps_profiles,
        }[kind]

    def _picks_power_now(self, tab, scope, appid) -> None:
        """What any power picked by hand in the ruling tab ends or takes note of."""
        if tab != self._ruling_scenario.current or not self._tdp_profiles.rules(scope, self._current_appid):
            return
        if self._game_power_write_allowed():
            self._clear_eco()
            self._exit_firmware_mode()
        self._note_tdp_choice(scope, appid)

    async def follow_power_tab(self, tab, kind, scope, appid, own) -> dict:
        """`own` False: this block stops having its own values here, so a game takes everyone's and low battery takes
        the battery's. True: the game's own ones, paused, come back."""
        self._init()
        if tab not in SCENARIOS or kind not in KINDS:
            raise ValueError("unknown power tab block")
        appid = None if appid is None else str(appid)
        if not self._power_edit_allowed(kind, scope) or (scope == "game" and appid is None):
            return await self.get_power_tabs()
        store = self._power_store(kind)

        def change():
            if not own:
                store.inherit(scope, appid)
            elif scope == "game" and store.has_game(appid):
                store.set_follow_global(appid, False)
        if kind == "tdp":
            self._picks_power_now(tab, scope, appid)
        elif kind == "cpu":
            self._note_cpu_frequency_edit(tab, scope, appid)
        await self._change_power(tab, change)
        self._announce_power_tabs()
        return await self.get_power_tabs()

    async def set_charger_maximum(self, enabled, scope, appid=None) -> dict:
        self._init()
        scope = "global" if appid is None else scope
        if self._power_edit_allowed("tdp", scope) and self._charger_maximum() is not None:
            self._picks_power_now(CHARGER, scope, appid)
            with editing(CHARGER):
                await self._change_power(
                    CHARGER, lambda: self._tdp_profiles.set_turbo(scope, bool(enabled), appid=appid))
            self._announce_power_tabs()
        return await self.get_power_tabs()

    async def set_fps_limit(self, tab, fps, scope, appid=None) -> dict:
        """The frontend writes it in Steam; None gives the limit back to Steam."""
        self._init()
        scope = "global" if appid is None else scope
        with viewing(tab):
            self._fps_profiles.set_limit(scope, fps, appid=appid)
        self._announce_power_tabs()
        return await self.get_power_tabs()

    async def return_fps_to_steam(self) -> dict:
        self._init()
        self._fps_profiles.reset()
        self._announce_power_tabs()
        return await self.get_power_tabs()

    async def get_steam_fps_before(self):
        self._init()
        return self._settings.get("steam_fps_before")

    async def keep_steam_fps_before(self, kept) -> bool:
        """Steam's own limit before Panel changed it. False: not on the disk yet, so Panel must not change it."""
        self._init()
        self._settings["steam_fps_before"] = kept if isinstance(kept, dict) else None
        return self._store.save_or_keep(self._settings)

    async def set_power_event(self, enabled, threshold, scope, appid=None) -> dict:
        self._init()
        scope = "global" if appid is None else scope
        self._power_events.set_event(scope, enabled, threshold, appid=appid)
        await self._follow_scenario()
        self._announce_power_tabs()
        return await self.get_power_tabs()

    async def follow_power_event(self, appid) -> dict:
        self._init()
        self._power_events.set_follow_global(appid, True)
        await self._follow_scenario()
        self._announce_power_tabs()
        return await self.get_power_tabs()

    # ---- reading ------------------------------------------------------------

    def _tab_block(self, tab, appid, limits) -> dict:
        power, fps = self._tdp_profiles, self._fps_profiles
        config, watts = power.auto_config(appid), power.effective(appid)["pl1"]
        fan, cpu = self._fan_curves.effective(appid), self._cpu_profiles.effective(appid)

        def with_origin(store, **values):
            return {**values, **store.origin(appid), "paused": appid is not None and store.paused(appid)}
        return {
            "tdp": with_origin(
                power,
                watts=self._clamp_tdp_request(watts, self._active_max(limits, self._charger_power(tab))),
                auto=config["enabled"] and self._auto_tdp_supported(), target_fps=config["target_fps"],
                maximum=power.turbo(appid), gpu_level=power.gpu_level(appid),
            ),
            "fps": with_origin(fps, limit=fps.limit(appid)),
            "fan": with_origin(self._fan_curves, preset=fan.get("split_preset") if fan.get("split") else fan["preset"]),
            "cpu": with_origin(self._cpu_profiles, **cpu),
            "gpu": with_origin(self._gpu_profiles, **self._gpu_profiles.clock(appid)),
        }

    def _power_tabs_state(self) -> dict:
        self._read_power_source()
        self._refresh_scenario()
        appid, ruling = self._current_appid, self._ruling_scenario.current
        tabs, limits = {}, self._limits()
        for tab in SCENARIOS:
            with viewing(tab):
                own = None if appid is None else self._tab_block(tab, appid, limits)
                with viewing_everyone():
                    everyone = self._tab_block(tab, None, limits)
            tabs[tab] = {"everyone": everyone, "game": own}
        events = self._power_events
        game_event = events.game_profile(appid) if appid is not None and not events.is_following_global(appid) else None
        return {
            "has_battery": self._has_battery,
            "percent": self._battery_percent,
            "appid": appid,
            "name": self._current_game_name,
            "ruling": ruling,
            "tabs": tabs,
            "event": {"everyone": events.event(None), "game": game_event and clean_event(game_event)},
            "charger_maximum": self._charger_maximum_shown(),
            "unit": getattr(self._tdp_backend, "unit", "W"),
            "tdp_supported": bool(getattr(self._tdp_backend, "supported", False)) and self._tdp_control_on(),
            "fps": {"chosen": self._fps_profiles.chosen(), "limit": self._fps_profiles.limit(appid)},
        }

    def _game_power_tabs(self, appid, limits=None) -> list:
        """The watts and the frame limit a game applies as its own, tab by tab, for the overview of every game."""
        event, tabs, limits = self._power_events.event(appid), [], limits or self._limits()
        for tab in SCENARIOS if self._has_battery else (BATTERY,):
            if tab == LOW_BATTERY and not event["enabled"]:
                continue
            with viewing(tab):
                block = self._tab_block(tab, appid, limits)
                own = {
                    kind: block[kind] for kind in ("tdp", "fps")
                    if self._power_store(kind).origin(appid) == {"game": True, "inherited": False}
                    and self._power_store(kind).own_values(appid) is not None
                }
            if own:
                tabs.append({"tab": tab, "threshold": event["threshold"], **own})
        return tabs

    async def get_power_tabs(self) -> dict:
        self._init()
        return await asyncio.to_thread(self._power_tabs_state)

    async def get_power_tab_state(self, tab, kind, scope="game") -> dict:
        """The usual state of a section, as it is in that tab for that scope."""
        self._init()
        if tab not in SCENARIOS or kind not in ("tdp", "cpu", "gpu", "fan"):
            raise ValueError("unknown power tab")
        everyone = scope == "global"
        rules_now = tab == self._ruling_scenario.current
        if rules_now and (not everyone or kind == "tdp" or self._power_store(kind).rules("global", self._current_appid)):
            return await {
                "tdp": self.get_tdp_state, "cpu": self.get_cpu_state,
                "gpu": self.get_gpu_clock, "fan": self.get_fan_curve_state,
            }[kind]()
        observation = await self._read_tdp_observation() if kind == "tdp" else None

        def read():
            with viewing(tab), viewing_everyone(everyone):
                if kind == "tdp":
                    return self._tdp_state(observation, None if rules_now else self._charger_power(tab))
                if kind == "fan":
                    return self._fan_curve_state()
                if kind == "gpu":
                    return self._gpu_clock_state()
                return self._saved_cpu_state()
        return await self._offload_call(read)

    def _saved_cpu_state(self) -> dict:
        """The switches show what is kept for this tab, not what the processor has now."""
        state, saved = self._cpu_state(), self._cpu_profiles.effective(self._current_appid)
        state.pop("core_threads", None)
        state.pop("active_threads", None)
        return {
            **state,
            "smt": {**state["smt"], "enabled": saved["smt"]},
            "boost": {**state["boost"], "enabled": saved["boost"]},
            "active_cores": saved["cores"] if saved["cores"] is not None else state["max_cores"],
            "frequency": {
                **state["frequency"], "status": "configured" if saved["frequency"]["manual"] else "automatic",
                "reason": None, "applied_min_khz": None, "applied_max_khz": None, "policy_state": [],
            },
        }
