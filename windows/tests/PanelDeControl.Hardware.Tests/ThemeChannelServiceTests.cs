using System.IO.Compression;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;
using PanelDeControl.Core.Themes;
using PanelDeControl.Hardware.Themes;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed partial class ThemeChannelServiceTests : IDisposable
{
    private const string Id = "both-channels";
    private const string Name = "Both-Channels";

    private readonly string root = Directory.CreateTempSubdirectory("pdc-theme-channels-").FullName;
    private readonly Pages pages = new();
    private readonly Connect connect = new();
    private readonly JsonObject list = ChannelContract.Read("releases");
    private string? panelVersion = "0.120.0.0";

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
    public async Task AThemeThatOnlyTheSignedListNamesIsListed()
    {
        var service = Service();
        await service.RefreshCatalogAsync(true, default);
        var product = ChannelContract.Product(list, "early-only");

        var entry = Response(service).Themes.Single(theme => theme.CatalogId == "early-only");

        Assert.Equal(product["cssLoaderName"]!.GetValue<string>(), entry.Name);
        Assert.Contains(entry.DisplayName!, text => text.Text == product["displayName"]!["en"]!.GetValue<string>());
        Assert.Equal("0.2.0", entry.PublishedVersion);
        Assert.Equal("install", entry.Channel!.Action);
        Assert.Null(entry.Channel.StableVersion);
        Assert.True(entry.Channel.NeedsAccess);
    }

    [Theory]
    [InlineData("no_access")]
    [InlineData("unlinked")]
    public async Task WithoutEarlyWhatIsInstalledStaysAndOnlyNewEarlyBuildsAreRefused(string reason)
    {
        var service = Service();
        await service.RefreshCatalogAsync(true, default);
        service.Channels!.Choose(Id, "early");
        await service.InstallAsync(Id, "1.1.0", default);
        service.SetEnabled(Name, true);
        connect.Downloads.Clear();
        connect.Refusal = reason;
        PublishEarly("1.2.0");

        var refusal = await Assert.ThrowsAsync<ConnectException>(() => service.InstallAsync(Id, "1.2.0", default));

        Assert.Equal(reason, refusal.Code);
        Assert.Empty(connect.Downloads);
        Assert.Equal(("early", "update", "1.2.0", true), Offered(service));
        Assert.Equal("1.1.0", Entry(service).InstalledVersion);
        Assert.True(Entry(service).Enabled);

        service.Channels.Choose(Id, "stable");
        await service.InstallAsync(Id, "1.0.0", default);
        Assert.Equal("1.0.0", Entry(service).InstalledVersion);
        Assert.True(Entry(service).Enabled);
    }

    [Fact]
    public async Task TheReportTellsWhatConnectLastAnswered()
    {
        var service = Service();
        await service.RefreshCatalogAsync(true, default);
        service.Channels!.Choose(Id, "early");
        await service.InstallAsync(Id, "1.1.0", default);
        var granted = Reported(service);
        Assert.Equal(("early", "1.1.0", "granted", "a6efe63b3cb1ec9b"), (granted.Chosen, granted.Installed, granted.Access, granted.Reference));
        Assert.NotNull(granted.Confirmed);

        connect.Refusal = "unverified";
        await service.Channels.AccessAsync(Id, default);
        Assert.Equal("granted", Reported(service).Access);
        connect.Refusal = "no_access";
        await service.Channels.AccessAsync(Id, default);
        Assert.Equal("no_access", Reported(service).Access);
        await service.UnlinkAsync(default);
        Assert.Equal("unlinked", Reported(service).Access);
        Assert.Null(Response(service).Releases!.Access);
    }

    [Fact]
    public async Task AStoredListThatCannotBeReadNeverOpensTheUnsignedWay()
    {
        await Service().RefreshCatalogAsync(true, default);
        var stored = Path.Combine(root, "releases.json");
        using var held = new FileStream(stored, FileMode.Open, FileAccess.Read, FileShare.None);
        var service = Service();

        Assert.True(service.Channels!.Lists(Id));
        Assert.False(service.Channels.Accepts(Id, 1, new string('0', 64)));
        await Refused("catalog_invalid", () => service.InstallAsync(Id, "1.0.0", default));
    }

    [Fact]
    public async Task ADamagedStoredListClosesTheUnsignedWayUntilASignedOneArrives()
    {
        await File.WriteAllTextAsync(Path.Combine(root, "releases.json"), "{");
        var channels = Service().Channels!;

        Assert.True(channels.Lists("nobody"));
        Assert.False(channels.Accepts("nobody", 1, new string('0', 64)));
        await channels.RefreshAsync(true, default);
        Assert.False(channels.Lists("nobody"));
        Assert.True(channels.Lists(Id));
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
    public async Task WhoeverWasInEarlyStaysThereOnceThatBuildIsTheStableOne()
    {
        var service = Service();
        await service.RefreshCatalogAsync(true, default);
        service.Channels!.Choose(Id, ReleaseChannels.Early);
        await service.InstallAsync(Id, "1.1.0", default);
        File.Delete(Path.Combine(root, "channels.json"));
        await service.RefreshCatalogAsync(true, default);

        var product = ChannelContract.Product(list, Id);
        var promoted = product["releases"]!.AsArray().Single(build => build!["version"]!.GetValue<string>() == "1.1.0")!;
        promoted["access"] = "public";
        promoted["artifacts"]!["any"]!["url"] = ThemeCatalog.ArtifactUrl(Id, "1.1.0").AbsoluteUri;
        product["channels"]!["stable"] = "1.1.0";
        list["revision"] = list["revision"]!.GetValue<int>() + 1;
        pages.Releases = ChannelContract.Sign(list);
        await service.RefreshCatalogAsync(true, default);

        Assert.Equal("1.1.0", Entry(service).Channel!.StableVersion);
        Assert.Equal(ReleaseChannels.Early, Offered(service).Channel);
    }

    [Fact]
    public async Task APackageWithoutAVersionIsNeverTakenForANewEnoughOne()
    {
        panelVersion = null;
        var service = Service();
        await service.RefreshCatalogAsync(true, default);

        Assert.Equal("needs_panel", Offered(service).Action);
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
    public async Task HowTheWaitEndedIsToldOnce()
    {
        var channels = Service().Channels!;
        await channels.StartLinkAsync(default);
        await channels.FinishLinkAsync(default);

        Assert.Equal("cancelled after 0 s, 1 checks", channels.CancelLink("cancelled"));
        Assert.Null(channels.CancelLink("gone"));
        Assert.Equal(new[] { "cancelled" }, connect.Ended);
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

    private static ThemeEntry Entry(ThemeService service) => Response(service).Themes.Single(theme => theme.Name == Name);

    private static ThemesAccess Reported(ThemeService service) => Response(service, report: true).Releases!.Access!.Single(theme => theme.Theme == Id);

    private static ThemesResponse Response(ThemeService service, bool report = false) => ThemesWireCodec.DeserializeResponse(ThemesWireCodec.SerializeResponse(
        ThemesResponseBuilder.Build(
            service.Catalog, service.Library(), service.Settings(), ThemeEngineStatus.Initial, channels: service.Channels, report: report)));

    private void PublishEarly(string version)
    {
        var product = ChannelContract.Product(list, Id);
        var release = product["releases"]!.AsArray().Single(build => build!["access"]!.GetValue<string>() == "early")!.DeepClone();
        var archive = Package(version);
        release["version"] = version;
        release["artifacts"]!["any"]!["size"] = archive.Length;
        release["artifacts"]!["any"]!["sha256"] = Convert.ToHexString(SHA256.HashData(archive)).ToLowerInvariant();
        product["releases"]!.AsArray().Add(release);
        product["channels"]!["early"] = version;
        list["revision"] = list["revision"]!.GetValue<int>() + 1;
        pages.Releases = ChannelContract.Sign(list);
        connect.Archives[version] = archive;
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
            new ThemeAccessRecord(Path.Combine(root, "access.json")),
            new ThemeKeeps(Path.Combine(root, "keeps.json"), Path.Combine(root, "copies"), clock),
            () => panelVersion,
            () => "ROG Ally"));

    private static byte[] Package(string version, string id = Id, string name = Name)
    {
        using var buffer = new MemoryStream();
        using (var zip = new ZipArchive(buffer, ZipArchiveMode.Create, leaveOpen: true))
        {
            foreach (var (path, content) in new[]
            {
                ("theme.json", $$$"""{"name":"{{{name}}}","version":"{{{version}}}","inject":{"tokens.css":["bigpicture"]}}"""),
                ("panel-theme.json", $$$"""{"schemaVersion":2,"catalogId":"{{{id}}}"}"""),
                ("tokens.css", ":root{--x:1}"),
            })
            {
                using var writer = new StreamWriter(zip.CreateEntry($"{name}/{path}").Open());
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

        public ThemeAccessAnswer? Answer { get; set; }

        public int Asked { get; private set; }

        public bool Linked { get; private set; } = true;

        public bool Unlinked => !Linked;

        public Task<ConnectLinkCode> StartLinkAsync(string deviceName, CancellationToken cancellationToken) =>
            Task.FromResult(new ConnectLinkCode("BCDF-GHJK", "https://connect.test/link", 600, 3, "device-secret"));

        public Task<bool> FinishLinkAsync(ConnectLinkCode link, Func<bool> wanted, CancellationToken cancellationToken) => Task.FromResult(answers.Dequeue());

        public List<string> Ended { get; } = new();

        public Task EndLinkAsync(ConnectLinkCode link, string reason)
        {
            Ended.Add(reason);
            return Task.CompletedTask;
        }

        public Task<ThemeAccessAnswer> AccessAsync(string product, CancellationToken cancellationToken, Action<string?>? answered = null)
        {
            answered?.Invoke("a6efe63b3cb1ec9b");
            Asked++;
            return Refusal is "offline" or "unlinked"
                ? throw new ConnectException(Refusal)
                : Task.FromResult(Answer ?? new ThemeAccessAnswer(Refusal == "no_access" ? "none" : Refusal ?? "granted", "unknown", null, Array.Empty<string>(), Array.Empty<string>()));
        }

        public Task<byte[]> DownloadAsync(string product, string version, string platform, ReleaseArtifact artifact, CancellationToken cancellationToken, Action<string?>? answered = null)
        {
            if (Refusal is not null)
            {
                throw new ConnectException(Refusal, reference: "b6efe63b3cb1ec9b");
            }

            answered?.Invoke("a6efe63b3cb1ec9b");
            Downloads.Add($"{product} {version} {platform}");
            return Task.FromResult(Archives[version]);
        }

        public Task UnlinkAsync(CancellationToken cancellationToken)
        {
            Linked = false;
            return Task.CompletedTask;
        }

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
