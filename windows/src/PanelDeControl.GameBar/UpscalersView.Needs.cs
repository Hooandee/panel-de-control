using System;
using System.Linq;
using System.Threading.Tasks;
using PanelDeControl.Core.Upscalers;
using Windows.UI.Text;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Media;

namespace PanelDeControl.GameBar;

/// <summary>What the user has to bring before the recipe is complete: files Panel cannot download and a missing runtime.</summary>
public sealed partial class UpscalersView
{
    private readonly VisibleStackPanel needsPanel = new() { Spacing = 6, Visibility = Visibility.Collapsed };

    /// <summary>Hides the Game Bar overlay so the file dialog or the browser opened next is not left behind it.</summary>
    public Func<Task>? HideOverlay { get; set; }

    private UIElement BuildNeedsPanel() => needsPanel;

    private async Task HideOverlayAsync()
    {
        if (HideOverlay is not { } hide)
        {
            return;
        }

        try
        {
            await hide();
        }
        catch (Exception)
        {
        }
    }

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
                    Style = Resource<Style>("PdcWarnTextStyle"),
                    TextWrapping = TextWrapping.WrapWholeWords,
                });
            }
        }

        var dependencies = detail?.Recipe?.Dependencies ?? Array.Empty<UpscalerDependencyStatus>();
        foreach (var dependency in dependencies)
        {
            if (dependency.State == "user_file")
            {
                needsPanel.Children.Add(BuildUserFileCard(dependency));
                continue;
            }

            var name = dependency.Name ?? dependency.Id;
            string? text = dependency switch
            {
                { State: "missing" } => string.Format(Localized("UpscalersNeedRuntime"), name),
                { State: "outdated" } => string.Format(Localized("UpscalersNeedRuntimeOutdated"), name, dependency.Required ?? "—"),
                _ => null,
            };
            if (text is null)
            {
                continue;
            }

            needsPanel.Children.Add(new TextBlock
            {
                Text = text,
                Style = Resource<Style>("PdcWarnTextStyle"),
                TextWrapping = TextWrapping.WrapWholeWords,
            });
            if (PageOf(dependency.Url) is { } page)
            {
                needsPanel.Children.Add(DownloadButton(page));
            }
        }

        needsPanel.Visibility = needsPanel.Children.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
    }

    private static Uri? PageOf(string? url) =>
        url is not null && Uri.TryCreate(url, UriKind.Absolute, out var page) && page.Scheme == Uri.UriSchemeHttps ? page : null;

    private static void PrepareText(Button button, string text, RoutedEventHandler click)
    {
        Prepare(button, "UpscalersBrowse", click);
        button.Content = text;
    }

    private Button DownloadButton(Uri page, string? source = null)
    {
        var open = new Button { IsEnabled = !gameBusy && !jobRunning && !settingsBusy && !loadingGame };
        Prepare(open, "UpscalersNeedOpen", (_, _) => OpenPage(page, source));
        return open;
    }

    /// <summary>The card of a file only the user can bring, with the same rows as Linux: status, the file found in Downloads, download, choose or change, remove.</summary>
    private UIElement BuildUserFileCard(UpscalerDependencyStatus dependency)
    {
        var idle = !gameBusy && !jobRunning && !settingsBusy && !loadingGame;
        var state = dependency.UserState ?? "missing";
        var missing = state == "missing";
        var page = PageOf(dependency.Url);
        var status = missing ? Localized("UpscalersUserFileMissing") : dependency.Installed ?? dependency.Filename ?? string.Empty;
        var caption = missing
            ? string.Format(Localized("UpscalersUserFileWhere"), dependency.Required ?? "—", page is null ? string.Empty : page.Host.Replace("www.", string.Empty))
            : state == "avoid" ? string.Format(Localized("UpscalersUserFileAvoid"), dependency.Installed ?? string.Empty, dependency.Required ?? "—")
            : state == "other_version" ? string.Format(Localized("UpscalersUserFileRecommended"), dependency.Required ?? "—")
            : null;

        var (card, rows) = BuildCard(dependency.Name ?? dependency.Id, status, caption);
        if (suggestions.TryGetValue(dependency.Id, out var found) && (missing || found.Filename != dependency.Filename))
        {
            var use = new Button { IsEnabled = idle };
            PrepareText(use, string.Format(Localized("UpscalersUserFileUse"), found.Filename), (_, _) => UseSuggestion(dependency.Id));
            rows.Children.Add(use);
        }

        if (state != "ready" && page is not null)
        {
            rows.Children.Add(DownloadButton(page, dependency.Id));
        }

        var browse = new Button { IsEnabled = idle };
        PrepareText(browse, Localized(missing ? "UpscalersBrowse" : "UpscalersUserFileChange"), (_, _) => Browse(dependency.Id));
        rows.Children.Add(browse);
        if (!missing)
        {
            var remove = new Button { IsEnabled = idle };
            PrepareText(remove, Localized("UpscalersModRemove"), (_, _) => SourceCall(dependency.Id, client.RemoveUserFileAsync(selectedAppId!, dependency.Id, Experimental), removing: true));
            remove.Style = Resource<Style>("PdcFormDangerButtonStyle");
            rows.Children.Add(remove);
        }

        AddSourceError(rows, dependency.Id);
        return card;
    }

    /// <summary>A card with the name and its status on one line and an optional caption under it; the caller adds the action rows to the returned stack.</summary>
    private (Border Card, StackPanel Rows) BuildCard(string title, string status, string? caption)
    {
        var header = new Grid();
        header.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        header.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        var name = new TextBlock
        {
            Text = title,
            Style = Resource<Style>("PdcBodyStyle"),
            FontWeight = FontWeights.SemiBold,
            TextWrapping = TextWrapping.WrapWholeWords,
        };
        var state = new TextBlock
        {
            Text = status,
            Style = Resource<Style>("PdcCaptionStyle"),
            Margin = new Thickness(8, 0, 0, 0),
            VerticalAlignment = VerticalAlignment.Center,
            TextWrapping = TextWrapping.WrapWholeWords,
        };
        Grid.SetColumn(state, 1);
        header.Children.Add(name);
        header.Children.Add(state);
        var rows = new StackPanel { Spacing = 6 };
        rows.Children.Add(header);
        if (!string.IsNullOrEmpty(caption))
        {
            rows.Children.Add(new TextBlock { Text = caption, Style = Resource<Style>("PdcCaptionStyle"), TextWrapping = TextWrapping.WrapWholeWords });
        }

        var card = new Border { Style = Resource<Style>("PdcInsetCardStyle"), Child = rows };
        return (card, rows);
    }

    private async void OpenPage(Uri? page, string? source = null)
    {
        if (page is null || selectedAppId is not { } appId)
        {
            return;
        }

        var watch = ++downloadGeneration;
        await HideOverlayAsync();
        var started = DateTime.UtcNow;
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

        if (watch != downloadGeneration || appId != selectedAppId) return;
        if (!opened)
        {
            ShowResult(Localized("UpscalersErrOpenPage"), false);
        }
        else if (source is not null && Experimental)
        {
            await WatchDownloadAsync(appId, source, started, watch);
        }
    }

    private int downloadGeneration;

    private async Task WatchDownloadAsync(string appId, string key, DateTime started, int watch)
    {
        UpscalerCandidate? previous = null;
        bool Watching() => watch == downloadGeneration && selectedAppId == appId && Experimental
            && !jobRunning && !gameBusy && DateTime.UtcNow - started < TimeSpan.FromMinutes(10);
        while (Watching())
        {
            await Task.Delay(TimeSpan.FromSeconds(2));
            if (!Watching()) return;
            var response = await client.SuggestFileAsync(appId, key == ModKey ? null : key);
            if (!Watching()) return;
            var file = response.Candidates?.Candidates.FirstOrDefault();
            if (file is not null && UserSourceMatch.StableDownload(previous, file, started)
                && !settingsBusy && !loadingGame && detail is { } game)
            {
                if (key == ModKey ? !UpscalerModNeed.Missing(game)
                    : game.Recipe?.Dependencies?.Any(item => item.Id == key && item.State == "user_file" && item.UserState != "ready") != true)
                {
                    return;
                }
                suggestions[key] = file;
                UseSuggestion(key);
                return;
            }
            previous = file;
        }
    }
}
