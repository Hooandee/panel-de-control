using PanelDeControl.Core.Themes;
using Xunit;

namespace PanelDeControl.Core.Tests;

public sealed class ThemesChannelRequestTests
{
    [Fact]
    public void EveryChannelRequestSurvivesThePipe()
    {
        foreach (var request in new[]
        {
            ThemesRequest.SetChannel("a-theme", ThemeChannel.Early), ThemesRequest.CheckAccess("a-theme"),
            ThemesRequest.StartLink(), ThemesRequest.CheckLink(), ThemesRequest.CancelLink(ThemesLinkEnd.Gone), ThemesRequest.Unlink(),
        })
        {
            var read = ThemesWireCodec.DeserializeRequest(ThemesWireCodec.SerializeRequest(request));
            Assert.Equal((request.Operation, request.CatalogId, request.Value), (read.Operation, read.CatalogId, read.Value));
        }
    }

    [Fact]
    public void OnlyKnownChannelsAreAccepted() =>
        Assert.Throws<InvalidDataException>(() => ThemesWireCodec.SerializeRequest(ThemesRequest.SetChannel("a-theme", "beta")));

    [Fact]
    public void OnlyKnownEndsOfALinkAreAccepted() =>
        Assert.Throws<InvalidDataException>(() => ThemesWireCodec.SerializeRequest(ThemesRequest.CancelLink("bored")));

    [Theory]
    [InlineData("1.1.0", "1.0.0", true)]
    [InlineData("1.0.0", "1.0.0", false)]
    [InlineData("0.9.0", "1.0.0", false)]
    [InlineData("1.1.0", null, false)]
    [InlineData(null, "1.0.0", false)]
    public void ReturningToStableIsAskedOnlyWhenItMeansAnOlderVersion(string? installed, string? stable, bool expected) =>
        Assert.Equal(expected, new ThemeEntry { InstalledVersion = installed, Channel = new ThemeChannel { StableVersion = stable } }.NewerThanStable);
}
