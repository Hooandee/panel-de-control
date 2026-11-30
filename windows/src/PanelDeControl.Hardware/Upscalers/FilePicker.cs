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
    private const uint ForceFileSystem = 0x00000040;
    private const uint PathMustExist = 0x00000800;
    private const uint FileMustExist = 0x00001000;
    private const int Cancelled = unchecked((int)0x800704C7);
    private const uint SigdnFileSystemPath = 0x80058000;
    private const uint ToolWindow = 0x00000080;
    private const uint TopMostStyle = 0x00000008;
    private const uint Popup = 0x80000000;
    private static readonly IntPtr TopMost = new(-1);
    private static readonly IntPtr PerMonitorAwareV2 = new(-4);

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
                SetThreadDpiAwarenessContext(PerMonitorAwareV2);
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
        var dialog = (IFileOpenDialog)new FileOpenDialogClass();
        var owner = CreateWindowEx(ToolWindow | TopMostStyle, "STATIC", null, Popup, 0, 0, 0, 0, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero);
        try
        {
            dialog.SetFileTypes(2, new[]
            {
                new FilterSpec { Name = request.FilterName + " (" + pattern + ")", Spec = pattern },
                new FilterSpec { Name = "Todos los archivos (*.*)", Spec = "*.*" },
            });
            dialog.SetFileTypeIndex(1);
            dialog.SetTitle(request.Title);
            dialog.GetOptions(out var options);
            dialog.SetOptions(options | ForceFileSystem | FileMustExist | PathMustExist);
            if (Directory.Exists(request.InitialFolder)
                && SHCreateItemFromParsingName(request.InitialFolder, IntPtr.Zero, typeof(IShellItem).GUID, out var folder) == 0)
            {
                dialog.SetFolder(folder);
            }

            if (owner != IntPtr.Zero)
            {
                ShowWindow(owner, 4);
                Foreground(owner);
            }

            var code = dialog.Show(owner);
            if (code == Cancelled)
            {
                return null;
            }

            Marshal.ThrowExceptionForHR(code);
            dialog.GetResult(out var item);
            item.GetDisplayName(SigdnFileSystemPath, out var path);
            return path;
        }
        finally
        {
            if (owner != IntPtr.Zero)
            {
                DestroyWindow(owner);
            }

            if (OperatingSystem.IsWindows())
            {
                Marshal.FinalReleaseComObject(dialog);
            }
        }
    }

    /// <summary>Takes the focus, which Windows only gives to the thread that owns the foreground window.</summary>
    private static void Foreground(IntPtr window)
    {
        var current = GetForegroundWindow();
        var other = current == IntPtr.Zero ? 0 : GetWindowThreadProcessId(current, out _);
        var own = GetCurrentThreadId();
        var attached = other != 0 && other != own && AttachThreadInput(own, other, true);
        SetWindowPos(window, TopMost, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040);
        SetForegroundWindow(window);
        if (attached)
        {
            AttachThreadInput(own, other, false);
        }
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct FilterSpec
    {
        [MarshalAs(UnmanagedType.LPWStr)]
        public string Name;
        [MarshalAs(UnmanagedType.LPWStr)]
        public string Spec;
    }

    [ComImport, Guid("DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7")]
    private class FileOpenDialogClass
    {
    }

    [ComImport, Guid("42f85136-db7e-439c-85f1-e4075d135fc8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IFileDialog
    {
        [PreserveSig]
        int Show(IntPtr owner);
        void SetFileTypes(uint count, [MarshalAs(UnmanagedType.LPArray)] FilterSpec[] filters);
        void SetFileTypeIndex(uint index);
        void GetFileTypeIndex(out uint index);
        void Advise(IntPtr events, out uint cookie);
        void Unadvise(uint cookie);
        void SetOptions(uint options);
        void GetOptions(out uint options);
        void SetDefaultFolder(IShellItem folder);
        void SetFolder(IShellItem folder);
        void GetFolder(out IShellItem folder);
        void GetCurrentSelection(out IShellItem item);
        void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string name);
        void GetFileName([MarshalAs(UnmanagedType.LPWStr)] out string name);
        void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string title);
        void SetOkButtonLabel([MarshalAs(UnmanagedType.LPWStr)] string text);
        void SetFileNameLabel([MarshalAs(UnmanagedType.LPWStr)] string text);
        void GetResult(out IShellItem item);
        void AddPlace(IShellItem item, uint placement);
        void SetDefaultExtension([MarshalAs(UnmanagedType.LPWStr)] string extension);
        void Close(int result);
        void SetClientGuid(ref Guid guid);
        void ClearClientData();
        void SetFilter(IntPtr filter);
    }

    [ComImport, Guid("d57c7288-d4ad-4768-be02-9d969532d960"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IFileOpenDialog : IFileDialog
    {
    }

    [ComImport, Guid("43826d1e-e718-42ee-bc55-a1e261c37bfe"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IShellItem
    {
        void BindToHandler(IntPtr bind, ref Guid handler, ref Guid id, out IntPtr result);
        void GetParent(out IShellItem parent);
        void GetDisplayName(uint kind, [MarshalAs(UnmanagedType.LPWStr)] out string name);
        void GetAttributes(uint mask, out uint attributes);
        void Compare(IShellItem other, uint hint, out int order);
    }

    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    private static extern int SHCreateItemFromParsingName(string path, IntPtr bind, in Guid iid, out IShellItem item);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr CreateWindowEx(uint exStyle, string className, string? name, uint style, int x, int y, int width, int height, IntPtr parent, IntPtr menu, IntPtr instance, IntPtr parameter);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool DestroyWindow(IntPtr window);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool ShowWindow(IntPtr window, int command);

    [DllImport("user32.dll")]
    private static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);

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
