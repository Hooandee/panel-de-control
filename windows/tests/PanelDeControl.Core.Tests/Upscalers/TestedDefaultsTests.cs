using PanelDeControl.Core.Data;
using PanelDeControl.Core.Upscalers;
using Xunit;

namespace PanelDeControl.Core.Tests.Upscalers;

public sealed class TestedDefaultsTests
{
    private const string Beta = "fsr-4.1.2-beta";

    [Fact]
    public void TheEmbeddedTableIsTheSharedFile()
    {
        var path = Path.Combine(AppContext.BaseDirectory, "Data", "Upscalers", "tested-profiles.json");
        var shared = TestedDefaults.Parse(File.ReadAllBytes(path));
        var raw = ((DataObject)DataValue.Parse(File.ReadAllBytes(path))).Keys.OrderBy(key => key).ToArray();

        Assert.Equal(raw, shared.Keys.OrderBy(key => key).ToArray());
        foreach (var appId in raw)
        {
            var guide = TestedDefaults.Guidance(appId)!;
            Assert.Equal(shared[appId].Name, guide.Name);
            Assert.Equal(shared[appId].HasProfile, guide.HasProfile);
            Assert.Equal(shared[appId].Build, guide.Build);
            Assert.Equal(shared[appId].MenuName, guide.MenuName);
        }
    }

    [Fact]
    public void TheWindowsProfilesAreTheValidatedGames()
    {
        var games = new[] { "292030", "2679460", "1687950", "1446780", "2246340", "1174180", "1091500", "2054970", "1462040", "2909400", "2322010" };
        foreach (var appId in games)
        {
            var guide = TestedDefaults.Guidance(appId)!;
            Assert.True(guide.HasProfile);
            Assert.Equal(("nvidia", Beta, "lite"), (guide.Gpu, guide.Build, guide.Model));
        }

        Assert.Equal(("DLSS", "dlss"), (TestedDefaults.Guidance("292030")!.MenuName, TestedDefaults.Guidance("292030")!.Input));
        Assert.Equal(("AMD FSR 2", "fsr2"), (TestedDefaults.Guidance("1174180")!.MenuName, TestedDefaults.Guidance("1174180")!.Input));
        Assert.Null(TestedDefaults.Guidance("1446780")!.MenuName);
        Assert.Null(TestedDefaults.Guidance("730"));
    }

    [Fact]
    public void LinuxOnlyGamesCarryNoWindowsProfile()
    {
        Assert.False(TestedDefaults.Guidance("548430")!.HasProfile);
        Assert.Null(TestedDefaults.For(Detail("548430"), "rdna2"));
    }

    [Fact]
    public void TheProfileGpuDecidesTheStar()
    {
        var star = TestedDefaults.For(Detail("292030"), "nvidia");

        Assert.Equal((Beta, "lite", "optiscaler"), (star!.Build, star.Model, star.Engine));
        Assert.Null(TestedDefaults.For(Detail("292030"), "rdna4"));
        Assert.Null(TestedDefaults.For(Detail("292030"), "unknown"));
    }

    [Fact]
    public void AnUnlistedGpuStillGetsTheStar()
    {
        var detail = Detail("292030");
        detail.Builds[0].Supported = false;

        Assert.NotNull(TestedDefaults.For(detail, "nvidia"));
    }

    [Fact]
    public void TheMenuInputMustBeInTheGame()
    {
        var detail = Detail("292030");
        detail.Inputs = new[] { new UpscalerInput { Kind = "fsr2", Files = new[] { "a.dll" } } };

        Assert.Null(TestedDefaults.For(detail, "nvidia"));
        Assert.Null(TestedDefaults.DetectedInput(TestedDefaults.Guidance("292030"), detail, detail.Builds[0]));
        detail.Inputs = new[] { new UpscalerInput { Kind = "dlss", Files = new string[0] } };
        Assert.Null(TestedDefaults.For(detail, "nvidia"));
    }

    [Fact]
    public void AGameWithoutAMenuInputOnlyNeedsItsProfile()
    {
        var detail = Detail("1446780");
        detail.Inputs = new UpscalerInput[0];

        Assert.NotNull(TestedDefaults.For(detail, "nvidia"));
    }

    [Fact]
    public void TheHintNamesTheMenuOptionForOptiScalerOnly()
    {
        var detail = Detail("292030");
        var guide = TestedDefaults.Guidance("292030");

        Assert.Equal("DLSS", TestedDefaults.DetectedInput(guide, detail, detail.Builds[0]));
        Assert.Null(TestedDefaults.DetectedInput(guide, detail, new UpscalerBuildEntry { Id = "d", Engine = "dll" }));
        detail.Exe = null;
        Assert.Null(TestedDefaults.DetectedInput(guide, detail, detail.Builds[0]));
    }

    [Fact]
    public void WithoutATargetExeThereIsNoStar()
    {
        var detail = Detail("292030");
        detail.Exe = null;

        Assert.Null(TestedDefaults.For(detail, "nvidia"));
    }

