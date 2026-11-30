using PanelDeControl.Core.Upscalers;

namespace PanelDeControl.Hardware.Upscalers;

/// <summary>A game whose OptiScaler is loaded into <see cref="Exe"/> as it starts: the game's folder, the install folder and the exe's name.</summary>
public sealed record InjectTarget(string AppId, string GameRoot, string Folder, string Exe);

public enum InjectVerdict
{
    Inject,
    Late,
    WrongImage,
}

/// <summary>When to look and whether a process found is the game's own, as plain functions.</summary>
public static class InjectPolicy
{
    public static readonly TimeSpan IdleInterval = TimeSpan.FromSeconds(2);
    public static readonly TimeSpan SlowInterval = TimeSpan.FromMilliseconds(500);
    public static readonly TimeSpan HotInterval = TimeSpan.FromMilliseconds(5);
    public static readonly TimeSpan HighResolutionBelow = TimeSpan.FromMilliseconds(50);
    public static readonly TimeSpan HotWindow = TimeSpan.FromMinutes(3);
    public static readonly TimeSpan MaximumAge = TimeSpan.FromSeconds(3);
    public static readonly TimeSpan RefreshEvery = TimeSpan.FromSeconds(30);

    /// <summary>The game is about to start: a launcher of its own runs, no process of the injected exe has been seen for it yet and this launcher session has not already had its turn.</summary>
    public static bool IsHot(bool launcherRunning, bool injectedExeSeen, bool sessionSpent) => launcherRunning && !injectedExeSeen && !sessionSpent;

    /// <param name="hotFor">How long this target has been hot; null when it is not.</param>
    public static TimeSpan Interval(TimeSpan? hotFor) =>
        hotFor is { } span && span < HotWindow ? HotInterval : SlowInterval;

    public static TimeSpan Next(IReadOnlyCollection<TimeSpan?> hotFor) =>
        hotFor.Count == 0 ? IdleInterval : hotFor.Select(value => Interval(value)).Min();

    /// <summary>A process of the game's own folder that is not the exe OptiScaler goes into: the game's launcher.</summary>
    public static bool IsLauncher(string? imagePath, string gameRoot, string exe)
    {
        if (string.IsNullOrEmpty(imagePath) || string.IsNullOrEmpty(gameRoot))
        {
            return false;
        }

        var image = Normalize(imagePath!);
        var root = Normalize(gameRoot).TrimEnd('\\') + "\\";
        return image.StartsWith(root, StringComparison.OrdinalIgnoreCase)
            && !string.Equals(Path.GetFileName(image), exe, StringComparison.OrdinalIgnoreCase);
    }

    public static InjectVerdict Judge(string? imagePath, string expectedPath, TimeSpan age)
    {
        if (imagePath is null || !SamePath(imagePath, expectedPath))
        {
            return InjectVerdict.WrongImage;
        }

        return age > MaximumAge ? InjectVerdict.Late : InjectVerdict.Inject;
    }

    public static bool SamePath(string left, string right) =>
        string.Equals(Normalize(left), Normalize(right), StringComparison.OrdinalIgnoreCase);

    private static string Normalize(string path)
    {
        try
        {
            return Path.GetFullPath(path).TrimEnd('\\');
        }
        catch (Exception exception) when (exception is ArgumentException or NotSupportedException or PathTooLongException)
        {
            return path;
        }
    }
}

/// <summary>
/// Some games cannot load a proxy DLL (their exe imports only from System32 and their launcher deletes unknown libraries),
/// so the companion loads OptiScaler into the game's process as it starts. It only ever loads the OptiScaler.dll Panel
/// installed, into the exe at the install's own path, and never suspends or ends anything.
/// </summary>
public sealed class UpscalerInjector
{
    private const string DllName = OptiScalerInstaller.InjectedName;

