using System.Diagnostics;
using PanelDeControl.Core.Hud;
using PanelDeControl.Core.Telemetry;
using PanelDeControl.Hardware;
using PanelDeControl.Hardware.Hud;
using PanelDeControl.Service.Hud;
using Xunit;

namespace PanelDeControl.Service.Tests;

public sealed class HudTests
{
    [Theory]
    [InlineData(4)]
    [InlineData(8)]
    public void OnlyCompletedSuccessfulPresentsForTheSameThreadContribute(int size)
    {
        var sampler = new HudSampler();
        var events = new PresentEvents(sampler);
        void Present(int ms, int flags = 0, int result = 0, int thread = 1)
        {
            var data = new byte[size + 16];
            BitConverter.TryWriteBytes(data.AsSpan(size), flags);
            BitConverter.TryWriteBytes(data.AsSpan(size + 4), 1); // SyncInterval
            long start = ms * Stopwatch.Frequency / 1000;
            events.Record(42, 1, start, size, data);
            events.Record(43, thread, start + ms, size, BitConverter.GetBytes(result));
        }
        Present(0);
        Present(5, flags: 1);
        Present(10, result: 1);
        Present(15, result: -1);
        Present(18, thread: 2);
        Present(20);
        Assert.Equal(50, sampler.Snapshot(0.1, null).Values["fps"]);
    }

    [Theory]
    [InlineData(-1, 2)]
    [InlineData(1, 0)]
    [InlineData(1, 5)]
    public async Task DeniesMalformedSubscriptionsBeforeStartingTheTrace(int pid, byte rate)
    {
        using var request = new MemoryStream([.. BitConverter.GetBytes(pid), rate]);
        await Assert.ThrowsAsync<InvalidDataException>(() => HudStream.SubscribeAsync(request, default));
    }

    [Fact]
    public async Task SlowSensorPollIsSharedAndDoesNotHoldUpTheFrameStream()
    {
        var source = new Sensors();
        var cache = new HudSensorCache(source, source);
        Assert.Null(cache.Latest());
        var first = await source.Started.Task.WaitAsync(TimeSpan.FromSeconds(2));
        Assert.Null(cache.Latest());
        source.Release.Set();
        Assert.Same(first, cache.Capture());
        Assert.Same(first, cache.Latest());
        Assert.Equal(1, source.Count);
        source.Release.Reset();
        source.UtcNow = source.UtcNow.AddSeconds(6);
        Assert.Null(cache.Latest());
        source.Release.Set();
        Assert.NotSame(first, cache.Capture());
        Assert.Equal(2, source.Count);
    }

    private sealed class Sensors : TimeProvider, IHardwareSnapshotProvider
    {
        public readonly TaskCompletionSource<HardwareSnapshot> Started = new(TaskCreationOptions.RunContinuationsAsynchronously);
        public readonly ManualResetEventSlim Release = new();
        public DateTimeOffset UtcNow { get; set; } = DateTimeOffset.UtcNow;
        public override long GetTimestamp() => UtcNow.Ticks;
        public override long TimestampFrequency => TimeSpan.TicksPerSecond;
        public int Count;

        public HardwareSnapshot Capture()
        {
            Interlocked.Increment(ref Count);
            var result = new HardwareSnapshot(UtcNow, "test", []);
            Started.TrySetResult(result);
            if (!Release.Wait(TimeSpan.FromSeconds(3)))
            {
                throw new TimeoutException();
            }
            return result;
        }
    }
}
