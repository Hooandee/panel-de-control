using System.Buffers.Binary;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace PanelDeControl.Hardware.Cleaner;

/// <summary>Opens before it decides: what is checked and what is deleted are the same file, wherever its path leads later.</summary>
internal static class CacheFiles
{
    private const uint ReadAttributes = 0x80;
    private const uint DeleteAccess = 0x00010000;
    private const uint ShareAll = 7;
    private const uint OpenExisting = 3;
    private const uint OpenReparsePoint = 0x00200000;
    private const uint BackupSemantics = 0x02000000;
    private const int DispositionInfo = 4;

    /// <summary>
    /// The folder below a base folder, as Windows names it, or null when it is missing, on the network or when a link
    /// anywhere in between leads somewhere else.
    /// </summary>
    public static string? Folder(string basePath, params string[] below)
    {
        if (RealFolder(basePath) is not { } real)
        {
            return null;
        }

        var expected = Path.Combine([real, .. below]);
        return string.Equals(RealFolder(expected), expected, StringComparison.OrdinalIgnoreCase) ? expected : null;
    }

    /// <summary>Removes a file nobody has open and says how many bytes it held, or null when it stays.</summary>
    /// <param name="path">Below a folder given by <see cref="Folder"/>.</param>
    public static long? Delete(string path)
    {
        // Without sharing, a file any program still has open is refused.
        using var file = CreateFile(path, DeleteAccess | ReadAttributes, 0, IntPtr.Zero, OpenExisting, OpenReparsePoint, IntPtr.Zero);
        var info = new byte[52];
        if (file.IsInvalid
            || !string.Equals(RealPath(file), path, StringComparison.OrdinalIgnoreCase)
            || !GetFileInformationByHandle(file, info))
        {
            return null;
        }

        var attributes = (FileAttributes)BinaryPrimitives.ReadUInt32LittleEndian(info);
        var links = BinaryPrimitives.ReadUInt32LittleEndian(info.AsSpan(40));
        if ((attributes & (FileAttributes.ReparsePoint | FileAttributes.Directory)) != 0 || links != 1)
        {
            return null;
        }

        var remove = 1;
        return SetFileInformationByHandle(file, DispositionInfo, ref remove, sizeof(int))
            ? ((long)BinaryPrimitives.ReadUInt32LittleEndian(info.AsSpan(32)) << 32) | BinaryPrimitives.ReadUInt32LittleEndian(info.AsSpan(36))
            : null;
    }

    private static string? RealFolder(string path)
    {
        using var folder = CreateFile(path, ReadAttributes, ShareAll, IntPtr.Zero, OpenExisting, BackupSemantics, IntPtr.Zero);
        return folder.IsInvalid || RealPath(folder) is not { } real || real.StartsWith(@"\\?\UNC\", StringComparison.OrdinalIgnoreCase)
            ? null
            : real;
    }

    private static string? RealPath(SafeFileHandle handle)
    {
        var buffer = new char[32768];
        var length = GetFinalPathNameByHandle(handle, buffer, (uint)buffer.Length, 0);
        return length == 0 || length >= buffer.Length ? null : new string(buffer, 0, (int)length);
    }

    [DllImport("kernel32.dll", EntryPoint = "CreateFileW", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern SafeFileHandle CreateFile(string name, uint access, uint share, IntPtr security, uint disposition, uint flags, IntPtr template);

    [DllImport("kernel32.dll", EntryPoint = "GetFinalPathNameByHandleW", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern uint GetFinalPathNameByHandle(SafeFileHandle file, [Out] char[] path, uint length, uint flags);

    [DllImport("kernel32.dll", ExactSpelling = true, SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetFileInformationByHandle(SafeFileHandle file, [Out] byte[] information);

    [DllImport("kernel32.dll", ExactSpelling = true, SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetFileInformationByHandle(SafeFileHandle file, int kind, ref int information, int size);
}
