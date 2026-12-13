using System.Runtime.InteropServices;
using PanelDeControl.Core.Telemetry;

namespace PanelDeControl.Hardware;

internal static class WindowsMemoryReader
{
    internal static IReadOnlyList<TelemetryReading> ReadRam()
    {
        const string source = "win32/GlobalMemoryStatusEx";
        var status = new MemoryStatus { Length = (uint)Marshal.SizeOf<MemoryStatus>() };
        if (OperatingSystem.IsWindows() && GlobalMemoryStatusEx(ref status) &&
            status.TotalPhysical > 0 && status.AvailablePhysical <= status.TotalPhysical)
        {
            return new[]
            {
                TelemetryReading.Available("ram.used", "RAM", status.TotalPhysical - status.AvailablePhysical, "bytes", source),
                TelemetryReading.Available("ram.total", "RAM", status.TotalPhysical, "bytes", source),
            };
        }

        return new[]
        {
            TelemetryReading.Unavailable("ram.used", "RAM", "bytes", ReadingStatus.Unavailable, "memory_status_unavailable"),
            TelemetryReading.Unavailable("ram.total", "RAM", "bytes", ReadingStatus.Unavailable, "memory_status_unavailable"),
        };
    }

    internal static IReadOnlyList<TelemetryReading> ReadVram(IEnumerable<SensorCandidate> candidates)
    {
        var adapters = candidates
            .Where(candidate => candidate.HardwareKind == HardwareKind.Gpu &&
                candidate.SensorKind == SensorKind.Bytes &&
                SensorPlausibility.IsPlausible(SensorKind.Bytes, candidate.Value))
            .GroupBy(candidate => candidate.Identifier[..Math.Max(0, candidate.Identifier.LastIndexOf("/smalldata/", StringComparison.Ordinal))])
            .Where(adapter => adapter.Key.Length > 0)
            .OrderBy(adapter => adapter.Key, StringComparer.Ordinal);

        foreach (var adapter in adapters)
        {
            // LHM's D3D readings come from adapter-wide D3DKMT statistics. DXGI
            // QueryVideoMemoryInfo would measure only the calling process.
            var pair = VramPair(adapter, "D3D Dedicated Memory", "d3dkmt")
                ?? VramPair(adapter, "GPU Memory", "vendor");
            if (pair is not null)
            {
                return pair;
            }
        }

        return UnavailableVram(ReadingStatus.Unavailable, "vram_sensor_not_found");
    }

    internal static IReadOnlyList<TelemetryReading> UnavailableVram(ReadingStatus status, string errorCode)
    {
        return new[]
        {
            TelemetryReading.Unavailable("vram.used", "VRAM", "bytes", status, errorCode),
            TelemetryReading.Unavailable("vram.total", "VRAM", "bytes", status, errorCode),
        };
    }

    private static TelemetryReading[]? VramPair(
        IGrouping<string, SensorCandidate> adapter, string sensorPrefix, string provider)
    {
        var used = adapter.FirstOrDefault(candidate => candidate.Name == sensorPrefix + " Used")?.Value;
        var total = adapter.FirstOrDefault(candidate => candidate.Name == sensorPrefix + " Total")?.Value;
        if (used is null || total is null or <= 0 || used > total)
        {
            return null;
        }

        var source = $"librehardwaremonitor/{provider}{adapter.Key}";
        return new[]
        {
            TelemetryReading.Available("vram.used", "VRAM", used.Value, "bytes", source),
            TelemetryReading.Available("vram.total", "VRAM", total.Value, "bytes", source),
        };
    }

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GlobalMemoryStatusEx(ref MemoryStatus status);

    [StructLayout(LayoutKind.Sequential)]
    private struct MemoryStatus
    {
        public uint Length;
        public uint Load;
        public ulong TotalPhysical;
        public ulong AvailablePhysical;
        public ulong TotalPageFile;
        public ulong AvailablePageFile;
        public ulong TotalVirtual;
        public ulong AvailableVirtual;
        public ulong AvailableExtendedVirtual;
    }
}
