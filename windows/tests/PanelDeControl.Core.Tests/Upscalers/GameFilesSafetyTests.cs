using System.Diagnostics;
using System.Runtime.InteropServices;
using PanelDeControl.Core.Upscalers;
using Xunit;

namespace PanelDeControl.Core.Tests.Upscalers;

public sealed class GameFilesSafetyTests : IDisposable
{
    private readonly string _root = Path.Combine(Path.GetTempPath(), "pdc-safety-" + Guid.NewGuid().ToString("N"));
    private readonly string _game;
    private readonly string _outside;
    private readonly string _sources;

    public GameFilesSafetyTests()
    {
        _game = Path.Combine(_root, "Game");
        _outside = Path.Combine(_root, "Outside");
        _sources = Path.Combine(_root, "Sources");
        Directory.CreateDirectory(_game);
        Directory.CreateDirectory(_outside);
        Directory.CreateDirectory(_sources);
    }

    [Fact]
    public void AJunctionBetweenTheGameAndTheFileIsRefusedAndNothingLeavesTheGame()
    {
        if (!Junction(Path.Combine(_game, "bin"), _outside))
        {
            return;
        }

        var error = Assert.Throws<UpscalerException>(() => GameFiles.Apply(_game, Sources(("bin/x.dll", "panel")), null));

        Assert.Equal("unsafe_folder", error.Code);
        Assert.Empty(Directory.GetFileSystemEntries(_outside));
        Assert.False(Directory.Exists(Path.Combine(_game, GameManifest.Folder)));
    }

    [Fact]
    public void RemovingNeverFollowsAJunctionInAManifestPath()
    {
        File.WriteAllText(Path.Combine(_outside, "x.dll"), "not panel's");
        if (!Junction(Path.Combine(_game, "bin"), _outside))
        {
            return;
        }
        var meta = Path.Combine(_game, GameManifest.Folder);
        Directory.CreateDirectory(meta);
        File.WriteAllText(Path.Combine(meta, GameManifest.FileName), "{\"files\": {\"bin/x.dll\": null}, \"backups\": [], \"dirs\": [], \"configuration\": {}, \"owned\": []}");

        Assert.Equal("unsafe_folder", Assert.Throws<UpscalerException>(() => GameFiles.Remove(_game)).Code);

        Assert.Equal("not panel's", File.ReadAllText(Path.Combine(_outside, "x.dll")));
    }

    [Fact]
    public void AFileThatWillNotComeOutStillLetsTheBackedUpOriginalsReturn()
    {
        File.WriteAllText(Path.Combine(_game, "dxgi.dll"), "game dxgi");
        GameFiles.Apply(_game, Sources(("b.dll", "panel b"), ("dxgi.dll", "panel dxgi")), null);

        IReadOnlyList<string> kept;
        using (new FileStream(Path.Combine(_game, "b.dll"), FileMode.Open, FileAccess.Read, FileShare.None))
        {
            kept = GameFiles.Remove(_game);
        }

        Assert.Equal(new[] { "b.dll" }, kept);
        Assert.Equal("game dxgi", File.ReadAllText(Path.Combine(_game, "dxgi.dll")));
        Assert.NotNull(GameFiles.ReadManifest(_game));
    }

    [Fact]
    public void ARetryAfterALockedFileDoesNotTakeTheReturnedOriginalsForChangedFiles()
    {
        File.WriteAllText(Path.Combine(_game, "dxgi.dll"), "game dxgi");
        File.WriteAllText(Path.Combine(_game, "libxess.dll"), "game xess");
        GameFiles.Apply(_game, Sources(("b.dll", "panel b"), ("dxgi.dll", "panel dxgi"), ("libxess.dll", "panel xess")), null);
        using (new FileStream(Path.Combine(_game, "b.dll"), FileMode.Open, FileAccess.Read, FileShare.None))
        {
            Assert.Equal(new[] { "b.dll" }, GameFiles.Remove(_game, true));
        }

        Assert.Empty(GameFiles.Remove(_game, true));

        Assert.False(File.Exists(Path.Combine(_game, "b.dll")));
        Assert.Equal("game dxgi", File.ReadAllText(Path.Combine(_game, "dxgi.dll")));
        Assert.Equal("game xess", File.ReadAllText(Path.Combine(_game, "libxess.dll")));
        Assert.False(Directory.Exists(Path.Combine(_game, GameManifest.Folder)));
    }

