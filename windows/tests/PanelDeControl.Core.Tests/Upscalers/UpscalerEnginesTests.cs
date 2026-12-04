using PanelDeControl.Core.Upscalers;
using Xunit;

namespace PanelDeControl.Core.Tests.Upscalers;

public sealed class UpscalerEnginesTests
{
    [Fact]
    public void EnginesFollowTheDropdownOrderAndSkipTheOnesWithoutBuilds()
    {
        Assert.Equal(new[] { "optiscaler", "dll", "helixsr" }, UpscalerEngines.Available(Builds()));
        Assert.Equal(new[] { "optiscaler" }, UpscalerEngines.Available(new[] { Build("a") }));
        Assert.Equal(new[] { "dll", "helixsr" }, UpscalerEngines.Available(Builds().Where(build => build.Engine is not null)));
        Assert.Empty(UpscalerEngines.Available(Array.Empty<UpscalerBuildEntry>()));
    }

    [Fact]
    public void EachEngineListsOnlyItsOwnBuilds()
    {
        var builds = Builds();

        Assert.Equal(new[] { "opti-a", "opti-b" }, UpscalerEngines.BuildsOf(builds, "optiscaler").Select(build => build.Id));
        Assert.Equal(new[] { "dll-a" }, UpscalerEngines.BuildsOf(builds, "dll").Select(build => build.Id));
        Assert.Equal(new[] { "hlx" }, UpscalerEngines.BuildsOf(builds, "helixsr").Select(build => build.Id));
    }

    [Fact]
    public void TheCurrentEngineIsTheOneOfTheBuildTheGameIsOn()
    {
        var detail = Detail();

        Assert.Equal("dll", UpscalerEngines.Current(detail, "dll-a"));
        Assert.Equal("optiscaler", UpscalerEngines.Current(detail, "gone"));
        Assert.Null(UpscalerEngines.Current(new UpscalerGameDetail(), null));
    }

    [Fact]
    public void ChangingEngineStartsOnItsRecommendedBuild()
    {
        var detail = Detail();
        detail.Preferred = "opti-b";

        Assert.Equal(("opti-b", "full"), UpscalerEngines.Recommended(detail, "optiscaler", null));
        Assert.Equal(("dll-a", null), UpscalerEngines.Recommended(detail, "dll", null));
        Assert.Equal(("hlx", null), UpscalerEngines.Recommended(detail, "helixsr", null));
        Assert.Null(UpscalerEngines.Recommended(new UpscalerGameDetail(), "dll", null));
    }

    [Fact]
    public void TheTestedBuildAndModelBeatTheRecommendedOne()
    {
        var detail = Detail();
        detail.Preferred = "opti-b";
        var tested = new TestedDefault("opti-a", "lite", "optiscaler");

        Assert.Equal(("opti-a", "lite"), UpscalerEngines.Recommended(detail, "optiscaler", tested));
        Assert.Equal(("dll-a", null), UpscalerEngines.Recommended(detail, "dll", tested));
    }

    [Fact]
    public void AnEngineWithoutARecommendationStartsOnItsFirstSupportedBuild()
    {
        var detail = Detail();
        detail.Preferred = "opti-a";
        detail.Builds = new[] { Build("dll-x", "dll", supported: false), Build("dll-y", "dll") };

        Assert.Equal(("dll-y", null), UpscalerEngines.Recommended(detail, "dll", null));
    }

    [Fact]
    public void ExplicitlyManualGamesRequireAChoiceEvenAfterChangingEngine()
    {
        var detail = Detail();
        detail.Preferred = string.Empty;
        var tested = new TestedDefault("opti-a", "lite", "optiscaler");

        Assert.Null(TestedDefaults.OpenBuild(detail, null, tested));
        Assert.Null(UpscalerEngines.Recommended(detail, "dll", tested));
        Assert.Equal("dll-a", TestedDefaults.OpenBuild(detail, "dll-a", tested));
        detail.Install = new UpscalerInstallEntry { Build = "opti-b", Status = UpscalerGameStates.Installed };
        Assert.Equal("opti-b", TestedDefaults.OpenBuild(detail, null, tested));
    }

    private static UpscalerGameDetail Detail() => new() { Builds = Builds(), Preferred = "opti-a" };

    private static UpscalerBuildEntry[] Builds() => new[]
    {
        Build("opti-a", null, true, "lite", "full"),
        Build("dll-a", "dll"),
        Build("opti-b", null, true, "full"),
        Build("hlx", "helixsr"),
    };

    private static UpscalerBuildEntry Build(string id, string? engine = null, bool supported = true, params string[] models) =>
        new() { Id = id, Engine = engine, Supported = supported, Models = models };
}