    [Fact]
    public void ABrokenRecipeLosesTheStar()
    {
        var detail = Detail("292030");
        detail.Recipe = new UpscalerRecipeStatus { Status = "verified", Installable = false };
        Assert.Null(TestedDefaults.For(detail, "nvidia"));

        detail.Recipe = new UpscalerRecipeStatus { Status = "broken", Installable = true };
        Assert.Null(TestedDefaults.For(detail, "nvidia"));

        detail.Recipe = new UpscalerRecipeStatus { Status = "verified", Installable = true };
        Assert.NotNull(TestedDefaults.For(detail, "nvidia"));
    }

    [Fact]
    public void ABuildTheGameDoesNotOfferHasNoStar()
    {
        var detail = Detail("292030");
        detail.Builds = new[] { new UpscalerBuildEntry { Id = "fsr-4.1.1", Models = new[] { "lite" }, Supported = true } };
        Assert.Null(TestedDefaults.For(detail, "nvidia"));

        detail = Detail("292030");
        detail.Builds[0].Models = new[] { "full" };
        Assert.Null(TestedDefaults.For(detail, "nvidia"));
    }

    [Fact]
    public void AnInstalledBuildWithMissingFilesLosesTheStar()
    {
        var detail = Detail("292030");
        detail.Install = new UpscalerInstallEntry { Build = Beta, Status = UpscalerGameStates.Missing };

        Assert.Null(TestedDefaults.For(detail, "nvidia"));
        detail.Install.Status = UpscalerGameStates.Installed;
        Assert.NotNull(TestedDefaults.For(detail, "nvidia"));
    }

    [Fact]
    public void ALumaGameNeedsItsDependencyReady()
    {
        var detail = Detail("2679460");
        Assert.Null(TestedDefaults.For(detail, "nvidia"));

        detail.Recipe = new UpscalerRecipeStatus
        {
            Status = "verified",
            Installable = true,
            Dependencies = new[] { new UpscalerDependencyStatus { Id = "luma-mrf", Kind = "game_files", State = "install" } },
        };
        Assert.NotNull(TestedDefaults.For(detail, "nvidia"));
    }

    [Fact]
    public void ADx12ConfigPendingHidesTheStarUntilTheRecipeSetsIt()
    {
        var detail = Detail("1174180");
        detail.Inputs = new[] { new UpscalerInput { Kind = "fsr2", Files = new[] { "a.dll" } } };
        Assert.Null(TestedDefaults.For(detail, "nvidia"));

        detail.Recipe = new UpscalerRecipeStatus { Status = "verified", Installable = true, GameConfig = true };
        Assert.NotNull(TestedDefaults.For(detail, "nvidia"));
    }

    [Fact]
    public void TheRecommendedLiteBuildIsSwappedForTheTestedOne()
    {
        var tested = new TestedDefault(Beta, "lite", "optiscaler");

        Assert.Equal(Beta, TestedDefaults.InitialBuild("fsr-4.1.1", tested));
        Assert.Equal(Beta, TestedDefaults.InitialBuild(Beta, tested));
        Assert.Equal("fsr-4.1.1", TestedDefaults.InitialBuild("fsr-4.1.1", null));
        Assert.Equal("xess", TestedDefaults.InitialBuild("xess", tested));
        Assert.Equal("fsr-4.1.1", TestedDefaults.InitialBuild("fsr-4.1.1", new TestedDefault("fsr-4.1.2-dll", "full", "dll")));
    }

    [Fact]
    public void InstalledAndPickedBuildsComeBeforeTheTestedOne()
    {
        var detail = Detail("292030");
        detail.Preferred = "fsr-4.1.1";
        detail.Builds = new[] { Build(Beta, "lite"), Build("fsr-4.1.1", "full", "lite"), Build("xess") };
        var tested = TestedDefaults.For(detail, "nvidia");

        Assert.Equal(Beta, TestedDefaults.OpenBuild(detail, null, tested));
        Assert.Equal("xess", TestedDefaults.OpenBuild(detail, "xess", tested));
        Assert.Equal("fsr-4.1.1", TestedDefaults.OpenBuild(detail, "fsr-4.1.1", tested));
        detail.Install = new UpscalerInstallEntry { Build = "fsr-4.1.1", Status = UpscalerGameStates.Installed };
        Assert.Equal("fsr-4.1.1", TestedDefaults.OpenBuild(detail, "xess", tested));
        detail.Install = null;
        Assert.Equal("xess", TestedDefaults.OpenBuild(detail, "xess", null));
        Assert.Equal("fsr-4.1.1", TestedDefaults.OpenBuild(detail, "gone", null));
        detail.Preferred = "gone";
        Assert.Equal(Beta, TestedDefaults.OpenBuild(detail, null, null));
    }

    private static UpscalerBuildEntry Build(string id, params string[] models) =>
        new() { Id = id, Family = "fsr", Version = "4", Supported = true, Models = models };

    private static UpscalerGameDetail Detail(string appId) => new()
    {
        Game = new UpscalerGameSummary { AppId = appId, Name = "Game" },
        Exe = @"Game\bin\game.exe",
        Inputs = new[] { new UpscalerInput { Kind = "dlss", Files = new[] { "nvngx_dlss.dll" } } },
        Builds = new[] { Build(Beta, "full", "lite") },
        Preferred = Beta,
    };
}
