using System;
using System.Linq;
using PanelDeControl.Core.Upscalers;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Media;

namespace PanelDeControl.GameBar;

/// <summary>What the user has to bring before the recipe is complete: files Panel cannot download and a missing runtime.</summary>
public sealed partial class UpscalersView
{
    private readonly StackPanel needsPanel = new() { Spacing = 6, Visibility = Visibility.Collapsed };

    private UIElement BuildNeedsPanel() => needsPanel;

    private void RenderNeeds()
    {
        needsPanel.Children.Clear();
        foreach (var need in detail?.Recipe?.Needs ?? Array.Empty<string>())
        {
            var key = need switch
            {
                "reframework" => "UpscalersNeedReframework",
                "nvngx_dlss" => "UpscalersNeedNvngxDlss",
                "anti_cheat_off" => "UpscalersNeedAntiCheatOff",
                _ => null,
            };
            if (key is not null)
            {
                needsPanel.Children.Add(new TextBlock
                {
                    Text = Localized(key),
                    Style = Resource<Style>("PdcCaptionStyle"),
                    TextWrapping = TextWrapping.WrapWholeWords,
                    Foreground = Resource<Brush>("PdcWarnBrush"),
                });
            }
        }

        var dependencies = detail?.Recipe?.Dependencies ?? Array.Empty<UpscalerDependencyStatus>();
        foreach (var dependency in dependencies)
        {
            var name = dependency.Name ?? dependency.Id;
            string? text = dependency switch
            {
                { State: "user_file", UserState: "missing" or null } => string.Format(Localized("UpscalersNeedUserFile"), name, dependency.Required ?? "—"),
                { State: "user_file", UserState: "avoid" } => string.Format(Localized("UpscalersNeedUserFileAvoid"), name, dependency.Required ?? "—"),
                { State: "user_file", UserState: "other_version" } => string.Format(Localized("UpscalersNeedUserFileOther"), name, dependency.Required ?? "—"),
                { State: "missing" } => string.Format(Localized("UpscalersNeedRuntime"), name),
                { State: "outdated" } => string.Format(Localized("UpscalersNeedRuntimeOutdated"), name, dependency.Required ?? "—"),
                _ => null,
            };
            if (text is null)
            {
                continue;
            }

            var line = new TextBlock
            {
                Text = text,
                Style = Resource<Style>("PdcCaptionStyle"),
                TextWrapping = TextWrapping.WrapWholeWords,
                Foreground = Resource<Brush>("PdcWarnBrush"),
            };
            needsPanel.Children.Add(line);
            if (dependency.Url is { } url && Uri.TryCreate(url, UriKind.Absolute, out var page) && page.Scheme == Uri.UriSchemeHttps)
            {
                var open = new Button { Tag = page };
                Prepare(open, "UpscalersNeedOpen", (sender, _) => OpenPage((Uri)((Button)sender).Tag));
                needsPanel.Children.Add(open);
            }

            if (dependency.State == "user_file")
            {
                AddChooser(dependency);
            }
        }

        needsPanel.Visibility = needsPanel.Children.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
    }

    private async void OpenPage(Uri? page)
    {
        if (page is null || selectedAppId is not { } appId)
        {
            return;
        }

        var opened = false;
        try
        {
            opened = (await client.OpenPageAsync(appId, page.AbsoluteUri)).Status == UpscalersResponseStatus.Ok;
        }
        catch (Exception)
        {
        }

        if (!opened)
        {
            try
            {
                opened = await Windows.System.Launcher.LaunchUriAsync(page);
            }
            catch (Exception)
            {
            }
        }

        if (!opened)
        {
            ShowResult(Localized("UpscalersErrOpenPage"), false);
        }
    }

    private void AddChooser(UpscalerDependencyStatus dependency)
    {
        if (suggestions.TryGetValue(dependency.Id, out var found))
        {
            needsPanel.Children.Add(new TextBlock
            {
                Text = string.Format(Localized("UpscalersFound"), found.Filename),
                Style = Resource<Style>("PdcCaptionStyle"),
                TextWrapping = TextWrapping.WrapWholeWords,
            });
            var use = new Button { IsEnabled = !gameBusy && !jobRunning };
            Prepare(use, "UpscalersFoundUse", (_, _) => UseSuggestion(dependency.Id));
            needsPanel.Children.Add(use);
        }

        var browse = new Button { IsEnabled = !gameBusy && !jobRunning };
        Prepare(browse, "UpscalersBrowse", (_, _) => Browse(dependency.Id));
        needsPanel.Children.Add(browse);
    }
}
