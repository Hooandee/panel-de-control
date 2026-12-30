using System.Globalization;
using System.Text.Json;
using PanelDeControl.Core.FileSystem;
using PanelDeControl.Hardware.Upscalers;

namespace PanelDeControl.Hardware.Hud;

/// <summary>The person's own Steam screenshots and game art, for the editor to show behind a design.</summary>
internal sealed class HudBackgrounds(SteamGames games, Func<IReadOnlyList<string>> steamRoots, Func<string?> activeProfile)
{
    private const int ShotLimit = 24;
    private const int GameLimit = 6;
    private static readonly string[] ArtKinds = ["library_hero", "header", "library_header", "library_600x900", "library_capsule"];
    private static readonly string[] Extensions = [".jpg", ".jpeg", ".png"];
    private static readonly IReadOnlyFileSystem Files = PhysicalFileSystem.Instance;

    private volatile Dictionary<string, string> shots = new();

    private sealed record Shot(string Id, uint AppId, string Path, DateTimeOffset Modified);

    internal object Respond(JsonElement request)
    {
        var type = request.GetProperty("type").GetString();
        var requestId = request.GetProperty("requestId").GetInt32();
        if (type == "backgroundCatalog")
        {
            var installed = games.All().Where(game => !game.IsXbox).OrderByDescending(game => game.LastPlayed).ToArray();
            var newest = Screenshots().OrderByDescending(shot => shot.Modified).Take(ShotLimit).ToArray();
            shots = newest.ToDictionary(shot => shot.Id, shot => shot.Path);
            return new
            {
                type, requestId,
                shots = newest.Select(shot => new
                {
                    id = shot.Id, appid = shot.AppId, mtime = shot.Modified.ToUnixTimeSeconds(),
                    name = installed.FirstOrDefault(game => game.AppId == Text(shot.AppId))?.Name,
                }).ToArray(),
                games = installed.Where(game => Art(game.AppId).Any()).Take(GameLimit)
                    .Select(game => new { appid = uint.Parse(game.AppId, CultureInfo.InvariantCulture), name = game.Name, lastPlayed = game.LastPlayed }).ToArray(),
            };
        }

        var id = request.GetProperty("id").GetString()!;
        var width = Math.Clamp(request.GetProperty("width").GetInt32(), 160, 1280);
        var candidates = request.GetProperty("kind").GetString() == "shot"
            ? shots.TryGetValue(id, out var shot) ? ShotFiles(shot, width) : []
            : uint.TryParse(id, NumberStyles.None, CultureInfo.InvariantCulture, out _) ? Art(id) : [];
        return new { type, requestId, url = candidates.Select(path => Image(path, width)).FirstOrDefault(url => url is not null) };
    }

    private IEnumerable<Shot> Screenshots()
    {
        if (activeProfile() is not { } profile)
        {
            yield break;
        }
        foreach (var remote in steamRoots().Select(root => Path.Combine(root, "userdata", profile, "760", "remote")))
        {
            foreach (var app in Files.List(remote))
            {
                if (!uint.TryParse(app.Name, NumberStyles.None, CultureInfo.InvariantCulture, out var appId))
                {
                    continue;
                }
                var folder = Path.Combine(remote, app.Name, "screenshots");
                foreach (var file in Files.List(folder).Where(file => IsJpeg(file.Name)))
                {
                    var path = Path.Combine(folder, file.Name);
                    yield return new Shot($"{profile}/{app.Name}/{file.Name}", appId, path, File.GetLastWriteTimeUtc(path));
                }
            }
        }
    }

    private static bool IsJpeg(string name) => Path.GetExtension(name).ToLowerInvariant() is ".jpg" or ".jpeg";

    private static string Text(uint appId) => appId.ToString(CultureInfo.InvariantCulture);

    /// <summary>The person's custom art first, then what Steam cached: in the game's folder, one level below, or beside it.</summary>
    private IEnumerable<string> Art(string appId)
    {
        var profile = activeProfile();
        return steamRoots().SelectMany(root =>
        {
            var grid = Path.Combine(root, "userdata", profile ?? "0", "config", "grid");
            var cache = Path.Combine(root, "appcache", "librarycache");
            var folder = Path.Combine(cache, appId);
            var folders = Files.List(folder).Where(entry => entry.IsDirectory).Select(entry => Path.Combine(folder, entry.Name)).Prepend(folder).ToArray();
            return new[] { "_hero", "", "p" }.SelectMany(suffix => Extensions.Select(extension => Path.Combine(grid, appId + suffix + extension)))
                .Concat(ArtKinds.SelectMany(kind => Extensions.SelectMany(extension =>
                    folders.Select(parent => Path.Combine(parent, kind + extension)).Append(Path.Combine(cache, $"{appId}_{kind}{extension}")))));
        }).Where(File.Exists);
    }

    private static string[] ShotFiles(string path, int width) => width <= 320
        ? [Path.Combine(Path.GetDirectoryName(path)!, "thumbnails", Path.GetFileName(path)), path]
        : [path];

    private static string? Image(string path, int width) =>
        CoverFiles.Read(Files, path) is { } source &&
        (CoverImages.Scale(source, width) ?? CoverImages.Scale(source, Math.Min(width, 640))) is { } scaled
            ? $"data:{scaled.Mime};base64,{Convert.ToBase64String(scaled.Data)}" : null;
}
