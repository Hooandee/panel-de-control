using System.Buffers.Binary;
using System.Diagnostics;
using Microsoft.Diagnostics.Tracing;
using Microsoft.Diagnostics.Tracing.Session;
using PanelDeControl.Core.Hud;

namespace PanelDeControl.Service.Hud;

internal sealed class PresentationTrace : IAsyncDisposable
{
    private static readonly Guid Dxgi = new("CA11C036-0102-4A2D-A6AD-F03CFED5D3C9");
    private const ulong PresentKeyword = 2;
    private readonly TraceEventSession session = new("PanelDeControl.Hud.DXGI");
    private readonly Task pump;

    internal bool Stopped { get; private set; }

    internal PresentationTrace(int pid, HudSampler sampler)
    {
        try
        {
            session.EnableProvider(Dxgi, TraceEventLevel.Verbose, PresentKeyword,
                new TraceEventProviderOptions { ProcessIDFilter = new[] { pid } });
            var events = new PresentEvents(sampler);
            var source = session.Source;
            source.AllEvents += e =>
            {
                if (e.ProcessID != pid || e.ProviderGuid != Dxgi || e.Version != 0)
                {
                    return;
                }
#pragma warning disable CS0618 // Absolute QPC ticks share Stopwatch's clock across processes.
                events.Record((int)e.ID, e.ThreadID, e.TimeStampQPC, e.PointerSize, e.EventData());
#pragma warning restore CS0618
            };
            pump = Task.Factory.StartNew(() => source.Process(), CancellationToken.None,
                TaskCreationOptions.LongRunning, TaskScheduler.Default);
        }
        catch
        {
            session.Dispose();
            throw;
        }
    }

    internal async ValueTask FlushAsync()
    {
        if (Stopped)
        {
            return;
        }
        try
        {
            if (!pump.IsCompleted)
            {
                session.Flush();
                return;
            }
        }
        catch (Exception)
        {
            // External session teardown should only expire the frame metrics.
        }
        await DisposeAsync();
    }

    public async ValueTask DisposeAsync()
    {
        if (Stopped)
        {
            return;
        }
        Stopped = true;
        try
        {
            session.Stop(noThrow: true);
            await pump.WaitAsync(TimeSpan.FromSeconds(2));
        }
        catch (Exception)
        {
            // Always release the trace handles, even if the consumer failed.
        }
        try
        {
            session.Dispose();
        }
        catch (Exception)
        {
            // A controller outside this service may have already stopped the trace.
        }
    }
}

internal sealed class PresentEvents(HudSampler sampler)
{
    private const int Start = 42;
    private const int Stop = 43;
    private const uint TestFlag = 1;
    private readonly Dictionary<int, (ulong Chain, long Tick)> pending = new();

    internal void Record(int id, int thread, long tick, int pointerSize, ReadOnlySpan<byte> data)
    {
        if (id == Start)
        {
            pending.Remove(thread);
            if (pointerSize is not (4 or 8) || data.Length < pointerSize + 4 ||
                (BinaryPrimitives.ReadUInt32LittleEndian(data[pointerSize..]) & TestFlag) != 0)
            {
                return;
            }
            var chain = pointerSize == 8 ? BinaryPrimitives.ReadUInt64LittleEndian(data)
                : BinaryPrimitives.ReadUInt32LittleEndian(data);
            if (pending.Count >= 1024)
            {
                pending.Clear();
            }
            pending[thread] = (chain, tick);
        }
        else if (id == Stop && pending.Remove(thread, out var start) && tick >= start.Tick &&
            data.Length >= 4 && BinaryPrimitives.ReadInt32LittleEndian(data) == 0)
        {
            sampler.Present(start.Chain, (double)start.Tick / Stopwatch.Frequency);
        }
    }
}
