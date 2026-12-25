using System.Linq;
using PanelDeControl.Core.Updates;
using Xunit;

namespace PanelDeControl.Core.Tests;

public sealed class ReleaseNotesTests
{
    private const string Body =
        "### Novedades\r\n\r\n- Llega el **HUD v2**.\r\n- Ver [la guía](https://example.com).\r\n\r\n" +
        "### What's new\n\n- HUD v2 is here.\n\n" +
        "### Neuigkeiten\n\n- Das HUD v2 ist da.\n\n" +
        "### Nouveautés\n\n- Voici le HUD v2.\n\n" +
        "### 新内容\n\n- HUD v2 来了。\n";

    [Theory]
    [InlineData("es-ES", "es")]
    [InlineData("en-GB", "en")]
    [InlineData("pt-PT", "pt-BR")]
    [InlineData("fr-CA", "fr")]
    [InlineData("zh-CN", "zh-CN")]
    [InlineData("zh-Hans-CN", "zh-CN")]
    [InlineData("zh_CN", "zh-CN")]
    [InlineData("zh", "zh-CN")]
    [InlineData("zh-TW", null)]
    [InlineData("zh-Hant-HK", null)]
    [InlineData("ja-JP", null)]
    [InlineData(null, null)]
    public void MapsTheSystemLanguage(string? tag, string? expected)
    {
        Assert.Equal(expected, ReleaseNotes.LanguageFor(tag));
    }

    [Fact]
    public void ShowsSimplifiedChineseNotesWithoutFallingBackToEnglish()
    {
        var section = Assert.Single(ReleaseNotes.ForLanguage(Body, "zh-CN"));

        Assert.Null(section.Heading);
        Assert.Equal("HUD v2 来了。", section.Lines.Single().Text);
    }

    [Fact]
    public void ShowsOnlyTheSystemLanguageAsPlainText()
    {
        var section = Assert.Single(ReleaseNotes.ForLanguage(Body, "es"));

        Assert.Null(section.Heading);
        Assert.Equal(new[] { "Llega el HUD v2.", "Ver la guía." }, section.Lines.Select(line => line.Text));
        Assert.All(section.Lines, line => Assert.True(line.Bullet));
    }

    [Fact]
    public void AnUnknownLanguageGetsSpanishAndEnglishWithTheirHeadings()
    {
        var sections = ReleaseNotes.ForLanguage(Body, null);

        Assert.Equal(new[] { "Novedades", "What's new" }, sections.Select(section => section.Heading));
        Assert.Equal("HUD v2 is here.", sections[1].Lines.Single().Text);
    }

    [Fact]
    public void ALanguageMissingFromTheReleaseAlsoFallsBackToSpanishAndEnglish()
    {
        Assert.Equal(2, ReleaseNotes.ForLanguage(Body, "it").Count);
    }

    [Fact]
    public void NotesWithoutLanguageSectionsAreShownWhole()
    {
        var section = Assert.Single(ReleaseNotes.ForLanguage("## v1.0.0\n- First\nPlain line", "de"));

        Assert.Equal(new[] { "First", "Plain line" }, section.Lines.Select(line => line.Text));
        Assert.Equal(new[] { true, false }, section.Lines.Select(line => line.Bullet));
    }

    [Fact]
    public void EmptyNotesHaveNoSections()
    {
        Assert.Empty(ReleaseNotes.ForLanguage(null, "es"));
    }
}
