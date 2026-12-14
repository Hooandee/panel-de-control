using System.Diagnostics;
using PanelDeControl.Core.Hud;
using PanelDeControl.Hardware;
using PanelDeControl.Hardware.Hud;

namespace PanelDeControl.Service.Hud;

internal sealed class HudPipeServer(HudSensorCache sensors, IPipeClientValidator clients) : ISnapshotServer
{
    public async Task RunAsync(TimeSpan idleTimeout, CancellationToken cancellationToken)
    {
        using var pipe = ServicePipeSecurity.Create(HudStream.PipeName);
        await pipe.WaitForConnectionAsync(cancellationToken);
        if (!clients.IsTrusted(pipe))
        {
            return;
        }
        try
        {
            using var timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
            timeout.CancelAfter(TimeSpan.FromSeconds(2));
            var (pid, rate) = await HudStream.SubscribeAsync(pipe, timeout.Token);
            var sampler = new HudSampler();
            await using var trace = TryStart(pid, sampler);
            using var timer = new PeriodicTimer(TimeSpan.FromSeconds(1d / rate));
            do
            {
                if (trace is not null)
                {
                    await trace.FlushAsync();
                }
                var sample = sampler.Snapshot((double)Stopwatch.GetTimestamp() / Stopwatch.Frequency, sensors.Latest());
                timeout.CancelAfter(TimeSpan.FromSeconds(2));
                await HudStream.SendAsync(pipe, sample, timeout.Token);
            }
            while (await timer.WaitForNextTickAsync(cancellationToken));
        }
        catch (Exception ex) when (ex is IOException or OperationCanceledException or InvalidDataException)
        {
            // The broker closes the subscription when focus changes or the HUD is disabled.
        }
    }

    private static PresentationTrace? TryStart(int pid, HudSampler sampler)
    {
        try
        {
            return pid == 0 ? null : new PresentationTrace(pid, sampler);
        }
        catch (Exception)
        {
            // Missing ETW permissions or an exhausted logger limit must not hide sensors.
            return null;
        }
    }
}
