using PanelDeControl.Hardware.Upscalers;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class UpscalerInjectorPolicyTests
{
    private const string Root = @"C:\Games\Steam\steamapps\common\Warframe";
    private const string Exe = "Warframe.x64.exe";
    private static readonly string ExePath = Root + @"\Tools\Windows\x64\" + Exe;

    [Fact]
    public void AnEmptyWatchListSleepsAndAWatchedGameIsPolledSlowly()
    {
        Assert.Equal(InjectPolicy.IdleInterval, InjectPolicy.Next(Array.Empty<TimeSpan?>()));
        Assert.Equal(InjectPolicy.SlowInterval, InjectPolicy.Next(new TimeSpan?[] { null, null }));
    }

    [Theory]
    [InlineData(0, 5)]
    [InlineData(9 * 60, 5)]
    [InlineData(10 * 60, 50)]
    [InlineData(45 * 60, 50)]
    public void ALauncherMakesPollingHotForTenMinutesThenFifty(int seconds, int milliseconds) =>
        Assert.Equal(TimeSpan.FromMilliseconds(milliseconds), InjectPolicy.Next(new TimeSpan?[] { null, TimeSpan.FromSeconds(seconds) }));

    [Theory]
    [InlineData(true, false, true)]
    [InlineData(true, true, false)]
    [InlineData(false, false, false)]
    [InlineData(false, true, false)]
    public void HotOnlyWhileALauncherRunsAndTheGameHasNotStarted(bool launcher, bool seen, bool hot) =>
        Assert.Equal(hot, InjectPolicy.IsHot(launcher, seen));

    [Theory]
    [InlineData(@"C:\Games\Steam\steamapps\common\Warframe\Tools\Launcher.exe", true)]
    [InlineData(@"c:\games\steam\steamapps\common\warframe\Launcher.exe", true)]
    [InlineData(@"C:\Games\Steam\steamapps\common\Warframe\Tools\Windows\x64\Warframe.x64.exe", false)]
    [InlineData(@"C:\Games\Steam\steamapps\common\Warframe2\Tools\Launcher.exe", false)]
    [InlineData(@"C:\Windows\System32\cmd.exe", false)]
    [InlineData(null, false)]
    public void ALauncherIsAnyOtherProcessOfTheGamesFolder(string? image, bool expected) =>
        Assert.Equal(expected, InjectPolicy.IsLauncher(image, Root, Exe));

    [Theory]
    [InlineData(@"C:\Games\Steam\steamapps\common\Warframe\Tools\Windows\x64\Warframe.x64.exe", 20, InjectVerdict.Inject)]
    [InlineData(@"c:\games\steam\steamapps\common\warframe\tools\windows\x64\..\x64\warframe.x64.exe", 2999, InjectVerdict.Inject)]
    [InlineData(@"C:\Games\Steam\steamapps\common\Warframe\Tools\Windows\x64\Warframe.x64.exe", 3001, InjectVerdict.Late)]
    [InlineData(@"D:\Copy\Warframe.x64.exe", 20, InjectVerdict.WrongImage)]
    [InlineData(null, 20, InjectVerdict.WrongImage)]
    public void OnlyTheInstalledExeStartedAFewMomentsAgoIsInjected(string? image, int ageMilliseconds, InjectVerdict expected) =>
        Assert.Equal(expected, InjectPolicy.Judge(image, ExePath, TimeSpan.FromMilliseconds(ageMilliseconds)));

    [Fact]
    public void TheProcessSnapshotNamesTheRunningProcesses()
    {
        var self = Environment.ProcessId;
        var rows = InjectNative.Snapshot();
        Assert.Contains(rows, row => row.Pid == self && row.Name.StartsWith("testhost", StringComparison.OrdinalIgnoreCase));
        Assert.True(InjectProcess.SelfIsNative());
    }
}
