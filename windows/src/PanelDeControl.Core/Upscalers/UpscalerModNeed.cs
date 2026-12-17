using System.Text.RegularExpressions;

namespace PanelDeControl.Core.Upscalers;

/// <summary>The mod a recipe needs the user to bring, as the Linux game page names it.</summary>
public static class UpscalerModNeed
{
    public const string SparkingDownload = "https://www.nexusmods.com/dragonballsparkingzero/mods/1551?tab=files&file_id=3903";

    public static bool Sparking(UpscalerGameDetail? detail) =>
        detail?.Game.AppId == "1790600" && detail.ModDownload == SparkingDownload;

    public static bool NeedsUpscalerBase(UpscalerDependencyStatus[]? dependencies) =>
        dependencies?.Any(item => item.Id == "puredark-upscaler-base" && item.UserState is "missing" or "avoid") == true;

    private static readonly Regex Named = new(@"\(([^()]+)\)$", RegexOptions.CultureInvariant);

    /// <summary>The OptiScaler wiki names the mod in its page title: «Elden-Ring-(ERSS‐FG)» gives «ERSS-FG».</summary>
    public static string? Name(string? page)
    {
        var match = page is null ? null : Named.Match(page);
        return match is { Success: true } ? match.Groups[1].Value.Replace('‐', '-').Replace('‑', '-').Replace('–', '-') : null;
    }

    /// <summary>Only the games in the shared mod table have a mod to bring, and a recipe that asks for a user file never does.</summary>
    public static bool Known(UpscalerGameDetail? detail) =>
        Sparking(detail) || detail is not null && UserMods.Downloads.ContainsKey(detail.Game.AppId)
        && detail.Recipe?.Dependencies?.Any(dependency => dependency.State == "user_file") != true;

    /// <summary>The recipe asks for a mod the user has not stored yet.</summary>
    public static bool Missing(UpscalerGameDetail? detail) =>
        (Sparking(detail) || Known(detail) && detail!.Recipe?.Needs?.Contains("mod") == true)
        && (detail!.Mod is null || detail.Mod.Removed == true || detail.Mod.Blocked == true);

    public static UpscalersRequest? Activation(UpscalerGameDetail detail, string? build, string? quality, string? model,
        string? route, bool experimental, bool confirmed)
    {
        if (!experimental || Sparking(detail) || Missing(detail) || detail.Game.Running == true || detail.Game.Updating
            || detail.Foreign is not null || detail.Game.State == UpscalerGameStates.Foreign
            || detail.AntiCheat && !confirmed || detail.Recipe is { Installable: false }
            || detail.Recipe?.Dependencies?.Any(item => item.State is "missing" or "outdated"
                || item.State == "user_file" && item.UserState is not ("ready" or "other_version")) == true)
        {
            return null;
        }

        if (detail.Install is { } installed)
        {
            return installed is { Engine: UpscalerEngines.OptiScaler, Status: UpscalerGameStates.Installed, Build.Length: > 0 }
                ? UpscalersRequest.Install(detail.Game.AppId, installed.Build, installed.Quality, installed.Model, experimental,
                    installed.Sharpness, installed.FrameGen == true, installed.FrameGenRoute, confirmed, installed.OptiScalerRelease)
                : null;
        }

        return build is not null && detail.Builds.Any(item => item.Id == build && UpscalerEngines.Of(item) == UpscalerEngines.OptiScaler)
            ? detail.InstallRequest(build, quality, model, experimental, confirmed, route) : null;
    }

    public static string? Name(UpscalerGameDetail? detail) => Sparking(detail) ? "DBSZ Upscaler 1.4.0" : Known(detail) ? Name(detail!.Recipe?.Page) : null;

    /// <summary>Where to get it: the known free download of the shared mod table, never a wiki page.</summary>
    public static string? Download(UpscalerGameDetail? detail) =>
        Sparking(detail) ? SparkingDownload : Known(detail) ? UserMods.Downloads[detail!.Game.AppId] : null;
}
