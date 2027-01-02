using System.Globalization;
using System.Text.Json;

namespace PanelDeControl.Hardware.Themes;

public sealed record ThemeAccessEntry(string Access, string Confirmed, string Changed, string? Reference);

/// <summary>What Connect last answered about each theme on this device. For reports alone: nothing is decided from it.</summary>
public sealed class ThemeAccessRecord
{
    private const long MaximumBytes = 64 * 1024;

    private readonly string path;
    private readonly TimeProvider clock;
    private readonly object gate = new();

    public ThemeAccessRecord(string path, TimeProvider? clock = null)
    {
        this.path = path;
        this.clock = clock ?? TimeProvider.System;
    }

    public IReadOnlyDictionary<string, ThemeAccessEntry> Read()
    {
        lock (gate)
        {
            return Load();
        }
    }

    /// <summary>An answer that settles nothing, like being offline, keeps the last one that did.</summary>
    public void Note(string themeId, string answer, string? reference)
    {
        var access = answer == "none" ? "no_access" : answer;
        if (access is "granted" or "no_access" or "relink" or "unlinked")
        {
            Save(themes => themes[themeId] = Entry(themes.GetValueOrDefault(themeId), access, reference));
        }
    }

    public void Unlinked() => Save(themes =>
    {
        foreach (var (theme, entry) in themes.ToArray())
        {
            themes[theme] = Entry(entry, "unlinked", null);
        }
    });

    private ThemeAccessEntry Entry(ThemeAccessEntry? before, string access, string? reference)
    {
        var now = clock.GetUtcNow().ToString("yyyy-MM-ddTHH:mm:ssZ", CultureInfo.InvariantCulture);
        return new ThemeAccessEntry(access, now, before?.Access == access ? before.Changed : now, reference);
    }

    private void Save(Action<Dictionary<string, ThemeAccessEntry>> change)
    {
        lock (gate)
        {
            var themes = Load();
            change(themes);
            try
            {
                AtomicFile.Write(path, JsonSerializer.SerializeToUtf8Bytes(themes));
            }
            catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
            {
                CompanionLog.Write("themes.access_write", exception.GetType().Name);
            }
        }
    }

    private Dictionary<string, ThemeAccessEntry> Load()
    {
        try
        {
            if (File.Exists(path) && new FileInfo(path).Length <= MaximumBytes
                && JsonSerializer.Deserialize<Dictionary<string, ThemeAccessEntry?>>(File.ReadAllBytes(path)) is { } stored)
            {
                return stored.Where(entry => entry.Value is not null).ToDictionary(entry => entry.Key, entry => entry.Value!, StringComparer.Ordinal);
            }
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or JsonException)
        {
            CompanionLog.Write("themes.access_read", exception.GetType().Name);
        }

        return new Dictionary<string, ThemeAccessEntry>(StringComparer.Ordinal);
    }
}
