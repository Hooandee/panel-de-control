using System.Text.Json.Nodes;
using PanelDeControl.Core.Upscalers;
using Xunit;

namespace PanelDeControl.Core.Tests.Upscalers;

public sealed class UpscalerModNeedTests
{
    [Fact]
    public void StandaloneDownloadNeedsNoOptiScalerRecipeAndNeverStartsAnotherInstall()
    {
        var game = new UpscalerGameDetail
        {
            Game = new UpscalerGameSummary { AppId = "1790600" },
            ModDownload = UpscalerModNeed.SparkingDownload,
            Builds = new[] { new UpscalerBuildEntry { Id = "fsr" } },
        };
        Assert.True(UpscalerModNeed.Missing(game));
        Assert.True(UserSourceMatch.Matches("DBSZ Upscaler-1551-1-4-0.zip", UserSourceMatch.ForMod(game.Game.AppId)));
        game.Mod = new UpscalerModStatus { Applied = true };
        Assert.False(UpscalerModNeed.Missing(game));
        Assert.Null(UpscalerModNeed.Activation(game, "fsr", null, null, null, true, true));
    }

    [Fact]
    public void OnlyTheLastSourceCanActivateAndReinstallKeepsThePlayersOptions()
    {
        var file = new UpscalerDependencyStatus { Id = "puredark-upscaler-base", State = "user_file", UserState = "missing" };
        var game = new UpscalerGameDetail
        {
            Game = new UpscalerGameSummary { AppId = "2050650" },
            Recipe = new UpscalerRecipeStatus { Installable = true, Dependencies = new[] { file } },
            Builds = new[] { new UpscalerBuildEntry { Id = "fsr" } },
        };
        UpscalersRequest? Activate() => UpscalerModNeed.Activation(game, "fsr", "quality", "full", null, true, false);
        Assert.Null(Activate());
        file.UserState = "ready";
        Assert.Equal("quality", Activate()!.Quality);
        game.AntiCheat = true;
        Assert.Null(Activate());
        game.AntiCheat = false;
        game.Game.Running = true;
        Assert.Null(Activate());
        game.Game.Running = false;
        game.Install = new UpscalerInstallEntry
        {
            Engine = "optiscaler", Status = UpscalerGameStates.Installed, Build = "previous",
            Quality = "balanced", Model = "int8", Sharpness = "low", FrameGen = true, FrameGenRoute = "fsr",
            OptiScalerRelease = "stable",
        };
        var request = Activate()!;
        Assert.Equal(("previous", "balanced", "int8", "low"), (request.Build, request.Quality, request.Model, request.Sharpness));
        Assert.True(request.FrameGen);
        Assert.Equal("fsr", request.FrameGenRoute);
        Assert.Equal("stable", request.OptiScalerRelease);
        game.Install.Engine = "helixsr";
        Assert.Null(Activate());
    }

    [Fact]
    public void TheEmbeddedModPagesAreTheSharedFile()
    {
        var shared = JsonNode.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "Data", "Upscalers", "user_mods.json")))!.AsObject();
        var expected = shared.ToDictionary(item => item.Key, item => item.Value!.GetValue<string>());

        Assert.Equal(expected.OrderBy(item => item.Key), UserMods.Downloads.OrderBy(item => item.Key));
        Assert.Equal("https://www.patreon.com/huutaiii/posts/erss-v6-free-for-125972766", UserMods.Downloads["1245620"]);
    }

    [Theory]
    [InlineData("Elden-Ring-(ERSS‐FG)", "ERSS-FG")]
    [InlineData("Some-Game", null)]
    [InlineData(null, null)]
    public void TheWikiPageNamesTheMod(string? page, string? name) => Assert.Equal(name, UpscalerModNeed.Name(page));

    [Fact]
    public void ADetailOnlyMissesAModWhileNoneIsStored()
    {
        UpscalerGameDetail Detail(string[]? needs, UpscalerModStatus? mod) => new()
        {
            Game = new UpscalerGameSummary { AppId = "1245620" },
            Recipe = new UpscalerRecipeStatus { Status = "verified", Needs = needs, Page = "Elden-Ring-(ERSS‐FG)" },
            Mod = mod,
        };

        Assert.True(UpscalerModNeed.Missing(Detail(new[] { "mod" }, null)));
        Assert.True(UpscalerModNeed.Missing(Detail(new[] { "mod" }, new UpscalerModStatus { Removed = true })));
        Assert.False(UpscalerModNeed.Missing(Detail(new[] { "mod" }, new UpscalerModStatus { Filename = "a.zip" })));
        Assert.False(UpscalerModNeed.Missing(Detail(new[] { "luma" }, null)));
        Assert.False(UpscalerModNeed.Missing(Detail(null, null)));
        Assert.Equal("https://www.patreon.com/huutaiii/posts/erss-v6-free-for-125972766", UpscalerModNeed.Download(Detail(null, null)));
        Assert.Equal("ERSS-FG", UpscalerModNeed.Name(Detail(new[] { "mod" }, null)));
    }

    [Fact]
    public void AGameWithoutAKnownModNeverShowsTheModEvenWhenTheWikiNamesOne()
    {
        var detail = new UpscalerGameDetail
        {
            Game = new UpscalerGameSummary { AppId = "2050650" },
            Recipe = new UpscalerRecipeStatus
            {
                Status = "verified",
                Needs = new[] { "reframework", "mod" },
                Page = "Resident-Evil-4-(2023)",
                Dependencies = new[] { new UpscalerDependencyStatus { Id = "puredark-upscaler-base", State = "user_file", UserState = "missing" } },
            },
        };

        Assert.False(UpscalerModNeed.Missing(detail));
        Assert.Null(UpscalerModNeed.Name(detail));
        Assert.Null(UpscalerModNeed.Download(detail));
        Assert.Empty(UpscalerPages.Allowed(detail));
    }

    [Fact]
    public void NeedsAndPageTravelOnTheWireOnlyWhenSet()
    {
        var recipe = new UpscalerRecipeStatus { Status = "verified", Needs = new[] { "mod", "anti_cheat_off" }, Page = "Elden-Ring-(ERSS‐FG)" };
        var parsed = UpscalersWireCodec.DeserializeResponse(UpscalersWireCodec.SerializeResponse(
            new UpscalersResponse { Status = UpscalersResponseStatus.Ok, Game = new UpscalerGameDetail { Recipe = recipe } }));

        Assert.Equal(new[] { "mod", "anti_cheat_off" }, parsed.Game!.Recipe!.Needs);
        Assert.Equal("Elden-Ring-(ERSS‐FG)", parsed.Game.Recipe.Page);
    }
}
