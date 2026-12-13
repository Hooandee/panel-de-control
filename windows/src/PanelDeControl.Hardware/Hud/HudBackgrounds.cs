using System.Buffers.Binary;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Runtime.Versioning;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.Win32;
using Microsoft.Win32.SafeHandles;
using PanelDeControl.Core.Steam;
using PanelDeControl.Hardware.Upscalers;

namespace PanelDeControl.Hardware.Hud;

[SupportedOSPlatform("windows")]
public sealed class HudBackgrounds
{
    private const int ShotLimit = 24;
    private const int GameLimit = 6;
    private const int GameScanLimit = 1024;
    private const int MaxShotFiles = 12_000;
    private const int MaxSourceBytes = 8 * 1024 * 1024;
    private const int MaxPixels = 40_000_000;
    private const FileAttributes UnsafeFile = FileAttributes.ReparsePoint | FileAttributes.Device | FileAttributes.Offline;
    private static readonly Regex ShotFile = new(@"^[a-z0-9_.-]{1,200}\.jpe?g$", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
    private static readonly Regex ArtHash = new(@"^[a-f0-9]{40}$", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
    private static readonly string[] ArtKinds = ["library_hero", "header", "library_header", "library_600x900", "library_capsule"];
    private static readonly string[] Extensions = [".jpg", ".jpeg", ".png"];
    private static readonly EnumerationOptions Enumeration = new()
    {
        AttributesToSkip = UnsafeFile,
        IgnoreInaccessible = true,
        RecurseSubdirectories = false,
    };

    private readonly Func<(string? Root, uint ActiveUser)> steam;
    private Dictionary<string, Shot> shots = new(StringComparer.Ordinal);
    private Dictionary<string, Game> games = new(StringComparer.Ordinal);
    private (string? Root, uint ActiveUser) indexedSteam;

    private sealed record Shot(string Id, uint AppId, long Modified, string Path);
    private sealed record Game(uint AppId, string Name, long LastPlayed, string[]? Art = null);

    public HudBackgrounds() : this(ReadSteam) { }

    internal HudBackgrounds(Func<(string? Root, uint ActiveUser)> steam) => this.steam = steam;

    public object Respond(JsonElement request)
    {
        var type = StringProperty(request, "type");
        var requestId = IntProperty(request, "requestId");
        if (type == "backgroundCatalog")
        {
            Refresh();
            return new
            {
                type, requestId,
                shots = shots.Values.Select(shot => new { id = shot.Id, appid = shot.AppId, mtime = shot.Modified, name = games.GetValueOrDefault(shot.AppId.ToString(CultureInfo.InvariantCulture))?.Name }).ToArray(),
                games = games.Values.Where(game => game.Art is { Length: > 0 })
                    .Select(game => new { appid = game.AppId, name = game.Name, lastPlayed = game.LastPlayed }).ToArray(),
            };
        }

        string? url = null;
        if (type == "backgroundImage" && StringProperty(request, "id") is { Length: > 0 and <= 32 } id)
        {
            var active = steam();
            if (active == indexedSteam)
            {
                var width = Math.Clamp(IntProperty(request, "width"), 160, 1280);
                url = StringProperty(request, "kind") switch
                {
                    "shot" when shots.TryGetValue(id, out var shot) => ShotImage(shot, width),
                    "art" when games.TryGetValue(id, out var game) && active.Root is { } root => (game.Art ?? GameArt(root, active.ActiveUser, game.AppId))
                        .Select(path => Image(path, width)).FirstOrDefault(image => image is not null),
                    _ => null,
                };
            }
        }
        return new { type = "backgroundImage", requestId, url };
    }

    private void Refresh()
    {
        indexedSteam = steam();
        games = new(StringComparer.Ordinal);
        shots = new(StringComparer.Ordinal);
        if (LocalDirectory(indexedSteam.Root) is not { } root) return;

        var artCount = 0;
        foreach (var game in InstalledGames(root).Take(GameScanLimit).OrderByDescending(game => game.LastPlayed).DistinctBy(game => game.AppId))
        {
            var art = artCount < GameLimit ? GameArt(root, indexedSteam.ActiveUser, game.AppId) : null;
            if (art is { Length: > 0 }) artCount++;
            games.Add(game.AppId.ToString(CultureInfo.InvariantCulture), game with { Art = art });
        }
        if (indexedSteam.ActiveUser == 0) return;

        var remote = Path.Combine(root, "userdata", indexedSteam.ActiveUser.ToString(CultureInfo.InvariantCulture), "760", "remote");
        var newest = new PriorityQueue<Shot, long>();
        var inspected = 0;
        foreach (var app in Entries(remote, "*", directories: true).Take(2048))
        {
            if (!TryId(Path.GetFileName(app), out var appid)) continue;
            foreach (var path in Entries(Path.Combine(app, "screenshots"), "*.jp*g", directories: false))
            {
                if (++inspected > MaxShotFiles) break;
                if (!ShotFile.IsMatch(Path.GetFileName(path)) || FileDetails(path) is not { } modified) continue;
                if (newest.Count == ShotLimit && newest.TryPeek(out _, out var oldest) && modified <= oldest) continue;
                if (!UnlinkedFile(path)) continue;
                var hash = SHA256.HashData(Encoding.UTF8.GetBytes(path.ToUpperInvariant()));
                var id = Convert.ToHexString(hash.AsSpan(0, 16)).ToLowerInvariant();
                newest.Enqueue(new Shot(id, appid, modified, path), modified);
                if (newest.Count > ShotLimit) newest.Dequeue();
            }
            if (inspected > MaxShotFiles) break;
        }
        shots = newest.UnorderedItems.Select(item => item.Element).OrderByDescending(shot => shot.Modified)
            .ToDictionary(shot => shot.Id, StringComparer.Ordinal);
    }

    private static IEnumerable<Game> InstalledGames(string root)
    {
        foreach (var library in Libraries(root).Take(16))
        {
            foreach (var path in Entries(Path.Combine(library, "steamapps"), "appmanifest_*.acf", directories: false).Take(2048))
            {
                var file = Path.GetFileNameWithoutExtension(path);
                if (!file.StartsWith("appmanifest_", StringComparison.OrdinalIgnoreCase) || !TryId(file[12..], out var appid) ||
                    ReadVdf(path, 256 * 1024)?.GetObject("appstate") is not { } state ||
                    !long.TryParse(state.GetString("stateflags"), out var flags) ||
                    (flags & SteamLibrary.StateFullyInstalled) == 0) continue;
                var name = state.GetString("name")?.Trim();
                if (string.IsNullOrEmpty(name)) name = appid.ToString(CultureInfo.InvariantCulture);
                long.TryParse(state.GetString("lastplayed"), out var played);
                yield return new Game(appid, name[..Math.Min(name.Length, 160)], played);
            }
        }
    }

    private static IEnumerable<string> Libraries(string root)
    {
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase) { root };
        yield return root;
        var index = ReadVdf(Path.Combine(root, "steamapps", "libraryfolders.vdf"), 1024 * 1024)?.GetObject("libraryfolders");
        if (index is null) yield break;
        foreach (var entry in index.Entries.Take(100))
        {
            if (!uint.TryParse(entry.Key, NumberStyles.None, CultureInfo.InvariantCulture, out _)) continue;
            var raw = entry.Value is VdfObject item ? item.GetString("path") : entry.Value as string;
            if (LocalDirectory(raw) is { } library && seen.Add(library)) yield return library;
        }
    }

    private static string[] GameArt(string root, uint activeUser, uint appid)
    {
        var cache = Path.Combine(root, "appcache", "librarycache");
        var grid = activeUser == 0 ? null : Path.Combine(root, "userdata", activeUser.ToString(CultureInfo.InvariantCulture), "config", "grid");
        var id = appid.ToString(CultureInfo.InvariantCulture);
        var app = Path.Combine(cache, id);
        var candidates = new List<string>();
        if (grid is not null)
        {
            foreach (var suffix in new[] { "_hero", "", "p" })
                candidates.AddRange(Extensions.Select(ext => Path.Combine(grid, id + suffix + ext)));
        }

        var folders = Entries(app, "*", directories: true).Take(48).Where(path => ArtHash.IsMatch(Path.GetFileName(path))).Prepend(app).ToArray();
        foreach (var kind in ArtKinds)
        {
            foreach (var ext in Extensions)
            {
                candidates.AddRange(folders.Select(folder => Path.Combine(folder, kind + ext)));
                candidates.Add(Path.Combine(cache, id + "_" + kind + ext));
            }
        }
        return candidates.Where(path => FileDetails(path) is not null && UnlinkedFile(path)).Take(8).ToArray();
    }

    private static string? ShotImage(Shot shot, int width)
    {
        if (width <= 320)
        {
            var thumbnail = Path.Combine(Path.GetDirectoryName(shot.Path)!, "thumbnails", Path.GetFileName(shot.Path));
            if (Image(thumbnail, width) is { } preview) return preview;
        }
        return Image(shot.Path, width);
    }

    private static string? Image(string path, int width)
    {
        var source = Read(path, MaxSourceBytes);
        if (source is null || !FitsImage(source)) return null;
        var scaled = CoverImages.Scale(source, width);
        if (scaled is null && width > 640) scaled = CoverImages.Scale(source, 640);
        return scaled is null ? null : $"data:{scaled.Mime};base64,{Convert.ToBase64String(scaled.Data)}";
    }

    private static bool FitsImage(ReadOnlySpan<byte> data)
    {
        if (data.Length >= 24 && data[..8].SequenceEqual(new byte[] { 137, 80, 78, 71, 13, 10, 26, 10 }) &&
            data[12..16].SequenceEqual("IHDR"u8))
        {
            return Fits(BinaryPrimitives.ReadUInt32BigEndian(data[16..20]), BinaryPrimitives.ReadUInt32BigEndian(data[20..24]));
        }
        if (data.Length < 4 || data[0] != 0xff || data[1] != 0xd8) return false;
        for (var start = 2; start + 4 <= data.Length;)
        {
            if (data[start++] != 0xff) return false;
            while (start < data.Length && data[start] == 0xff) start++;
            if (start + 3 > data.Length) return false;
            var marker = data[start++];
            var length = BinaryPrimitives.ReadUInt16BigEndian(data.Slice(start, 2));
            if (marker is 0xda or 0xd9 || length < 2 || start + length > data.Length) return false;
            if (marker is 0xc0 or 0xc1 or 0xc2)
            {
                return length >= 8 && Fits(BinaryPrimitives.ReadUInt16BigEndian(data.Slice(start + 5, 2)),
                    BinaryPrimitives.ReadUInt16BigEndian(data.Slice(start + 3, 2)));
            }
            start += length;
        }
        return false;
    }

    private static bool Fits(uint width, uint height) =>
        width is > 0 and <= 8192 && height is > 0 and <= 8192 && width * height <= MaxPixels && height <= width * 4;

    private static VdfObject? ReadVdf(string path, int max)
    {
        var data = Read(path, max);
        if (data is null) return null;
        try { return ValveTextVdf.Parse(data); }
        catch (VdfFormatException) { return null; }
    }

    private static byte[]? Read(string path, int max)
    {
        try
        {
            using var stream = OpenKnownFile(path);
            if (stream is null) return null;
            var length = stream.Length;
            if (length <= 0 || length > max) return null;
            var buffer = new byte[(int)length];
            stream.ReadExactly(buffer);
            return buffer;
        }
        catch (Exception error) when (FileError(error)) { return null; }
    }

    private static FileStream? OpenKnownFile(string path)
    {
        if (!SafePath(path, directory: false)) return null;
        var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
        if (GetFileInformationByHandle(stream.SafeFileHandle, out var info) && info.Links == 1 &&
            ((FileAttributes)info.Attributes & UnsafeFile) == 0 && MatchesHandle(stream.SafeFileHandle, path)) return stream;
        stream.Dispose();
        return null;
    }

    private static bool UnlinkedFile(string path)
    {
        try
        {
            using var stream = OpenKnownFile(path);
            return stream is not null;
        }
        catch (Exception error) when (FileError(error)) { return false; }
    }

    private static bool MatchesHandle(SafeFileHandle handle, string path)
    {
        var finalPath = new StringBuilder(32768);
        var length = GetFinalPathNameByHandle(handle, finalPath, (uint)finalPath.Capacity, 0);
        return length > 4 && length < finalPath.Capacity &&
            string.Equals(finalPath.ToString(), @"\\?\" + path, StringComparison.OrdinalIgnoreCase);
    }

    private static long? FileDetails(string path)
    {
        if (!SafePath(path, directory: false)) return null;
        try
        {
            var info = new FileInfo(path);
            return info.Length is > 0 and <= MaxSourceBytes ? new DateTimeOffset(info.LastWriteTimeUtc).ToUnixTimeSeconds() : null;
        }
        catch (Exception error) when (FileError(error)) { return null; }
    }

    private static IEnumerable<string> Entries(string path, string pattern, bool directories)
    {
        if (!SafePath(path, directory: true)) yield break;
        IEnumerator<string> entries;
        try { entries = (directories ? Directory.EnumerateDirectories(path, pattern, Enumeration) : Directory.EnumerateFiles(path, pattern, Enumeration)).GetEnumerator(); }
        catch (Exception error) when (FileError(error)) { yield break; }
        using (entries)
        {
            while (true)
            {
                string entry;
                try { if (!entries.MoveNext()) yield break; entry = entries.Current; }
                catch (Exception error) when (FileError(error)) { yield break; }
                yield return entry;
            }
        }
    }

    private static string? LocalDirectory(string? raw)
    {
        try
        {
            if (raw is null || raw.Length < 3 || !char.IsAsciiLetter(raw[0]) || raw[1] != ':' || raw[2] is not ('\\' or '/')) return null;
            var path = Path.TrimEndingDirectorySeparator(Path.GetFullPath(raw));
            if (path.AsSpan(2).Contains(':') || new DriveInfo(path[..3]).DriveType is not (DriveType.Fixed or DriveType.Removable)) return null;
            return SafePath(path, directory: true) ? path : null;
        }
        catch (Exception error) when (FileError(error)) { return null; }
    }

    private static bool SafePath(string path, bool directory)
    {
        try
        {
            var attributes = File.GetAttributes(path);
            if ((attributes & UnsafeFile) != 0 || ((attributes & FileAttributes.Directory) != 0) != directory) return false;
            for (var parent = Path.GetDirectoryName(path); parent is not null; parent = Path.GetDirectoryName(parent))
                if ((File.GetAttributes(parent) & UnsafeFile) != 0) return false;
            return true;
        }
        catch (Exception error) when (FileError(error)) { return false; }
    }

    private static bool FileError(Exception error) =>
        error is IOException or UnauthorizedAccessException or ArgumentException or NotSupportedException or System.Security.SecurityException;

    private static bool TryId(string value, out uint id) =>
        uint.TryParse(value, NumberStyles.None, CultureInfo.InvariantCulture, out id) && id != 0;

    private static string? StringProperty(JsonElement request, string key) =>
        request.ValueKind == JsonValueKind.Object && request.TryGetProperty(key, out var value) && value.ValueKind == JsonValueKind.String ? value.GetString() : null;

    private static int IntProperty(JsonElement request, string key) =>
        request.ValueKind == JsonValueKind.Object && request.TryGetProperty(key, out var value) &&
        value.ValueKind == JsonValueKind.Number && value.TryGetInt32(out var number) ? number : 0;

    private static (string? Root, uint ActiveUser) ReadSteam()
    {
        try
        {
            using var key = Registry.CurrentUser.OpenSubKey(@"Software\Valve\Steam\ActiveProcess");
            var user = key?.GetValue("ActiveUser") is int id ? unchecked((uint)id) : 0;
            using var steamKey = Registry.CurrentUser.OpenSubKey(@"Software\Valve\Steam");
            var root = LocalDirectory(steamKey?.GetValue("SteamPath") as string);
            return root is not null && SafePath(Path.Combine(root, "steam.exe"), directory: false) ? (root, user) : (null, 0);
        }
        catch (Exception error) when (FileError(error)) { return (null, 0); }
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct FileInformation
    {
        public uint Attributes;
        public System.Runtime.InteropServices.ComTypes.FILETIME Created, Accessed, Modified;
        public uint Volume, SizeHigh, SizeLow, Links, IndexHigh, IndexLow;
    }

    [DllImport("kernel32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetFileInformationByHandle(SafeFileHandle file, out FileInformation information);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
    private static extern uint GetFinalPathNameByHandle(SafeFileHandle file, StringBuilder path, uint size, uint flags);
}
