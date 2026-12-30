using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Runtime.Versioning;
using Microsoft.Win32;
using PanelDeControl.Core.FileSystem;
using PanelDeControl.Core.Steam;
using PanelDeControl.Hardware.Themes;
using PanelDeControl.Hardware.Upscalers;

namespace PanelDeControl.Hardware.Hud;

internal sealed record HudGame(IntPtr Window, int Pid, string Image, uint? AppId, int? PlayedMinutes, double Started);

[SupportedOSPlatform("windows")]
internal sealed class HudGameReader(SteamGames games, SteamRootSource steam)
{
    private HudGame? cached;
    private IntPtr rejected;
    private long retryAt;

    internal HudGame? RunningGame
    {
        get
        {
            if (cached is not { } game)
            {
                return null;
            }
            try
            {
                using var process = Process.GetProcessById(game.Pid);
                return process.HasExited ? null : game;
            }
            catch (Exception ex) when (ex is ArgumentException or InvalidOperationException)
            {
                return null;
            }
            catch (Win32Exception)
            {
                // Protected and elevated games deny the query while they are still running.
                return game;
            }
        }
    }

    internal HudGame? Read()
    {
        var foreground = ForegroundProcessReader.Read();
        if (foreground?.Image is not { } image || foreground.ProcessId == Environment.ProcessId ||
            GameBarFocusReturner.Classify(foreground.Window) != ForegroundKind.Other ||
            InGameOverlayWindow.ExclusiveFullscreen())
        {
            return null;
        }
        if (cached?.Window == foreground.Window && cached.Pid == foreground.ProcessId)
        {
            return cached.AppId.HasValue || InGameOverlayWindow.CoversMonitor(foreground.Window) ? cached : null;
        }
        if (foreground.Window == rejected && Environment.TickCount64 < retryAt)
        {
            return null;
        }
        var app = SteamApp(image);
        if (app is null && (!InGameOverlayWindow.CoversMonitor(foreground.Window) || !WindowsGame(image)))
        {
            rejected = foreground.Window;
            retryAt = Environment.TickCount64 + 5000;
            return null;
        }
        return cached = new HudGame(foreground.Window, foreground.ProcessId, image, app,
            app is { } id ? PlayedMinutes(id) : null,
            cached?.Pid == foreground.ProcessId ? cached.Started : Started(foreground.ProcessId));
    }

    /// <summary>Seconds since Windows started, leaving out the time suspended.</summary>
    internal static double AwakeSeconds
    {
        get
        {
            QueryUnbiasedInterruptTime(out var ticks);
            return ticks / (double)TimeSpan.TicksPerSecond;
        }
    }

    [DllImport("kernel32.dll")]
    private static extern bool QueryUnbiasedInterruptTime(out ulong ticks);

    private static double Started(int pid)
    {
        var start = InGameBadgeService.ProcessStart(pid);
        var running = start > 0 ? DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() / 1000d - start : 0;
        return AwakeSeconds - Math.Max(0, running);
    }

    private static bool WindowsGame(string image)
    {
        using var games = Registry.CurrentUser.OpenSubKey(@"System\GameConfigStore\Children");
        if (games is null)
        {
            return false;
        }
        foreach (var id in games.GetSubKeyNames())
        {
            using var child = games.OpenSubKey(id);
            if (string.Equals(child?.GetValue("MatchedExeFullPath") as string, image, StringComparison.OrdinalIgnoreCase))
            {
                return true;
            }
        }
        return false;
    }

    private uint? SteamApp(string image)
    {
        using var key = Registry.CurrentUser.OpenSubKey(@"Software\Valve\Steam");
        if (key?.GetValue("RunningAppID") is not int running || running == 0)
        {
            return null;
        }
        return games.FindRunning(unchecked((uint)running)) is { } app && IsGameImage(image, app.Root)
            ? uint.Parse(app.AppId, CultureInfo.InvariantCulture) : null;
    }

    internal static bool IsGameImage(string image, string root) =>
        Path.GetFullPath(image).StartsWith(Path.TrimEndingDirectorySeparator(Path.GetFullPath(root))
            + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase);

    private int? PlayedMinutes(uint id)
    {
        if (steam.ActiveProfile() is not { } profile || steam.Roots() is not [var root, ..])
        {
            return null;
        }
        var path = Path.Combine(root, "userdata", profile, "config", "localconfig.vdf");
        var minutes = ValveTextVdf.TryRead(PhysicalFileSystem.Instance, path)?
            .GetObject("userlocalconfigstore")?.GetObject("software")?.GetObject("valve")?.GetObject("steam")?
            .GetObject("apps")?.GetObject(id.ToString(CultureInfo.InvariantCulture))?.GetString("playtime");
        return int.TryParse(minutes, out var value) && value >= 0 ? value : null;
    }
}
