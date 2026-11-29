using System.Reflection;
using PanelDeControl.Core.Data;

namespace PanelDeControl.Core.Upscalers;

/// <summary>Games whose page says something up front, from <c>shared/upscalers/notices.json</c> (Linux reads the same file).</summary>
public static class UpscalerNotices
{
    private const string Resource = "PanelDeControl.Core.Upscalers.notices.json";

    private static readonly Lazy<IReadOnlyDictionary<string, string>> Table = new Lazy<IReadOnlyDictionary<string, string>>(Load);

    public static IReadOnlyDictionary<string, string> All => Table.Value;

    /// <summary>The notice key for a Steam appid, or null.</summary>
    public static string? For(string? steamAppId) =>
        steamAppId is not null && Table.Value.TryGetValue(steamAppId, out var key) ? key : null;

    /// <summary>The Linux condition: shown until the recipe's game config is in place (or when the recipe sets none).</summary>
    public static bool ConfigPending(UpscalerGameDetail detail) =>
        detail.Recipe?.GameConfig != true || detail.Install?.GameConfig?.Any(item => item.State is "missing" or "failed") == true;

    public static string? NoticeFor(UpscalerGameDetail detail) =>
        ConfigPending(detail) ? For(detail.Game.AppId) : null;

    /// <summary>The Linux condition: the in-game settings are the OptiScaler route's.</summary>
    public static IReadOnlyList<UpscalerGameSetting> GameSettingsFor(UpscalerGameDetail detail, string? engine) =>
        engine == "optiscaler" ? detail.Recipe?.GameSettings ?? Array.Empty<UpscalerGameSetting>() : Array.Empty<UpscalerGameSetting>();

    private static IReadOnlyDictionary<string, string> Load()
    {
        using var stream = typeof(UpscalerNotices).Assembly.GetManifestResourceStream(Resource)
            ?? throw new InvalidOperationException(Resource);
        using var buffer = new MemoryStream();
        stream.CopyTo(buffer);
        var table = new Dictionary<string, string>(StringComparer.Ordinal);
        foreach (var member in ((DataObject)DataValue.Parse(buffer.ToArray())).Members)
        {
            if (member.Value is DataString text)
            {
                table[member.Key] = text.Value;
            }
        }

        return table;
    }
}
