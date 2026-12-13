using PanelDeControl.Core.Telemetry;
using PanelDeControl.Hardware;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class LibreHardwareCandidateMapperTests
{
    [Fact]
    public void MapsCpuAndAmdGpuSensorsToPortableKinds()
    {
        var readings = new[]
        {
            new LibreSensorReading("cpu/0/temp/0", "Cpu", "Temperature", "CPU Package", 72),
            new LibreSensorReading("gpu/0/load/0", "GpuAmd", "Load", "GPU Core", 0),
        };

        var candidates = LibreHardwareCandidateMapper.Map(readings);

        Assert.Collection(
            candidates,
            candidate =>
            {
                Assert.Equal(HardwareKind.Cpu, candidate.HardwareKind);
                Assert.Equal(SensorKind.Temperature, candidate.SensorKind);
                Assert.Equal(72, candidate.Value);
            },
            candidate =>
            {
                Assert.Equal(HardwareKind.Gpu, candidate.HardwareKind);
                Assert.Equal(SensorKind.Load, candidate.SensorKind);
                Assert.Equal(0, candidate.Value);
            });
    }

    [Fact]
    public void HybridSystemUsesOneActiveAdapterForGpuAndVram()
    {
        var candidates = LibreHardwareCandidateMapper.Map([
            new("/gpu-amd/0/load/0", "GpuAmd", "Load", "GPU Core", 5),
            new("/gpu-amd/0/smalldata/0", "GpuAmd", "SmallData", "GPU Memory Used", 128),
            new("/gpu-amd/0/smalldata/1", "GpuAmd", "SmallData", "GPU Memory Total", 1024),
            new("/gpu-nvidia/0/load/0", "GpuNvidia", "Load", "GPU Core", 86),
            new("/gpu-nvidia/0/smalldata/0", "GpuNvidia", "SmallData", "GPU Memory Used", 512),
            new("/gpu-nvidia/0/smalldata/1", "GpuNvidia", "SmallData", "GPU Memory Total", 8192),
        ]);
        var active = SensorSelector.SelectActiveGpu(candidates);
        Assert.All(active, c => Assert.StartsWith("/gpu-nvidia/0/", c.Identifier));
        Assert.Equal(512 * 1024d * 1024, WindowsMemoryReader.ReadVram(active)[0].Value);
    }

    [Fact]
    public void DedicatedVideoMemoryUsesOneAdapterAndConvertsLhmMiBToBytes()
    {
        var readings = new[]
        {
            new LibreSensorReading("/gpu-amd/0/smalldata/0", "GpuAmd", "SmallData", "D3D Dedicated Memory Used", 123),
            new LibreSensorReading("/gpu-amd/1/smalldata/1", "GpuAmd", "SmallData", "D3D Dedicated Memory Total", 4096),
            new LibreSensorReading("/gpu-nvidia/0/smalldata/0", "GpuNvidia", "SmallData", "GPU Memory Used", 256),
            new LibreSensorReading("/gpu-nvidia/0/smalldata/1", "GpuNvidia", "SmallData", "GPU Memory Total", 8192),
        };

        var vram = WindowsMemoryReader.ReadVram(LibreHardwareCandidateMapper.Map(readings));

        Assert.Equal(256 * 1024d * 1024, Assert.Single(vram, reading => reading.Id == "vram.used").Value);
        Assert.Equal(8192 * 1024d * 1024, Assert.Single(vram, reading => reading.Id == "vram.total").Value);
    }

    [Fact]
    public void IgnoresWritableControlsAndUnknownHardware()
    {
        var readings = new[]
        {
            new LibreSensorReading("gpu/0/control/0", "GpuAmd", "Control", "GPU Fan", 50),
            new LibreSensorReading("board/0/temp/0", "Motherboard", "Temperature", "Board", 44),
        };

        var candidates = LibreHardwareCandidateMapper.Map(readings);

        Assert.Empty(candidates);
    }
}
