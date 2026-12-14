using PanelDeControl.Hardware.Themes;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

// Timings measured with Game Bar over a game: opened and closed again 375-430 ms later (two presses), left open
// 129754 ms (one press).
public sealed class GameBarButtonPolicyTests
{
    [Fact]
    public void OpeningAndClosingGameBarAtOnceOverAGameGoesHome()
    {
        var policy = new GameBarButtonPolicy();

        policy.Shown(GameBarButtonPolicy.OverGame);

        Assert.Equal(GameBarAction.Game, policy.Hidden(TimeSpan.FromMilliseconds(420), gameRunning: true));
    }

    [Fact]
    public void GameBarLeftOpenOverAGameIsGameBarsOwn()
    {
        var policy = new GameBarButtonPolicy();

        policy.Shown(GameBarButtonPolicy.OverGame);

        Assert.Equal(GameBarAction.None, policy.Hidden(TimeSpan.FromMilliseconds(129754), gameRunning: true));
    }

    [Theory]
    [InlineData("none")]
    [InlineData("inactive")]
    [InlineData("no_host")]
    [InlineData("unreachable")]
    public void OverBigPictureWithoutAGameOrATheme_TwoPressesDoNothing(string hostAnswer)
    {
        var policy = new GameBarButtonPolicy();

        policy.Shown(hostAnswer);

        Assert.Equal(GameBarAction.None, policy.Hidden(TimeSpan.FromMilliseconds(420), gameRunning: true));
    }

    [Theory]
    [InlineData(184, true)]
    [InlineData(192, true)]
    [InlineData(1000, false)]
    [InlineData(1359, false)]
    public void BigPictureMenuRequiresAQuickClose(int duration, bool expected)
    {
        var policy = new GameBarButtonPolicy();
        policy.Shown("steam_menu");
        Assert.Equal(expected ? GameBarAction.SteamMenu : GameBarAction.None, policy.Hidden(TimeSpan.FromMilliseconds(duration), gameRunning: false));
        Assert.Equal(GameBarAction.None, policy.Hidden(TimeSpan.FromMilliseconds(191), gameRunning: false));
    }

    [Fact]
    public void EachOpeningCountsOnce()
    {
        var policy = new GameBarButtonPolicy();

        policy.Shown(GameBarButtonPolicy.OverGame);
        Assert.Equal(GameBarAction.Game, policy.Hidden(TimeSpan.FromMilliseconds(420), gameRunning: true));

        Assert.Equal(GameBarAction.None, policy.Hidden(TimeSpan.FromMilliseconds(300), gameRunning: true));
    }

    [Fact]
    public void GameBarClosingAsTheGameEndsIsNotTheButton()
    {
        var policy = new GameBarButtonPolicy();

        policy.Shown(GameBarButtonPolicy.OverGame);

        Assert.Equal(GameBarAction.None, policy.Hidden(TimeSpan.FromMilliseconds(420), gameRunning: false));
    }

    [Fact]
    public void GameBarClosedByTheWidgetsHomeButtonIsNotASecondPress()
    {
        var policy = new GameBarButtonPolicy();

        policy.Shown(GameBarButtonPolicy.OverGame);
        policy.Forget();

        Assert.Equal(GameBarAction.None, policy.Hidden(TimeSpan.FromMilliseconds(420), gameRunning: true));
    }
}
