using System.Text;

namespace PanelDeControl.Core.Steam;

public static class SteamShortcuts
{
    private const int MaximumBytes = 8 * 1024 * 1024;
    private const int MaximumStringBytes = 4096;
    private const int MaximumDepth = 8;
    private static readonly UTF8Encoding Utf8 = new(false, true);

    public static IReadOnlyList<SteamApp> Read(Stream stream, Func<string, bool> isFile)
    {
        try
        {
            if (!stream.CanSeek || stream.Length > MaximumBytes)
            {
                return Array.Empty<SteamApp>();
            }

            using var reader = new BinaryReader(stream, Utf8, leaveOpen: true);
            var root = ReadObject(reader, 0);
            if (!root.TryGetValue("shortcuts", out var entries) || entries is not Dictionary<string, object> shortcuts)
            {
                return Array.Empty<SteamApp>();
            }

            var games = new List<SteamApp>();
            foreach (var value in shortcuts.Values)
            {
                if (value is not Dictionary<string, object> item
                    || !item.TryGetValue("appid", out var idValue) || idValue is not uint id || id < 0x80000000
                    || !item.TryGetValue("appname", out var nameValue) || nameValue is not string { Length: > 0 } name
                    || !item.TryGetValue("exe", out var exeValue) || exeValue is not string raw)
                {
                    continue;
                }

                var exe = raw.Trim().Trim('"').Replace('/', '\\');
                if (!IsLocalExecutable(exe) || !isFile(exe))
                {
                    continue;
                }

                var appId = id.ToString(System.Globalization.CultureInfo.InvariantCulture);
                var separator = exe.LastIndexOf('\\');
                games.Add(new SteamApp(appId, name.Substring(0, Math.Min(name.Length, 128)), exe.Substring(0, separator),
                    SteamLibrary.StateFullyInstalled, null, exe.Substring(separator + 1)));
            }

            return games.GroupBy(game => game.AppId)
                .Where(group => group.Select(game => game.Root + "\\" + game.ShortcutExe)
                    .Distinct(StringComparer.OrdinalIgnoreCase).Count() == 1)
                .Select(group => group.First()).ToArray();
        }
        catch (Exception error) when (error is IOException or EndOfStreamException or InvalidDataException or DecoderFallbackException or ArgumentException)
        {
            return Array.Empty<SteamApp>();
        }
    }

    private static bool IsLocalExecutable(string path)
    {
        if (path.Length < 7 || path[0] is not (>= 'A' and <= 'Z' or >= 'a' and <= 'z') || path[1] != ':' || path[2] is not ('\\' or '/')
            || !path.EndsWith(".exe", StringComparison.OrdinalIgnoreCase) || path.IndexOf(':', 2) >= 0)
        {
            return false;
        }

        var parts = path.Substring(3).Split('\\');
        if (parts[parts.Length - 1].ToLowerInvariant() is "steam.exe" or "epicgameslauncher.exe" or "galaxyclient.exe"
            or "eadesktop.exe" or "ubisoftconnect.exe" or "playnite.fullscreenapp.exe" or "playnite.desktopapp.exe"
            or "heroic.exe" or "chrome.exe" or "msedge.exe" or "firefox.exe" or "discord.exe" or "battle.net.exe")
        {
            return false;
        }
        return parts.Length >= 2 && !parts[0].Equals("Windows", StringComparison.OrdinalIgnoreCase)
            && !parts.Any(part => part.Length == 0 || part.EndsWith(".", StringComparison.Ordinal)
                || part.EndsWith(" ", StringComparison.Ordinal) || part.Equals("WindowsApps", StringComparison.OrdinalIgnoreCase));
    }

    private static Dictionary<string, object> ReadObject(BinaryReader reader, int depth)
    {
        if (depth > MaximumDepth)
        {
            throw new InvalidDataException();
        }

        var result = new Dictionary<string, object>(StringComparer.OrdinalIgnoreCase);
        while (reader.BaseStream.Position < reader.BaseStream.Length)
        {
            var kind = reader.ReadByte();
            if (kind == 8)
            {
                return result;
            }

            var key = ReadString(reader);
            object value = kind switch
            {
                0 => ReadObject(reader, depth + 1),
                1 => ReadString(reader),
                2 or 3 or 4 or 6 => reader.ReadUInt32(),
                7 or 10 => reader.ReadUInt64(),
                _ => throw new InvalidDataException(),
            };
            if (!result.ContainsKey(key))
            {
                result.Add(key, value);
            }
        }

        throw new EndOfStreamException();
    }

    private static string ReadString(BinaryReader reader)
    {
        using var bytes = new MemoryStream();
        for (var index = 0; index < MaximumStringBytes; index++)
        {
            var value = reader.ReadByte();
            if (value == 0)
            {
                return Utf8.GetString(bytes.ToArray());
            }

            bytes.WriteByte(value);
        }

        // Consume an oversized field without treating its prefix as a valid path.
        while (reader.BaseStream.Position < reader.BaseStream.Length)
        {
            if (reader.ReadByte() == 0) return string.Empty;
        }
        throw new EndOfStreamException();
    }
}
