using System.Security.Cryptography;
using PanelDeControl.Core.Themes;
using PanelDeControl.Hardware.Themes;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

/// <summary>What happens on the device to an early build when its owner stops paying or gets the money back.</summary>
public sealed partial class ThemeChannelServiceTests
{
    private const string OnlyId = "early-only";

    private readonly Clock clock = new();

    private string OnlyName => ChannelContract.Product(list, OnlyId)["cssLoaderName"]!.GetValue<string>();

    [Fact]
    public async Task PaidAMonthAndLeftKeepsTheBuildAndCanInstallItAgainWithoutAConnection()
    {
        var service = await WithFirstBuild();
        await Told(service, "none", "keeps", "0.1.0", new[] { "0.1.0" });
        Assert.Equal((null, "0.1.0", true), Held(service));

        connect.Refusal = "no_access";
        await Assert.ThrowsAsync<ConnectException>(() => service.InstallAsync(OnlyId, "0.2.0", default));
        service.Uninstall(OnlyName);
        pages.Releases = null;
        connect.Downloads.Clear();
        await service.InstallAsync(OnlyId, "0.1.0", default);
        service.SetEnabled(OnlyName, true);
        Assert.Equal((null, "0.1.0", true), Held(service));
        Assert.Empty(connect.Downloads);
    }

    [Fact]
    public async Task AKeptBuildThatNeedsANewerPanelIsRefusedAlsoWithoutAConnection()
    {
        var service = await WithFirstBuild();
        await Told(service, "none", "keeps", "0.1.0", new[] { "0.1.0" });
        service.Uninstall(OnlyName);
        pages.Releases = null;
        panelVersion = "0.0.1.0";

        var refusal = await Assert.ThrowsAsync<ThemeInstallException>(() => service.InstallAsync(OnlyId, "0.1.0", default));

        Assert.Equal("incompatible_panel", refusal.Code);
    }

    [Fact]
    public async Task ADamagedCopyIsAskedForAgain()
    {
        var service = await WithFirstBuild();
        await Told(service, "none", "keeps", "0.1.0", new[] { "0.1.0" });
        await File.WriteAllTextAsync(Path.Combine(root, "copies", OnlyId, "0.1.0.zip"), "bad");
        connect.Downloads.Clear();
        await service.InstallAsync(OnlyId, "0.1.0", default);
        Assert.Equal(new[] { "early-only 0.1.0 any" }, connect.Downloads);
    }

    [Fact]
    public async Task MoneyBackTurnsItOffAndLeavesNoCopy()
    {
        var service = await WithFirstBuild();
        await Told(service, "none", "stops", null, lost: new[] { "0.1.0" });

        Assert.Equal(("no_access", null, false), Held(service));
        Assert.Empty(Directory.GetFiles(Path.Combine(root, "copies"), "*.zip", SearchOption.AllDirectories));
        await Refused("no_access", () => Task.Run(() => service.SetEnabled(OnlyName, true)));

        await Told(service, "granted", "while_linked", "0.1.0");
        service.SetEnabled(OnlyName, true);
        Assert.Equal((null, "0.1.0", true), Held(service));
    }

    [Fact]
    public async Task WhatWasDownloadedWithTheMoneyBackGoesAndThePaidOneReturns()
    {
        var service = await WithFirstBuild();
        await service.InstallAsync(OnlyId, "0.2.0", default);
        await Told(service, "none", "keeps", "0.1.0", new[] { "0.1.0" }, new[] { "0.2.0" });
        Assert.Equal(("no_access", "0.1.0", false), Held(service));

        await service.InstallAsync(OnlyId, "0.1.0", default);
        service.SetEnabled(OnlyName, true);
        Assert.Equal((null, "0.1.0", true), Held(service));
    }

