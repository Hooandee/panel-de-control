using System.Security.Cryptography;
using System.Text.Json;

namespace PanelDeControl.Hardware.Themes;

/// <summary><c>Installed</c> is unknown when Connect cannot tell, and then nothing changes.</summary>
public sealed record ThemeAccessAnswer(
    string Access, string Installed, string? Version, IReadOnlyList<string> Theirs, IReadOnlyList<string> Lost);

public sealed record ThemeKeep
{
    public string? Installed { get; init; }

    public string? Version { get; init; }

    public string[] Theirs { get; init; } = Array.Empty<string>();

    public string[] Lost { get; init; } = Array.Empty<string>();

    /// <summary>The builds that came from Connect to this device.</summary>
    public string[] Delivered { get; init; } = Array.Empty<string>();

    public string? Reason { get; init; }

    public bool Granted { get; init; }

    public DateTimeOffset? Asked { get; init; }
}

/// <summary>What Connect says about the early builds it gave this device: which may stay, and a copy of the one to go back to.</summary>
public sealed class ThemeKeeps
{
    private const string ForGood = "keeps";
    private const string WhileLinked = "while_linked";
    private const string Stops = "stops";
    private const int MaximumDelivered = 20;
    private const long MaximumBytes = 64 * 1024;

    private readonly string path;
    private readonly string copies;
    private readonly TimeProvider clock;
    private readonly object gate = new();

    public ThemeKeeps(string path, string copies, TimeProvider? clock = null)
    {
        this.path = path;
        this.copies = copies;
        this.clock = clock ?? TimeProvider.System;
    }

    /// <summary>Without room for the copy, the build can still be asked for again.</summary>
    public void Delivered(string themeId, string version, byte[] archive)
    {
        lock (gate)
        {
            var keep = Entry(themeId);
            Save(themeId, keep with
            {
                // Access was there a moment ago: an earlier refusal no longer says anything.
                Installed = keep.Installed == ForGood ? ForGood : WhileLinked,
                Version = version,
                Reason = null,
                Lost = keep.Lost.Where(build => build != version).ToArray(),
                Delivered = keep.Delivered.Where(build => build != version).TakeLast(MaximumDelivered - 1).Append(version).ToArray(),
            });
            if (CopyPath(themeId, version) is { } copy && Stored(() => AtomicFile.Write(copy, archive)))
            {
                KeepOnly(themeId, keep.Theirs.Take(1).Append(version));
            }
        }
    }

    public void Note(string themeId, ThemeAccessAnswer answer)
    {
        if (answer.Installed is not (ForGood or WhileLinked or Stops))
        {
            return;
        }

        var stops = answer.Installed == Stops;
        lock (gate)
        {
            var keep = Entry(themeId);
            // Another account may be linked now: only having given it back takes away what was theirs for good.
            var theirs = answer.Theirs.Concat(keep.Theirs.Except(answer.Lost)).Distinct(StringComparer.Ordinal).ToArray();
            var lost = stops && theirs.Length > 0
                ? answer.Lost.Concat(keep.Delivered.Except(theirs)).Distinct(StringComparer.Ordinal).ToArray()
                : answer.Lost.ToArray();
            var version = answer.Version ?? theirs.FirstOrDefault();
            Save(themeId, keep with
            {
                Installed = theirs.Length > 0 ? ForGood : answer.Installed,
                Version = version,
                Theirs = theirs,
                Lost = lost,
                Reason = !stops && lost.Length == 0 ? null : answer.Access == "relink" ? "relink" : "no_access",
                Granted = answer.Access == "granted",
                Asked = clock.GetUtcNow(),
            });
            if (stops || lost.Length > 0)
            {
                KeepOnly(themeId, theirs.Append(version ?? string.Empty));
            }
        }
    }

    /// <summary>Whatever is not theirs for good needs the link.</summary>
    public void Unlinked()
    {
        lock (gate)
        {
            foreach (var (theme, keep) in Load())
            {
                if (keep.Installed == WhileLinked)
                {
                    Save(theme, keep with { Installed = Stops, Reason = "unlinked", Granted = false });
                }
                else if (keep.Installed == ForGood)
                {
                    Save(theme, keep with
                    {
                        Version = keep.Theirs.FirstOrDefault(),
                        Lost = keep.Delivered.Except(keep.Theirs).ToArray(),
                        Reason = keep.Reason ?? "unlinked",
                        Granted = false,
                    });
                }
            }
        }
    }

