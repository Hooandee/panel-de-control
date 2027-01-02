using System.Runtime.InteropServices;
using PanelDeControl.Core.Controls;

namespace PanelDeControl.Hardware;

public enum DisplayModeChange
{
    Applied,
    Rejected,
    Failed,
}

public interface IDisplayModeProvider
{
    /// <summary>The device name of the main screen; every other call names the screen it is about.</summary>
    string? MainScreen();

    int? CurrentRefreshRate(string screen);

    IReadOnlyList<int> SupportedRefreshRates(string screen);

    DisplayModeChange SetRefreshRate(string screen, int hertz);
}

public interface IRefreshRateController
{
    RefreshRateResponse Get();

    RefreshRateResponse Set(int hertz, string? screen = null);
}

public sealed class RefreshRateController : IRefreshRateController
{
    private readonly IDisplayModeProvider provider;

    public RefreshRateController(IDisplayModeProvider provider)
    {
        this.provider = provider;
    }

    public RefreshRateResponse Get()
    {
        return provider.MainScreen() is { } screen
            && provider.CurrentRefreshRate(screen) is int current
            && RefreshRateRequest.IsPlausible(current)
            ? RefreshRateResponse.Available(current, Plausible(provider.SupportedRefreshRates(screen))).On(screen)
            : RefreshRateResponse.Unavailable("display_mode_unreadable");
    }

    public RefreshRateResponse Set(int hertz, string? screen = null)
    {
        if (provider.MainScreen() is not { } main)
        {
            return RefreshRateResponse.Unavailable("display_mode_unreadable");
        }

        var supported = Plausible(provider.SupportedRefreshRates(main));
        var before = Readable(provider.CurrentRefreshRate(main));
        if (screen is not null && screen != main)
        {
            return RefreshRateResponse.Rejected("refresh_screen_changed", supported, before).On(main);
        }

        if (!supported.Contains(hertz))
        {
            return RefreshRateResponse.Rejected("refresh_rate_not_supported", supported, before).On(main);
        }

        var change = provider.SetRefreshRate(main, hertz);
        var observed = Readable(provider.CurrentRefreshRate(main));
        if (change == DisplayModeChange.Rejected)
        {
            return RefreshRateResponse.Rejected("display_mode_rejected", supported, observed).On(main);
        }

        return (observed == hertz
            ? RefreshRateResponse.Applied(hertz, hertz, supported)
            : RefreshRateResponse.Unverifiable(
                hertz,
                observed,
                supported,
                change == DisplayModeChange.Failed ? "display_mode_failed" : "refresh_rate_mismatch")).On(main);
    }

    private static int[] Plausible(IEnumerable<int> rates) =>
        rates.Where(RefreshRateRequest.IsPlausible).Distinct().OrderBy(rate => rate).ToArray();

    private static int? Readable(int? hertz) =>
        hertz is int value && RefreshRateRequest.IsPlausible(value) ? value : null;
}

public sealed class PrimaryDisplayModeProvider : IDisplayModeProvider
{
    private const int EnumCurrentSettings = -1;
    private const int DisplayChangeSuccessful = 0;
    private const int DisplayChangeRestart = 1;
    private const int DisplayChangeBadMode = -2;
    private const uint UpdateRegistry = 0x00000001;
    private const uint FieldDisplayFrequency = 0x00400000;
    private const uint PrimaryMonitor = 1;

    public string? MainScreen()
    {
        var info = new MonitorInfo { cbSize = (uint)Marshal.SizeOf<MonitorInfo>() };
        return GetMonitorInfo(MonitorFromPoint(0, PrimaryMonitor), ref info) ? info.szDevice : null;
    }

    public int? CurrentRefreshRate(string screen)
    {
        var mode = NewMode();
        return EnumDisplaySettings(screen, EnumCurrentSettings, ref mode) ? (int)mode.dmDisplayFrequency : null;
    }

