using PanelDeControl.Core.Hud;
using Xunit;

namespace PanelDeControl.Core.Tests;

public sealed class HudSessionTests
{
    [Fact]
    public void SteamTimeIncludesSessionAndSurvivesBriefTripsToTheMenu()
    {
        var session = new HudSession();
        session.Observe(123, 10);
        session.Observe(null, 22);
        session.Observe(123, 55);
        var sample = new HudSample { At = 60 };
        session.AddTimes(sample, 10);
        Assert.Equal(50, sample.Values["session"]);
        Assert.Equal(650, sample.Values["playtime"]);
        session.Observe(null, 70);
        session.Observe(123, 131);
        sample.At = 140;
        session.AddTimes(sample, null);
        Assert.Equal(9, sample.Values["session"]);
        Assert.Null(sample.Values["playtime"]);
        session.Observe(456, 140);
        session.AddTimes(sample, 1);
        Assert.Equal(60, sample.Values["playtime"]);
    }

    [Fact]
    public void PreviewSupportsFrameDesignsWithoutReportingLiveData()
    {
        var sample = new HudSampler().Snapshot(0, null);
        var live = new Dictionary<string, bool>();
        var preview = new Dictionary<string, bool>();
        HudSession.UpdateCapabilities(live, sample, false);
        HudSession.UpdateCapabilities(preview, sample, true);
        Assert.False(live["fps"]);
        Assert.True(preview["fps"]);
        Assert.True(preview["low1"]);
        Assert.True(preview["frametime"]);
        Assert.False(preview["fps_per_watt"]);
        Assert.Null(sample.Values["fps"]);
        sample.Values["battery"] = 58;
        HudSession.UpdateCapabilities(live, sample, false);
        Assert.True(live["battery_time"]);
    }
}
