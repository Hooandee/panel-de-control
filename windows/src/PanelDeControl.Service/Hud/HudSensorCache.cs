using PanelDeControl.Core.Telemetry;
using PanelDeControl.Hardware;

namespace PanelDeControl.Service.Hud;

internal sealed class HudSensorCache(IHardwareSnapshotProvider source, TimeProvider clock) : IHardwareSnapshotProvider
{
    private readonly object gate = new();
    private Task<HardwareSnapshot>? capture;
    private HardwareSnapshot? last;
    private long started;
    private long captured;

    public HardwareSnapshot Capture() => Refresh().GetAwaiter().GetResult();

    public HardwareSnapshot? Latest()
    {
        Refresh();
        lock (gate)
        {
            return clock.GetElapsedTime(captured) <= TimeSpan.FromSeconds(5) ? last : null;
        }
    }

    private Task<HardwareSnapshot> Refresh()
    {
        lock (gate)
        {
            if (capture is null || (capture.IsCompleted && clock.GetElapsedTime(started) >= TimeSpan.FromSeconds(1)))
            {
                started = clock.GetTimestamp();
                capture = Task.Run(() =>
                {
                    var snapshot = source.Capture();
                    lock (gate)
                    {
                        last = snapshot;
                        captured = clock.GetTimestamp();
                    }
                    return snapshot;
                });
                _ = capture.ContinueWith(task => _ = task.Exception,
                    TaskContinuationOptions.OnlyOnFaulted);
            }
            return capture;
        }
    }
}
