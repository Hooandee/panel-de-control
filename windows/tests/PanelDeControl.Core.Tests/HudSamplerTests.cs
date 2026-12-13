using PanelDeControl.Core.Hud;
using PanelDeControl.Core.Telemetry;
using Xunit;

namespace PanelDeControl.Core.Tests;

public sealed class HudSamplerTests
{
    [Fact]
    public void DominantChainKeepsSlowFramesBeyondTheFpsWindowAndExpires()
    {
        var sampler = new HudSampler();
        sampler.Present(1, 0);
        for (var i = 0; i <= 200; i++)
        {
            sampler.Present(1, 0.1 + i * 0.01);
            if (i % 3 == 0)
            {
                sampler.Present(2, 0.1 + i * 0.01);
            }
        }
        var result = sampler.Snapshot(2.1, null);
        Assert.Equal(100, result.Values["fps"]!.Value, 6);
        Assert.Equal(1000d / 55, result.Values["low1"]!.Value, 6);
        Assert.Equal(15, result.Values["margin_40"]!.Value, 6);
        Assert.Equal(90, result.Frametime.Length);
        Assert.Equal(100, result.Frametime.Max(), 6);
        Assert.Null(sampler.Snapshot(3.2, null).Values["fps"]);
        Assert.Empty(sampler.Snapshot(4.2, null).Fps);
        sampler.Present(1, 5);
        Assert.Null(sampler.Snapshot(5, null).Values["low1"]);
    }

    [Theory]
    [InlineData(0, 10, 5d)]
    [InlineData(1, 10, null)]
    [InlineData(0, 0, null)]
    public void SensorUnitsAndEfficiencyUseRealDischargeOnly(int ac, int watts, double? efficiency)
    {
        var sampler = new HudSampler();
        sampler.Present(1, 0);
        sampler.Present(1, 0.02);
        var sensors = new HardwareSnapshot(DateTimeOffset.UtcNow, "test", [
            TelemetryReading.Available("power.ac", "AC", ac, "bool", "battery"),
            TelemetryReading.Available("battery.discharging", "Battery", 1 - ac, "bool", "battery"),
            TelemetryReading.Available("power.draw", "Power", watts, "W", "battery"),
            TelemetryReading.Available("battery.time_remaining", "Time", 10, "min", "battery"),
            TelemetryReading.Available("ram.used", "RAM", 1L << 34, "B", "memory"),
            TelemetryReading.Available("fan.gpu.rpm", "Fan", 2000, "rpm", "firmware"),
            TelemetryReading.Available("fan.cpu.rpm", "Fan", 1000, "rpm", "firmware"),
        ]);
        var values = sampler.Snapshot(0.02, sensors).Values;
        Assert.Equal(efficiency, values["fps_per_watt"]);
        Assert.Equal(16, values["ram"]);
        Assert.Equal(600, values["battery_time"]);
        Assert.Equal(2000, values["fan"]);
        Assert.Null(values["tdp"]);
        Assert.Null(values["vram"]);
    }
}
