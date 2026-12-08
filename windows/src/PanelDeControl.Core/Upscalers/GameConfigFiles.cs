using System.Text;
using System.Text.RegularExpressions;

namespace PanelDeControl.Core.Upscalers;

/// <summary>What <see cref="GameConfigFiles.Apply"/> did to one setting, kept with the install so removal can put it back.</summary>
public sealed class GameConfigRecord
{
    public string File { get; set; } = "";

    public string Tag { get; set; } = "";

    public string? Attribute { get; set; }

    public string Value { get; set; } = "";

    /// <summary><c>set</c>, <c>already</c>, <c>missing</c> (no file or element yet) or <c>failed</c>.</summary>
    public string State { get; set; } = "missing";

    public string? Before { get; set; }

    public string? Path { get; set; }
}

/// <summary>
/// Settings a recipe sets in the game's own XML config under the user's profile folder, undone on removal
/// (<c>py_modules/upscalers/game_config.py</c>). One element's text or attribute per entry, written in place so the rest
/// of the file stays byte for byte, and put back only while it still holds what Panel wrote.
/// </summary>
public static class GameConfigFiles
{
    private const int MaximumBytes = 512 * 1024;
    private static readonly UTF8Encoding Strict = new(false, true);

    /// <param name="profile">The user's profile folder.</param>
    /// <param name="entries">The settings to change; a path under <c>Documents/</c> follows the Documents folder.</param>
    /// <param name="documents">Where Documents really is (OneDrive moves it); <c>profile/Documents</c> when omitted.</param>
    public static IReadOnlyList<GameConfigRecord> Apply(string? profile, IEnumerable<GameConfigChange> entries, string? documents = null)
    {
        var records = new List<GameConfigRecord>();
        foreach (var entry in entries)
        {
            var record = new GameConfigRecord { File = entry.File, Tag = entry.Element, Attribute = entry.Attribute, Value = entry.Value };
            records.Add(record);
            var path = Resolve(profile, documents, entry.File);
            var text = path is null ? null : Read(path);
            var match = text is null ? null : Element(entry.Element, entry.Attribute).Match(text);
            if (path is null || text is null || match is null || !match.Success)
            {
                continue;
            }
            var valueGroup = ValueGroup(entry.Attribute);
            record.Before = match.Groups[valueGroup].Value;
            record.Path = path;
            if (InPlace(record.Before, entry.Value, entry.Off))
            {
                record.State = "already";
                continue;
            }
            try
            {
                Write(path, text.Substring(0, match.Groups[valueGroup].Index) + entry.Value + text.Substring(match.Groups[valueGroup].Index + match.Groups[valueGroup].Length));
                record.State = "set";
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException)
            {
                record.State = "failed";
            }
        }
        return records;
    }

    /// <summary>A reinstall that left Panel's earlier edit in place finds it as <c>already</c>: the user's original value stays the one to put back.</summary>
    public static IReadOnlyList<GameConfigRecord> Carry(IEnumerable<GameConfigRecord>? previous, IEnumerable<GameConfigRecord> records)
    {
        var earlier = (previous ?? Array.Empty<GameConfigRecord>()).Where(record => record.State == "set").ToList();
        var carried = new List<GameConfigRecord>();
        foreach (var record in records)
        {
            var before = earlier.FirstOrDefault(old => old.File == record.File && old.Tag == record.Tag && old.Attribute == record.Attribute && old.Path == record.Path);
            if (record.State == "already" && before is not null)
            {
                record.State = "set";
                record.Before = before.Before ?? "";
            }
            carried.Add(record);
        }
        return carried;
    }

    private static string? Resolve(string? profile, string? documents, string file)
    {
        const string prefix = "Documents/";
        if (file.StartsWith(prefix, StringComparison.Ordinal))
        {
            var folder = string.IsNullOrEmpty(documents) ? (string.IsNullOrEmpty(profile) ? null : System.IO.Path.Combine(profile, "Documents")) : documents;
            return folder is null ? null : System.IO.Path.Combine(folder, file.Substring(prefix.Length).Replace('/', System.IO.Path.DirectorySeparatorChar));
        }
        return string.IsNullOrEmpty(profile) ? null : System.IO.Path.Combine(profile, file.Replace('/', System.IO.Path.DirectorySeparatorChar));
    }

    public static void Restore(IEnumerable<GameConfigRecord> records)
    {
        foreach (var record in records)
        {
            var path = record.Path;
            if (record.State != "set" || path is null || path.Length == 0)
            {
                continue;
            }
            var text = Read(path);
            var match = text is null ? null : Element(record.Tag, record.Attribute).Match(text);
            // The user (or the game) changed it since: theirs now.
            var valueGroup = ValueGroup(record.Attribute);
            if (text is null || match is null || !match.Success || match.Groups[valueGroup].Value != record.Value)
            {
                continue;
            }
            try
            {
                Write(path, text.Substring(0, match.Groups[valueGroup].Index) + (record.Before ?? "") + text.Substring(match.Groups[valueGroup].Index + match.Groups[valueGroup].Length));
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException)
            {
            }
        }
    }

    private static int ValueGroup(string? attribute) => attribute is null ? 2 : 3;

    /// <summary>With <paramref name="off"/>, any value but it is a mode the user already picked and counts as in place.</summary>
    private static bool InPlace(string current, string value, string? off) => current == value || (off is not null && current != off);

    private static Regex Element(string tag, string? attribute = null) =>
        attribute is null
            ? new("(<" + Regex.Escape(tag) + ">)([^<]{0,200})(</" + Regex.Escape(tag) + ">)", RegexOptions.CultureInvariant)
            : new("(<" + Regex.Escape(tag) + @"\b[^>]*?\s" + Regex.Escape(attribute) + @"\s*=\s*)([""'])([^""']{0,200})\2", RegexOptions.CultureInvariant);

    private static string? Read(string path)
    {
        try
        {
            var info = new FileInfo(path);
            if (!info.Exists || (info.Attributes & FileAttributes.ReparsePoint) != 0 || info.Length > MaximumBytes)
            {
                return null;
            }
            // Bytes, not a text reader: the game's line ends and any byte order mark stay as they are.
            return Strict.GetString(File.ReadAllBytes(path));
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or ArgumentException)
        {
            return null;
        }
    }

    private static void Write(string path, string text)
    {
        var temporary = System.IO.Path.Combine(System.IO.Path.GetDirectoryName(path)!, "." + System.IO.Path.GetFileName(path) + ".pdc");
        File.WriteAllBytes(temporary, new UTF8Encoding(false).GetBytes(text));
        try
        {
            File.Replace(temporary, path, null);
        }
        finally
        {
            if (File.Exists(temporary))
            {
                File.Delete(temporary);
            }
        }
    }
}