    public IReadOnlyList<int> SupportedRefreshRates(string screen)
    {
        var current = NewMode();
        if (!EnumDisplaySettings(screen, EnumCurrentSettings, ref current))
        {
            return Array.Empty<int>();
        }

        var rates = new SortedSet<int>();
        var candidate = NewMode();
        for (var index = 0; EnumDisplaySettings(screen, index, ref candidate); index++)
        {
            if (candidate.dmPelsWidth == current.dmPelsWidth &&
                candidate.dmPelsHeight == current.dmPelsHeight &&
                candidate.dmBitsPerPel == current.dmBitsPerPel)
            {
                rates.Add((int)candidate.dmDisplayFrequency);
            }

            candidate = NewMode();
        }

        return rates.ToArray();
    }

    public DisplayModeChange SetRefreshRate(string screen, int hertz)
    {
        var mode = NewMode();
        if (!EnumDisplaySettings(screen, EnumCurrentSettings, ref mode))
        {
            return DisplayModeChange.Failed;
        }

        mode.dmDisplayFrequency = (uint)hertz;
        mode.dmFields = FieldDisplayFrequency;
        var result = ChangeDisplaySettingsEx(screen, ref mode, IntPtr.Zero, UpdateRegistry, IntPtr.Zero);
        return result switch
        {
            DisplayChangeSuccessful or DisplayChangeRestart => DisplayModeChange.Applied,
            DisplayChangeBadMode => DisplayModeChange.Rejected,
            _ => DisplayModeChange.Failed,
        };
    }

    private static DisplayMode NewMode() => new() { dmSize = (ushort)Marshal.SizeOf<DisplayMode>() };

    // DEVMODEW display layout; the printer union members are folded into position fields.
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct DisplayMode
    {
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)]
        public string dmDeviceName;
        public ushort dmSpecVersion;
        public ushort dmDriverVersion;
        public ushort dmSize;
        public ushort dmDriverExtra;
        public uint dmFields;
        public int dmPositionX;
        public int dmPositionY;
        public uint dmDisplayOrientation;
        public uint dmDisplayFixedOutput;
        public short dmColor;
        public short dmDuplex;
        public short dmYResolution;
        public short dmTTOption;
        public short dmCollate;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)]
        public string dmFormName;
        public ushort dmLogPixels;
        public uint dmBitsPerPel;
        public uint dmPelsWidth;
        public uint dmPelsHeight;
        public uint dmDisplayFlags;
        public uint dmDisplayFrequency;
        public uint dmICMMethod;
        public uint dmICMIntent;
        public uint dmMediaType;
        public uint dmDitherType;
        public uint dmReserved1;
        public uint dmReserved2;
        public uint dmPanningWidth;
        public uint dmPanningHeight;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct MonitorInfo
    {
        public uint cbSize;
        public int monitorLeft;
        public int monitorTop;
        public int monitorRight;
        public int monitorBottom;
        public int workLeft;
        public int workTop;
        public int workRight;
        public int workBottom;
        public uint dwFlags;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)]
        public string szDevice;
    }

    // POINT travels by value as one 64-bit argument.
    [DllImport("user32.dll", ExactSpelling = true)]
    private static extern IntPtr MonitorFromPoint(long point, uint fallback);

    [DllImport("user32.dll", EntryPoint = "GetMonitorInfoW", CharSet = CharSet.Unicode, ExactSpelling = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetMonitorInfo(IntPtr monitor, ref MonitorInfo info);

    [DllImport("user32.dll", EntryPoint = "EnumDisplaySettingsW", CharSet = CharSet.Unicode, ExactSpelling = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool EnumDisplaySettings(string? deviceName, int modeNumber, ref DisplayMode mode);

    [DllImport("user32.dll", EntryPoint = "ChangeDisplaySettingsExW", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern int ChangeDisplaySettingsEx(string? deviceName, ref DisplayMode mode, IntPtr window, uint flags, IntPtr parameter);
}
