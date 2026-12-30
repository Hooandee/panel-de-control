using System.Diagnostics;
using Microsoft.Extensions.Logging;
using PanelDeControl.Core.Hud;
using PanelDeControl.Hardware;
using PanelDeControl.Hardware.Hud;

namespace PanelDeControl.Service.Hud;

internal sealed class HudPipeServer(HudSensorCache sensors, IPipeClientValidator clients, ILogger<HudPipeServer> log) : ISnapshotServer
{
    private static readonly TimeSpan TraceRetry = TimeSpan.FromSeconds(10);
    private string? reported;

    public async Task RunAsync(TimeSpan idleTimeout, CancellationToken cancellationToken)
    {
        await using var pipe = await PipeInstances.CreateAsync(ServicePipeSecurity.Create, HudStream.PipeName, cancellationToken);
        using var clientRelease = PipeClientRelease.For(pipe);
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
            var trace = TryStart(pid, sampler);
            var retryAt = Stopwatch.GetTimestamp();
            try
            {
                using var timer = new PeriodicTimer(TimeSpan.FromSeconds(1d / rate));
                do
                {
                    if (trace is not null)
                    {
                        await trace.FlushAsync();
                    }
                    if (trace is null or { Stopped: true } && Stopwatch.GetElapsedTime(retryAt) >= TraceRetry)
                    {
                        retryAt = Stopwatch.GetTimestamp();
                        trace = TryStart(pid, sampler);
                    }
                    var sample = sampler.Snapshot((double)Stopwatch.GetTimestamp() / Stopwatch.Frequency, sensors.Latest());
                    timeout.CancelAfter(TimeSpan.FromSeconds(2));
                    await HudStream.SendAsync(pipe, sample, timeout.Token);
                }
                while (await timer.WaitForNextTickAsync(cancellationToken));
            }
            finally
            {
                if (trace is not null)
                {
                    await trace.DisposeAsync();
                }
            }
        }
        catch (Exception ex) when (ex is IOException or OperationCanceledException or InvalidDataException)
        {
            // The broker closes the subscription when focus changes or the HUD is disabled.
        }
    }

    private PresentationTrace? TryStart(int pid, HudSampler sampler)
    {
        try
        {
            return pid == 0 ? null : new PresentationTrace(pid, sampler);
        }
        catch (Exception ex)
        {
            // Missing ETW permissions or an exhausted logger limit must not hide sensors.
            if (reported != ex.Message)
            {
                reported = ex.Message;
                log.LogWarning(ex, "HUD frame trace unavailable");
            }
            return null;
        }
    }
}
