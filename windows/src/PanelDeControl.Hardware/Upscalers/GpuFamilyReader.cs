using System.Management;
using System.Runtime.InteropServices;
using PanelDeControl.Core.Upscalers;

namespace PanelDeControl.Hardware.Upscalers;

/// <summary>The machine's GPU family for upscaler suggestions, from WMI's processor name and display adapters.</summary>
public static class GpuFamilyReader
{
    private static readonly HashSet<string> ArcMfgIds = new(StringComparer.Ordinal)
    {
        "0x56a0", "0x56a1", "0x56a2", "0x56a3", "0x56a4", "0x56a5", "0x56a6",
        "0x56b0", "0x56b1", "0x56b2", "0x56b3", "0x56ba", "0x56bb", "0x56bc", "0x56bd", "0x56be", "0x56bf",
        "0x5690", "0x5691", "0x5692", "0x5693", "0x5694", "0x5695", "0x5696", "0x5697",
        "0x7d51", "0x7dd1", "0x64a0",
        "0xe202", "0xe209", "0xe20b", "0xe20c", "0xe20d", "0xe210", "0xe211", "0xe212", "0xe216",
        "0xe220", "0xe221", "0xe222", "0xe223",
        "0xb080", "0xb081", "0xb082", "0xb083", "0xb084", "0xb085", "0xb086", "0xb087",
    };

    public static GpuFamilyResult Read(GpuFamily rules)
    {
        if (!OperatingSystem.IsWindows())
        {
            return new GpuFamilyResult("unknown", "unknown");
        }

        string? manufacturer = null;
        string? name = null;
        var gpus = new List<PciGpu>();
        var names = new List<string?>();
        try
        {
            using (var processors = new ManagementObjectSearcher("SELECT Manufacturer, Name FROM Win32_Processor"))
            using (var results = processors.Get())
            {
                foreach (ManagementObject processor in results)
                {
                    manufacturer = Convert.ToString(processor["Manufacturer"]);
                    name = Convert.ToString(processor["Name"])?.Trim();
                    break;
                }
            }

            using (var adapters = new ManagementObjectSearcher("SELECT Name, PNPDeviceID FROM Win32_VideoController"))
            using (var results = adapters.Get())
            {
                foreach (ManagementObject adapter in results)
                {
                    if (GpuFamily.FromPnpId(Convert.ToString(adapter["PNPDeviceID"])) is { } gpu)
                    {
                        gpus.Add(gpu);
                        names.Add(Convert.ToString(adapter["Name"])?.Trim());
                    }
                }
            }
        }
        catch (Exception exception) when (exception is ManagementException or COMException or UnauthorizedAccessException)
        {
        }

        var result = rules.DetectDiscrete(GpuFamily.CpuVendor(manufacturer), name, gpus);
        var chosen = rules.ChosenAdapter(gpus);
        var adapterName = chosen >= 0 ? names[chosen] : names.FirstOrDefault(entry => !string.IsNullOrEmpty(entry));
        var arcMfg = gpus.Any(adapter => adapter.Vendor == "0x8086" && ArcMfgIds.Contains(adapter.Device));
        return new GpuFamilyResult(result.Generation, result.Source, string.IsNullOrEmpty(adapterName) ? null : adapterName, arcMfg);
    }
}
