using System.Buffers.Binary;
using System.Runtime.InteropServices;
using System.Text;
using PanelDeControl.Core.Display;

namespace PanelDeControl.Hardware.Display;

public interface IHdrScreens
{
    /// <summary>The connected screens that can show HDR, or null when Windows does not answer.</summary>
    IReadOnlyList<HdrScreen>? Read();

    bool Set(string id, bool enabled);
}

/// <summary>
/// The "Use HDR" switch of Windows, per screen. Windows 11 24H2 tells HDR apart from wide colour; before that only
/// the older "advanced color" state exists.
/// </summary>
public sealed class WindowsHdrScreens : IHdrScreens
{
    private const uint OnlyActivePaths = 2;
    private const int PathSize = 72;
    private const int ModeSize = 64;
    private const int InsufficientBuffer = 122;

    private const uint ActiveModeHdr = 2;

    private const uint GetTargetName = 2;
    private const uint GetAdvancedColor = 9;
    private const uint SetAdvancedColor = 10;
    private const uint GetAdvancedColor2 = 15;
    private const uint SetHdrState = 16;

    public IReadOnlyList<HdrScreen>? Read()
    {
        if (!OperatingSystem.IsWindows() || Targets() is not { } targets)
        {
            return null;
        }

        var screens = new List<HdrScreen>();
        foreach (var target in targets)
        {
            if (State(target) is { Supported: true } state)
            {
                screens.Add(new HdrScreen { Id = target.Id, Name = Name(target), Enabled = state.Enabled, Active = state.Active });
            }
        }

        return screens;
    }

    public bool Set(string id, bool enabled)
    {
        // The id is looked up again: a screen unplugged meanwhile must not hand its id to another one.
        if (!OperatingSystem.IsWindows() || Targets()?.FirstOrDefault(item => item.Id == id) is not { } target || State(target) is not { Supported: true } state)
        {
            return false;
        }

        if (Write(target, state, enabled))
        {
            return true;
        }

        // Windows can refuse the change and still keep it as the choice for later, for example with the screen locked.
        if (enabled != state.Enabled)
        {
            Write(target, state, state.Enabled);
        }

        return false;
    }

    private static bool Write(Target target, ScreenState state, bool enabled)
    {
        var packet = Packet(state.SeparatesHdr ? SetHdrState : SetAdvancedColor, 24, target);
        packet[20] = enabled ? (byte)1 : (byte)0;
        return DisplayConfigSetDeviceInfo(packet) == 0;
    }

    private static ScreenState? State(Target target)
    {
        var packet = Packet(GetAdvancedColor2, 36, target);
        if (DisplayConfigGetDeviceInfo(packet) == 0)
        {
            var flags = BinaryPrimitives.ReadUInt32LittleEndian(packet.AsSpan(20));
            return new ScreenState((flags & 0x10) != 0 && (flags & 0x08) == 0, (flags & 0x20) != 0, BinaryPrimitives.ReadUInt32LittleEndian(packet.AsSpan(32)) == ActiveModeHdr, true);
        }

        packet = Packet(GetAdvancedColor, 32, target);
        if (DisplayConfigGetDeviceInfo(packet) != 0)
        {
            return null;
        }

        var legacy = BinaryPrimitives.ReadUInt32LittleEndian(packet.AsSpan(20));
        return new ScreenState((legacy & 0x01) != 0 && (legacy & 0x08) == 0, (legacy & 0x02) != 0, (legacy & 0x02) != 0, false);
    }

    private static string Name(Target target)
    {
        var packet = Packet(GetTargetName, 420, target);
        return DisplayConfigGetDeviceInfo(packet) == 0
            ? Encoding.Unicode.GetString(packet, 36, 128).Split('\0')[0]
            : string.Empty;
    }

    private static List<Target>? Targets()
    {
        // A screen plugged in between both calls makes the buffers too small.
        for (var attempt = 0; attempt < 3; attempt++)
        {
            if (GetDisplayConfigBufferSizes(OnlyActivePaths, out var pathCount, out var modeCount) != 0)
            {
                return null;
            }

            var paths = new byte[pathCount * PathSize];
            var modes = new byte[modeCount * ModeSize];
            var result = QueryDisplayConfig(OnlyActivePaths, ref pathCount, paths, ref modeCount, modes, IntPtr.Zero);
            if (result == InsufficientBuffer)
            {
                continue;
            }

            if (result != 0)
            {
                return null;
            }

            var targets = new List<Target>();
            for (var index = 0; index < pathCount; index++)
            {
                var path = paths.AsSpan(index * PathSize, PathSize);
                var target = new Target(
                    BinaryPrimitives.ReadUInt64LittleEndian(path[20..]),
                    BinaryPrimitives.ReadUInt32LittleEndian(path[28..]));
                if (!targets.Contains(target))
                {
                    targets.Add(target);
                }
            }

            return targets;
        }

        return null;
    }

    private static byte[] Packet(uint type, int size, Target target)
    {
        var packet = new byte[size];
        BinaryPrimitives.WriteUInt32LittleEndian(packet, type);
        BinaryPrimitives.WriteInt32LittleEndian(packet.AsSpan(4), size);
        BinaryPrimitives.WriteUInt64LittleEndian(packet.AsSpan(8), target.Adapter);
        BinaryPrimitives.WriteUInt32LittleEndian(packet.AsSpan(16), target.Number);
        return packet;
    }

    private sealed record Target(ulong Adapter, uint Number)
    {
        public string Id => $"{Adapter:x}-{Number:x}";
    }

    private sealed record ScreenState(bool Supported, bool Enabled, bool Active, bool SeparatesHdr);

    [DllImport("user32.dll")]
    private static extern int GetDisplayConfigBufferSizes(uint flags, out uint pathCount, out uint modeCount);

    [DllImport("user32.dll")]
    private static extern int QueryDisplayConfig(uint flags, ref uint pathCount, [Out] byte[] paths, ref uint modeCount, [Out] byte[] modes, IntPtr topology);

    [DllImport("user32.dll")]
    private static extern int DisplayConfigGetDeviceInfo([In, Out] byte[] packet);

    [DllImport("user32.dll")]
    private static extern int DisplayConfigSetDeviceInfo([In] byte[] packet);
}