    [Theory]
    [InlineData("unverified", null)]
    [InlineData("relink", null)]
    [InlineData("none", null)]
    [InlineData("granted", "offline")]
    public async Task NothingIsTurnedOffWhenConnectCannotTell(string access, string? refusal)
    {
        var service = await WithFirstBuild();
        connect.Refusal = refusal;
        await Told(service, access, "unknown", null);
        Assert.Equal((null, "0.1.0", true), Held(service));
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task UnlinkingInTheFirstMonthTurnsItOffUntilLinkedAgain(bool here)
    {
        var service = await WithFirstBuild();
        if (here)
        {
            await service.UnlinkAsync(default);
            service.TurnOffHeld();
        }
        else
        {
            connect.Refusal = "unlinked";
            await Review(service);
        }

        Assert.Equal(("unlinked", null, false), Held(service));
    }

    [Fact]
    public async Task UnlinkingTakesTheBuildOfTheMonthStillRunningAndLeavesThePaidOne()
    {
        var service = await WithFirstBuild();
        await Told(service, "granted", "keeps", "0.1.0", new[] { "0.1.0" });
        await service.InstallAsync(OnlyId, "0.2.0", default);
        await Told(service, "granted", "keeps", "0.2.0", new[] { "0.1.0" });
        Assert.Equal((null, "0.2.0", true), Held(service));

        await service.UnlinkAsync(default);
        service.TurnOffHeld();
        Assert.Equal(("unlinked", "0.1.0", false), Held(service));
        pages.Releases = null;
        await service.InstallAsync(OnlyId, "0.1.0", default);
        Assert.Null(Held(service).Hold);
    }

    [Fact]
    public async Task ADownloadOfSomebodyWhoAlreadyPaidAMonthAlsoNeedsTheLink()
    {
        connect.Answer = new ThemeAccessAnswer("granted", "keeps", null, Array.Empty<string>(), Array.Empty<string>());
        var service = Service();
        var later = await WithFirstBuild(service);
        await later.Channels!.AccessAsync(OnlyId, default);
        await later.InstallAsync(OnlyId, "0.2.0", default);
        await later.UnlinkAsync(default);
        Assert.Equal(("unlinked", null, false), Held(later));
    }

    [Fact]
    public async Task LinkingAnotherAccountDoesNotTakeWhatWasTheirs()
    {
        var service = await WithFirstBuild();
        await Told(service, "none", "keeps", "0.1.0", new[] { "0.1.0" });
        await Told(service, "none", "stops", null);
        Assert.Equal((null, "0.1.0", true), Held(service));
        await Told(service, "none", "stops", null, lost: new[] { "0.1.0" });
        Assert.Equal(("no_access", null, false), Held(service));
    }

    [Theory]
    [InlineData("none", "stops", "no_access")]
    [InlineData("none", "keeps", "no_access")]
    [InlineData("granted", "while_linked", null)]
    [InlineData("unverified", "unknown", null)]
    public async Task ACopyOfSomebodyElsesIsOnOnlyForWhoMayHaveIt(string access, string installed, string? hold)
    {
        var service = await WithFirstBuild();
        File.Delete(Path.Combine(root, "keeps.json"));
        Assert.Null(Held(service).Hold);

        await Told(service, access, installed, null);
        Assert.Equal((hold, hold is null), (Held(service).Hold, Held(service).Enabled));
    }

    [Fact]
    public async Task ACopyOfSomebodyElsesNeedsTheLink()
    {
        var service = await WithFirstBuild();
        await connect.UnlinkAsync(default);
        File.Delete(Path.Combine(root, "keeps.json"));
        await Review(service);
        Assert.Equal(("unlinked", null, false), Held(service));
    }

    [Fact]
    public async Task AThemeWithAStableVersionIsNeverTurnedOff()
    {
        var service = Service();
        await service.RefreshCatalogAsync(true, default);
        service.Channels!.Choose(Id, "early");
        await service.InstallAsync(Id, "1.1.0", default);
        service.SetEnabled(Name, true);
        connect.Answer = new ThemeAccessAnswer("none", "stops", null, Array.Empty<string>(), new[] { "1.1.0" });
        await service.Channels.AccessAsync(Id, default);
        await service.UnlinkAsync(default);
        service.TurnOffHeld();

        Assert.True(Entry(service).Enabled);
        Assert.Null(Entry(service).Channel!.Hold);
    }

    [Fact]
    public async Task AsksAFewTimesADay()
    {
        var service = await WithFirstBuild();
        await Told(service, "none", "keeps", "0.1.0", new[] { "0.1.0" });
        var asked = connect.Asked;
        await service.Channels!.ReviewAsync(_ => "0.1.0", default);
        Assert.Equal(asked, connect.Asked);
        clock.Now += TimeSpan.FromHours(7);
        await service.Channels.ReviewAsync(_ => "0.1.0", default);
        Assert.Equal(asked + 1, connect.Asked);
    }

    /// <summary>Downloaded and on, and then a newer build is published.</summary>
    private async Task<ThemeService> WithFirstBuild(ThemeService? given = null)
    {
        foreach (var release in ChannelContract.Product(list, OnlyId)["releases"]!.AsArray())
        {
            var version = release!["version"]!.GetValue<string>();
            var archive = Package(version, OnlyId, OnlyName);
            release["artifacts"]!["any"]!["size"] = archive.Length;
            release["artifacts"]!["any"]!["sha256"] = Convert.ToHexString(SHA256.HashData(archive)).ToLowerInvariant();
            connect.Archives[version] = archive;
        }

        var service = given ?? Service();
        await PublishOnly(service, "0.1.0");
        await service.InstallAsync(OnlyId, "0.1.0", default);
        service.SetEnabled(OnlyName, true);
        await PublishOnly(service, "0.2.0");
        return service;
    }

    private async Task PublishOnly(ThemeService service, string version)
    {
        ChannelContract.Product(list, OnlyId)["channels"]!["early"] = version;
        list["revision"] = list["revision"]!.GetValue<int>() + 1;
        pages.Releases = ChannelContract.Sign(list);
        await service.RefreshCatalogAsync(true, default);
    }

    private Task Told(ThemeService service, string access, string installed, string? version, string[]? theirs = null, string[]? lost = null)
    {
        connect.Answer = new ThemeAccessAnswer(access, installed, version, theirs ?? Array.Empty<string>(), lost ?? Array.Empty<string>());
        return Review(service);
    }

    private async Task Review(ThemeService service)
    {
        clock.Now += TimeSpan.FromHours(7);
        await service.Channels!.ReviewAsync(name => service.Library().Themes.FirstOrDefault(theme => theme.Name == name)?.Manifest.Version, default);
        service.TurnOffHeld();
    }

    private (string? Hold, string? Kept, bool Enabled) Held(ThemeService service)
    {
        var entry = Response(service).Themes.Single(theme => theme.Name == OnlyName);
        return (entry.Channel!.Hold, entry.Channel.KeptVersion, entry.Enabled);
    }

    private sealed class Clock : TimeProvider
    {
        public DateTimeOffset Now { get; set; } = new(2027, 1, 1, 0, 0, 0, TimeSpan.Zero);

        public override DateTimeOffset GetUtcNow() => Now;
    }
}
