using System.Runtime.InteropServices;
using System.Text;

namespace PanelDeControl.Hardware.Upscalers;

public readonly record struct ProcessRow(int Pid, string Name);

/// <summary>An open game process, held while it is checked and injected so the checks and the load describe the same process.</summary>
internal sealed class InjectProcess : IDisposable
{
    private IntPtr handle;

    private InjectProcess(IntPtr handle)
    {
        this.handle = handle;
    }

    public static InjectProcess? Open(int pid, out int error)
    {
        var opened = InjectNative.OpenProcess(InjectNative.InjectAccess, false, pid);
        error = opened == IntPtr.Zero ? Marshal.GetLastWin32Error() : 0;
        return opened == IntPtr.Zero ? null : new InjectProcess(opened);
    }

    public string? ImagePath()
    {
        var builder = new StringBuilder(1024);
        var size = builder.Capacity;
        return InjectNative.QueryFullProcessImageName(handle, 0, builder, ref size) ? builder.ToString(0, size) : null;
    }

    public TimeSpan? Age() =>
        InjectNative.GetProcessTimes(handle, out var created, out _, out _, out _)
            ? TimeSpan.FromTicks(Math.Max(0, DateTime.UtcNow.ToFileTimeUtc() - created))
            : null;

    /// <summary>True only when the process runs natively, with no WOW64 or ARM emulation layer.</summary>
    public bool IsNative() => InjectNative.IsWow64Process2(handle, out var machine, out _) && machine == 0;

    public static bool SelfIsNative() => InjectNative.IsWow64Process2(InjectNative.GetCurrentProcess(), out var machine, out _) && machine == 0;

    /// <summary>Starts LoadLibraryW(path) inside the process; <paramref name="finish"/> receives the outcome once it ends or after ten seconds.</summary>
    public string? BeginLoad(string path, Action<string> finish)
    {
        var loader = InjectNative.GetProcAddress(InjectNative.GetModuleHandle("kernel32.dll"), "LoadLibraryW");
        if (loader == IntPtr.Zero)
        {
            return "no_loader";
        }

        var bytes = Encoding.Unicode.GetBytes(path + "\0");
        var memory = InjectNative.VirtualAllocEx(handle, IntPtr.Zero, (UIntPtr)bytes.Length, 0x3000, 0x04);
        if (memory == IntPtr.Zero)
        {
            return "alloc_failed:" + Marshal.GetLastWin32Error();
        }

        if (!InjectNative.WriteProcessMemory(handle, memory, bytes, (UIntPtr)bytes.Length, out _))
        {
            var error = Marshal.GetLastWin32Error();
            InjectNative.VirtualFreeEx(handle, memory, UIntPtr.Zero, 0x8000);
            return "write_failed:" + error;
        }

        var thread = InjectNative.CreateRemoteThread(handle, IntPtr.Zero, UIntPtr.Zero, loader, memory, 0, out _);
        if (thread == IntPtr.Zero)
        {
            var error = Marshal.GetLastWin32Error();
            InjectNative.VirtualFreeEx(handle, memory, UIntPtr.Zero, 0x8000);
            return "thread_failed:" + error;
        }

        var owned = handle;
        handle = IntPtr.Zero;
        _ = Task.Run(() =>
        {
            string outcome;
            try
            {
                if (InjectNative.WaitForSingleObject(thread, 10_000) != 0)
                {
                    outcome = "timeout";
                }
                else
                {
                    outcome = InjectNative.GetExitCodeThread(thread, out var code) && code != 0 ? "loaded" : "load_failed";
                    InjectNative.VirtualFreeEx(owned, memory, UIntPtr.Zero, 0x8000);
                }
            }
            catch (Exception exception)
            {
                outcome = "error:" + exception.GetType().Name;
            }
            finally
            {
                InjectNative.CloseHandle(thread);
                InjectNative.CloseHandle(owned);
            }

            finish(outcome);
        });
        return null;
    }

    public void Dispose()
    {
        if (handle != IntPtr.Zero)
        {
            InjectNative.CloseHandle(handle);
            handle = IntPtr.Zero;
        }
    }
}

