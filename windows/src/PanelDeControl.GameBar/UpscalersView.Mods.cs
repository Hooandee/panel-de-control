using System;
using System.Linq;
using PanelDeControl.Core.Upscalers;
using Windows.UI.Text;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Media;

namespace PanelDeControl.GameBar;

/// <summary>Files the user brings: a game mod and the files a recipe cannot download, found in Downloads or chosen in the file dialog.</summary>
public sealed partial class UpscalersView
{
    private readonly StackPanel sourcesPanel = new() { Spacing = 6 };
    private readonly StackPanel modPanel = new() { Spacing = 6 };
    private readonly StackPanel modHost = new() { Spacing = 6, Visibility = Visibility.Collapsed };
    private readonly TextBlock modNeedText = new();
    private readonly Button modOpenButton = new();
    private readonly TextBlock modStatus = new();
    private readonly TextBlock modFoundText = new();
    private readonly Button modUseButton = new();
    private readonly Button modBrowseButton = new();
    private readonly PasswordBox passwordBox = new() { Visibility = Visibility.Collapsed };
    private readonly Button removeModButton = new();
    private readonly StackPanel dependencyButtons = new() { Spacing = 4 };
    private readonly System.Collections.Generic.Dictionary<string, UpscalerCandidate> suggestions = new();

    private const string ModKey = "";

    private UIElement BuildSourcesEditor()
    {
        var title = new TextBlock { Style = Resource<Style>("PdcBodyStyle"), FontWeight = FontWeights.SemiBold, Text = Localized("UpscalersSourcesTitle") };
        modStatus.Style = Resource<Style>("PdcCaptionStyle");
        modStatus.TextWrapping = TextWrapping.WrapWholeWords;
        CollapseWhenEmpty(modStatus);
        modNeedText.Style = Resource<Style>("PdcCaptionStyle");
        modNeedText.TextWrapping = TextWrapping.WrapWholeWords;
        modNeedText.Foreground = Resource<Brush>("PdcWarnBrush");
        modFoundText.Style = Resource<Style>("PdcCaptionStyle");
        modFoundText.TextWrapping = TextWrapping.WrapWholeWords;
        Prepare(modOpenButton, "UpscalersNeedOpen", (_, _) => OpenPage(modOpenButton.Tag as Uri));
        Prepare(modUseButton, "UpscalersFoundUse", (_, _) => UseSuggestion(ModKey));
        Prepare(modBrowseButton, "UpscalersBrowse", (_, _) => Browse(ModKey));
        passwordBox.Header = Localized("UpscalersModPassword");
        Prepare(removeModButton, "UpscalersModRemove", (_, _) => SourceCall(client.RemoveModAsync(selectedAppId!, Experimental)));
        sourcesPanel.Children.Add(title);
        modPanel.Children.Add(modNeedText);
        modPanel.Children.Add(modOpenButton);
        modPanel.Children.Add(modFoundText);
        modPanel.Children.Add(modUseButton);
        modPanel.Children.Add(modBrowseButton);
        modPanel.Children.Add(passwordBox);
        modPanel.Children.Add(modStatus);
        modPanel.Children.Add(removeModButton);
        sourcesPanel.Children.Add(modPanel);
        sourcesPanel.Children.Add(dependencyButtons);
        return sourcesPanel;
    }

