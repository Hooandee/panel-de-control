using PanelDeControl.Core.Upscalers;
using PanelDeControl.Hardware.Upscalers;

namespace PanelDeControl.Hardware.Hud;

/// <summary>
/// Names the frame generator while the running game's logs show it generating. The logs do not carry the multiplier
/// in use, so the HUD gets neither a multiplier nor base FPS.
/// </summary>
internal sealed class HudFrameGen(
    UpscalerStateStore store,
    Func<IReadOnlyDictionary<string, string>> installedRoots,
    InGameFactsReader reader,
    Func<int, double> processStart,
    Func<DateTimeOffset>? clock = null)
{
    private static readonly TimeSpan Interval = TimeSpan.FromSeconds(2);
    private (int Pid, DateTimeOffset At, string? Model)? last;

    internal string? Read(string image, int pid)
    {
        var now = clock?.Invoke() ?? DateTimeOffset.UtcNow;
        if (last is { } hit && hit.Pid == pid && now - hit.At < Interval)
        {
            return hit.Model;
        }
        string? model = null;
        try
        {
            var app = installedRoots().FirstOrDefault(game => GameGuards.IsRunningUnder(game.Value, [image])).Key;
            if (app is not null && store.Install(app) is { } stored &&
                stored.Install.Options.FrameGen &&
                reader.Read(stored, null, now, processStart(pid)) is { Active: true, Generating: true } facts)
            {
                model = InGameContent.FrameGenName(facts.FrameGenRoute);
            }
        }
        catch (Exception ex)
        {
            CompanionLog.Write("hud.framegen", ex.GetType().Name);
        }
        last = (pid, now, model);
        return model;
    }
}
