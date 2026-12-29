using System.Runtime.InteropServices;
using System.Runtime.Versioning;
using System.Text;

namespace PanelDeControl.Hardware.Hud;

/// <summary>
/// M1 and M2 never reach XInput on the ROG Ally: with ASUS's default mapping both send the same vendor report,
/// so they can only be told apart from the rest of the pad, not from each other.
/// </summary>
[SupportedOSPlatform("windows")]
internal sealed class AllyMacroButtons
{
    internal const string Name = "M1/M2";
    private const ushort UsagePage = 0xFF31;
    private const ushort Usage = 0x76;
    private const uint InputSink = 0x100;
    private const uint WmInput = 0xFF;
    private const uint RawInputData = 0x10000003;
    private const uint DeviceName = 0x20000007;

    private volatile bool down;
    private Action<bool>? changed;

    internal bool Down => down;

    internal static bool IsAlly(string device) =>
        device.Contains("VID_0B05&PID_1B4C", StringComparison.OrdinalIgnoreCase) ||
        device.Contains("VID_0B05&PID_1ABE", StringComparison.OrdinalIgnoreCase);

    internal void Report(ReadOnlySpan<byte> report)
    {
        if (report.Length < 2 || report[0] != 0x5A)
        {
            return;
        }
        var pressed = report[1] == 0xA5;
        if (pressed != down)
        {
            down = pressed;
            changed?.Invoke(pressed);
        }
    }

    internal void Start(Action<bool> onChanged)
    {
        if (Interlocked.CompareExchange(ref changed, onChanged, null) is null)
        {
            new Thread(Run) { IsBackground = true, Name = "PanelDeControl.AllyMacroButtons" }.Start();
        }
    }

    private void Run()
    {
        try
        {
            var window = CreateWindowEx(0, "Static", null, 0, 0, 0, 0, 0, new IntPtr(-3), IntPtr.Zero, IntPtr.Zero, IntPtr.Zero);
            var device = new RawDevice { UsagePage = UsagePage, Usage = Usage, Flags = InputSink, Target = window };
            if (window == IntPtr.Zero || !RegisterRawInputDevices([device], 1, (uint)Marshal.SizeOf<RawDevice>()))
            {
                CompanionLog.Write("hud.macro_buttons", $"unavailable {Marshal.GetLastWin32Error()}");
                return;
            }
            while (GetMessage(out var message, IntPtr.Zero, 0, 0) > 0)
            {
                if (message.Id == WmInput)
                {
                    Read(message.LParam);
                }
                DispatchMessage(ref message);
            }
        }
        catch (Exception ex)
        {
            CompanionLog.Write("hud.macro_buttons", ex.GetType().Name);
        }
    }

    private void Read(IntPtr input)
    {
        var header = 8 + 2 * IntPtr.Size;
        uint size = 0;
        _ = GetRawInputData(input, RawInputData, null, ref size, (uint)header);
        var data = new byte[size];
        if (size < header + 8 || GetRawInputData(input, RawInputData, data, ref size, (uint)header) != size)
        {
            return;
        }
        var name = new StringBuilder(512);
        var length = (uint)name.Capacity;
        if (GetRawInputDeviceInfo((IntPtr)BitConverter.ToInt64(data, 8), DeviceName, name, ref length) is 0 or uint.MaxValue
            || !IsAlly(name.ToString()))
        {
            return;
        }
        var width = BitConverter.ToInt32(data, header);
        var count = BitConverter.ToInt32(data, header + 4);
        for (var index = 0; index < count && width > 0 && header + 8 + (index + 1) * width <= data.Length; index++)
        {
            Report(data.AsSpan(header + 8 + index * width, width));
        }
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct RawDevice
    {
        public ushort UsagePage;
        public ushort Usage;
        public uint Flags;
        public IntPtr Target;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct Message
    {
        public IntPtr Window;
        public uint Id;
        public IntPtr WParam;
        public IntPtr LParam;
        public uint Time;
        public int X;
        public int Y;
        public uint Private;
    }

    [DllImport("user32.dll", EntryPoint = "CreateWindowExW", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr CreateWindowEx(uint extended, string type, string? title, uint style, int x, int y,
        int width, int height, IntPtr parent, IntPtr menu, IntPtr instance, IntPtr parameter);
    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool RegisterRawInputDevices(RawDevice[] devices, uint count, uint size);
    [DllImport("user32.dll", EntryPoint = "GetMessageW")]
    private static extern int GetMessage(out Message message, IntPtr window, uint first, uint last);
    [DllImport("user32.dll", EntryPoint = "DispatchMessageW")]
    private static extern IntPtr DispatchMessage(ref Message message);
    [DllImport("user32.dll")]
    private static extern uint GetRawInputData(IntPtr input, uint command, byte[]? data, ref uint size, uint header);
    [DllImport("user32.dll", EntryPoint = "GetRawInputDeviceInfoW", CharSet = CharSet.Unicode)]
    private static extern uint GetRawInputDeviceInfo(IntPtr device, uint command, StringBuilder data, ref uint size);
}
