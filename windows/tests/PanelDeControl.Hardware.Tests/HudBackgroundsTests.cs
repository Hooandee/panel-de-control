using System.Text.Json;
using PanelDeControl.Core.FileSystem;
using PanelDeControl.Hardware.Hud;
using PanelDeControl.Hardware.Upscalers;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class HudBackgroundsTests : IDisposable
{
    private static readonly byte[] Png = Convert.FromBase64String(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==");
    private readonly string root = Directory.CreateTempSubdirectory("pdc-hud-").FullName;

    public void Dispose() => Directory.Delete(root, recursive: true);

    [Fact]
    public void OffersTheActiveProfilesNewestShotsAndTheLastPlayedGamesWithArt()
    {
        Game(10, "Old", 100);
        Game(20, "Recent", 200);
        Game(30, "Without art", 300);
        Write("appcache/librarycache/10/header.jpg");
        Write("appcache/librarycache/20/0123/library_hero.jpg");
        Write("userdata/7/760/remote/10/screenshots/a.jpg", age: 2);
        Write("userdata/7/760/remote/10/screenshots/b.jpg", age: 1);
        Write("userdata/8/760/remote/20/screenshots/other-profile.jpg");
        var backgrounds = new HudBackgrounds(new SteamGames(PhysicalFileSystem.Instance, () => [root]), () => [root], () => "7");

        var catalog = Ask(backgrounds, new { type = "backgroundCatalog", requestId = 1 });

        Assert.Equal(["7/10/b.jpg", "7/10/a.jpg"], catalog.GetProperty("shots").EnumerateArray().Select(shot => shot.GetProperty("id").GetString()));
        Assert.Equal("Old", catalog.GetProperty("shots")[0].GetProperty("name").GetString());
        Assert.Equal([20u, 10u], catalog.GetProperty("games").EnumerateArray().Select(game => game.GetProperty("appid").GetUInt32()));
        Assert.StartsWith("data:image/", Url(backgrounds, "shot", "7/10/b.jpg"));
        Assert.StartsWith("data:image/", Url(backgrounds, "art", "20"));
        Assert.Null(Url(backgrounds, "shot", "../../secret.jpg"));
        Assert.Null(Url(backgrounds, "art", "../10"));
    }

    private static string? Url(HudBackgrounds backgrounds, string kind, string id) =>
        Ask(backgrounds, new { type = "backgroundImage", requestId = 2, kind, id, width = 320 }).GetProperty("url").GetString();

    private static JsonElement Ask(HudBackgrounds backgrounds, object request) =>
        JsonSerializer.SerializeToElement(backgrounds.Respond(JsonSerializer.SerializeToElement(request)));

    private void Game(int id, string name, int lastPlayed)
    {
        Directory.CreateDirectory(Path.Combine(root, "steamapps", "common", name));
        File.WriteAllText(Path.Combine(root, "steamapps", $"appmanifest_{id}.acf"),
            $$"""
            "AppState" { "appid" "{{id}}" "name" "{{name}}" "installdir" "{{name}}" "StateFlags" "4" "LastPlayed" "{{lastPlayed}}" }
            """);
    }

    private void Write(string path, int age = 0)
    {
        var file = Path.Combine(root, path);
        Directory.CreateDirectory(Path.GetDirectoryName(file)!);
        File.WriteAllBytes(file, Png);
        File.SetLastWriteTimeUtc(file, DateTime.UtcNow.AddMinutes(-age));
    }
}
