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
