using PanelDeControl.Core.Hud;
using Xunit;

namespace PanelDeControl.Core.Tests;

public sealed class HudCapabilitiesTests
{
    [Fact]
    public void PreviewSupportsFrameDesignsWithoutReportingLiveData()
    {
        var sample = new HudSampler().Snapshot(0, null);
        var live = new Dictionary<string, bool>();
        var preview = new Dictionary<string, bool>();
        HudCapabilities.Update(live, sample, false);
        HudCapabilities.Update(preview, sample, true);
        Assert.False(live["fps"]);
        Assert.True(preview["fps"]);
        Assert.True(preview["low1"]);
        Assert.True(preview["frametime"]);
        Assert.False(preview["fps_per_watt"]);
        Assert.Null(sample.Values["fps"]);
        sample.Values["battery"] = 58;
        HudCapabilities.Update(live, sample, false);
        Assert.True(live["battery_time"]);
    }
}
