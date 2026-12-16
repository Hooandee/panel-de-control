using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Xml;
using System.Xml.Linq;
using PanelDeControl.Core.FileSystem;
using PanelDeControl.Core.Steam;

namespace PanelDeControl.Hardware.Upscalers;

public sealed record XboxRegisteredPackage(string Name, string InstallLocation, bool Framework, bool Resource);

public sealed class XboxGameInventory
{
    private const int MaximumConfigBytes = 256 * 1024;
    private const ulong FirstAppId = 5000000000000000000UL;
    private const ulong AppIdRange = 4000000000000000000UL;
    private static readonly TimeSpan CacheAge = TimeSpan.FromMinutes(1);
    private readonly IReadOnlyFileSystem files;
    private readonly Func<IReadOnlyList<XboxRegisteredPackage>> registered;
    private readonly Func<IReadOnlyList<string>> volumes;
    private readonly Action<string, string> log;
    private readonly object sync = new();
    private DateTimeOffset cachedAt;
    private volatile IReadOnlyList<SteamApp> cached = Array.Empty<SteamApp>();
    private Task? refresh;

    public XboxGameInventory(IReadOnlyFileSystem files, Action<string, string>? log = null,
        Func<IReadOnlyList<XboxRegisteredPackage>>? registered = null, Func<IReadOnlyList<string>>? volumes = null)
    {
        this.files = files;
        this.log = log ?? ((step, detail) => CompanionLog.Write(step, detail));
        this.registered = registered ?? ReadRegistered;
        this.volumes = volumes ?? LocalVolumes;
    }

    public IReadOnlyList<SteamApp> All()
    {
        lock (sync)
        {
            if (DateTimeOffset.UtcNow - cachedAt >= CacheAge && refresh?.IsCompleted != false)
            {
                cachedAt = DateTimeOffset.UtcNow;
                refresh = Task.Run(Refresh);
            }
            return cached;
        }
    }

    public Task WarmUp()
    {
        All();
        return refresh ?? Task.CompletedTask;
    }

    private void Refresh()
    {
        try
        {
            var packages = registered();
            var reasons = new Dictionary<string, int>(StringComparer.Ordinal);
            cached = Discover(files, volumes(), packages, reason =>
            {
                reasons[reason] = reasons.TryGetValue(reason, out var count) ? count + 1 : 1;
            });
            log("upscalers.xbox_inventory", $"status=ok registered={packages.Count} games={cached.Count} protected={cached.Count(game => game.IsProtected)} "
                + string.Join(" ", reasons.OrderBy(pair => pair.Key).Select(pair => $"{pair.Key}={pair.Value}")));
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidDataException or System.ComponentModel.Win32Exception or JsonException)
        {
            var reason = error is IOException && error.Message.StartsWith("powershell_", StringComparison.Ordinal)
                ? error.Message : error.GetType().Name;
            log("upscalers.xbox_inventory", $"status=unavailable reason={reason}");
        }
    }

    public static IReadOnlyList<SteamApp> Discover(IReadOnlyFileSystem files, IEnumerable<string> volumes, IEnumerable<XboxRegisteredPackage> packages,
        Action<string>? trace = null)
    {
        var known = packages.Where(package => !package.Framework && !package.Resource && package.Name.Length > 0)
            .GroupBy(package => package.Name, StringComparer.OrdinalIgnoreCase)
            .ToDictionary(group => group.Key, group => group.First(), StringComparer.OrdinalIgnoreCase);
        var found = new Dictionary<string, SteamApp>(StringComparer.OrdinalIgnoreCase);
        var ambiguous = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var volume in volumes)
        {
            var xboxRoot = Join(volume, "XboxGames");
            if (files.IsSymbolicLink(xboxRoot))
            {
                continue;
            }
            foreach (var folder in files.List(xboxRoot).Where(entry => entry.IsDirectory && !entry.IsSymbolicLink))
            {
                var content = Join(Join(xboxRoot, folder.Name), "Content");
                if (files.IsSymbolicLink(content))
                {
                    continue;
                }
                var game = ReadGame(files, content, known, protectedRoot: false, out var reason);
                trace?.Invoke("flat_" + reason);
                if (game is not null && !found.TryAdd(game.AppId, game))
                {
                    ambiguous.Add(game.AppId);
                }
            }
        }

        foreach (var id in ambiguous)
        {
            found.Remove(id);
            trace?.Invoke("flat_ambiguous");
        }
        foreach (var package in known.Values)
        {
            if (package.InstallLocation.Length == 0)
            {
                continue;
            }

            var game = ReadGame(files, package.InstallLocation, known, protectedRoot: true, out var reason);
            if (reason != "no_config")
            {
                trace?.Invoke("package_" + reason);
            }
            if (game is not null && !found.ContainsKey(game.AppId))
            {
                found.Add(game.AppId, game);
            }
        }

