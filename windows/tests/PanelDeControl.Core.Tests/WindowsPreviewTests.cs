using System.Linq;
using PanelDeControl.Core.Presentation;
using Xunit;

namespace PanelDeControl.Core.Tests;

public sealed class WindowsPreviewTests
{
    [Fact]
    public void ShowsOnlySectionsWithRealBlocksAndOnlyThoseBlocks()
    {
        var visible = WindowsPreview.VisibleSections(SectionCatalog.All);

        Assert.Equal(new[] { "power", "system", "display", "fans", "hud", "upscalers", "cleaner", "themes", "settings" }, visible.Select(section => section.Id));
        Assert.All(visible, section => Assert.All(WindowsPreview.VisibleBlocks(section), block => Assert.Equal(BlockState.Available, block.State)));
        Assert.DoesNotContain(WindowsPreview.VisibleBlocks(SectionCatalog.Find("power")), block => block.Id == "autoTdp");
    }

    [Fact]
    public void PowerLimitsStayReadOnlyWhileTheCheckedControlsAreUsable()
    {
        foreach (var id in new[] { "themes", "upscalers", "display", "system", "cleaner" })
        {
            var section = SectionCatalog.Find(id);
            Assert.All(section.Blocks, block => Assert.False(WindowsPreview.IsReadOnly(section, block)));
        }

        var power = SectionCatalog.Find("power");
        Assert.True(WindowsPreview.IsReadOnly(power, power.Blocks.Single(block => block.Id == "tdp")));
        Assert.False(WindowsPreview.IsReadOnly(power, power.Blocks.Single(block => block.Id == "steamPerformance")));

        var settings = SectionCatalog.Find("settings");
        Assert.False(WindowsPreview.IsReadOnly(settings, settings.Blocks.Single(block => block.Id == "diagnostics")));
        Assert.False(WindowsPreview.IsReadOnly(settings, settings.Blocks.Single(block => block.Id == "reports")));
        Assert.False(WindowsPreview.IsReadOnly(settings, settings.Blocks.Single(block => block.Id == "updates")));
        var hud = SectionCatalog.Find("hud");
        Assert.False(WindowsPreview.IsReadOnly(hud, hud.Blocks.Single(block => block.Id == "overlay")));

        Assert.All(
            SectionCatalog.All.Where(section => section.Id is not ("themes" or "upscalers" or "display" or "system" or "cleaner")),
            section => Assert.All(
                section.Blocks.Where(block => !(section.Id == "settings" && block.Id is "diagnostics" or "reports" or "updates" or "analytics")
                    && !(section.Id == "hud" && block.Id == "overlay") && block.Id != "steamPerformance"),
                block => Assert.True(WindowsPreview.IsReadOnly(section, block))));
    }
}
