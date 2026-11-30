using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32;
using PanelDeControl.Core.Upscalers;

namespace PanelDeControl.Hardware.Upscalers;

/// <summary>
/// A page opened by the companion (a background process) stays behind the active window and Game Bar because
/// of the foreground lock: once launched, the window of the app that shows it is raised with a synthetic Alt.
/// </summary>
internal static class PageWindowRaiser
{
    private const string WindowsSecurityProcess = "SecHealthUI";
    private static readonly TimeSpan Wait = TimeSpan.FromSeconds(5);
    private static readonly TimeSpan Step = TimeSpan.FromMilliseconds(100);
    private static readonly TimeSpan Settle = TimeSpan.FromSeconds(3);
    private const int MaxAttempts = 5;

    internal static string? ProcessForPage(Uri page, Func<string?> defaultBrowserCommand)
    {
        if (page.AbsoluteUri.Equals(UpscalerPages.ProtectionHistory, StringComparison.OrdinalIgnoreCase)
            || page.Scheme.Equals("windowsdefender", StringComparison.OrdinalIgnoreCase))
        {
            return WindowsSecurityProcess;
        }

        return page.Scheme == Uri.UriSchemeHttps ? ProcessFromCommand(defaultBrowserCommand()) : null;
    }

    internal static string? ProcessFromCommand(string? command)
    {
        command = command?.Trim();
        if (string.IsNullOrEmpty(command))
        {
            return null;
        }

        var path = command[0] == '"'
            ? command[1..].Split('"')[0]
            : command.Split(' ')[0];
        var name = Path.GetFileNameWithoutExtension(path);
        return name.Length == 0 ? null : name;
    }

    [System.Runtime.Versioning.SupportedOSPlatform("windows")]
    internal static void RaiseInBackground(Uri page)
    {
        var covered = GetForegroundWindow();
        _ = Task.Run(async () =>
        {
            try
            {
                var process = ProcessForPage(page, DefaultBrowserCommand);
                if (process is null)
                {
                    return;
                }

                CompanionLog.Write("upscalers.page_raise", $"result={await RaiseAsync(process, covered).ConfigureAwait(false)}");
            }
            catch (Exception exception) when (exception is InvalidOperationException or System.ComponentModel.Win32Exception
                or UnauthorizedAccessException or System.Security.SecurityException or IOException)
            {
                CompanionLog.Write("upscalers.page_raise", exception);
            }
        });
    }

    [System.Runtime.Versioning.SupportedOSPlatform("windows")]
    private static string? DefaultBrowserCommand()
    {
        using var choice = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice");
        if (choice?.GetValue("ProgId") is not string progId || progId.Length == 0)
        {
            return null;
        }

        using var command = Registry.ClassesRoot.OpenSubKey($@"{progId}\shell\open\command");
        return command?.GetValue(null) as string;
    }

    private static async Task<string> RaiseAsync(string processName, IntPtr covered)
    {
        var deadline = DateTime.UtcNow + Wait;
        do
        {
            var window = FindWindow(processName);
            if (window != IntPtr.Zero)
            {
                return await KeepInFrontAsync(window, covered).ConfigureAwait(false);
            }

            await Task.Delay(Step).ConfigureAwait(false);
        }
        while (DateTime.UtcNow < deadline);

        return "not_found";
    }

    // Game Bar finishes hiding after the first raise and Windows hands the focus back to the window it covered;
    // anything else in front was put there by the user, and a game must not lose its focus to this.
    private static async Task<string> KeepInFrontAsync(IntPtr window, IntPtr covered)
    {
        var deadline = DateTime.UtcNow + Settle;
        var steady = 0;
        var attempts = 0;
        var raised = false;
        while (DateTime.UtcNow < deadline)
        {
            var front = GetForegroundWindow();
            if (front == window)
            {
                if (++steady >= 5)
                {
                    return "raised";
                }
            }
            else
            {
                steady = 0;
                if (front != covered && !IsGameBar(front))
                {
                    return "yielded";
                }

                if (attempts++ >= MaxAttempts)
                {
                    break;
                }

                keybd_event(VkMenu, 0, 0, UIntPtr.Zero);
                keybd_event(VkMenu, 0, KeyEventKeyUp, UIntPtr.Zero);
                ShowWindow(window, SwRestore);
                raised |= SetForegroundWindow(window);
            }

            await Task.Delay(Step).ConfigureAwait(false);
        }

        return raised ? "raised_unsteady" : "refused";
    }

    [DllImport("user32.dll")]
    private static extern IntPtr GetForegroundWindow();

    private static bool IsGameBar(IntPtr handle)
    {
        try
        {
            GetWindowThreadProcessId(handle, out var owner);
            using var process = Process.GetProcessById((int)owner);
            return process.ProcessName.StartsWith("GameBar", StringComparison.OrdinalIgnoreCase);
        }
        catch (Exception exception) when (exception is ArgumentException or InvalidOperationException or System.ComponentModel.Win32Exception)
        {
            return false;
        }
    }

    private static IntPtr FindWindow(string processName)
    {
        var pids = new HashSet<uint>();
        foreach (var process in Process.GetProcessesByName(processName))
        {
            pids.Add((uint)process.Id);
            process.Dispose();
        }

        if (pids.Count == 0)
        {
            return IntPtr.Zero;
        }

        var found = IntPtr.Zero;
        EnumWindows((handle, _) =>
        {
            if (!IsWindowVisible(handle))
            {
                return true;
            }

            var className = new StringBuilder(64);
            GetClassName(handle, className, className.Capacity);
            GetWindowThreadProcessId(handle, out var owner);
            // A store app's own CoreWindow takes the focus without coming up: the frame around it is what shows.
            if (pids.Contains(owner) && className.ToString() != "Windows.UI.Core.CoreWindow")
            {
                found = handle;
                return false;
            }

            if (className.ToString() == "ApplicationFrameWindow")
            {
                EnumChildWindows(handle, (child, _) =>
                {
                    GetWindowThreadProcessId(child, out var childOwner);
                    if (pids.Contains(childOwner))
                    {
                        found = handle;
                        return false;
                    }

                    return true;
                }, IntPtr.Zero);
            }

            return found == IntPtr.Zero;
        }, IntPtr.Zero);
        return found;
    }

    private const int SwRestore = 9;
    private const byte VkMenu = 0x12;
    private const uint KeyEventKeyUp = 0x0002;

    private delegate bool EnumWindowsProc(IntPtr handle, IntPtr parameter);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool EnumWindows(EnumWindowsProc callback, IntPtr parameter);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool EnumChildWindows(IntPtr parent, EnumWindowsProc callback, IntPtr parameter);

    [DllImport("user32.dll")]
    private static extern uint GetWindowThreadProcessId(IntPtr handle, out uint processId);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int GetClassName(IntPtr handle, StringBuilder className, int maxCount);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool IsWindowVisible(IntPtr handle);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool ShowWindow(IntPtr handle, int command);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetForegroundWindow(IntPtr handle);

    [DllImport("user32.dll")]
    private static extern void keybd_event(byte virtualKey, byte scanCode, uint flags, UIntPtr extraInfo);
}