    private void RenderSources()
    {
        var idle = !gameBusy && !settingsBusy && !jobRunning && !loadingGame;
        var needsMod = UpscalerModNeed.Missing(detail);
        var hasMod = detail?.Mod is { Removed: not true };
        var modGame = UpscalerModNeed.Known(detail) || hasMod;
        var modParent = needsMod ? modHost : sourcesPanel;
        if (modPanel.Parent != modParent)
        {
            (modPanel.Parent as Panel)?.Children.Remove(modPanel);
            modParent.Children.Insert(needsMod ? 0 : 1, modPanel);
        }

        var files = detail?.Recipe?.Dependencies?.Where(dependency => dependency.State == "user_file").ToList() ?? new();
        sourcesPanel.Visibility = detail is not null && advancedOpen && (modGame || files.Count > 0) ? Visibility.Visible : Visibility.Collapsed;
        modHost.Visibility = needsMod ? Visibility.Visible : Visibility.Collapsed;
        modPanel.Visibility = needsMod || (modGame && sourcesPanel.Visibility == Visibility.Visible) ? Visibility.Visible : Visibility.Collapsed;
        var modName = UpscalerModNeed.Name(detail);
        modNeedText.Text = needsMod ? Localized("UpscalersNeedMod") + (modName is null ? string.Empty : " (" + modName + ")") : string.Empty;
        modNeedText.Visibility = needsMod ? Visibility.Visible : Visibility.Collapsed;
        modOpenButton.Tag = needsMod && Uri.TryCreate(UpscalerModNeed.Download(detail), UriKind.Absolute, out var modPage) && modPage.Scheme == Uri.UriSchemeHttps ? modPage : null;
        modOpenButton.Visibility = modOpenButton.Tag is null ? Visibility.Collapsed : Visibility.Visible;
        var found = needsMod && suggestions.TryGetValue(ModKey, out var suggestion) ? suggestion : null;
        modFoundText.Text = found is null ? string.Empty : string.Format(Localized("UpscalersFound"), found.Filename);
        modFoundText.Visibility = found is null ? Visibility.Collapsed : Visibility.Visible;
        modUseButton.Visibility = modFoundText.Visibility;
        modUseButton.IsEnabled = idle;
        modBrowseButton.IsEnabled = idle;
        var mod = hasMod ? detail!.Mod : null;
        modStatus.Text = mod is null
            ? string.Empty
            : string.Format(Localized("UpscalersModStored"), mod.Filename, mod.Count) + (mod.Applied ? " · " + Localized("UpscalersModApplied") : string.Empty);
        removeModButton.Visibility = mod is not null ? Visibility.Visible : Visibility.Collapsed;
        removeModButton.IsEnabled = idle;
        if (dependencyButtons.Children.Count != files.Count * 2 || dependencyButtons.Tag as string != detail?.Game.AppId)
        {
            dependencyButtons.Children.Clear();
            dependencyButtons.Tag = detail?.Game.AppId;
            foreach (var dependency in files)
            {
                var browse = new Button { Tag = dependency.Id };
                Prepare(browse, "UpscalersUserFileAdd", (_, _) => Browse(dependency.Id));
                browse.Content = string.Format(Localized("UpscalersUserFileAdd"), dependency.Name ?? dependency.Id);
                var remove = new Button { Tag = dependency.Id };
                Prepare(remove, "UpscalersUserFileRemove", (_, _) => SourceCall(client.RemoveUserFileAsync(selectedAppId!, dependency.Id, Experimental)));
                remove.Content = string.Format(Localized("UpscalersUserFileRemove"), dependency.Name ?? dependency.Id);
                dependencyButtons.Children.Add(browse);
                dependencyButtons.Children.Add(remove);
            }
        }

        foreach (var button in dependencyButtons.Children.OfType<Button>())
        {
            var dependency = files.FirstOrDefault(item => item.Id == button.Tag as string);
            var removing = dependencyButtons.Children.IndexOf(button) % 2 == 1;
            button.Visibility = removing && dependency?.UserState is not ("ready" or "other_version" or "avoid") ? Visibility.Collapsed : Visibility.Visible;
            button.IsEnabled = idle;
        }
    }

    /// <summary>Looks in Downloads for the one file the game asks for; runs whenever the game is loaded or refreshed.</summary>
    private async void RefreshSuggestions(string appId)
    {
        var keys = new System.Collections.Generic.List<string>();
        if (UpscalerModNeed.Missing(detail))
        {
            keys.Add(ModKey);
        }

        keys.AddRange((detail?.Recipe?.Dependencies ?? Array.Empty<UpscalerDependencyStatus>())
            .Where(dependency => dependency.State == "user_file" && dependency.UserState is not "ready").Select(dependency => dependency.Id));
        var next = new System.Collections.Generic.Dictionary<string, UpscalerCandidate>();
        foreach (var key in keys)
        {
            var response = await client.SuggestFileAsync(appId, key == ModKey ? null : key);
            if (appId != selectedAppId)
            {
                return;
            }

            if (response.Candidates?.Candidates is { Length: > 0 } list)
            {
                next[key] = list[0];
            }
        }

        suggestions.Clear();
        foreach (var item in next)
        {
            suggestions[item.Key] = item.Value;
        }

        RenderSources();
        RenderNeeds();
    }

    private void UseSuggestion(string key)
    {
        if (selectedAppId is not { } appId || !suggestions.TryGetValue(key, out var suggestion))
        {
            return;
        }

        SourceCall(key == ModKey
            ? client.AddModAsync(appId, suggestion.Path, PasswordText(), Experimental)
            : client.AddUserFileAsync(appId, key, suggestion.Path, Experimental));
    }

    private void Browse(string key)
    {
        if (selectedAppId is { } appId)
        {
            SourceCall(client.PickFileAsync(appId, key == ModKey ? null : key, key == ModKey ? PasswordText() : null, Experimental));
        }
    }

    private string? PasswordText() => passwordBox.Visibility == Visibility.Visible && passwordBox.Password.Length > 0 ? passwordBox.Password : null;

    private async void SourceCall(System.Threading.Tasks.Task<UpscalersResponse> call)
    {
        if (selectedAppId is not { } appId || gameBusy)
        {
            return;
        }

        gameBusy = true;
        UpdateActionState();
        var response = await call;
        gameBusy = false;
        if (appId != selectedAppId)
        {
            return;
        }

        if (response.ErrorCode == "cancelled")
        {
            UpdateActionState();
            return;
        }

        if (response.Status == UpscalersResponseStatus.Ok && response.Game is { } game)
        {
            detail = game;
            suggestions.Clear();
            passwordBox.Visibility = Visibility.Collapsed;
            passwordBox.Password = string.Empty;
            ShowResult(Localized("UpscalersApplied"), true);
            RenderView();
            return;
        }

        if (response.ErrorCode is "mod_password" or "mod_password_wrong" or "mod_password_invalid")
        {
            passwordBox.Visibility = Visibility.Visible;
        }

        ShowResult(ErrorMessage(response.ErrorCode ?? "upscalers_response_unavailable"), false);
        UpdateActionState();
    }
}
