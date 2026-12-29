using System;
using System.Collections.Generic;
using PanelDeControl.Core.Data;

namespace PanelDeControl.Core.Upscalers;

/// <summary>
/// Which download is the one a game's mod or a recipe's user file asks for, by file name
/// (<c>shared/upscalers/user_file_patterns.json</c>, Linux can read the same file).
/// </summary>
public static class UserSourceMatch
{
    public const int MaximumMatches = 20;

    public static readonly IReadOnlyDictionary<string, string[]> ModPatterns;
    public static readonly IReadOnlyDictionary<string, string[]> FilePatterns;

    static UserSourceMatch()
    {
        const string Resource = "PanelDeControl.Core.Upscalers.user_file_patterns.json";
        using var stream = typeof(UserSourceMatch).Assembly.GetManifestResourceStream(Resource)
            ?? throw new InvalidOperationException(Resource);
        using var buffer = new MemoryStream();
        stream.CopyTo(buffer);
        var root = (DataObject)DataValue.Parse(buffer.ToArray());
        ModPatterns = Table(root, "mods");
        FilePatterns = Table(root, "user_files");
    }

    private static IReadOnlyDictionary<string, string[]> Table(DataObject root, string name)
    {
        var table = new Dictionary<string, string[]>(StringComparer.Ordinal);
        foreach (var section in root.Members.Where(member => member.Key == name && member.Value is DataObject))
        {
            foreach (var member in ((DataObject)section.Value).Members)
            {
                if (member.Value is DataArray list)
                {
                    table[member.Key] = list.Items.OfType<DataString>().Select(item => item.Value).ToArray();
                }
            }
        }

        return table;
    }

    public static IReadOnlyList<string> ForMod(string appId) => ModPatterns.TryGetValue(appId, out var patterns) ? patterns
        : appId == "1790600" ? new[] { "*DBSZ*Upscaler*.zip", "*Sparking*Upscaler*.zip", "*Upscaler*-1551-*.zip" } : Array.Empty<string>();

    public static IReadOnlyList<string> ForDependency(string id) => FilePatterns.TryGetValue(id, out var patterns) ? patterns : Array.Empty<string>();

    public static bool StableDownload(UpscalerCandidate? before, UpscalerCandidate? now, DateTime openedUtc) =>
        now is { Size: > 0, WrittenUtc: { } stamp } && stamp >= openedUtc.Ticks && stamp <= DateTime.UtcNow.Ticks
        && before?.Path == now.Path && before.Size == now.Size && before.WrittenUtc == stamp;

    /// <summary>A pattern is a case-insensitive substring; one with <c>*</c> or <c>?</c> is a glob over the whole name.</summary>
    public static bool Matches(string filename, IEnumerable<string> patterns) =>
        patterns.Any(pattern => pattern.Length > 0 && (pattern.IndexOfAny(new[] { '*', '?' }) >= 0
            ? Glob(filename, pattern)
            : filename.IndexOf(pattern, StringComparison.OrdinalIgnoreCase) >= 0));

    private static bool Glob(string text, string pattern)
    {
        int t = 0, p = 0, star = -1, mark = 0;
        while (t < text.Length)
        {
            if (p < pattern.Length && pattern[p] == '*')
            {
                star = p++;
                mark = t;
            }
            else if (p < pattern.Length && (pattern[p] == '?' || char.ToUpperInvariant(pattern[p]) == char.ToUpperInvariant(text[t])))
            {
                t++;
                p++;
            }
            else if (star >= 0)
            {
                p = star + 1;
                t = ++mark;
            }
            else
            {
                return false;
            }
        }

        while (p < pattern.Length && pattern[p] == '*')
        {
            p++;
        }

        return p == pattern.Length;
    }

    /// <summary>
    /// The files in the folders that carry one of the patterns, best first: those written at or after <paramref name="since"/>
    /// (when the user opened the download page), newest first, then the rest, newest first.
    /// </summary>
    public static IReadOnlyList<DownloadCandidate> Find(IEnumerable<string> folders, IReadOnlyList<string> patterns, IEnumerable<string> extensions, DateTime? since)
    {
        if (patterns.Count == 0)
        {
            return Array.Empty<DownloadCandidate>();
        }

        var found = new List<(long Stamp, string Path, long Size)>();
        var allowed = extensions.ToArray();
        foreach (var folder in folders)
        {
            try
            {
                if (UserFiles.NotPlain(System.IO.Path.GetFullPath(folder)))
                {
                    continue;
                }

                foreach (var entry in new DirectoryInfo(folder).EnumerateFiles())
                {
                    if (allowed.Any(extension => entry.Name.EndsWith(extension, StringComparison.OrdinalIgnoreCase))
                        && Matches(entry.Name, patterns) && !UserFiles.IsLink(entry.FullName))
                    {
                        found.Add((entry.LastWriteTimeUtc.Ticks, entry.FullName, entry.Length));
                    }
                }
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException or ArgumentException or NotSupportedException)
            {
            }
        }

        var limit = since?.ToUniversalTime().Ticks ?? long.MaxValue;
        return found
            .OrderByDescending(item => item.Stamp >= limit)
            .ThenByDescending(item => item.Stamp)
            .ThenByDescending(item => item.Path, StringComparer.Ordinal)
            .Take(MaximumMatches)
            .Select(item => new DownloadCandidate(item.Path, System.IO.Path.GetFileName(item.Path), item.Size))
            .ToList();
    }
}
