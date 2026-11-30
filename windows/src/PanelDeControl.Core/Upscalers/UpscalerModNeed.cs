using System.Text.RegularExpressions;

namespace PanelDeControl.Core.Upscalers;

/// <summary>The mod a recipe needs the user to bring, as the Linux game page names it.</summary>
public static class UpscalerModNeed
{
    private const string WikiPage = "https://github.com/optiscaler/OptiScaler/wiki/";

    private static readonly Regex Named = new(@"\(([^()]+)\)$", RegexOptions.CultureInvariant);

    /// <summary>The OptiScaler wiki names the mod in its page title: «Elden-Ring-(ERSS‐FG)» gives «ERSS-FG».</summary>
    public static string? Name(string? page)
    {
        var match = page is null ? null : Named.Match(page);
        return match is { Success: true } ? match.Groups[1].Value.Replace('‐', '-').Replace('‑', '-').Replace('–', '-') : null;
    }

    /// <summary>The recipe asks for a mod the user has not stored yet.</summary>
    public static bool Missing(UpscalerGameDetail? detail) =>
        detail?.Recipe?.Needs?.Contains("mod") == true && (detail.Mod is null || detail.Mod.Removed == true);

    /// <summary>Where to get it: a known free download, else the wiki entry that names it.</summary>
    public static string? Download(UpscalerGameDetail? detail) =>
        detail?.ModDownload
        ?? (detail?.Recipe?.Page is { Length: > 0 } page ? WikiPage + Uri.EscapeDataString(page).Replace("%28", "(").Replace("%29", ")") : null);
}
