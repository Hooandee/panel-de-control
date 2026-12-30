using PanelDeControl.Hardware.Hud;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class HudSettingsTests
{
    [Fact]
    public void TogglePreservesTheDesignAndFailedWriteDoesNotChangeReadback()
    {
        var directory = Directory.CreateTempSubdirectory();
        try
        {
            var path = Path.Combine(directory.FullName, "hud.json");
            var store = new HudSettingsStore(path);
            store.Save("""{"active":"gallery:fluidez","rateHz":10,"shortcut":"Pad:L1+R1"}""");
            store.SetEnabled(true);
            var reloaded = new HudSettingsStore(path);
            Assert.True(reloaded.Current.Enabled);
            Assert.Equal(4, reloaded.Current.Rate);
            Assert.Equal("Pad:L1+R1", reloaded.Current.Shortcut);
            Assert.Equal("gallery:fluidez", reloaded.Current.Json.GetProperty("active").GetString());
            Directory.CreateDirectory(path + ".tmp");
            Assert.ThrowsAny<UnauthorizedAccessException>(() => reloaded.SetEnabled(false));
            Assert.True(reloaded.Current.Enabled);
            Assert.True(new HudSettingsStore(path).Current.Enabled);
        }
        finally
        {
            directory.Delete(recursive: true);
        }
    }

    [Theory]
    [InlineData("{\"layouts\":")]
    [InlineData("""{"version":2,"layouts":{}}""")]
    public void KeepsACopyOfSettingsItCannotRead(string saved)
    {
        var directory = Directory.CreateTempSubdirectory();
        try
        {
            var path = Path.Combine(directory.FullName, "hud.json");
            File.WriteAllText(path, saved);
            new HudSettingsStore(path).SetEnabled(true);
            Assert.Equal(saved, File.ReadAllText(path + ".bad"));
            Assert.True(new HudSettingsStore(path).Current.Enabled);
        }
        finally
        {
            directory.Delete(recursive: true);
        }
    }

    [Fact]
    public void ALockedFileKeepsItsDesigns()
    {
        if (!OperatingSystem.IsWindows())
        {
            return;
        }
        var directory = Directory.CreateTempSubdirectory();
        try
        {
            var path = Path.Combine(directory.FullName, "hud.json");
            new HudSettingsStore(path).Save("""{"active":"gallery:fluidez"}""");
            HudSettingsStore store;
            using (new FileStream(path, FileMode.Open, FileAccess.ReadWrite, FileShare.None))
            {
                store = new HudSettingsStore(path);
                Assert.Throws<IOException>(() => store.SetEnabled(true));
            }
            Assert.Equal("gallery:fluidez", store.Current.Json.GetProperty("active").GetString());
            store.SetEnabled(true);
            Assert.Equal("gallery:fluidez", new HudSettingsStore(path).Current.Json.GetProperty("active").GetString());
        }
        finally
        {
            directory.Delete(recursive: true);
        }
    }

    [Fact]
    public void MixedSteamLibrarySeparatorsMatchOnlyTheGameDirectory()
    {
        if (OperatingSystem.IsWindows())
        {
            Assert.True(HudGameReader.IsGameImage(@"D:\Steam\steamapps\common\Demo\bin\Demo.exe", "D:/Steam/steamapps/common/Demo"));
            Assert.False(HudGameReader.IsGameImage(@"D:\Steam\steamapps\common\Demo2\other.exe", "D:/Steam/steamapps/common/Demo"));
        }
    }
}
