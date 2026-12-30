using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace PanelDeControl.Hardware.Hud;

[Flags]
internal enum MacroButton
{
    None = 0,
    M1 = 1,
    M2 = 2,
}

/// <summary>
/// By default the ROG Ally reports M1 and M2 as the same modifier. The controller can give each one a key instead,
/// but a button cannot keep ASUS's function at the same time, so only the ones in use are changed.
/// </summary>
internal sealed class AllyMacroButtons(Func<byte[], bool?> write, string marker, Func<long> clock)
{
    private const int RetryDelay = 5000;

    // Armoury Crate loads its own map some time after a game comes to the front.
    private static readonly int[] Reapply = [2000, 10000];
    private readonly Queue<long> due = new();

    // The marker survives a companion that ended without giving the buttons back.
    private MacroButton? applied = File.Exists(marker) ? null : MacroButton.None;
    private int foreground;
    private long seenAt = clock();
    private long retryAt;

    internal AllyMacroButtons()
        : this(Send, Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "PanelDeControl", "ally-macro-buttons"), () => Environment.TickCount64)
    {
    }

    internal static MacroButton In(string? shortcut)
    {
        var keys = shortcut?.StartsWith("Pad:", StringComparison.Ordinal) == true ? shortcut[4..].Split('+') : [];
        return (keys.Contains("M1") ? MacroButton.M1 : 0) | (keys.Contains("M2") ? MacroButton.M2 : 0);
    }

    internal void Keep(MacroButton wanted, int foregroundGame)
    {
        var now = clock();
        if (foregroundGame != foreground || now - seenAt > 10000)
        {
            due.Clear();
            foreach (var delay in Reapply)
            {
                due.Enqueue(now + delay);
            }
        }
        foreground = foregroundGame;
        seenAt = now;
        var refresh = due.Count > 0 && now >= due.Peek();
        if (refresh)
        {
            due.Dequeue();
        }
        if ((wanted == applied && (!refresh || wanted == MacroButton.None)) || now < retryAt)
        {
            return;
        }
        try
        {
            if (wanted != MacroButton.None)
            {
                Directory.CreateDirectory(Path.GetDirectoryName(marker)!);
                File.WriteAllText(marker, "");
            }
            var written = write(Packet(wanted));
            if (written is not true)
            {
                retryAt = now + RetryDelay;
                if (written is null && applied == MacroButton.None)
                {
                    File.Delete(marker);
                }
                else
                {
                    applied = null;
                }
                return;
            }
            if (applied != wanted)
            {
                CompanionLog.Write("hud.macro_buttons", wanted.ToString());
            }
            applied = wanted;
            if (wanted == MacroButton.None)
            {
                File.Delete(marker);
            }
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            retryAt = now + RetryDelay;
            CompanionLog.Write("hud.macro_buttons", ex.GetType().Name);
        }
    }

    internal void Release()
    {
        retryAt = 0;
        Keep(MacroButton.None, 0);
    }

    // M2 comes first. Each button has a main and a secondary slot of 11 bytes; type 2 is a PS/2 set 2 code (28 is F17,
    // 30 is F18). 8E and 8F are ASUS's modifiers.
    internal static byte[] Packet(MacroButton own)
    {
        var packet = new byte[64];
        ReadOnlySpan<byte> header = [0x5A, 0xD1, 0x02, 0x08, 0x2C];
        header.CopyTo(packet);
        var m2 = own.HasFlag(MacroButton.M2) ? (byte)0x30 : (byte)0x8E;
        var m1 = own.HasFlag(MacroButton.M1) ? (byte)0x28 : (byte)0x8F;
        byte[] codes = [m2, m2, m1, m1];
        for (var slot = 0; slot < codes.Length; slot++)
        {
            packet[5 + slot * 11] = 2;
            packet[7 + slot * 11] = codes[slot];
        }
        return packet;
    }

    internal static bool Present()
    {
        using var device = Open();
        return device is not null;
    }

    private static bool? Send(byte[] packet)
    {
        using var device = Open();
        if (device is null)
        {
            return null;
        }
        if (HidD_SetFeature(device, packet, packet.Length))
        {
            return true;
        }
        CompanionLog.Write("hud.macro_buttons", $"write_failed {Marshal.GetLastWin32Error()}");
        return false;
    }

    private static SafeFileHandle? Open()
    {
        var hid = new Guid("4D1E55B2-F16F-11CF-88CB-001111000030");
        if (CM_Get_Device_Interface_List_Size(out var length, ref hid, null, 0) != 0)
        {
            return null;
        }
        var list = new char[length];
        if (CM_Get_Device_Interface_List(ref hid, null, list, length, 0) != 0)
        {
            return null;
        }
        foreach (var path in new string(list).Split('\0', StringSplitOptions.RemoveEmptyEntries))
        {
            if (!path.Contains("vid_0b05&pid_1b4c", StringComparison.OrdinalIgnoreCase) &&
                !path.Contains("vid_0b05&pid_1abe", StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }
            var device = CreateFile(path, 0xC0000000, 3, IntPtr.Zero, 3, 0, IntPtr.Zero);
            if (!device.IsInvalid && IsControl(device))
            {
                return device;
            }
            device.Dispose();
        }
        return null;
    }

    private static bool IsControl(SafeFileHandle device)
    {
        if (!HidD_GetPreparsedData(device, out var data))
        {
            return false;
        }
        try
        {
            var caps = new ushort[32];
            return HidP_GetCaps(data, caps) == 0x00110000 && caps[1] == 0xFF31 && caps[0] == 0x76 && caps[4] == 64;
        }
        finally
        {
            HidD_FreePreparsedData(data);
        }
    }

    [DllImport("cfgmgr32.dll", EntryPoint = "CM_Get_Device_Interface_List_SizeW", CharSet = CharSet.Unicode)]
    private static extern int CM_Get_Device_Interface_List_Size(out int length, ref Guid type, string? device, uint flags);
    [DllImport("cfgmgr32.dll", EntryPoint = "CM_Get_Device_Interface_ListW", CharSet = CharSet.Unicode)]
    private static extern int CM_Get_Device_Interface_List(ref Guid type, string? device, [Out] char[] list, int length, uint flags);
    [DllImport("kernel32.dll", EntryPoint = "CreateFileW", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern SafeFileHandle CreateFile(string path, uint access, uint share, IntPtr security, uint creation, uint flags, IntPtr template);
    [DllImport("hid.dll", SetLastError = true)]
    private static extern bool HidD_SetFeature(SafeFileHandle device, byte[] report, int length);
    [DllImport("hid.dll")]
    private static extern bool HidD_GetPreparsedData(SafeFileHandle device, out IntPtr data);
    [DllImport("hid.dll")]
    private static extern bool HidD_FreePreparsedData(IntPtr data);
    [DllImport("hid.dll")]
    private static extern int HidP_GetCaps(IntPtr data, [Out] ushort[] caps);
}
