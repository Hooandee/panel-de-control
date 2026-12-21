import { ReactNode } from "react";
import { LuActivity, LuBattery, LuBatteryCharging, LuClock, LuCpu, LuFan, LuGamepad2, LuGauge, LuMemoryStick, LuMicrochip, LuThermometer, LuTimer, LuZap, LuCalendar, LuHourglass, LuCopy } from "react-icons/lu";

import type { MetricId } from "../../core/types";

/** What each readout looks like in a list: one glyph per metric. */
export const METRIC_ICON: Record<MetricId, ReactNode> = {
  battery_compact: <LuBattery />, fps_per_watt: <LuZap />, margin_30: <LuTimer />, margin_40: <LuTimer />, margin_60: <LuTimer />,
  fps: <LuGauge />, low1: <LuActivity />, frametime: <LuTimer />, cpu_load: <LuCpu />, gpu_load: <LuMicrochip />,
  cpu_temp: <LuThermometer />, gpu_temp: <LuThermometer />, battery_temp: <LuThermometer />, fan: <LuFan />,
  tdp: <LuZap />, power: <LuZap />, battery: <LuBattery />, battery_power: <LuZap />, battery_time: <LuBatteryCharging />,
  ram: <LuMemoryStick />, vram: <LuMemoryStick />, clock: <LuClock />, date: <LuCalendar />, session: <LuGamepad2 />, playtime: <LuHourglass />, fg_mult: <LuCopy />, fg_base: <LuGauge />,
};
