using System.Text.Json;
using System.Text.Json.Nodes;
using System.Runtime.InteropServices;
using PanelDeControl.Core.Hud;

namespace PanelDeControl.Hardware.Hud;

internal sealed record HudSettings(JsonElement Json)
{
    internal bool Enabled => Json.GetProperty("enabled").GetBoolean();
    internal int Rate => Json.GetProperty("rateHz").GetInt32();
    internal string? Shortcut => Json.TryGetProperty("shortcut", out var value) ? value.GetString() : null;

    internal static HudSettings Parse(string? json) =>
        new(JsonSerializer.Deserialize<JsonElement>(HudModel.Normalize(json)));
}

internal sealed class HudSettingsStore
{
    private readonly string path;
    private readonly object gate = new();
    private volatile HudSettings current = HudSettings.Parse(null);
    private volatile bool loaded;

    // AppData is virtualized and removed when Setup replaces the widget package.
    internal static string DefaultPath()
    {
        var savedGames = new Guid("4C5C32FF-BB9D-43B0-B5B4-2D72E54EAAA4");
        var result = SHGetKnownFolderPath(ref savedGames, 0, IntPtr.Zero, out var path);
        try
        {
            var folder = result == 0 ? Marshal.PtrToStringUni(path) : null;
            return Path.Combine(folder ?? Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "PanelDeControl", "hud.json");
        }
        finally
        {
            Marshal.FreeCoTaskMem(path);
        }
    }

    [DllImport("shell32.dll")]
    private static extern int SHGetKnownFolderPath(ref Guid id, uint flags, IntPtr token, out IntPtr path);

    internal HudSettingsStore(string path) => this.path = path;

    internal HudSettings Current
    {
        get
        {
            if (!loaded)
            {
                try
                {
                    Load();
                }
                catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
                {
                    // Another program has the file open; the next look tries again.
                }
            }
            return current;
        }
    }

    // Saving over a file that could not be read would lose the person's designs.
    private void Load()
    {
        lock (gate)
        {
            if (loaded)
            {
                return;
            }
            if (File.Exists(path))
            {
                var json = File.ReadAllText(path);
                if (!HudModel.CanRead(json))
                {
                    CompanionLog.Write("hud.load", "unreadable");
                    File.Copy(path, path + ".bad", overwrite: true);
                }
                current = HudSettings.Parse(json);
            }
            loaded = true;
        }
    }

    internal HudSettings SetEnabled(bool enabled)
    {
        lock (gate)
        {
            Load();
            var json = JsonNode.Parse(current.Json.GetRawText())!.AsObject();
            json["enabled"] = enabled;
            json["mode"] = "v2";
            return Save(json.ToJsonString());
        }
    }

    internal HudSettings Save(string json)
    {
        lock (gate)
        {
            Load();
            var next = HudSettings.Parse(json);
            Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            var temp = path + ".tmp";
            File.WriteAllText(temp, next.Json.GetRawText());
            File.Move(temp, path, overwrite: true);
            current = next;
            return next;
        }
    }
}
