using PanelDeControl.Hardware.Upscalers;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class PageWindowRaiserTests
{
    [Theory]
    [InlineData("\"C:\\Program Files\\Mozilla Firefox\\firefox.exe\" -osint -url \"%1\"", "firefox")]
    [InlineData("\"C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe\" --single-argument %1", "msedge")]
    [InlineData("C:\\Tools\\brave.exe %1", "brave")]
    [InlineData("", null)]
    [InlineData(null, null)]
    public void NamesTheBrowserProcessFromItsOpenCommand(string? command, string? expected) =>
        Assert.Equal(expected, PageWindowRaiser.ProcessFromCommand(command));

    [Fact]
    public void WindowsSecurityPageTargetsItsAppProcess() =>
        Assert.Equal("SecHealthUI", PageWindowRaiser.ProcessForPage(new Uri("windowsdefender://history"), () => null));

    [Fact]
    public void HttpsPageTargetsTheDefaultBrowser() =>
        Assert.Equal("firefox", PageWindowRaiser.ProcessForPage(new Uri("https://example.com/x"), () => "\"C:\\ff\\firefox.exe\" -url \"%1\""));

    [Fact]
    public void HttpsPageWithUnknownBrowserIsNotRaised() =>
        Assert.Null(PageWindowRaiser.ProcessForPage(new Uri("https://example.com/x"), () => null));
}
