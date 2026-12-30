using System.Buffers.Binary;
using System.Runtime.InteropServices;
using System.Text;
using LibreHardwareMonitor.PawnIo;
using Microsoft.Win32.SafeHandles;
using PanelDeControl.Core.Telemetry;

namespace PanelDeControl.Service;

internal static class RyzenPowerReader
{
    // LHM 0.9.6's UpdatePmTable hides failed refreshes. Use its signed module but check
    // the PawnIO result before reading the table, which otherwise retains old limits.
    private const uint LoadBinary = 0xA1B22084;
    private const uint Execute = 0xA1B22104;
    private static readonly Lazy<byte[]> Module = new(() =>
    {
        using var stream = typeof(RyzenSmu).Assembly.GetManifestResourceStream(
            "LibreHardwareMonitor.Resources.PawnIo.RyzenSMU.bin");
        if (stream is null) return [];
        var bytes = new byte[stream.Length];
        stream.ReadExactly(bytes);
        return bytes;
    });

    public static RyzenPowerLimits? Read()
    {
        if (!OperatingSystem.IsWindows() || !PawnIo.IsInstalled || Module.Value.Length == 0) return null;
        using var device = CreateFile(@"\\?\GLOBALROOT\Device\PawnIO", 0xC0000000, 3, 0, 3, 0, 0);
        if (device.IsInvalid ||
            !DeviceIoControl(device, LoadBinary, Module.Value, Module.Value.Length, [], 0, out _, 0) ||
            !Mutex.TryOpenExisting(@"Global\Access_PCI", out var pci))
        {
            return null;
        }

        using (pci)
        {
            try
            {
                if (!pci.WaitOne(0)) return null;
            }
            catch (AbandonedMutexException)
            {
                // The caller owns an abandoned mutex.
            }

            try
            {
                return ReadTable((command, data) =>
                {
                    var name = new byte[32];
                    Encoding.ASCII.GetBytes(command, name);
                    return DeviceIoControl(device, Execute, name, name.Length, data, data.Length, out var count, 0)
                        && count == data.Length;
                });
            }
            finally
            {
                pci.ReleaseMutex();
            }
        }
    }

    internal static RyzenPowerLimits? ReadTable(Func<string, byte[], bool> execute)
    {
        var header = new byte[16];
        if (!execute("ioctl_resolve_pm_table", header)) return null;
        var version = BinaryPrimitives.ReadUInt32LittleEndian(header);
        if (!RyzenPowerLimits.Supports(version) || !execute("ioctl_update_pm_table", [])) return null;

        var table = new byte[24];
        return execute("ioctl_read_pm_table", table)
            ? RyzenPowerLimits.Decode(version, MemoryMarshal.Cast<byte, float>(table).ToArray())
            : null;
    }

    [DllImport("kernel32.dll", EntryPoint = "CreateFileW", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern SafeFileHandle CreateFile(string name, uint access, uint share, nint security,
        uint disposition, uint flags, nint template);

    [DllImport("kernel32.dll", ExactSpelling = true)]
    private static extern bool DeviceIoControl(SafeFileHandle device, uint code, byte[] input, int inputSize,
        [Out] byte[] output, int outputSize, out int returned, nint overlapped);
}
