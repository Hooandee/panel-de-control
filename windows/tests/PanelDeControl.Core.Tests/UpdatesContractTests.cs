using System;
using PanelDeControl.Core.Updates;
using Xunit;

namespace PanelDeControl.Core.Tests;

public sealed class UpdatesContractTests
{
    private const string Digest = "sha256:" + "AB12CD34EF56AB12CD34EF56AB12CD34EF56AB12CD34EF56AB12CD34EF56AB12";

    [Theory]
    [InlineData("panel-de-control-v0.107.0", "0.107.0")]
    [InlineData("v1.2.3", "1.2.3")]
    [InlineData("0.107.0.0", "0.107.0")]
    public void ReadsTagsAndPackageVersions(string text, string expected)
    {
        Assert.True(ReleaseVersion.TryParse(text, out var version));
        Assert.Equal(expected, version.ToString());
    }

    [Fact]
    public void ComparesVersionsNumerically()
    {
        Assert.True(ReleaseVersion.TryParse("0.107.0", out var older));
        Assert.True(ReleaseVersion.TryParse("0.108.0", out var newer));
        Assert.True(ReleaseVersion.TryParse("0.99.9", out var lower));

        Assert.True(newer.CompareTo(older) > 0);
        Assert.True(lower.CompareTo(older) < 0);
    }

    [Fact]
    public void PicksTheWindowsSetupOfTheLatestRelease()
    {
        var release = GitHubReleaseParser.Parse(Release("panel-de-control-v0.108.0", "PanelDeControl-Windows-Setup-0.108.0.exe", Digest), out var error);

        Assert.Null(error);
        Assert.NotNull(release);
        Assert.Equal("0.108.0", release!.Version.ToString());
        Assert.Equal("https://github.com/Hooandee/panel-de-control/releases/download/panel-de-control-v0.108.0/PanelDeControl-Windows-Setup-0.108.0.exe", release.AssetUrl);
        Assert.Equal(Digest.Substring(7).ToLowerInvariant(), release.Sha256);
        Assert.Equal(1234, release.AssetSize);
        Assert.Equal("https://github.com/Hooandee/panel-de-control/releases/tag/panel-de-control-v0.108.0", release.PageUrl);
        Assert.StartsWith("### Novedades", release.Notes);
    }

    [Fact]
    public void AReleaseWithoutTheInstallerYetIsNotAnUpdate()
    {
        Assert.Null(GitHubReleaseParser.Parse(Release("panel-de-control-v0.108.0", "Panel de Control.zip", Digest), out var error));
        Assert.Equal("update_no_installer", error);
    }

    [Fact]
    public void AnInstallerWithoutDigestCannotBeVerified()
    {
        Assert.Null(GitHubReleaseParser.Parse(Release("panel-de-control-v0.108.0", "PanelDeControl-Windows-Setup-0.108.0.exe", null), out var error));
        Assert.Equal("update_no_digest", error);
    }

    [Fact]
    public void RejectsDownloadsOutsideTheRepository()
    {
        var json = Release("panel-de-control-v0.108.0", "PanelDeControl-Windows-Setup-0.108.0.exe", Digest)
            .Replace("https://github.com/Hooandee/panel-de-control/releases/download/", "https://example.com/");

        Assert.Null(GitHubReleaseParser.Parse(json, out var error));
        Assert.Equal("update_no_installer", error);
    }

    [Theory]
    [InlineData("{}")]
    [InlineData("not json")]
    [InlineData("{\"tag_name\":\"latest\"}")]
    public void UnreadableReleasesHaveNoVersion(string json)
    {
        Assert.Null(GitHubReleaseParser.Parse(json, out var error));
        Assert.Equal("update_no_version", error);
    }

    [Fact]
    public void ChecksOnceADay()
    {
        var now = new DateTimeOffset(2026, 12, 10, 12, 0, 0, TimeSpan.Zero);

        Assert.True(UpdateSchedule.IsDue(null, now));
        Assert.False(UpdateSchedule.IsDue(now.AddHours(-23), now));
        Assert.True(UpdateSchedule.IsDue(now.AddHours(-24), now));
        Assert.True(UpdateSchedule.IsDue(now.AddHours(2), now));
    }

    [Fact]
    public void RoundTripsRequestsAndResponses()
    {
        var request = UpdateWireCodec.DeserializeRequest(UpdateWireCodec.SerializeRequest(new UpdateRequest(UpdateCommand.SetAuto, false)));
        Assert.Equal(UpdateCommand.SetAuto, request.Command);
        Assert.False(request.Auto);

        var response = UpdateWireCodec.DeserializeResponse(UpdateWireCodec.SerializeResponse(
            new UpdateResponse(UpdatePhase.Available, "0.107.0", "0.108.0", "https://github.com/x", true, "2026-12-10T12:00:00.0000000+00:00", 0, null, null)));
        Assert.Equal(UpdatePhase.Available, response.Phase);
        Assert.Equal("0.108.0", response.Latest);
        Assert.True(response.Auto);
    }

    [Fact]
    public void SetAutoNeedsItsValue()
    {
        Assert.Throws<System.IO.InvalidDataException>(() => UpdateWireCodec.DeserializeRequest("{\"command\":3}"));
    }

    private static string Release(string tag, string assetName, string? digest) =>
        "{\"tag_name\":\"" + tag + "\",\"draft\":false,\"prerelease\":false," +
        "\"html_url\":\"https://github.com/Hooandee/panel-de-control/releases/tag/" + tag + "\"," +
        "\"published_at\":\"2026-12-10T10:00:00Z\",\"body\":\"### Novedades\\n- algo\"," +
        "\"assets\":[{\"name\":\"" + assetName + "\",\"size\":1234," +
        (digest is null ? "\"digest\":null," : "\"digest\":\"" + digest + "\",") +
        "\"browser_download_url\":\"https://github.com/Hooandee/panel-de-control/releases/download/" + tag + "/" + assetName + "\"}]}";
}
