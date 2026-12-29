using System.IO.Pipes;
using System.Text;
using PanelDeControl.Core.Controls;
using PanelDeControl.Hardware;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class CpuControllerTests
{
    [Fact]
    public void DisablingBoostIsAppliedOnlyWhenTheSchemeReadsBackDisabled()
    {
        var settings = new FakeSettings(boostMode: 2, maximum: 100);
        var response = new CpuController(settings).SetBoost(false);

        Assert.Equal(ControlStatus.Applied, response.Status);
        Assert.False(response.BoostEnabled);
        Assert.Equal(0u, settings.BoostMode);
    }

    [Fact]
    public void ReenablingBoostRestoresThePreviousMode()
    {
        var settings = new FakeSettings(boostMode: 4, maximum: 100);
        var controller = new CpuController(settings);

        controller.SetBoost(false);
        var response = controller.SetBoost(true);

        Assert.Equal(ControlStatus.Applied, response.Status);
        Assert.Equal(4u, settings.BoostMode);
    }

    [Fact]
    public void BatteryAndChargerKeepTheirOwnBoostAcrossARestart()
    {
        var folder = Path.Combine(Path.GetTempPath(), "pdc-cpu-" + Guid.NewGuid().ToString("N"));
        var path = Path.Combine(folder, "boost");
        var settings = new FakeSettings(boostMode: 3, maximum: 100);
        settings.BoostModes[true] = 2;
        try
        {
            new CpuController(settings, path).SetBoost(false);
            Assert.Equal(2u, settings.BoostModes[true]);

            settings.Charger = true;
            new CpuController(settings, path).SetBoost(false);
            new CpuController(settings, path).SetMaximumState(70);
            settings.Charger = false;
            Assert.Equal(ControlStatus.Applied, new CpuController(settings, path).SetBoost(true).Status);

            Assert.Equal(3u, settings.BoostModes[false]);
            Assert.Equal(0u, settings.BoostModes[true]);
            Assert.Equal(100u, settings.Maximums[false]);
            Assert.Equal(70u, settings.Maximums[true]);
        }
        finally
        {
            Directory.Delete(folder, recursive: true);
        }
    }

    [Fact]
    public void AChoiceMadeForAnotherPowerSourceOrPlanIsNotWritten()
    {
        var settings = new FakeSettings(boostMode: 2, maximum: 100) { Charger = true };
        var controller = new CpuController(settings);
        var seen = controller.Get().Profile;

        settings.Charger = false;
        Assert.Equal("cpu_profile_changed", controller.SetMaximumState(70, seen).ErrorCode);
        settings.Charger = true;
        settings.Scheme = Guid.NewGuid();
        Assert.Equal("cpu_profile_changed", controller.SetBoost(false, seen).ErrorCode);

        Assert.Equal(0, settings.Writes);
    }

    [Fact]
    public void WriteThatDoesNotStickIsUnverifiable()
    {
        var settings = new FakeSettings(boostMode: 2, maximum: 100) { Sticks = false };
        var response = new CpuController(settings).SetMaximumState(60);

        Assert.Equal(ControlStatus.Unverifiable, response.Status);
        Assert.Equal(100, response.MaximumStatePercent);
        Assert.Equal("power_settings_mismatch", response.ErrorCode);
    }

    [Fact]
    public void DeniedWriteAsksForPermissionWithoutClaimingAState()
    {
        var settings = new FakeSettings(boostMode: 2, maximum: 100) { DenyWrites = true };
        var response = new CpuController(settings).SetMaximumState(60);

        Assert.Equal(ControlStatus.PermissionRequired, response.Status);
        Assert.Null(response.MaximumStatePercent);
    }

    [Fact]
    public void OutOfRangeStateNeverReachesTheScheme()
    {
        var settings = new FakeSettings(boostMode: 2, maximum: 100);
        var response = new CpuController(settings).SetMaximumState(0);

        Assert.Equal(ControlStatus.Rejected, response.Status);
        Assert.Equal(0, settings.Writes);
    }

    [Fact]
    public void ImplausibleSchemeValueIsNeverRoundedIntoAState()
    {
        var response = new CpuController(new FakeSettings(boostMode: 2, maximum: 0)).Get();

        Assert.Equal(ControlStatus.Unavailable, response.Status);
        Assert.Null(response.MaximumStatePercent);
    }

    [Fact]
    public async Task PipeServerReturnsTheActiveSchemeState()
    {
        var pipeName = $"pcpu-{Guid.NewGuid():N}";
        var server = new CpuControlPipeServer(
            pipeName,
            new CpuController(new FakeSettings(boostMode: 2, maximum: 90)),
            name => new NamedPipeServerStream(name, PipeDirection.InOut, 1, PipeTransmissionMode.Byte, PipeOptions.Asynchronous));
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(5));

        var serverTask = server.RunOnceAsync(timeout.Token);
        await using var client = new NamedPipeClientStream(".", pipeName, PipeDirection.InOut, PipeOptions.Asynchronous);
        await client.ConnectAsync(timeout.Token);
        await using var writer = new StreamWriter(client, new UTF8Encoding(false), leaveOpen: true) { AutoFlush = true };
        using var reader = new StreamReader(client, leaveOpen: true);
        await writer.WriteLineAsync(CpuControlWireCodec.SerializeRequest(CpuControlRequest.Get()));
        var response = CpuControlWireCodec.DeserializeResponse((await reader.ReadLineAsync(timeout.Token))!);
        await serverTask;

        Assert.Equal(ControlStatus.Available, response.Status);
        Assert.True(response.BoostEnabled);
        Assert.Equal(90, response.MaximumStatePercent);
    }

    private sealed class FakeSettings : IProcessorPowerSettings
    {
        public FakeSettings(uint boostMode, uint maximum)
        {
            BoostModes = new() { [false] = boostMode, [true] = boostMode };
            Maximums = new() { [false] = maximum, [true] = maximum };
        }

        public Guid Scheme { get; set; } = new("381b4222-f694-41f0-9685-ff5bb260df2e");

        public bool Charger { get; set; }

        public Dictionary<bool, uint> BoostModes { get; }

        public Dictionary<bool, uint> Maximums { get; }

        public uint BoostMode => BoostModes[Charger];

        public bool Sticks { get; init; } = true;

        public bool DenyWrites { get; init; }

        public int Writes { get; private set; }

        public ProcessorPowerState? ReadActive(out bool accessDenied)
        {
            accessDenied = false;
            return new ProcessorPowerState(BoostModes[Charger], Maximums[Charger], Charger, Scheme);
        }

        public PowerSettingsWrite Write(ProcessorPowerState target, uint? boostMode, uint? maximumStatePercent)
        {
            Writes++;
            if (DenyWrites)
            {
                return PowerSettingsWrite.AccessDenied;
            }

            if (Sticks)
            {
                BoostModes[target.OnExternalPower] = boostMode ?? BoostModes[target.OnExternalPower];
                Maximums[target.OnExternalPower] = maximumStatePercent ?? Maximums[target.OnExternalPower];
            }

            return PowerSettingsWrite.Applied;
        }
    }
}
