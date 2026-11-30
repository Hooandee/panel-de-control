using System.Runtime.InteropServices;

namespace PanelDeControl.Hardware.Upscalers;

/// <param name="Extensions">With the dot, lower case: <c>.zip</c>.</param>
public sealed record FilePickRequest(string Title, string FilterName, IReadOnlyList<string> Extensions, string InitialFolder);

/// <summary>Asks the user for one file. The path comes only from the user's choice, never from a request.</summary>
public interface IFilePicker
{
    /// <returns>The chosen path, or null when the user cancelled.</returns>
    string? Pick(FilePickRequest request);
}

/// <summary>The Windows Open File dialog, shown by the companion so it does not depend on the Game Bar widget's sandbox.</summary>
public sealed class NativeFilePicker : IFilePicker
{
    private const int MaximumPath = 32768;
    private const uint ExplorerFlags = 0x00080000 | 0x00001000 | 0x00000800 | 0x00000008;
    private const uint HookFlag = 0x00000020;
    private const uint InitDialog = 0x0110;
    private static readonly IntPtr TopMost = new(-1);

    private delegate IntPtr HookProcedure(IntPtr dialog, uint message, IntPtr wParam, IntPtr lParam);

    public string? Pick(FilePickRequest request)
    {
        if (!OperatingSystem.IsWindows())
        {
            throw new PlatformNotSupportedException();
        }

        string? result = null;
        Exception? failure = null;
        var thread = new Thread(() =>
        {
            try
            {
                result = Show(request);
            }
            catch (Exception exception)
            {
                failure = exception;
            }
        })
        { IsBackground = true, Name = "PanelDeControl.FilePicker" };
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        thread.Join();
        return failure is null ? result : throw new InvalidOperationException("The file dialog failed.", failure);
    }

    private static string? Show(FilePickRequest request)
    {
        var pattern = string.Join(";", request.Extensions.Select(extension => "*" + extension));
        var filter = request.FilterName + " (" + pattern + ")\0" + pattern + "\0Todos los archivos (*.*)\0*.*\0\0";
        var buffer = Marshal.AllocHGlobal(MaximumPath * 2);
        HookProcedure hook = Foreground;
        try
        {
            Marshal.WriteInt16(buffer, 0, 0);
            var dialog = new OpenFileName
            {
                StructSize = (uint)Marshal.SizeOf<OpenFileName>(),
                Owner = IntPtr.Zero,
                Filter = filter,
                FilterIndex = 1,
                File = buffer,
                MaxFile = MaximumPath,
                InitialDirectory = Directory.Exists(request.InitialFolder) ? request.InitialFolder : null,
                Title = request.Title,
                Flags = ExplorerFlags | HookFlag,
                Hook = Marshal.GetFunctionPointerForDelegate(hook),
            };
            var picked = GetOpenFileName(ref dialog);
            GC.KeepAlive(hook);
            return picked ? Marshal.PtrToStringUni(buffer) : null;
        }
        finally
        {
            Marshal.FreeHGlobal(buffer);
        }
    }

    /// <summary>Raises the dialog above the game and takes the focus, which Windows only gives to the thread that owns the foreground window.</summary>
    private static IntPtr Foreground(IntPtr child, uint message, IntPtr wParam, IntPtr lParam)
    {
        if (message == InitDialog)
        {
            var dialog = GetParent(child);
            var current = GetForegroundWindow();
            var other = current == IntPtr.Zero ? 0 : GetWindowThreadProcessId(current, out _);
            var own = GetCurrentThreadId();
            var attached = other != 0 && other != own && AttachThreadInput(own, other, true);
            SetWindowPos(dialog, TopMost, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040);
            SetForegroundWindow(dialog);
            if (attached)
            {
                AttachThreadInput(own, other, false);
            }
        }

        return IntPtr.Zero;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct OpenFileName
    {
        public uint StructSize;
        public IntPtr Owner;
        public IntPtr Instance;
        public string Filter;
        public string? CustomFilter;
        public uint MaxCustomFilter;
        public uint FilterIndex;
        public IntPtr File;
        public uint MaxFile;
        public string? FileTitle;
        public uint MaxFileTitle;
        public string? InitialDirectory;
        public string Title;
        public uint Flags;
        public ushort FileOffset;
        public ushort FileExtension;
        public string? DefaultExtension;
        public IntPtr CustomData;
        public IntPtr Hook;
        public string? TemplateName;
        public IntPtr Reserved;
        public uint ReservedFlags;
        public uint FlagsEx;
    }

    [DllImport("comdlg32.dll", CharSet = CharSet.Unicode, EntryPoint = "GetOpenFileNameW")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetOpenFileName(ref OpenFileName dialog);

    [DllImport("user32.dll")]
    private static extern IntPtr GetParent(IntPtr window);

    [DllImport("user32.dll")]
    private static extern IntPtr GetForegroundWindow();

    [DllImport("user32.dll")]
    private static extern uint GetWindowThreadProcessId(IntPtr window, out uint process);

    [DllImport("kernel32.dll")]
    private static extern uint GetCurrentThreadId();

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool AttachThreadInput(uint from, uint to, [MarshalAs(UnmanagedType.Bool)] bool attach);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int width, int height, uint flags);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetForegroundWindow(IntPtr window);
}
