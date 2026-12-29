using PanelDeControl.Hardware.Hud;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class HudInputTests
{
    [Fact]
    public void AllyMacroButtonTogglesOncePerPress()
    {
        var buttons = new AllyMacroButtons();
        var input = new HudInput(() => buttons.Down);
        Assert.False(input.Pressed("Pad:M1/M2"));

        buttons.Report(Convert.FromHexString("5AA500000000"));
        Assert.True(input.Pressed("Pad:M1/M2"));
        Assert.False(input.Pressed("Pad:M1/M2"));

        buttons.Report(Convert.FromHexString("5A0000000000"));
        Assert.False(input.Pressed("Pad:M1/M2"));
        buttons.Report(Convert.FromHexString("5AA500000000"));
        Assert.True(input.Pressed("Pad:M1/M2"));
    }

    [Theory]
    [InlineData(@"\\?\HID#VID_0B05&PID_1B4C&MI_02&Col01#8&29d5f6f3&0&0000#{4d1e55b2-f16f-11cf-88cb-001111000030}", true)]
    [InlineData(@"\\?\HID#VID_0B05&PID_19B6&MI_02&Col01#8&1&0&0000#{4d1e55b2-f16f-11cf-88cb-001111000030}", false)]
    public void ReadsOnlyTheAllyController(string device, bool expected) =>
        Assert.Equal(expected, AllyMacroButtons.IsAlly(device));
}
