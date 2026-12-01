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
    [InlineData(179, 5)]
    [InlineData(180, 500)]
    [InlineData(45 * 60, 500)]
    public void ALauncherMakesPollingHotForThreeMinutesThenSlow(int seconds, int milliseconds) =>
        Assert.Equal(TimeSpan.FromMilliseconds(milliseconds), InjectPolicy.Next(new TimeSpan?[] { null, TimeSpan.FromSeconds(seconds) }));

    [Fact]
    public void OnlyTheHotIntervalRaisesTheTimerResolution()
    {
        Assert.True(InjectPolicy.HotInterval < InjectPolicy.HighResolutionBelow);
        Assert.False(InjectPolicy.SlowInterval < InjectPolicy.HighResolutionBelow);
        Assert.False(InjectPolicy.IdleInterval < InjectPolicy.HighResolutionBelow);
    }

    [Theory]
    [InlineData(true, false, false, true)]
    [InlineData(true, true, false, false)]
    [InlineData(true, false, true, false)]
    [InlineData(false, false, false, false)]
    [InlineData(false, true, false, false)]
    public void HotOnlyWhileALauncherRunsTheGameHasNotStartedAndTheSessionHasNotHadItsTurn(bool launcher, bool seen, bool spent, bool hot) =>
        Assert.Equal(hot, InjectPolicy.IsHot(launcher, seen, spent));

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

    [Fact]
    public void EveryNativeImportResolves()
    {
        foreach (var method in typeof(InjectNative).GetMethods(System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static))
        {
            if (method.GetCustomAttributes(typeof(System.Runtime.InteropServices.DllImportAttribute), false).FirstOrDefault() is System.Runtime.InteropServices.DllImportAttribute import)
            {
                var library = System.Runtime.InteropServices.NativeLibrary.Load(import.Value);
                var name = import.EntryPoint ?? method.Name;
                var suffix = import.CharSet == System.Runtime.InteropServices.CharSet.Unicode ? "W" : "A";
                var found = System.Runtime.InteropServices.NativeLibrary.TryGetExport(library, name, out _)
                    || (!import.ExactSpelling && System.Runtime.InteropServices.NativeLibrary.TryGetExport(library, name + suffix, out _));
                Assert.True(found, method.Name);
            }
        }

        Assert.NotEqual(IntPtr.Zero, InjectNative.GetProcAddress(InjectNative.GetModuleHandle("kernel32.dll"), "LoadLibraryW"));
    }
}
