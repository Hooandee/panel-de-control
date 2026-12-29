using System.Globalization;
using System.Text.RegularExpressions;

namespace PanelDeControl.Core.Upscalers;

/// <summary>What a build is called in a list or on a cover, as <c>badgeLabel</c> does on Linux.</summary>
public static class UpscalerLabel
{
    public static string Badge(string family, string version, IReadOnlyCollection<string> models, string? model)
    {
        if (family == "proton")
        {
            return version;
        }

        var name = family switch
        {
            "xess" => "XeSS",
            "helixsr" => "HLX",
            "dittosr" => "DittoSR",
            _ => "FSR",
        };
        var lite = models.Contains("lite") && model != "full" ? " Lite" : string.Empty;
        return $"{name} {version}{lite}".Trim();
    }

    public static string? Badge(UpscalerBuild? build, string? model) =>
        build is null ? null : Badge(build, build.Version, model);

    private static string Badge(UpscalerBuild build, string version, string? model)
    {
        var labelVersion = build.Id == "fsr-4.1.1" && version == "4.1.2" ? version + " INT8" : version;
        return Badge(build.Family, labelVersion, build.Models.Select(entry => entry.Id).ToArray(), model);
    }

    public static string? ConfiguredVersion(BuildCatalog catalog, InstalledUpscaler install)
    {
        var build = catalog.Build(install.Build);
        if (build?.Id != "fsr-4.1.1")
        {
            return build?.Version;
        }

        if (install.Archive == catalog.Archives["optiscaler_beta"])
        {
            return install.Options.OptiScalerRelease == "nightly"
                && install.Components.All(component => component.Key != "amdxcffx64-4.1.1")
                ? build.Version : "4.1.1";
        }
        if (install.Archive.Length > 0 && install.Archive != catalog.Archives["optiscaler_signed"])
        {
            return build.Version;
        }

        // Older receipts kept the 0.9.4 id even when the release resolver installed a newer archive.
        var tag = install.Origins.TryGetValue(install.Archive, out var origin) ? origin.Version : null;
        var match = Regex.Match(tag ?? string.Empty, @"^v?0\.9\.([0-9]+)(?:\D|$)", RegexOptions.CultureInvariant);
        return match.Success && int.TryParse(match.Groups[1].Value, NumberStyles.None, CultureInfo.InvariantCulture, out var patch) && patch >= 5
            ? build.Version : "4.1.1";
    }

    public static string? Badge(BuildCatalog catalog, InstalledUpscaler install) =>
        catalog.Build(install.Build) is { } build && ConfiguredVersion(catalog, install) is { } version
            ? Badge(build, version, install.Options.Model)
            : null;
}