    /// <summary>Why the installed build may not be on, or null.</summary>
    public string? Hold(string themeId, string? installed, bool unlinked)
    {
        var keep = Entry(themeId);
        if (installed is null)
        {
            return null;
        }

        if (!keep.Delivered.Contains(installed))
        {
            // Copied from somewhere else: it needs somebody here who may have it. Until Connect has answered, nobody knows.
            return keep.Granted || keep.Theirs.Contains(installed) || Version(themeId) == installed ? null
                : unlinked ? "unlinked"
                : keep.Asked is null ? null : keep.Reason ?? "no_access";
        }

        return (keep.Installed == Stops || keep.Lost.Contains(installed))
            ? keep.Reason ?? "no_access"
            : null;
    }

    /// <summary>The build that can be installed again without access to the new ones.</summary>
    public string? Version(string themeId) => Entry(themeId) is { Installed: ForGood or WhileLinked } keep ? keep.Version : null;

    public bool HasCopy(string themeId, string version) => CopyPath(themeId, version) is { } copy && File.Exists(copy);

    public bool Due(string themeId, TimeSpan every)
    {
        var keep = Entry(themeId);
        return keep.Reason is "unlinked" or "relink"
            || keep.Asked is not { } asked || clock.GetUtcNow() - asked is var age && (age < TimeSpan.Zero || age >= every);
    }

    public byte[]? Copy(string themeId, string version, long size, string sha256)
    {
        try
        {
            return CopyPath(themeId, version) is { } copy && new FileInfo(copy) is { Exists: true } file && file.Length == size && File.ReadAllBytes(copy) is var bytes
                && Convert.ToHexString(SHA256.HashData(bytes)).Equals(sha256, StringComparison.OrdinalIgnoreCase) ? bytes : null;
        }
        catch (Exception exception) when (IsStorage(exception))
        {
            return null;
        }
    }

    public IReadOnlyDictionary<string, ThemeKeep> Read()
    {
        lock (gate)
        {
            return Load();
        }
    }

    private ThemeKeep Entry(string themeId) => Read().GetValueOrDefault(themeId) ?? new ThemeKeep();

    private string? CopyPath(string themeId, string version) =>
        ThemeStorageStore.IsSafeId(themeId) && ReleaseList.IsVersion(version) ? Path.Combine(copies, themeId, version + ".zip") : null;

    private void KeepOnly(string themeId, IEnumerable<string> versions)
    {
        var wanted = versions.ToHashSet(StringComparer.Ordinal);
        var folder = Path.Combine(copies, themeId);
        Stored(() =>
        {
            foreach (var copy in ThemeStorageStore.IsSafeId(themeId) && Directory.Exists(folder) ? Directory.GetFiles(folder, "*.zip") : Array.Empty<string>())
            {
                if (!wanted.Contains(Path.GetFileNameWithoutExtension(copy)))
                {
                    File.Delete(copy);
                }
            }
        });
    }

    private void Save(string themeId, ThemeKeep keep)
    {
        var themes = Load();
        themes[themeId] = keep;
        Stored(() => AtomicFile.Write(path, JsonSerializer.SerializeToUtf8Bytes(themes)));
    }

    private Dictionary<string, ThemeKeep> Load()
    {
        try
        {
            if (File.Exists(path) && new FileInfo(path).Length <= MaximumBytes
                && JsonSerializer.Deserialize<Dictionary<string, ThemeKeep?>>(File.ReadAllBytes(path)) is { } stored)
            {
                return stored.Where(entry => entry.Value is { Theirs: not null, Lost: not null, Delivered: not null })
                    .ToDictionary(entry => entry.Key, entry => entry.Value!, StringComparer.Ordinal);
            }
        }
        catch (Exception exception) when (IsStorage(exception) || exception is JsonException)
        {
            CompanionLog.Write("themes.keeps_read", exception.GetType().Name);
        }

        return new Dictionary<string, ThemeKeep>(StringComparer.Ordinal);
    }

    private static bool Stored(Action write)
    {
        try
        {
            write();
            return true;
        }
        catch (Exception exception) when (IsStorage(exception))
        {
            CompanionLog.Write("themes.keeps_write", exception.GetType().Name);
            return false;
        }
    }

    private static bool IsStorage(Exception exception) => exception is IOException or UnauthorizedAccessException;
}
