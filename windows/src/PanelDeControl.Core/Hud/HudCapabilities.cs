namespace PanelDeControl.Core.Hud;

public static class HudCapabilities
{
    private static readonly string[] FrameMetrics = ["fps", "low1", "frametime", "margin_30", "margin_40", "margin_60"];

    public static void Update(Dictionary<string, bool> capabilities, HudSample sample, bool editor)
    {
        foreach (var item in sample.Values)
        {
            capabilities[item.Key] = item.Value.HasValue || (capabilities.TryGetValue(item.Key, out var seen) && seen);
        }
        capabilities["clock"] = capabilities["date"] = true;
        capabilities["session"] = capabilities["playtime"] = true;
        // Needs the multiplier in use, which no Windows source publishes.
        capabilities["fg_base"] = false;
        if (capabilities.TryGetValue("battery", out var battery) && battery)
        {
            capabilities["battery_time"] = true;
        }
        if (editor)
        {
            // Template previews use example data, even when the game isn't presenting.
            foreach (var id in FrameMetrics)
            {
                capabilities[id] = true;
            }
            capabilities["fps_per_watt"] = capabilities.TryGetValue("battery_power", out var power) && power;
        }
    }
}
