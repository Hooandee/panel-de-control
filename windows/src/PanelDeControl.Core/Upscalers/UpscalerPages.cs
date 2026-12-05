namespace PanelDeControl.Core.Upscalers;

/// <summary>The download pages a game's page offers, and the only ones the companion opens for it.</summary>
public static class UpscalerPages
{
    public static IReadOnlyList<Uri> Allowed(UpscalerGameDetail? detail)
    {
        var pages = new List<Uri>();
        var urls = (detail?.Recipe?.Dependencies ?? Array.Empty<UpscalerDependencyStatus>()).Select(dependency => dependency.Url)
            .Append(UpscalerModNeed.Download(detail));
        foreach (var url in urls)
        {
            if (Uri.TryCreate(url, UriKind.Absolute, out var page) && page.Scheme == Uri.UriSchemeHttps
                && !pages.Any(known => known.AbsoluteUri == page.AbsoluteUri))
            {
                pages.Add(page);
            }
        }

        return pages;
    }

    /// <summary>Where the user allows a file the antivirus blocked; the only page that is not https.</summary>
    public const string ProtectionHistory = "windowsdefender://history";

    /// <summary>The page to open, or null when the URL is not https or not exactly one the game offers.</summary>
    public static Uri? Accept(string? url, UpscalerGameDetail? detail) =>
        url == ProtectionHistory || url == ProtectionHistory + "/" ? new Uri(ProtectionHistory) :
        Uri.TryCreate(url, UriKind.Absolute, out var page) && page.Scheme == Uri.UriSchemeHttps
            && Allowed(detail).Any(known => known.AbsoluteUri == page.AbsoluteUri)
            ? page
            : null;
}
