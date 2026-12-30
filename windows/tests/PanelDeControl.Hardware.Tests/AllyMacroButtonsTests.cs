using PanelDeControl.Hardware.Hud;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class AllyMacroButtonsTests : IDisposable
{
    private readonly string marker = Path.Combine(Path.GetTempPath(), Path.GetRandomFileName());
    private readonly List<byte[]> writes = [];
    private long now;

    public void Dispose() => File.Delete(marker);

    private AllyMacroButtons Create() => new(packet => { writes.Add(packet); return true; }, marker, () => now);

    [Theory]
    [InlineData("Pad:M1+X", 0x8E, 0x28)]
    [InlineData("Pad:M2", 0x30, 0x8F)]
    [InlineData("Pad:M1+M2", 0x30, 0x28)]
    [InlineData("Ctrl+F10", 0x8E, 0x8F)]
    public void OnlyTheShortcutButtonLosesTheAsusFunction(string shortcut, byte first, byte second)
    {
        var packet = AllyMacroButtons.Packet(AllyMacroButtons.In(shortcut));

        Assert.Equal(new byte[] { 0x5A, 0xD1, 0x02, 0x08, 0x2C }, packet[..5]);
        Assert.Equal([first, first, second, second], new[] { packet[7], packet[18], packet[29], packet[40] });
    }

    [Fact]
    public void LeavesTheControllerAloneUntilAShortcutNeedsIt()
    {
        var buttons = Create();
        buttons.Keep(MacroButton.None, 0);
        buttons.Keep(MacroButton.None, 42);
        now = 60000;
        buttons.Keep(MacroButton.None, 42);
        buttons.Release();

        Assert.Empty(writes);
    }

    [Fact]
    public void ReappliesAfterAGameTakesTheFrontAndGivesTheButtonBack()
    {
        var buttons = Create();
        buttons.Keep(MacroButton.M1, 0);
        buttons.Keep(MacroButton.M1, 0);
        Assert.Single(writes);

        buttons.Keep(MacroButton.M1, 42);
        for (now = 100; now <= 12000; now += 100)
        {
            buttons.Keep(MacroButton.M1, 42);
        }
        Assert.Equal(3, writes.Count);

        buttons.Release();
        Assert.Equal(AllyMacroButtons.Packet(MacroButton.None), writes[^1]);
        Assert.False(File.Exists(marker));
    }

    [Fact]
    public void RetriesWhenReapplyingFails()
    {
        bool? result = true;
        var buttons = new AllyMacroButtons(packet => { writes.Add(packet); return result; }, marker, () => now);
        buttons.Keep(MacroButton.M1, 0);
        buttons.Keep(MacroButton.M1, 42);
        result = null;
        now = 2000;
        buttons.Keep(MacroButton.M1, 42);
        result = true;
        now = 7000;
        buttons.Keep(MacroButton.M1, 42);

        Assert.Equal(3, writes.Count);
    }

    [Fact]
    public void LeavesNoMarkerWithoutTheController()
    {
        new AllyMacroButtons(_ => null, marker, () => now).Keep(MacroButton.M1, 0);

        Assert.False(File.Exists(marker));
    }

    [Fact]
    public void GivesTheButtonsBackAfterACrash()
    {
        Create().Keep(MacroButton.M1 | MacroButton.M2, 0);
        Create().Keep(MacroButton.None, 0);

        Assert.Equal(AllyMacroButtons.Packet(MacroButton.None), writes[^1]);
        Assert.Equal(2, writes.Count);
    }
}