    private readonly Func<IReadOnlyList<InjectTarget>> loadTargets;
    private readonly Action<string, string> log;
    private readonly Func<IReadOnlyList<ProcessRow>> snapshot;
    private readonly Dictionary<string, HashSet<int>> handled = new(StringComparer.Ordinal);
    private readonly Dictionary<string, DateTime> hotSince = new(StringComparer.Ordinal);
    private readonly HashSet<string> spent = new(StringComparer.Ordinal);
    private readonly Dictionary<int, (string Name, string? Image)> images = new();
    private readonly Dictionary<string, (long Length, long Written, string Hash)> verified = new(StringComparer.OrdinalIgnoreCase);
    private volatile bool refresh = true;
    private IReadOnlyList<InjectTarget> targets = Array.Empty<InjectTarget>();
    private bool highResolution;

    public UpscalerInjector(Func<IReadOnlyList<InjectTarget>> loadTargets, Action<string, string>? log = null, Func<IReadOnlyList<ProcessRow>>? snapshot = null)
    {
        this.loadTargets = loadTargets;
        this.log = log ?? CompanionLog.Write;
        this.snapshot = snapshot ?? InjectNative.Snapshot;
    }

    /// <summary>An install or uninstall finished: the watch list is read again on the next turn.</summary>
    public void Refresh() => refresh = true;

    public async Task RunAsync(CancellationToken cancellationToken)
    {
        var nextRefresh = DateTime.MinValue;
        try
        {
            while (!cancellationToken.IsCancellationRequested)
            {
                TimeSpan delay;
                try
                {
                    if (refresh || DateTime.UtcNow >= nextRefresh)
                    {
                        refresh = false;
                        nextRefresh = DateTime.UtcNow + InjectPolicy.RefreshEvery;
                        Reload();
                    }

                    delay = targets.Count == 0 ? InjectPolicy.IdleInterval : Tick();
                }
                catch (Exception exception) when (exception is not OperationCanceledException)
                {
                    log("upscalers.inject", "error " + exception.GetType().Name);
                    delay = InjectPolicy.SlowInterval;
                }

                SetResolution(delay < InjectPolicy.HighResolutionBelow);
                await Task.Delay(delay, cancellationToken).ConfigureAwait(false);
            }
        }
        finally
        {
            SetResolution(false);
        }
    }

    private void Reload()
    {
        targets = loadTargets();
        var current = new HashSet<string>(targets.Select(target => target.AppId), StringComparer.Ordinal);
        foreach (var gone in handled.Keys.Where(id => !current.Contains(id)).ToList())
        {
            handled.Remove(gone);
            hotSince.Remove(gone);
            spent.Remove(gone);
        }

        foreach (var target in targets)
        {
            try
            {
                _ = DllProblem(target);
            }
            catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
            {
            }
        }
    }

    private TimeSpan Tick()
    {
        var rows = snapshot();
        var alive = new HashSet<int>();
        foreach (var row in rows)
        {
            alive.Add(row.Pid);
        }

        foreach (var gone in images.Keys.Where(pid => !alive.Contains(pid)).ToList())
        {
            images.Remove(gone);
        }

        var now = DateTime.UtcNow;
        var hot = new List<TimeSpan?>(targets.Count);
        foreach (var target in targets)
        {
            if (!handled.TryGetValue(target.AppId, out var seen))
            {
                handled[target.AppId] = seen = new HashSet<int>();
            }

            seen.RemoveWhere(pid => !alive.Contains(pid));
            var launcher = false;
            foreach (var row in rows)
            {
                if (string.Equals(row.Name, target.Exe, StringComparison.OrdinalIgnoreCase))
                {
                    if (seen.Add(row.Pid))
                    {
                        Attempt(target, row.Pid);
                    }

                    continue;
                }

                if (!launcher && InjectPolicy.IsLauncher(ImageOf(row), target.GameRoot, target.Exe))
                {
                    launcher = true;
                }
            }

            if (!launcher)
            {
                spent.Remove(target.AppId);
            }
            else if (seen.Count > 0)
            {
                spent.Add(target.AppId);
            }

            if (InjectPolicy.IsHot(launcher, seen.Count > 0, spent.Contains(target.AppId)))
            {
                if (!hotSince.TryGetValue(target.AppId, out var since))
                {
                    hotSince[target.AppId] = since = now;
                }

                hot.Add(now - since);
            }
            else
            {
                hotSince.Remove(target.AppId);
                hot.Add(null);
            }
        }

        return InjectPolicy.Next(hot);
    }

