using System.Text;
using PanelDeControl.Core.FileSystem;
using PanelDeControl.Hardware.Upscalers;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class SteamShortcutInventoryTests
{
    [Fact]
    public void ARealShortcutAppearsAndResolvesToItsExecutableFolder()
    {
        var files = new MemoryWindowsFiles();
        files.Add(@"C:\Steam\userdata\12\config\shortcuts.vdf", Shortcut(0xF1234567, "Juego externo", @"C:\Games\Juego\juego.exe"));
        files.Add(@"C:\Games\Juego\juego.exe", new byte[] { 1 });
        var games = new SteamGames(files, () => new[] { @"C:\Steam" });

        var row = Assert.Single(games.All());
        Assert.Equal("4045620583", row.AppId);
        Assert.Equal(@"C:\Games\Juego", games.Find(row.AppId)!.Root);
        Assert.True(row.IsShortcut);
    }

    [Fact]
    public void ARunningShortcutIsFoundByTheTruncatedIdSteamPublishes()
    {
        var files = new MemoryWindowsFiles();
        files.Add(@"C:\Steam\userdata\12\config\shortcuts.vdf", Shortcut(4058597676, "Juego externo", @"C:\Games\Juego\juego.exe"));
        files.Add(@"C:\Games\Juego\juego.exe", new byte[] { 1 });
        var games = new SteamGames(files, () => new[] { @"C:\Steam" });

        Assert.Equal("4058597676", games.FindRunning(15288620)!.AppId);
        Assert.Null(games.FindRunning(15288621));
    }

    [Fact]
    public void ShortcutsUseOnlyTheActiveProfileAndNeverTargetSteamOrAStore()
    {
        var files = new MemoryWindowsFiles();
        foreach (var (profile, exe) in new[] { ("12", @"C:\Games\game.exe"), ("13", @"C:\Games\other.exe") })
        {
            files.Add($@"C:\Steam\userdata\{profile}\config\shortcuts.vdf", Shortcut(0xF1234567, "Juego", exe));
            files.Add(exe, new byte[] { 1 });
        }

        var games = new SteamGames(files, () => new[] { @"C:\Steam" }, activeProfile: () => "13");
        Assert.Equal("other.exe", Assert.Single(games.All()).ShortcutExe);
        foreach (var exe in new[] { @"C:\Steam\steam.exe", @"C:\Steam\other.exe", @"C:\Epic\EpicGamesLauncher.exe" })
        {
            files.Add(exe, new byte[] { 1 });
            files.Add(@"C:\Steam\userdata\13\config\shortcuts.vdf", Shortcut(0xF1234567, "Juego", exe));
            Assert.Empty(games.All());
            Assert.Null(games.Find("4045620583"));
        }
    }

    [Fact]
    public void XboxInventoryUsesRegisteredIdentityAndRejectsDigitalExtras()
    {
        var files = new MemoryWindowsFiles();
        files.Add(@"C:\XboxGames\Game\Content\MicrosoftGame.config", Encoding.UTF8.GetBytes("<Game configVersion=\"1\"><Identity Name=\"Publisher.Game\"/><ExecutableList><Executable Name=\"game.exe\"/></ExecutableList><ShellVisuals DefaultDisplayName=\"Juego Xbox\"/></Game>"));
        files.Add(@"C:\XboxGames\Game\Content\game.exe", new byte[] { 1 });
        files.Add(@"C:\XboxGames\Halo Art\Content\MicrosoftGame.config", Encoding.UTF8.GetBytes("<Game configVersion=\"1\"><Identity Name=\"Microsoft.ProjectMeteoriteDigitalExtras\"/><ExecutableList><Executable Name=\"HCEDigitalExtrasApp.exe\"/></ExecutableList><ShellVisuals DefaultDisplayName=\"Halo: Campaign Evolved - Digital Story &amp; Art Collection\"/></Game>"));
        files.Add(@"C:\XboxGames\Halo Art\Content\HCEDigitalExtrasApp.exe", new byte[] { 1 });
        var packages = new[]
        {
            new XboxRegisteredPackage("Publisher.Game", @"C:\Program Files\WindowsApps\Publisher.Game_1", false, false),
            new XboxRegisteredPackage("Microsoft.ProjectMeteoriteDigitalExtras", @"C:\Program Files\WindowsApps\Microsoft.ProjectMeteoriteDigitalExtras_1", false, false),
        };

        var reasons = new List<string>();
        var rows = XboxGameInventory.Discover(files, new[] { @"C:\" }, packages, reasons.Add);

        var game = Assert.Single(rows);
        Assert.Equal("Juego Xbox", game.Name);
        Assert.Equal(@"C:\XboxGames\Game\Content", game.Root);
        Assert.True(game.IsXbox);
        Assert.False(game.IsProtected);
        Assert.Contains("flat_supplement", reasons);
    }

    [Fact]
    public void XboxMigrationNeverChoosesAnUnconfirmedCopy()
    {
        var files = new MemoryWindowsFiles();
        var volumes = new[] { @"D:\", @"C:\" };
        foreach (var volume in volumes)
        {
            files.Add(volume + @"XboxGames\Game\Content\MicrosoftGame.config", Encoding.UTF8.GetBytes("<Game><Identity Name=\"Publisher.Game\"/><Executable Name=\"game.exe\"/><ShellVisuals DefaultDisplayName=\"Game\"/></Game>"));
            files.Add(volume + @"XboxGames\Game\Content\game.exe", new byte[] { 1 });
        }
        var active = new XboxRegisteredPackage("Publisher.Game", @"D:\XboxGames\Game\Content\", false, false);
        var game = Assert.Single(XboxGameInventory.Discover(files, volumes, new[] { active }));
        Assert.Equal(@"D:\XboxGames\Game\Content", game.Root);
        Assert.False(game.IsProtected);
        var alias = new XboxRegisteredPackage("Publisher.Game", @"C:\Program Files\WindowsApps\Publisher.Game_1", false, false);
        Assert.Empty(XboxGameInventory.Discover(files, volumes, new[] { alias }));
    }

    [Fact]
    public void RegisteredPackageInWindowsAppsIsVisibleButProtected()
    {
        var files = new MemoryWindowsFiles();
        var location = @"C:\Program Files\WindowsApps\Publisher.Game_1";
        files.Add(location + @"\MicrosoftGame.config", Encoding.UTF8.GetBytes("<Game><Identity Name=\"Publisher.Game\"/><ExecutableList><Executable Name=\"game.exe\"/></ExecutableList><ShellVisuals DefaultDisplayName=\"Juego Xbox\"/></Game>"));

        var game = Assert.Single(XboxGameInventory.Discover(files, new[] { @"C:\" }, new[] { new XboxRegisteredPackage("Publisher.Game", location, false, false) }));

        Assert.True(game.IsProtected);
        Assert.Equal(location, game.Root);
    }

    private static byte[] Shortcut(uint id, string name, string exe)
    {
        using var buffer = new MemoryStream();
        using var writer = new BinaryWriter(buffer, Encoding.UTF8, leaveOpen: true);
        Object("shortcuts", () => Object("0", () =>
        {
            writer.Write((byte)2); Word("appid"); writer.Write(id);
            writer.Write((byte)1); Word("appname"); Word(name);
            writer.Write((byte)1); Word("exe"); Word("\"" + exe + "\"");
        }));
        writer.Write((byte)8);
        return buffer.ToArray();

        void Word(string value) => writer.Write(Encoding.UTF8.GetBytes(value + "\0"));
        void Object(string key, Action body)
        {
            writer.Write((byte)0); Word(key); body(); writer.Write((byte)8);
        }
    }

    private sealed class MemoryWindowsFiles : IReadOnlyFileSystem
    {
        private readonly Dictionary<string, byte[]> files = new(StringComparer.OrdinalIgnoreCase);
        private readonly HashSet<string> directories = new(StringComparer.OrdinalIgnoreCase);

        public void Add(string path, byte[] bytes)
        {
            path = Normalize(path);
            files[path] = bytes;
            for (var slash = path.LastIndexOf('/'); slash > 0; slash = path.LastIndexOf('/', slash - 1))
            {
                directories.Add(path.Substring(0, slash));
            }
        }

        public IReadOnlyList<FileSystemEntry> List(string path)
        {
            var prefix = Normalize(path).TrimEnd('/') + "/";
            return files.Keys.Concat(directories)
                .Where(entry => entry.StartsWith(prefix, StringComparison.OrdinalIgnoreCase) && entry.IndexOf('/', prefix.Length) < 0)
                .Select(entry => new FileSystemEntry(entry.Substring(prefix.Length), directories.Contains(entry), false))
                .ToArray();
        }

        public bool IsFile(string path) => files.ContainsKey(Normalize(path));
        public bool IsDirectory(string path) => directories.Contains(Normalize(path));
        public bool Exists(string path) => IsFile(path) || IsDirectory(path);
        public bool IsSymbolicLink(string path) => false;
        public long? Length(string path) => files.TryGetValue(Normalize(path), out var data) ? data.Length : null;
        public Stream? OpenRead(string path) => files.TryGetValue(Normalize(path), out var data) ? new MemoryStream(data) : null;
        private static string Normalize(string path) => path.Replace('\\', '/').TrimEnd('/');
    }
}
