using System.Runtime.InteropServices;
using PanelDeControl.Core.Telemetry;

namespace PanelDeControl.Hardware;

internal static class DxgiProcessMemoryReader
{
    private static readonly Guid Factory1Id = new("770AAE78-F26F-4DBA-A829-253C83D1B387");
    private static readonly Guid Adapter3Id = new("645967A4-1392-4310-A798-8053CE3E93FD");
    private const int EnumAdapters1Slot = 12;
    private const int QueryVideoMemoryInfoSlot = 14;
    private const uint LocalSegmentGroup = 0;
    private const string UsageId = "dxgi.local_memory.process_usage";
    private const string BudgetId = "dxgi.local_memory.process_budget";

    internal static IReadOnlyList<TelemetryReading> Read()
    {
        const string usageLabel = "Memoria gráfica local del proceso";
        const string budgetLabel = "Presupuesto gráfico local del proceso";
        const string source = "dxgi/primary-adapter/QueryVideoMemoryInfo";
        if (OperatingSystem.IsWindows() && QueryPrimaryAdapter() is { } info)
        {
            return new[]
            {
                TelemetryReading.Available(UsageId, usageLabel, info.CurrentUsage, "bytes", source),
                TelemetryReading.Available(BudgetId, budgetLabel, info.Budget, "bytes", source),
            };
        }

        return new[]
        {
            TelemetryReading.Unavailable(UsageId, usageLabel, "bytes", ReadingStatus.Unavailable, "dxgi_process_memory_unavailable"),
            TelemetryReading.Unavailable(BudgetId, budgetLabel, "bytes", ReadingStatus.Unavailable, "dxgi_process_memory_unavailable"),
        };
    }

    private static VideoMemoryInfo? QueryPrimaryAdapter()
    {
        IntPtr factory = IntPtr.Zero;
        IntPtr adapter = IntPtr.Zero;
        IntPtr adapter3 = IntPtr.Zero;
        try
        {
            var factoryId = Factory1Id;
            var adapterId = Adapter3Id;
            if (CreateDXGIFactory1(ref factoryId, out factory) < 0 ||
                Method<EnumAdapters1>(factory, EnumAdapters1Slot)(factory, 0, out adapter) < 0 ||
                Marshal.QueryInterface(adapter, ref adapterId, out adapter3) < 0 ||
                Method<QueryVideoMemoryInfo>(adapter3, QueryVideoMemoryInfoSlot)(
                    adapter3, 0, LocalSegmentGroup, out var info) < 0)
            {
                return null;
            }

            return info;
        }
        finally
        {
            if (adapter3 != IntPtr.Zero)
            {
                Marshal.Release(adapter3);
            }
            if (adapter != IntPtr.Zero)
            {
                Marshal.Release(adapter);
            }
            if (factory != IntPtr.Zero)
            {
                Marshal.Release(factory);
            }
        }
    }

    private static T Method<T>(IntPtr instance, int slot) where T : Delegate
    {
        return Marshal.GetDelegateForFunctionPointer<T>(Marshal.ReadIntPtr(Marshal.ReadIntPtr(instance), slot * IntPtr.Size));
    }

    [DllImport("dxgi.dll", ExactSpelling = true)]
    private static extern int CreateDXGIFactory1(ref Guid interfaceId, out IntPtr factory);

    [UnmanagedFunctionPointer(CallingConvention.StdCall)]
    private delegate int EnumAdapters1(IntPtr factory, uint index, out IntPtr adapter);

    [UnmanagedFunctionPointer(CallingConvention.StdCall)]
    private delegate int QueryVideoMemoryInfo(IntPtr adapter, uint nodeIndex, uint segmentGroup, out VideoMemoryInfo info);

    [StructLayout(LayoutKind.Sequential)]
    private struct VideoMemoryInfo
    {
        public ulong Budget;
        public ulong CurrentUsage;
        public ulong AvailableForReservation;
        public ulong CurrentReservation;
    }
}
