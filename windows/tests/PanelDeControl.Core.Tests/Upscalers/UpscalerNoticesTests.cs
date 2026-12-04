using System.Text.Json.Nodes;
using PanelDeControl.Core.Upscalers;
using Xunit;

namespace PanelDeControl.Core.Tests.Upscalers;

public sealed class UpscalerNoticesTests
{
    [Fact]
    public void TheEmbeddedTableIsTheSharedFile()
    {
        var shared = JsonNode.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "Data", "Upscalers", "notices.json")))!.AsObject();
        var expected = shared.ToDictionary(item => item.Key, item => item.Value is JsonObject perSystem ? perSystem["windows"]?.GetValue<string>() : item.Value!.GetValue<string>())
            .Where(item => item.Value is not null).ToDictionary(item => item.Key, item => item.Value!);

        Assert.Equal(expected.OrderBy(item => item.Key), UpscalerNotices.All.OrderBy(item => item.Key));
        Assert.Equal("up.notice.rdr2Dx12", UpscalerNotices.For("1174180"));
    }

    [Fact]
    public void ALookupAnswersOnlyForListedGames()
    {
        Assert.Equal("up.notice.dlssRemoved", UpscalerNotices.For("3564740"));
        Assert.Null(UpscalerNotices.For("230410"));
        Assert.Null(UpscalerNotices.For("526870"));
        Assert.Null(UpscalerNotices.For(null));
    }

    [Fact]
    public void AMissingGameConfigKeepsTheNoticeUntilItIsSet()
    {
        var detail = Detail("1174180", recipeConfig: true, "missing");
        Assert.Equal("up.notice.rdr2Dx12", UpscalerNotices.NoticeFor(detail));

        Assert.Equal("up.notice.rdr2Dx12", UpscalerNotices.NoticeFor(Detail("1174180", true, "failed")));
        Assert.Null(UpscalerNotices.NoticeFor(Detail("1174180", true, "set")));
        Assert.Null(UpscalerNotices.NoticeFor(Detail("1174180", true, "already")));
        Assert.Equal("up.notice.rdr2Dx12", UpscalerNotices.NoticeFor(Detail("1174180", recipeConfig: false)));
    }

    [Fact]
    public void TheMissingStateSurfacesOnTheWire()
    {
        var parsed = UpscalersWireCodec.DeserializeResponse(UpscalersWireCodec.SerializeResponse(
            new UpscalersResponse { Status = UpscalersResponseStatus.Ok, Game = Detail("1174180", true, "missing") }));

        Assert.True(parsed.Game!.Recipe!.GameConfig);
        var state = Assert.Single(parsed.Game.Install!.GameConfig!);
        Assert.Equal(("API", "missing"), (state.Tag, state.State));
        Assert.Equal("up.notice.rdr2Dx12", UpscalerNotices.NoticeFor(parsed.Game));
    }

    [Fact]
    public void EmptyGameConfigStaysOffTheWire()
    {
        var wire = UpscalersWireCodec.SerializeResponse(new UpscalersResponse
        {
            Status = UpscalersResponseStatus.Ok,
            Game = new UpscalerGameDetail { Recipe = new UpscalerRecipeStatus { Status = "verified" }, Install = new UpscalerInstallEntry { Build = "x", Proxy = "dxgi" } },
        });

        Assert.DoesNotContain("game_config", wire);
    }

    [Fact]
    public void GameAndAnrSettingsSurfaceOnTheWire()
    {
        var recipe = new UpscalerRecipeStatus
        {
            Status = "verified",
            GameSettings = UpscalerGameSetting.From(new[] { new KeyValuePair<string, string>("Ray Tracing", "Off") }),
            AnrSettings = UpscalerGameSetting.From(new[] { new KeyValuePair<string, string>("Frame Gen", "On") }),
        };
        var parsed = UpscalersWireCodec.DeserializeResponse(UpscalersWireCodec.SerializeResponse(
            new UpscalersResponse { Status = UpscalersResponseStatus.Ok, Game = new UpscalerGameDetail { Recipe = recipe } }));

        var game = Assert.Single(parsed.Game!.Recipe!.GameSettings!);
        Assert.Equal(("Ray Tracing", "Off"), (game.Setting, game.Value));
        var anr = Assert.Single(parsed.Game.Recipe.AnrSettings!);
        Assert.Equal(("Frame Gen", "On"), (anr.Setting, anr.Value));
    }

    [Fact]
    public void RecipesWithoutSettingsKeepThemOffTheWire()
    {
        Assert.Null(UpscalerGameSetting.From(Array.Empty<KeyValuePair<string, string>>()));
        var wire = UpscalersWireCodec.SerializeResponse(new UpscalersResponse
        {
            Status = UpscalersResponseStatus.Ok,
            Game = new UpscalerGameDetail { Recipe = new UpscalerRecipeStatus { Status = "verified" } },
        });

        Assert.DoesNotContain("game_settings", wire);
        Assert.DoesNotContain("anr_settings", wire);
    }

    [Fact]
    public void GameSettingsShowOnlyForTheOptiScalerEngine()
    {
        var detail = new UpscalerGameDetail
        {
            Recipe = new UpscalerRecipeStatus
            {
                Status = "verified",
                GameSettings = new[] { new UpscalerGameSetting { Setting = "AMD FSR 2", Value = "Quality" } },
            },
        };

        Assert.Single(UpscalerNotices.GameSettingsFor(detail, "optiscaler"));
        Assert.Empty(UpscalerNotices.GameSettingsFor(detail, "dll"));
        Assert.Empty(UpscalerNotices.GameSettingsFor(detail, null));
        Assert.Empty(UpscalerNotices.GameSettingsFor(new UpscalerGameDetail(), "optiscaler"));
    }

    private static UpscalerGameDetail Detail(string appId, bool recipeConfig, string? state = null) => new()
    {
        Game = new UpscalerGameSummary { AppId = appId, Name = "Game" },
        Recipe = new UpscalerRecipeStatus { Status = "verified", GameConfig = recipeConfig ? true : null },
        Install = state is null
            ? null
            : new UpscalerInstallEntry
            {
                Build = "x",
                Proxy = "dxgi",
                GameConfig = new[] { new UpscalerGameConfigState { Tag = "API", State = state } },
            },
    };
}
