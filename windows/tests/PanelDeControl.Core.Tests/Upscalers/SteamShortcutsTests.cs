using System.Text;
using PanelDeControl.Core.Steam;
using Xunit;

namespace PanelDeControl.Core.Tests.Upscalers;

public sealed class SteamShortcutsTests
{
    [Fact]
    public void LongLaunchOptionsDoNotHideOtherGames()
    {
        using var data = new MemoryStream();
        using (var writer = new BinaryWriter(data, Encoding.UTF8, leaveOpen: true))
        {
            Object(writer, "shortcuts", () =>
            {
                Object(writer, "0", () => Text(writer, "LaunchOptions", new string('x', 5000)));
                Object(writer, "1", () =>
                {
                    Number(writer, "appid", 0xF1234567);
                    Text(writer, "appname", "Game");
                    Text(writer, "exe", @"C:\Games\Game\game.exe");
                });
            });
            writer.Write((byte)8);
        }
        data.Position = 0;
        Assert.Equal("Game", Assert.Single(SteamShortcuts.Read(data, _ => true)).Name);
    }

    [Theory]
    [InlineData("D:/Games/Game/game.exe", 0)]
    [InlineData("C:/Games/Game/other.exe", 0)]
    [InlineData("c:/games/game/GAME.exe", 1)]
    public void DuplicateIdsRequireTheSameExecutable(string other, int expected)
    {
        using var data = new MemoryStream();
        using (var writer = new BinaryWriter(data, Encoding.UTF8, leaveOpen: true))
        {
            Object(writer, "shortcuts", () =>
            {
                var index = 0;
                foreach (var exe in new[] { @"C:\Games\Game\game.exe", other })
                {
                    Object(writer, (index++).ToString(), () =>
                    {
                        Number(writer, "appid", 0xF1234567);
                        Text(writer, "appname", "Game");
                        Text(writer, "exe", exe);
                    });
                }
            });
            writer.Write((byte)8);
        }
        data.Position = 0;
        Assert.Equal(expected, SteamShortcuts.Read(data, _ => true).Count);
    }

    [Fact]
    public void ReadsAnInstalledWindowsShortcutAndRejectsAnAbsentTarget()
    {
        using var data = new MemoryStream();
        using (var writer = new BinaryWriter(data, Encoding.UTF8, leaveOpen: true))
        {
            Object(writer, "shortcuts", () =>
            {
                Object(writer, "0", () =>
                {
                    Number(writer, "appid", 0xF1234567);
                    Text(writer, "appname", "Juego externo");
                    Text(writer, "exe", "\"C:\\Games\\Juego\\juego.exe\"");
                });
                Object(writer, "1", () =>
                {
                    Number(writer, "appid", 0xF1234568);
                    Text(writer, "appname", "Ausente");
                    Text(writer, "exe", "\"C:\\Missing\\juego.exe\"");
                });
            });
            writer.Write((byte)8);
        }

        data.Position = 0;
        var games = SteamShortcuts.Read(data, path => path == @"C:\Games\Juego\juego.exe");

        var game = Assert.Single(games);
        Assert.Equal("4045620583", game.AppId);
        Assert.Equal(@"C:\Games\Juego", game.Root);
        Assert.Equal("juego.exe", game.ShortcutExe);
        Assert.True(game.IsShortcut);
    }

    private static void Object(BinaryWriter writer, string key, Action body)
    {
        writer.Write((byte)0);
        writer.Write(Encoding.UTF8.GetBytes(key + "\0"));
        body();
        writer.Write((byte)8);
    }

    private static void Text(BinaryWriter writer, string key, string value)
    {
        writer.Write((byte)1);
        writer.Write(Encoding.UTF8.GetBytes(key + "\0" + value + "\0"));
    }

    private static void Number(BinaryWriter writer, string key, uint value)
    {
        writer.Write((byte)2);
        writer.Write(Encoding.UTF8.GetBytes(key + "\0"));
        writer.Write(value);
    }
}
