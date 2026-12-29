namespace PanelDeControl.Core.Hud;

public sealed class HudSession
{
    private static readonly string[] FrameMetrics = ["fps", "low1", "frametime", "margin_30", "margin_40", "margin_60"];
    private long? game;
    private double started;
    private double? gone;

    public void Observe(long? identity, double now)
    {
        if (identity is null)
        {
            gone ??= now;
            return;
        }
        if (identity != game || now - gone > 60)
        {
            game = identity;
            started = now;
        }
        gone = null;
    }

    public void AddTimes(HudSample sample, int? previousMinutes)
    {
        double? elapsed = game is null || gone.HasValue ? null : Math.Round(Math.Max(0, sample.At - started));
        sample.Values["session"] = elapsed;
        sample.Values["playtime"] = previousMinutes * 60d + elapsed;
    }

    public static void UpdateCapabilities(Dictionary<string, bool> capabilities, HudSample sample, bool editor)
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