internal static class InjectNative
{
    // CREATE_THREAD | VM_OPERATION | VM_READ | VM_WRITE | QUERY_INFORMATION | QUERY_LIMITED_INFORMATION
    public const uint InjectAccess = 0x043A | 0x1000;

    private const uint SnapProcess = 0x2;
    private static readonly IntPtr InvalidHandle = new(-1);

    public static List<ProcessRow> Snapshot()
    {
        var rows = new List<ProcessRow>(256);
        var snapshot = CreateToolhelp32Snapshot(SnapProcess, 0);
        if (snapshot == InvalidHandle)
        {
            return rows;
        }

        try
        {
            var entry = new ProcessEntry { Size = (uint)Marshal.SizeOf<ProcessEntry>() };
            for (var more = Process32FirstW(snapshot, ref entry); more; more = Process32NextW(snapshot, ref entry))
            {
                rows.Add(new ProcessRow((int)entry.ProcessId, entry.ExeFile));
            }
        }
        finally
        {
            CloseHandle(snapshot);
        }

        return rows;
    }

    public static string? ImagePath(int pid)
    {
        var handle = OpenProcess(0x1000, false, pid);
        if (handle == IntPtr.Zero)
        {
            return null;
        }

        try
        {
            var builder = new StringBuilder(1024);
            var size = builder.Capacity;
            return QueryFullProcessImageName(handle, 0, builder, ref size) ? builder.ToString(0, size) : null;
        }
        finally
        {
            CloseHandle(handle);
        }
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct ProcessEntry
    {
        public uint Size;
        public uint Usage;
        public uint ProcessId;
        public UIntPtr DefaultHeapId;
        public uint ModuleId;
        public uint Threads;
        public uint ParentProcessId;
        public int PriorityClassBase;
        public uint Flags;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 260)]
        public string ExeFile;
    }

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern IntPtr CreateToolhelp32Snapshot(uint flags, uint processId);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool Process32FirstW(IntPtr snapshot, ref ProcessEntry entry);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool Process32NextW(IntPtr snapshot, ref ProcessEntry entry);

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern IntPtr OpenProcess(uint desiredAccess, [MarshalAs(UnmanagedType.Bool)] bool inheritHandle, int processId);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool CloseHandle(IntPtr handle);

    [DllImport("kernel32.dll")]
    public static extern IntPtr GetCurrentProcess();

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool QueryFullProcessImageName(IntPtr process, uint flags, StringBuilder exeName, ref int size);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool GetProcessTimes(IntPtr process, out long created, out long exited, out long kernel, out long user);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool IsWow64Process2(IntPtr process, out ushort processMachine, out ushort nativeMachine);

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern IntPtr VirtualAllocEx(IntPtr process, IntPtr address, UIntPtr size, uint allocationType, uint protect);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool VirtualFreeEx(IntPtr process, IntPtr address, UIntPtr size, uint freeType);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool WriteProcessMemory(IntPtr process, IntPtr address, byte[] buffer, UIntPtr size, out UIntPtr written);

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern IntPtr CreateRemoteThread(IntPtr process, IntPtr attributes, UIntPtr stackSize, IntPtr start, IntPtr parameter, uint flags, out uint threadId);

    [DllImport("kernel32.dll", EntryPoint = "GetModuleHandleW", CharSet = CharSet.Unicode, ExactSpelling = true)]
    public static extern IntPtr GetModuleHandle([MarshalAs(UnmanagedType.LPWStr)] string name);

    [DllImport("kernel32.dll", CharSet = CharSet.Ansi, ExactSpelling = true)]
    public static extern IntPtr GetProcAddress(IntPtr module, string name);

    [DllImport("kernel32.dll")]
    public static extern uint WaitForSingleObject(IntPtr handle, uint milliseconds);

    [DllImport("kernel32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool GetExitCodeThread(IntPtr thread, out uint code);

    [DllImport("winmm.dll")]
    public static extern uint timeBeginPeriod(uint milliseconds);

    [DllImport("winmm.dll")]
    public static extern uint timeEndPeriod(uint milliseconds);
}