        return found.Values.ToArray();
    }

    private static SteamApp? ReadGame(IReadOnlyFileSystem files, string root, IReadOnlyDictionary<string, XboxRegisteredPackage> packages, bool protectedRoot, out string reason)
    {
        reason = "no_config";
        var path = Join(root, "MicrosoftGame.config");
        if (files.Length(path) is not long length || length is < 1 or > MaximumConfigBytes)
        {
            return null;
        }

        try
        {
            using var stream = files.OpenRead(path);
            if (stream is null)
            {
                reason = "unreadable";
                return null;
            }

            using var reader = XmlReader.Create(stream, new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null, MaxCharactersInDocument = MaximumConfigBytes });
            var game = XDocument.Load(reader).Root;
            if (game?.Name.LocalName != "Game")
            {
                reason = "invalid_config";
                return null;
            }

            var identity = game.Elements().FirstOrDefault(element => element.Name.LocalName == "Identity")?.Attribute("Name")?.Value;
            if (identity is null || !packages.TryGetValue(identity, out var package))
            {
                reason = "not_registered";
                return null;
            }

            var location = package.InstallLocation.TrimEnd('\\', '/');
            if (!protectedRoot && location.Contains(@"\XboxGames\", StringComparison.OrdinalIgnoreCase)
                && !location.Equals(root, StringComparison.OrdinalIgnoreCase))
            {
                reason = "moved";
                return null;
            }

            var display = game.Elements().FirstOrDefault(element => element.Name.LocalName == "ShellVisuals")?.Attribute("DefaultDisplayName")?.Value;
            if (string.IsNullOrWhiteSpace(display) || display.StartsWith("ms-resource:", StringComparison.OrdinalIgnoreCase))
            {
                reason = "no_title";
                return null;
            }

            if (IsSupplement(identity))
            {
                reason = "supplement";
                return null;
            }

            var executable = game.Descendants().FirstOrDefault(element => element.Name.LocalName == "Executable")?.Attribute("Name")?.Value;
            if (string.IsNullOrWhiteSpace(executable) || Path.IsPathRooted(executable) || executable.Contains(":") || executable.StartsWith("\\", StringComparison.Ordinal)
                || executable.Contains("..") || !executable.EndsWith(".exe", StringComparison.OrdinalIgnoreCase))
            {
                reason = "no_exe";
                return null;
            }

            var exe = Join(root, executable);
            var protectedFolder = protectedRoot || !files.IsFile(exe) || files.IsSymbolicLink(exe);
            if (!protectedFolder)
            {
                using var readable = files.OpenRead(exe);
                protectedFolder = readable is null;
            }

            var id = XboxAppId(identity);
            reason = protectedFolder ? "protected" : "manageable";
            return new SteamApp(id, display.Substring(0, Math.Min(display.Length, 128)), root, 4, null, isXbox: true, isProtected: protectedFolder);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or XmlException or ArgumentException)
        {
            reason = "unreadable";
            return null;
        }
    }

    // This registered Halo art collection declares its own executable like a game.
    private static bool IsSupplement(string identity) =>
        string.Equals(identity, "Microsoft.ProjectMeteoriteDigitalExtras", StringComparison.OrdinalIgnoreCase);

    private static string Join(string root, string child) => root.TrimEnd('\\', '/') + "\\" + child;

    private static string XboxAppId(string identity)
    {
        using var sha = SHA256.Create();
        var bytes = sha.ComputeHash(Encoding.UTF8.GetBytes("xbox:" + identity.ToLowerInvariant()));
        var value = BitConverter.ToUInt64(bytes, 0) % AppIdRange + FirstAppId;
        return value.ToString(System.Globalization.CultureInfo.InvariantCulture);
    }

    public static bool IsSyntheticAppId(string appId) => ulong.TryParse(appId, out var value)
        && value >= FirstAppId && value < FirstAppId + AppIdRange;

    private static IReadOnlyList<string> LocalVolumes() => DriveInfo.GetDrives()
        .Where(drive => drive.DriveType is DriveType.Fixed or DriveType.Removable && drive.IsReady)
        .Select(drive => drive.RootDirectory.FullName).ToArray();

    private static IReadOnlyList<XboxRegisteredPackage> ReadRegistered()
    {
        const string script = "$ProgressPreference='SilentlyContinue'; [Console]::OutputEncoding=[Text.Encoding]::UTF8; @(Get-AppxPackage | Select-Object Name,InstallLocation,IsFramework,IsResourcePackage) | ConvertTo-Json -Compress";
        var encoded = Convert.ToBase64String(Encoding.Unicode.GetBytes(script));
        var powershell = Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe");
        using var process = Process.Start(new ProcessStartInfo(powershell, "-NoProfile -NonInteractive -EncodedCommand " + encoded)
        {
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            StandardOutputEncoding = Encoding.UTF8,
        }) ?? throw new IOException("powershell_start");
        var output = process.StandardOutput.ReadToEndAsync();
        if (!process.WaitForExit(3000))
        {
            try
            {
                process.Kill();
            }
            catch (InvalidOperationException)
            {
            }
            throw new IOException("powershell_timeout");
        }

        if (process.ExitCode != 0)
        {
            throw new IOException("powershell_exit");
        }

        using var json = JsonDocument.Parse(output.GetAwaiter().GetResult());
        var values = json.RootElement.ValueKind == JsonValueKind.Array
            ? json.RootElement.EnumerateArray().ToArray()
            : new[] { json.RootElement };
        return values.Where(item => item.ValueKind == JsonValueKind.Object)
            .Select(item => new XboxRegisteredPackage(
                Value(item, "Name"), Value(item, "InstallLocation"), Flag(item, "IsFramework"), Flag(item, "IsResourcePackage")))
            .ToArray();
    }

    private static string Value(JsonElement item, string key) => item.TryGetProperty(key, out var value) && value.ValueKind == JsonValueKind.String ? value.GetString() ?? "" : "";
    private static bool Flag(JsonElement item, string key) => item.TryGetProperty(key, out var value) && value.ValueKind == JsonValueKind.True;
}