    [Fact]
    public void AFinalRemovalFinishesWhenAGameUpdateReplacedOneOfPanelsFiles()
    {
        File.WriteAllText(Path.Combine(_game, "dxgi.dll"), "game dxgi");
        File.WriteAllText(Path.Combine(_game, "libxess.dll"), "game xess");
        GameFiles.Apply(_game, Sources(("b.dll", "panel b"), ("dxgi.dll", "panel dxgi"), ("libxess.dll", "panel xess")), null);
        File.SetAttributes(Path.Combine(_game, "libxess.dll"), FileAttributes.Normal);
        File.WriteAllText(Path.Combine(_game, "libxess.dll"), "updated game xess");

        Assert.True(GameFiles.HoldsInstall(_game));

        Assert.Equal(new[] { "libxess.dll" }, GameFiles.Remove(_game, true));

        Assert.False(GameFiles.HoldsInstall(_game));
        Assert.Equal("updated game xess", File.ReadAllText(Path.Combine(_game, "libxess.dll")));
        Assert.Equal("game dxgi", File.ReadAllText(Path.Combine(_game, "dxgi.dll")));
        Assert.False(File.Exists(Path.Combine(_game, "b.dll")));
        Assert.Null(GameFiles.ReadManifest(_game));
        Assert.Equal("game xess", File.ReadAllText(Path.Combine(_game, GameManifest.Folder, "originals", "libxess.dll")));

        GameFiles.RecoverOrphan(_game, _ => false);

        Assert.Equal("updated game xess", File.ReadAllText(Path.Combine(_game, "libxess.dll")));
        Assert.False(Directory.Exists(Path.Combine(_game, GameManifest.Folder)));
    }

    [Fact]
    public void ALockedFileStopsTheOrphanRecoveryAndTheGamesOriginalStaysBackedUp()
    {
        File.WriteAllText(Path.Combine(_game, "dxgi.dll"), "game dxgi");
        GameFiles.Apply(_game, Sources(("dxgi.dll", "panel dxgi")), null);
        var dxgi = Path.Combine(_game, "dxgi.dll");

        using (new FileStream(dxgi, FileMode.Open, FileAccess.Read, FileShare.None))
        {
            Assert.Equal(new[] { "dxgi.dll" }, GameFiles.Remove(_game));
            Assert.Equal("running", Assert.Throws<UpscalerException>(() => GameFiles.RecoverOrphan(_game, _ => false)).Code);
        }

        Assert.Equal("game dxgi", File.ReadAllText(Path.Combine(_game, GameManifest.Folder, "backup", "dxgi.dll")));
        GameFiles.RecoverOrphan(_game, _ => false);
        Assert.Equal("game dxgi", File.ReadAllText(dxgi));
        Assert.False(Directory.Exists(Path.Combine(_game, GameManifest.Folder)));
    }

    [Fact]
    public void AFileTheGameReplacedIsStillClearedAsAnOrphanWithItsStaleBackup()
    {
        File.WriteAllText(Path.Combine(_game, "dxgi.dll"), "game dxgi");
        GameFiles.Apply(_game, Sources(("dxgi.dll", "panel dxgi")), null);
        File.WriteAllText(Path.Combine(_game, "dxgi.dll"), "updated dxgi");

        Assert.Equal(new[] { "dxgi.dll" }, GameFiles.Remove(_game));
        GameFiles.RecoverOrphan(_game, _ => false);

        Assert.Equal("updated dxgi", File.ReadAllText(Path.Combine(_game, "dxgi.dll")));
        Assert.False(Directory.Exists(Path.Combine(_game, GameManifest.Folder)));
    }

