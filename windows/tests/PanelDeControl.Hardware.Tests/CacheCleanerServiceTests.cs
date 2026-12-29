using PanelDeControl.Core.Cleaner;
using PanelDeControl.Core.Steam;
using PanelDeControl.Hardware.Cleaner;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class CacheCleanerServiceTests : IDisposable
{
    private readonly string root = Directory.CreateTempSubdirectory("pdc-cleaner").FullName;
    private bool playing;

    public void Dispose() => Directory.Delete(root, recursive: true);

    [Fact]
    public void OnlyTheChosenCachesAreEmptiedAndTheRestStays()
    {
        var driver = Write("local/NVIDIA/DXCache/a.nvph", 300);
        var directX = Write("local/D3DSCache/x/b.val", 20);
        var other = Write("local/NVIDIA/settings.json", 7);
        var steam = Write("steam/steamapps/shadercache/620/nvidiav1/c.foz", 50);
        var game = Write("steam/steamapps/common/Portal 2/save.sav", 9);
        var service = Create();

        var scan = Send(service, CleanerCommand.Scan);
        Assert.Equal(new[] { ("driver.nvidia", 300L), ("steam.620", 50L), ("directx", 20L) }, scan.Items.Select(item => (item.Id, item.Bytes)));

        var cleaned = Send(service, CleanerCommand.Clean, "driver.nvidia", "steam.620");

        Assert.Equal((CleanerStatus.Cleaned, 350L, 0), (cleaned.Status, cleaned.RemovedBytes, cleaned.KeptFiles));
        Assert.Equal(new[] { "directx" }, cleaned.Items.Select(item => item.Id));
        Assert.Equal(new[] { false, false, true, true, true }, new[] { driver, steam, directX, other, game }.Select(File.Exists));
    }

    [Fact]
    public void GamesSteamNoLongerNamesAreShownTogether()
    {
        Write("steam/steamapps/shadercache/70/a.foz", 5);
        Write("steam/steamapps/shadercache/4000000000/b.foz", 6);
        var item = Assert.Single(Send(Create(), CleanerCommand.Scan).Items);
        Assert.Equal(("steam.unknown", string.Empty, 11L), (item.Id, item.Name, item.Bytes));
    }

    [Fact]
    public void NothingIsRemovedWhileAGameIsRunning()
    {
        var file = Write("local/D3DSCache/b.val", 20);
        playing = true;
        Assert.Equal("cleaner_game_running", Send(Create(), CleanerCommand.Clean, "directx").ErrorCode);
        Assert.True(File.Exists(file));
    }

    [Fact]
    public void AFileInUseIsCountedAsKept()
    {
        var file = Write("local/D3DSCache/b.val", 20);
        using var open = new FileStream(file, FileMode.Open, FileAccess.Read, FileShare.Read);
        var cleaned = Send(Create(), CleanerCommand.Clean, "directx");
        Assert.Equal((0L, 1), (cleaned.RemovedBytes, cleaned.KeptFiles));
    }

    [Theory]
    [InlineData("..")]
    [InlineData("steam...")]
    [InlineData("driver.nvidia/../..")]
    public void AnUnknownNameCleansNothing(string id) =>
        Assert.Equal(CleanerStatus.Rejected, Send(Create(), CleanerCommand.Clean, id).Status);

    private CacheCleanerService Create() => new(
        Path.Combine(root, "local"), Path.Combine(root, "low"), () => [Path.Combine(root, "steam")], id => id == "620" ? new SteamApp(id, "Portal 2", root, 4, null) : null, () => playing);

    private static CleanerResponse Send(CacheCleanerService service, CleanerCommand command, params string[] ids) =>
        service.Handle(new CleanerRequest { Command = command, Ids = ids }, CancellationToken.None);

    private string Write(string path, int bytes)
    {
        var full = Path.GetFullPath(Path.Combine(root, path));
        Directory.CreateDirectory(Path.GetDirectoryName(full)!);
        File.WriteAllBytes(full, new byte[bytes]);
        return full;
    }
}
