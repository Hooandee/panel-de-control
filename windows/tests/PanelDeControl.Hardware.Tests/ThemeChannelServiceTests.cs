using System.IO.Compression;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;
using PanelDeControl.Core.Themes;
using PanelDeControl.Hardware.Themes;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class ThemeChannelServiceTests : IDisposable
{
    private const string Id = "both-channels";
    private const string Name = "Both-Channels";

    private readonly string root = Directory.CreateTempSubdirectory("pdc-theme-channels-").FullName;
    private readonly Pages pages = new();
    private readonly Connect connect = new();
    private readonly JsonObject list = ChannelContract.Read("releases");
    private string panelVersion = "0.120.0.0";

    public ThemeChannelServiceTests()
    {
        foreach (var release in ChannelContract.Product(list, Id)["releases"]!.AsArray())
        {
            var version = release!["version"]!.GetValue<string>();
            var archive = Package(version);
            release["artifacts"]!["any"]!["size"] = archive.Length;
            release["artifacts"]!["any"]!["sha256"] = Convert.ToHexString(SHA256.HashData(archive)).ToLowerInvariant();
            pages.Archives[version] = connect.Archives[version] = archive;
        }

        pages.Releases = ChannelContract.Sign(list);
    }

    public void Dispose() => Directory.Delete(root, recursive: true);

    [Fact]
    public async Task AThemeGoesToEarlyAndBack()
    {
        var service = Service();
        await service.RefreshCatalogAsync(true, default);
        Assert.Equal(("stable", "install", "1.0.0", false), Offered(service));
        await service.InstallAsync(Id, "1.0.0", default);
        service.SetEnabled(Name, true);
        Assert.Equal(("stable", "none", null, false), Offered(service));

        service.Channels!.Choose(Id, "early");
        Assert.Equal(("early", "update", "1.1.0", true), Offered(service));
        await service.InstallAsync(Id, "1.1.0", default);
        Assert.Equal(("early", "none", null, false), Offered(service));
        Assert.Equal(new[] { "both-channels 1.1.0 any" }, connect.Downloads);

        service.Channels.Choose(Id, "stable");
        Assert.Equal(("stable", "return", "1.0.0", false), Offered(service));
        await service.InstallAsync(Id, "1.0.0", default);

        Assert.Equal("1.0.0", Entry(service).InstalledVersion);
        Assert.True(Entry(service).Enabled);
        Assert.Single(connect.Downloads);
    }

    [Fact]
    public async Task LosingAccessKeepsWhatIsInstalled()
    {
        var service = Service();
        await service.RefreshCatalogAsync(true, default);
        await service.InstallAsync(Id, "1.0.0", default);
        service.Channels!.Choose(Id, "early");
        connect.Refusal = "no_access";

        var refusal = await Assert.ThrowsAsync<ConnectException>(() => service.InstallAsync(Id, "1.1.0", default));

        Assert.Equal("no_access", refusal.Code);
        Assert.Equal("1.0.0", Entry(service).InstalledVersion);
    }

    [Fact]
    public async Task InstallsOnlyWhatTheChannelOffersRightNow()
    {
        var service = Service();
        await service.RefreshCatalogAsync(true, default);

        await Refused("publication_changed", () => service.InstallAsync(Id, "1.1.0", default));
        await Refused("unknown_theme", () => service.InstallAsync("nobody", "1.0.0", default));
        pages.Releases = null;
        await Refused("catalog_unavailable", () => service.InstallAsync(Id, "1.0.0", default));
        pages.Releases = ChannelContract.Bytes(list);
        await Refused("catalog_invalid", () => service.InstallAsync(Id, "1.0.0", default));

        Assert.Equal(("stable", "install", "1.0.0", false), Offered(service));
        Assert.Empty(service.Library().Themes);
        Assert.Empty(connect.Downloads);
    }

    [Fact]
    public async Task AListNobodySignedLeavesTheStableCatalogInCharge()
    {
        pages.Releases = ChannelContract.Bytes(list);
        var service = Service();
        await service.RefreshCatalogAsync(true, default);

        Assert.Null(service.Channels!.Theme(Id));
        Assert.Null(Entry(service).Channel);
        Assert.Equal("1.0.0", Entry(service).PublishedVersion);
        await service.InstallAsync(Id, "1.0.0", default);
        Assert.Equal("1.0.0", Entry(service).InstalledVersion);
    }

    [Fact]
    public async Task WhatTheSignedListDoesNotNameKeepsComingFromTheCatalog()
    {
        list["products"]!.AsArray().Remove(ChannelContract.Product(list, Id));
        pages.Releases = ChannelContract.Sign(list);
        var service = Service();
        await service.RefreshCatalogAsync(true, default);

        Assert.Null(Entry(service).Channel);
        Assert.Equal("1.0.0", Entry(service).PublishedVersion);
        await service.InstallAsync(Id, "1.0.0", default);
        Assert.Equal("1.0.0", Entry(service).InstalledVersion);
    }

    [Fact]
    public async Task AnOlderPanelIsToldToUpdate()
    {
        panelVersion = "0.119.9.0";
        var service = Service();
        await service.RefreshCatalogAsync(true, default);

        Assert.Equal("needs_panel", Offered(service).Action);
        await Refused("incompatible_panel", () => service.InstallAsync(Id, "1.0.0", default));
    }

    [Fact]
    public async Task TheLinkSecretStaysInTheCompanion()
    {
        var channels = Service().Channels!;
        var link = await channels.StartLinkAsync(default);

        Assert.DoesNotContain("device-secret", string.Join("|", link.UserCode, link.Url, link));
        Assert.False(await channels.FinishLinkAsync(default));
        Assert.True(await channels.FinishLinkAsync(default));
        Assert.Equal("expired", (await Assert.ThrowsAsync<ConnectException>(() => channels.FinishLinkAsync(default))).Code);
    }

    [Fact]
    public void TheQrIsSquareWithItsQuietZone()
    {
        var rows = QrCode.Rows("https://connect.hooandee.dev/link?code=BCDFGHJK");

        Assert.All(rows, row => Assert.Equal(rows.Length, row.Length));
        Assert.All(rows.Take(4), row => Assert.DoesNotContain('1', row));
        Assert.Equal("00001111111", rows[4][..11]);
    }

    private static async Task Refused(string code, Func<Task> install) =>
        Assert.Equal(code, (await Assert.ThrowsAsync<ThemeInstallException>(install)).Code);

    private static (string Channel, string Action, string? Version, bool NeedsAccess) Offered(ThemeService service)
    {
        var channel = Entry(service).Channel!;
        return (channel.Current, channel.Action, channel.Version, channel.NeedsAccess);
    }

    private static ThemeEntry Entry(ThemeService service)
    {
        var response = ThemesResponseBuilder.Build(
            service.Catalog, service.Library(), service.Settings(), ThemeEngineStatus.Initial, channels: service.Channels);
        return ThemesWireCodec.DeserializeResponse(ThemesWireCodec.SerializeResponse(response)).Themes.Single(theme => theme.Name == Name);
    }

    private ThemeService Service() => new(
        Path.Combine(root, "library"),
        pages,
        new NoSteam(),
        Path.Combine(root, "imports"),
        new ThemeChannelService(
            pages,
            connect,
            new ChannelChoices(Path.Combine(root, "channels.json")),
            new NewestReleaseList(Path.Combine(root, "releases.json"), ChannelContract.Keys),
            () => panelVersion,
            () => "ROG Ally"));

    private static byte[] Package(string version)
    {
        using var buffer = new MemoryStream();
        using (var zip = new ZipArchive(buffer, ZipArchiveMode.Create, leaveOpen: true))
        {
            foreach (var (path, content) in new[]
            {
                ("theme.json", $$$"""{"name":"{{{Name}}}","version":"{{{version}}}","inject":{"tokens.css":["bigpicture"]}}"""),
                ("panel-theme.json", $$$"""{"schemaVersion":2,"catalogId":"{{{Id}}}"}"""),
                ("tokens.css", ":root{--x:1}"),
            })
            {
                using var writer = new StreamWriter(zip.CreateEntry($"{Name}/{path}").Open());
                writer.Write(content);
            }
        }

        return buffer.ToArray();
    }

    private sealed class Pages : IThemeCatalogSource
    {
        public Dictionary<string, byte[]> Archives { get; } = new();

        public byte[]? Releases { get; set; }

        public Task<byte[]> CatalogAsync(CancellationToken cancellationToken)
        {
            var archive = Archives["1.0.0"];
            return Task.FromResult(Encoding.UTF8.GetBytes($$$"""
                {"schemaVersion":1,"themes":[{"schemaVersion":1,"catalogId":"{{{Id}}}","cssLoaderName":"{{{Name}}}","version":"1.0.0",
                "author":"Hooandee","displayName":{"en":"Both"},"description":{"en":"Both"},"artifact":{
                "url":"{{{ThemeCatalog.ArtifactUrl(Id, "1.0.0")}}}","size":{{{archive.Length}}},"sha256":"{{{Convert.ToHexString(SHA256.HashData(archive)).ToLowerInvariant()}}}"}}]}
                """));
        }

        public Task<byte[]> EarlyCatalogAsync(CancellationToken cancellationToken) => throw new HttpRequestException("offline");

        public Task<byte[]> ReleasesAsync(CancellationToken cancellationToken) =>
            Releases is null ? throw new HttpRequestException("offline") : Task.FromResult(Releases);

        public Task<byte[]> ArtifactAsync(ThemeRelease release, CancellationToken cancellationToken) => Task.FromResult(Archives[release.Version]);
    }

    private sealed class Connect : IConnectClient
    {
        private readonly Queue<bool> answers = new(new[] { false, true });

        public Dictionary<string, byte[]> Archives { get; } = new();

        public List<string> Downloads { get; } = new();

        public string? Refusal { get; set; }

        public bool Linked => true;

        public Task<ConnectLinkCode> StartLinkAsync(string deviceName, CancellationToken cancellationToken) =>
            Task.FromResult(new ConnectLinkCode("BCDF-GHJK", "https://connect.test/link", 600, 3, "device-secret"));

        public Task<bool> FinishLinkAsync(ConnectLinkCode link, CancellationToken cancellationToken) => Task.FromResult(answers.Dequeue());

        public Task<string> AccessAsync(string product, CancellationToken cancellationToken) => Task.FromResult("granted");

        public Task<byte[]> DownloadAsync(string product, string version, string platform, ReleaseArtifact artifact, CancellationToken cancellationToken)
        {
            if (Refusal is not null)
            {
                throw new ConnectException(Refusal);
            }

            Downloads.Add($"{product} {version} {platform}");
            return Task.FromResult(Archives[version]);
        }

        public Task UnlinkAsync(CancellationToken cancellationToken) => Task.CompletedTask;

        public Task ClosePendingAsync(CancellationToken cancellationToken) => Task.CompletedTask;
    }

    private sealed class NoSteam : ISteamInstallation
    {
        public string? SteamPath => null;

        public bool DebuggingEnabled => false;

        public bool BetaClient => false;

        public bool IsRunning => false;

        public void EnableDebugging()
        {
        }

        public Task RestartInBigPictureAsync(CancellationToken cancellationToken) => Task.CompletedTask;
    }
}