    [Fact]
    public void AnyFailureWhilePlacingRollsTheGameBack()
    {
        File.WriteAllText(Path.Combine(_game, "dxgi.dll"), "game dxgi");
        var calls = 0;

        Assert.Throws<InvalidOperationException>(() => GameFiles.Apply(_game, Sources(("a.dll", "a"), ("dxgi.dll", "panel dxgi")), null, (source, destination) =>
        {
            if (++calls == 2)
            {
                throw new InvalidOperationException("boom");
            }
            File.Copy(source, destination, false);
        }));

        Assert.Equal("game dxgi", File.ReadAllText(Path.Combine(_game, "dxgi.dll")));
        Assert.False(File.Exists(Path.Combine(_game, "a.dll")));
        Assert.False(Directory.Exists(Path.Combine(_game, GameManifest.Folder)));
    }

    [Fact]
    public void ProtectedLibrariesAndBackupsAreClearedFromALeftoverInstall()
    {
        File.WriteAllText(Path.Combine(_game, "dxgi.dll"), "game dxgi");
        GameFiles.Apply(_game, Sources(("dxgi.dll", "panel dxgi")), null, protect: true);
        var meta = Path.Combine(_game, GameManifest.Folder);
        File.Delete(Path.Combine(meta, GameManifest.FileName));

        GameFiles.RecoverOrphan(_game, _ => false);

        Assert.Equal("game dxgi", File.ReadAllText(Path.Combine(_game, "dxgi.dll")));
        Assert.False(Directory.Exists(meta));
    }

    [Fact]
    public void ReadOnlyLeftoversDoNotKeepTheManifestFolderAlive()
    {
        GameFiles.Apply(_game, Sources(("dxgi.dll", "panel dxgi")), null, protect: true);
        var stale = Path.Combine(_game, GameManifest.Folder, "backup", "stale.dll");
        Directory.CreateDirectory(Path.GetDirectoryName(stale)!);
        File.WriteAllText(stale, "old");
        File.SetAttributes(stale, FileAttributes.ReadOnly);

        Assert.Empty(GameFiles.Remove(_game));

        Assert.False(Directory.Exists(Path.Combine(_game, GameManifest.Folder)));
        Assert.False(File.Exists(Path.Combine(_game, "dxgi.dll")));
    }

    [Fact]
    public void RemovingAReframeworkInstallTakesOutWhatItGeneratedAndKeepsTheGamesOwnFiles()
    {
        File.WriteAllText(Path.Combine(_game, "config.ini"), "game config");
        Directory.CreateDirectory(Path.Combine(_game, "reframework"));
        File.WriteAllText(Path.Combine(_game, "reframework", "mine.lua"), "user");
        GameFiles.Apply(_game, Sources(("dinput8.dll", "panel fw"), (ReframeworkConfig.FileName, "REFrameworkConfig_MenuOpen=false")), "[OptiScaler]");
        File.WriteAllText(Path.Combine(_game, "re2_framework_log.txt"), "log");
        File.WriteAllText(Path.Combine(_game, "reframework_crash.txt"), "crash");
        File.WriteAllText(Path.Combine(_game, "ref_ui.ini"), "ui");
        Directory.CreateDirectory(Path.Combine(_game, "_storage_", "inner"));
        File.WriteAllText(Path.Combine(_game, "_storage_", "inner", "x.bin"), "x");
        File.WriteAllText(Path.Combine(_game, "unrelated.txt"), "keep");

        Assert.Empty(GameFiles.Remove(_game, true));

        Assert.False(File.Exists(Path.Combine(_game, "re2_framework_log.txt")));
        Assert.False(File.Exists(Path.Combine(_game, "reframework_crash.txt")));
        Assert.False(File.Exists(Path.Combine(_game, "ref_ui.ini")));
        Assert.False(Directory.Exists(Path.Combine(_game, "_storage_")));
        Assert.False(File.Exists(Path.Combine(_game, "dinput8.dll")));
        Assert.Equal("game config", File.ReadAllText(Path.Combine(_game, "config.ini")));
        Assert.Equal("user", File.ReadAllText(Path.Combine(_game, "reframework", "mine.lua")));
        Assert.Equal("keep", File.ReadAllText(Path.Combine(_game, "unrelated.txt")));
    }