    private string? ImageOf(ProcessRow row)
    {
        if (!images.TryGetValue(row.Pid, out var known) || !string.Equals(known.Name, row.Name, StringComparison.Ordinal))
        {
            images[row.Pid] = known = (row.Name, InjectNative.ImagePath(row.Pid));
        }

        return known.Image;
    }

    private void Attempt(InjectTarget target, int pid)
    {
        var age = -1L;
        try
        {
            using var process = InjectProcess.Open(pid, out var error);
            if (process is null)
            {
                Report(target, pid, age, "open_failed:" + error);
                return;
            }

            var started = process.Age();
            age = started is { } span ? (long)span.TotalMilliseconds : -1;
            var expected = Path.Combine(target.Folder, target.Exe);
            switch (InjectPolicy.Judge(process.ImagePath(), expected, started ?? TimeSpan.MaxValue))
            {
                case InjectVerdict.WrongImage:
                    Report(target, pid, age, "other_image");
                    return;
                case InjectVerdict.Late:
                    log("upscalers.inject_late", $"appid={target.AppId} pid={pid} age_ms={age}");
                    return;
            }

            if (!process.IsNative() || !InjectProcess.SelfIsNative())
            {
                Report(target, pid, age, "emulated");
                return;
            }

            if (DllProblem(target) is { } problem)
            {
                Report(target, pid, age, problem);
                return;
            }

            var failure = process.BeginLoad(Path.Combine(target.Folder, DllName), outcome => Report(target, pid, age, outcome));
            if (failure is not null)
            {
                Report(target, pid, age, failure);
            }
        }
        catch (Exception exception) when (exception is not OperationCanceledException)
        {
            Report(target, pid, age, "error:" + exception.GetType().Name);
        }
    }

    // The file is Panel's own: the one the manifest lists, still with the hash it was installed with, and no link.
    private string? DllProblem(InjectTarget target)
    {
        var path = Path.Combine(target.Folder, DllName);
        var info = new FileInfo(path);
        if (!info.Exists)
        {
            return "dll_missing";
        }

        if ((info.Attributes & FileAttributes.ReparsePoint) != 0)
        {
            return "dll_link";
        }

        var manifest = GameFiles.ReadManifest(target.Folder);
        if (manifest is null || manifest.Incomplete || !manifest.Owns(DllName))
        {
            return "dll_not_panel";
        }

        if (manifest.Hash(DllName) is not { Length: > 0 } expected)
        {
            return null;
        }

        if (verified.TryGetValue(path, out var known) && known.Length == info.Length && known.Written == info.LastWriteTimeUtc.Ticks
            && string.Equals(known.Hash, expected, StringComparison.OrdinalIgnoreCase))
        {
            return null;
        }

        if (!string.Equals(GameFiles.Sha256(path), expected, StringComparison.OrdinalIgnoreCase))
        {
            verified.Remove(path);
            return "dll_changed";
        }

        verified[path] = (info.Length, info.LastWriteTimeUtc.Ticks, expected);
        return null;
    }

    private void Report(InjectTarget target, int pid, long age, string result) =>
        log("upscalers.inject", $"appid={target.AppId} pid={pid} age_ms={age} result={result}");

    private void SetResolution(bool wanted)
    {
        if (wanted == highResolution)
        {
            return;
        }

        highResolution = wanted;
        if (wanted)
        {
            InjectNative.timeBeginPeriod(1);
        }
        else
        {
            InjectNative.timeEndPeriod(1);
        }
    }
}
