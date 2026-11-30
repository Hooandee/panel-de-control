using PanelDeControl.Core.Upscalers;
using Xunit;

namespace PanelDeControl.Core.Tests.Upscalers;

public sealed class UpscalerPagesTests
{
    private static UpscalerGameDetail Detail() => new()
    {
        ModDownload = "https://www.patreon.com/huutaiii/posts/erss-fg-free-v4-125972766",
        Recipe = new UpscalerRecipeStatus
        {
            Status = "verified",
            Dependencies = new[]
            {
                new UpscalerDependencyStatus { Id = "base", State = "user_file", Url = "https://www.nexusmods.com/game/mods/1" },
                new UpscalerDependencyStatus { Id = "plain", State = "install", Url = "http://insecure.example/x" },
                new UpscalerDependencyStatus { Id = "none", State = "install" },
            },
        },
    };

    [Fact]
    public void TheAllowlistIsTheHttpsPagesTheGamePageOffers()
    {
        var allowed = UpscalerPages.Allowed(Detail()).Select(page => page.AbsoluteUri).ToArray();

        Assert.Equal(new[] { "https://www.nexusmods.com/game/mods/1", "https://www.patreon.com/huutaiii/posts/erss-fg-free-v4-125972766" }, allowed);
        Assert.Empty(UpscalerPages.Allowed(null));
        Assert.Empty(UpscalerPages.Allowed(new UpscalerGameDetail()));
    }

    [Fact]
    public void OnlyAnOfferedHttpsPageIsAccepted()
    {
        Assert.NotNull(UpscalerPages.Accept("https://www.nexusmods.com/game/mods/1", Detail()));
        Assert.Null(UpscalerPages.Accept("https://www.nexusmods.com/game/mods/2", Detail()));
        Assert.Null(UpscalerPages.Accept("https://www.nexusmods.com/game/mods/1#other", Detail()));
        Assert.Null(UpscalerPages.Accept("http://insecure.example/x", Detail()));
        Assert.Null(UpscalerPages.Accept("file:///C:/Windows/System32/calc.exe", Detail()));
        Assert.Null(UpscalerPages.Accept("not a url", Detail()));
        Assert.Null(UpscalerPages.Accept(null, Detail()));
    }

    [Fact]
    public void AnOpenPageRequestCarriesTheUrlAndNoOtherOperationMay()
    {
        var parsed = UpscalersWireCodec.DeserializeRequest(
            UpscalersWireCodec.SerializeRequest(UpscalersRequest.OpenPage("1245620", "https://www.patreon.com/x")));
        Assert.Equal((UpscalersOperation.OpenPage, "1245620", "https://www.patreon.com/x"), (parsed.Operation, parsed.AppId, parsed.Url));

        Assert.ThrowsAny<Exception>(() => UpscalersWireCodec.DeserializeRequest("{\"operation\":1,\"appid\":\"1245620\",\"url\":\"https://a.example\"}"));
        Assert.ThrowsAny<Exception>(() => UpscalersWireCodec.DeserializeRequest("{\"operation\":26,\"appid\":\"1245620\"}"));
        Assert.ThrowsAny<Exception>(() => UpscalersWireCodec.DeserializeRequest("{\"operation\":26,\"appid\":\"1245620\",\"url\":\"https://a.example/\\u0007\"}"));
    }
}