    [Fact]
    public void TheGamesOwnSettingsAndAnotherToolsLibrariesSurviveARemovalEvenWhenCreatedAfterTheInstall()
    {
        GameFiles.Apply(_game, Sources(("dinput8.dll", "panel fw"), (ReframeworkConfig.FileName, "REFrameworkConfig_MenuOpen=false")), "[OptiScaler]");
        File.WriteAllText(Path.Combine(_game, "config.ini"), "game settings");
        Directory.CreateDirectory(Path.Combine(_game, "_storage_"));
        File.WriteAllText(Path.Combine(_game, "_storage_", "amd_fidelityfx_upscaler_dx12.dll"), "helix");

        Assert.Empty(GameFiles.Remove(_game));

        Assert.Equal("game settings", File.ReadAllText(Path.Combine(_game, "config.ini")));
        Assert.Equal("helix", File.ReadAllText(Path.Combine(_game, "_storage_", "amd_fidelityfx_upscaler_dx12.dll")));
    }

    [Theory]
    [InlineData("data/settings.json", false)]
    [InlineData("autorun/mine.lua", true)]
    [InlineData("plugins/extra.dll", true)]
    public void AReframeworkFolderCreatedSinceTheInstallGoesOnlyWithoutUserScriptsOrPlugins(string file, bool kept)
    {
        GameFiles.Apply(_game, Sources(("dinput8.dll", "panel fw"), (ReframeworkConfig.FileName, "REFrameworkConfig_MenuOpen=false")), "[OptiScaler]");
        var path = Path.Combine(_game, "reframework", file.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        File.WriteAllText(path, "x");

        Assert.Empty(GameFiles.Remove(_game, true));

        Assert.Equal(kept, File.Exists(path));
    }

    [Theory]
    [InlineData(null)]
    [InlineData("[OptiScaler]")]
    public void ReframeworkLoadedAsReShade64TakesItsRuntimeFilesOutWhateverTheEngine(string? ini)
    {
        File.WriteAllText(Path.Combine(_game, "reframework_crash.txt"), "mine");
        GameFiles.Apply(_game, Sources(("d3d12.dll", "panel"), ("ReShade64.dll", "panel fw"), (ReframeworkConfig.FileName, "REFrameworkConfig_MenuOpen=false")), ini);
        File.WriteAllText(Path.Combine(_game, "re2_framework_log.txt"), "log");
        File.WriteAllText(Path.Combine(_game, "ReShade.log"), "log");
        Directory.CreateDirectory(Path.Combine(_game, "reframework", "data"));
        File.WriteAllText(Path.Combine(_game, "reframework", "data", "x.json"), "x");

        Assert.Empty(GameFiles.Remove(_game, true));

        Assert.False(File.Exists(Path.Combine(_game, "re2_framework_log.txt")));
        Assert.False(File.Exists(Path.Combine(_game, "ReShade.log")));
        Assert.False(Directory.Exists(Path.Combine(_game, "reframework")));
        Assert.Equal("mine", File.ReadAllText(Path.Combine(_game, "reframework_crash.txt")));
    }

    [Fact]
    public void AReinstallKeepsWhatReframeworkWroteWhileItRan()
    {
        GameFiles.Apply(_game, Sources(("dinput8.dll", "panel fw"), (ReframeworkConfig.FileName, "REFrameworkConfig_MenuOpen=false")), "[OptiScaler]");
        Directory.CreateDirectory(Path.Combine(_game, "reframework", "data"));
        File.WriteAllText(Path.Combine(_game, "reframework", "data", "settings.json"), "mine");
        File.WriteAllText(Path.Combine(_game, "ref_ui.ini"), "ui");

        Assert.Empty(GameFiles.Remove(_game, false));

        Assert.Equal("mine", File.ReadAllText(Path.Combine(_game, "reframework", "data", "settings.json")));
        Assert.Equal("ui", File.ReadAllText(Path.Combine(_game, "ref_ui.ini")));
        Assert.False(File.Exists(Path.Combine(_game, "dinput8.dll")));
    }

    private void ModFolderInstall(bool preexisting)
    {
        if (preexisting)
        {
            Directory.CreateDirectory(Path.Combine(_game, "ERSS2"));
        }
        GameFiles.Apply(_game, Sources(("ERSS2/ERSS2Loader.dll", "mod")), null);
        foreach (var log in new[] { "ERSS-FG.log", "sl.log", "imgui_ERSS-FG.ini" })
        {
            File.WriteAllText(Path.Combine(_game, "ERSS2", log), "runtime");
        }
    }

    [Fact]
    public void AFolderTheInstallCreatedForAModGoesWithWhatTheModWroteOnAFinalRemoval()
    {
        ModFolderInstall(false);

        Assert.Empty(GameFiles.Remove(_game, true));

        Assert.False(Directory.Exists(Path.Combine(_game, "ERSS2")));
        Assert.False(Directory.Exists(Path.Combine(_game, GameManifest.Folder)));
    }

    [Fact]
    public void AFileTheUserPutInAFolderTheInstallCreatedSurvivesWithItsFolder()
    {
        ModFolderInstall(false);
        File.WriteAllText(Path.Combine(_game, "ERSS2", "my-preset.toml"), "mine");

        Assert.Empty(GameFiles.Remove(_game, true));

        Assert.Equal(new[] { "my-preset.toml" }, Directory.GetFiles(Path.Combine(_game, "ERSS2")).Select(Path.GetFileName));
    }

    [Theory]
    [InlineData("..\\Outside")]
    [InlineData("ERSS2/../../Outside")]
    [InlineData("C:\\Windows")]
    public void AManifestFolderOutsideTheGameIsNeverTouched(string entry)
    {
        File.WriteAllText(Path.Combine(_outside, "x.log"), "not panel's");
        var meta = Path.Combine(_game, GameManifest.Folder);
        Directory.CreateDirectory(meta);
        File.WriteAllText(Path.Combine(meta, GameManifest.FileName),
            "{\"files\": {}, \"backups\": [], \"dirs\": [" + System.Text.Json.JsonSerializer.Serialize(entry) + "], \"configuration\": {}, \"owned\": []}");

        Assert.Equal("unsafe_folder", Assert.Throws<UpscalerException>(() => GameFiles.Remove(_game, true)).Code);

        Assert.True(File.Exists(Path.Combine(_outside, "x.log")));
    }

    [Fact]
    public void AManifestFolderBehindAJunctionIsNeverTouched()
    {
        Directory.CreateDirectory(Path.Combine(_outside, "inner"));
        File.WriteAllText(Path.Combine(_outside, "inner", "x.log"), "not panel's");
        if (!Junction(Path.Combine(_game, "link"), _outside))
        {
            return;
        }
        var meta = Path.Combine(_game, GameManifest.Folder);
        Directory.CreateDirectory(meta);
        File.WriteAllText(Path.Combine(meta, GameManifest.FileName), "{\"files\": {}, \"backups\": [], \"dirs\": [\"link/inner\"], \"configuration\": {}, \"owned\": []}");

        Assert.Equal("unsafe_folder", Assert.Throws<UpscalerException>(() => GameFiles.Remove(_game, true)).Code);

        Assert.True(File.Exists(Path.Combine(_outside, "inner", "x.log")));
    }

    [Fact]
    public void PanelsOwnFolderReplacedByAJunctionIsRefused()
    {
        File.WriteAllText(Path.Combine(_outside, GameManifest.FileName), "{\"files\": {}, \"backups\": [], \"dirs\": [], \"configuration\": {}, \"owned\": []}");
        File.WriteAllText(Path.Combine(_outside, "x.log"), "not panel's");
        if (!Junction(Path.Combine(_game, GameManifest.Folder), _outside))
        {
            return;
        }

        Assert.Equal("unsafe_folder", Assert.Throws<UpscalerException>(() => GameFiles.Remove(_game, true)).Code);

        Assert.True(File.Exists(Path.Combine(_outside, "x.log")));
    }

    [Fact]
    public void AReinstallKeepsWhatTheModWroteAndCarriesTheFolder()
    {
        ModFolderInstall(false);

        Assert.Empty(GameFiles.Remove(_game, false, out var carry));

        Assert.True(File.Exists(Path.Combine(_game, "ERSS2", "sl.log")));
        Assert.False(File.Exists(Path.Combine(_game, "ERSS2", "ERSS2Loader.dll")));
        Assert.Contains("ERSS2", carry!.Dirs);
    }

    [Fact]
    public void AFolderTheGameAlreadyHadIsNeverWiped()
    {
        ModFolderInstall(true);

        Assert.Empty(GameFiles.Remove(_game, true));

        Assert.True(File.Exists(Path.Combine(_game, "ERSS2", "sl.log")));
        Assert.False(File.Exists(Path.Combine(_game, "ERSS2", "ERSS2Loader.dll")));
    }

    [Fact]
    public void PanelsBinariesTheGameCopiedIntoStorageGoAndTheGamesOwnCopiesStay()
    {
        File.WriteAllText(Path.Combine(_game, "dxgi.dll"), "game dxgi");
        GameFiles.Apply(_game, Sources(("dxgi.dll", "optiscaler"), ("dinput8.dll", "panel fw"), (ReframeworkConfig.FileName, "REFrameworkConfig_MenuOpen=false")), "[OptiScaler]");
        var storage = Path.Combine(_game, "_storage_");
        Directory.CreateDirectory(storage);
        File.WriteAllText(Path.Combine(storage, "dxgi.dll"), "optiscaler");
        File.WriteAllText(Path.Combine(storage, "dinput8.dll"), "panel fw");
        File.WriteAllText(Path.Combine(storage, "amd_fidelityfx_dx12.dll"), "game fsr");
        File.WriteAllText(Path.Combine(storage, "steam_api64.dll"), "game steam");

        Assert.Empty(GameFiles.Remove(_game));

        Assert.False(File.Exists(Path.Combine(storage, "dinput8.dll")));
        Assert.False(File.Exists(Path.Combine(storage, "dxgi.dll")));
        Assert.Equal("game fsr", File.ReadAllText(Path.Combine(storage, "amd_fidelityfx_dx12.dll")));
        Assert.Equal("game steam", File.ReadAllText(Path.Combine(storage, "steam_api64.dll")));
        Assert.Equal("game dxgi", File.ReadAllText(Path.Combine(_game, "dxgi.dll")));
    }

    [Fact]
    public void ACopyOfTheGamesOwnDxgiInStorageStaysAndStorageGoesWhenOnlyPanelsCopiesWereInIt()
    {
        File.WriteAllText(Path.Combine(_game, "dxgi.dll"), "game dxgi");
        GameFiles.Apply(_game, Sources(("dxgi.dll", "optiscaler"), ("dinput8.dll", "panel fw"), (ReframeworkConfig.FileName, "REFrameworkConfig_MenuOpen=false")), "[OptiScaler]");
        var storage = Path.Combine(_game, "_storage_");
        Directory.CreateDirectory(storage);
        File.WriteAllText(Path.Combine(storage, "dxgi.dll"), "game dxgi");

        Assert.Empty(GameFiles.Remove(_game));

        Assert.Equal("game dxgi", File.ReadAllText(Path.Combine(storage, "dxgi.dll")));

        Directory.Delete(storage, true);
        File.Delete(Path.Combine(_game, "dxgi.dll"));
        GameFiles.Apply(_game, Sources(("dxgi.dll", "optiscaler"), ("dinput8.dll", "panel fw"), (ReframeworkConfig.FileName, "REFrameworkConfig_MenuOpen=false")), "[OptiScaler]");
        Directory.CreateDirectory(storage);
        File.WriteAllText(Path.Combine(storage, "dxgi.dll"), "optiscaler");
        File.WriteAllText(Path.Combine(storage, "dinput8.dll"), "panel fw");

        Assert.Empty(GameFiles.Remove(_game, true));

        Assert.False(Directory.Exists(storage));
    }

    [Fact]
    public void AnInstallWithoutASnapshotLeavesTheRuntimeFilesAlone()
    {
        GameFiles.Apply(_game, Sources(("dinput8.dll", "panel fw"), (ReframeworkConfig.FileName, "REFrameworkConfig_MenuOpen=false")), "[OptiScaler]");
        var path = Path.Combine(_game, GameManifest.Folder, GameManifest.FileName);
        File.WriteAllText(path, System.Text.RegularExpressions.Regex.Replace(File.ReadAllText(path), @",\s*""preexisting"": \[\]", ""));
        File.WriteAllText(Path.Combine(_game, "config.ini"), "game config");

        GameFiles.Remove(_game);

        Assert.Equal("game config", File.ReadAllText(Path.Combine(_game, "config.ini")));
    }

    [Fact]
    public void TwoSpellingsOfOneFileAreOneManifestEntryOnWindows()
    {
        var manifest = new GameManifest();
        manifest.Set("Bin/A.dll", null);
        manifest.Set("bin/a.dll", "hash");

        var windows = RuntimeInformation.IsOSPlatform(OSPlatform.Windows);
        Assert.Equal(windows ? 1 : 2, manifest.Files.Count);
        Assert.Equal(windows, manifest.Owns("BIN/A.DLL"));
    }

    public void Dispose()
    {
        foreach (var link in Directory.GetDirectories(_root, "*", SearchOption.AllDirectories)
                     .Where(path => (File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0).ToList())
        {
            Directory.Delete(link);
        }
        foreach (var file in Directory.GetFiles(_root, "*", SearchOption.AllDirectories))
        {
            File.SetAttributes(file, FileAttributes.Normal);
        }
        Directory.Delete(_root, true);
    }

    private IReadOnlyList<KeyValuePair<string, string>> Sources(params (string Relative, string Text)[] files)
    {
        var result = new List<KeyValuePair<string, string>>();
        foreach (var (relative, text) in files)
        {
            var path = Path.Combine(_sources, Guid.NewGuid().ToString("N"));
            File.WriteAllText(path, text);
            result.Add(new KeyValuePair<string, string>(relative, path));
        }
        return result;
    }

    internal static bool Junction(string link, string target)
    {
        try
        {
            using var process = Process.Start(new ProcessStartInfo("cmd.exe", "/c mklink /J \"" + link + "\" \"" + target + "\"")
            {
                CreateNoWindow = true,
                UseShellExecute = false,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
            })!;
            process.StandardOutput.ReadToEnd();
            process.StandardError.ReadToEnd();
            process.WaitForExit();
            return process.ExitCode == 0 && Directory.Exists(link);
        }
        catch (Exception error) when (error is System.ComponentModel.Win32Exception or InvalidOperationException or IOException)
        {
            return false;
        }
    }
}
