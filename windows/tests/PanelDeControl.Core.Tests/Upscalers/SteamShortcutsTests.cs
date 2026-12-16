using System.Text;
using PanelDeControl.Core.Steam;
using Xunit;

namespace PanelDeControl.Core.Tests.Upscalers;

public sealed class SteamShortcutsTests
{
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
