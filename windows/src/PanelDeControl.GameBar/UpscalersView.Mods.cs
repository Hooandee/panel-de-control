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
    private readonly VisibleStackPanel sourcesPanel = new() { Spacing = 6 };
    private readonly VisibleStackPanel modPanel = new() { Spacing = 6 };
    private readonly VisibleStackPanel modHost = new() { Spacing = 6, Visibility = Visibility.Collapsed };
    private readonly PasswordBox passwordBox = new() { Visibility = Visibility.Collapsed };
    private readonly System.Collections.Generic.Dictionary<string, UpscalerCandidate> suggestions = new();

    private const string ModKey = "";
    private (string Key, string Text, bool Antivirus)? sourceError;
    private UpscalerCandidate? attempted;
    private UpscalerCandidate? lockedFile;
    private Button? usePasswordButton;

    private UIElement BuildSourcesEditor()
    {
        var title = new TextBlock { Style = Resource<Style>("PdcBodyStyle"), FontWeight = FontWeights.SemiBold, Text = Localized("UpscalersSourcesTitle") };
        passwordBox.Header = Localized("UpscalersModPassword");
        passwordBox.PasswordChanged += (_, _) => RefreshUsePassword();
        passwordBox.KeyDown += (_, args) =>
        {
            if (args.Key == Windows.System.VirtualKey.Enter)
            {
                UsePassword();
            }
        };
        sourcesPanel.Children.Add(title);
        sourcesPanel.Children.Add(modPanel);
        return sourcesPanel;
    }

    private static string ShortName(string name) => name.Length > 30 ? name.Substring(0, 17) + "…" + name.Substring(name.Length - 12) : name;

    private void RenderSources()
    {
        var idle = !gameBusy && !settingsBusy && !jobRunning && !loadingGame;
        var mod = detail?.Mod;
        var blocked = mod is { Blocked: true };
        var present = mod is { Removed: not true, Blocked: not true } ? mod : null;
        var sparking = UpscalerModNeed.Sparking(detail);
        if (sparking)
        {
            idle = idle && detail!.Game.Running != true && !detail.Game.Updating && detail.Install is null;
        }
        var needed = sparking || UpscalerModNeed.Known(detail) && detail!.Recipe?.Needs?.Contains("mod") == true;
        var modGame = UpscalerModNeed.Known(detail) || mod is not null;
        var card = needed || mod is not null;
        var modParent = card ? modHost : sourcesPanel;
        if (modPanel.Parent != modParent)
        {
            (modPanel.Parent as Panel)?.Children.Remove(modPanel);
            modParent.Children.Insert(card ? 0 : 1, modPanel);
        }

        (passwordBox.Parent as Panel)?.Children.Remove(passwordBox);
        modPanel.Children.Clear();
        sourcesPanel.Visibility = detail is not null && advancedOpen && modGame && !card ? Visibility.Visible : Visibility.Collapsed;
        modHost.Visibility = card ? Visibility.Visible : Visibility.Collapsed;
        modPanel.Visibility = detail is not null && modGame ? Visibility.Visible : Visibility.Collapsed;
        if (detail is null || !modGame)
        {
            return;
        }

        if (!card)
        {
            var add = new Button { IsEnabled = idle };
            Prepare(add, "UpscalersModAdd", (_, _) => Browse(ModKey));
            modPanel.Children.Add(add);
            AddSourceError(modPanel, ModKey);
            if (passwordBox.Visibility == Visibility.Visible)
            {
                modPanel.Children.Add(passwordBox);
            }

            return;
        }

        var modName = UpscalerModNeed.Name(detail);
        var state = mod is { Removed: true } ? Localized("UpscalersModStateRemoving")
            : blocked ? Localized("UpscalersModStateBlocked")
            : present is null ? Localized("UpscalersUserFileMissing")
            : present.Applied ? Localized("UpscalersModStateActive")
            : Localized("UpscalersModStateReady");
        var caption = present?.Filename is { Length: > 0 } filename ? ShortName(filename)
            : mod is null && needed ? Localized("UpscalersModRequired")
            : null;
        var locked = present is null && !blocked && passwordBox.Visibility == Visibility.Visible;
        if (locked)
        {
            caption = lockedFile is { } file ? ShortName(file.Filename) : null;
        }

        if (sparking)
        {
            caption = null;
            if (present is not null)
            {
                state = Localized(present.Applied ? "UpscalersStateInstalled" : "UpscalersStatusBroken");
            }
            if (detail.LaunchPending == true) state = Localized("UpscalersSteamPending");
        }
        var (border, rows) = BuildCard(modName is null ? Localized("UpscalersModTitle") : string.Format(Localized("UpscalersModNamed"), modName), state, caption);
        if (locked)
        {
            rows.Children.Add(passwordBox);
            usePasswordButton = new Button();
            Prepare(usePasswordButton, "UpscalersModUsePassword", (_, _) => UsePassword());
            rows.Children.Add(usePasswordButton);
            var cancel = new Button { IsEnabled = !gameBusy };
            Prepare(cancel, "UpscalersCancel", (_, _) => CancelPassword());
            rows.Children.Add(cancel);
            RefreshUsePassword();
            AddSourceError(rows, ModKey);
            modPanel.Children.Add(border);
            return;
        }

        if (blocked)
        {
            rows.Children.Add(new TextBlock
            {
                Text = Localized("UpscalersModBlockedNote"),
                Style = Resource<Style>("PdcWarnTextStyle"),
                TextWrapping = TextWrapping.WrapWholeWords,
            });
            rows.Children.Add(ProtectionHistoryButton());
        }

        if (suggestions.TryGetValue(ModKey, out var found) && present is null)
        {
            var use = new Button { IsEnabled = idle };
            PrepareText(use, string.Format(Localized("UpscalersUserFileUse"), found.Filename), (_, _) => UseSuggestion(ModKey));
            rows.Children.Add(use);
        }

        if (present is null && PageOf(UpscalerModNeed.Download(detail)) is { } page)
        {
            var download = DownloadButton(page, ModKey);
            download.IsEnabled = idle;
            rows.Children.Add(download);
        }

        var browse = new Button { IsEnabled = idle };
        PrepareText(browse, Localized(present is null ? "UpscalersBrowse" : "UpscalersUserFileChange"), (_, _) => Browse(ModKey));
        if (!sparking || present is null)
        {
            rows.Children.Add(browse);
        }
        if (present is not null)
        {
            var remove = new Button { IsEnabled = idle };
            PrepareText(remove, Localized("UpscalersModRemove"), (_, _) => SourceCall(ModKey, client.RemoveModAsync(selectedAppId!, Experimental), removing: true));
            remove.Style = Resource<Style>("PdcFormDangerButtonStyle");
            rows.Children.Add(remove);
        }

        AddSourceError(rows, ModKey);
        modPanel.Children.Add(border);
    }

    private void AddSourceError(Panel rows, string key)
    {
        if (sourceError is not { } error || error.Key != key)
        {
            return;
        }

        rows.Children.Add(new TextBlock
        {
            Text = error.Text,
            Style = Resource<Style>("PdcWarnTextStyle"),
            TextWrapping = TextWrapping.WrapWholeWords,
        });
        if (error.Antivirus)
        {
            rows.Children.Add(ProtectionHistoryButton());
        }
    }

    /// <summary>Looks in Downloads for the one file the game asks for; runs whenever the game is loaded or refreshed.</summary>
    private async void RefreshSuggestions(string appId)
    {
        var generation = selectionGeneration;
        var current = detail;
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
            if (appId != selectedAppId || generation != selectionGeneration || current != detail)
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

    private void RefreshUsePassword()
    {
        if (usePasswordButton is not null)
        {
            usePasswordButton.IsEnabled = !gameBusy && !settingsBusy && !jobRunning && !loadingGame && passwordBox.Password.Length > 0;
        }
    }

    private void UsePassword()
    {
        if (usePasswordButton is not { IsEnabled: true } || selectedAppId is not { } appId)
        {
            return;
        }

        if (lockedFile is { } file)
        {
            attempted = file;
            SourceCall(ModKey, client.AddModAsync(appId, file.Path, PasswordText(), Experimental));
        }
        else
        {
            Browse(ModKey);
        }
    }

    private void ClearModAttempt()
    {
        downloadGeneration++;
        suggestions.Clear();
        passwordBox.Visibility = Visibility.Collapsed;
        passwordBox.Password = string.Empty;
        lockedFile = null;
        attempted = null;
        sourceError = null;
    }

    private void CancelPassword()
    {
        ClearModAttempt();
        RenderSources();
        RenderNeeds();
    }

    private void UseSuggestion(string key)
    {
        if (selectedAppId is not { } appId || !suggestions.TryGetValue(key, out var suggestion))
        {
            return;
        }

        attempted = key == ModKey ? suggestion : null;
        SourceCall(key, key == ModKey
            ? client.AddModAsync(appId, suggestion.Path, PasswordText(), Experimental)
            : client.AddUserFileAsync(appId, key, suggestion.Path, Experimental));
    }

    private void Browse(string key)
    {
        if (selectedAppId is { } appId)
        {
            attempted = null;
            SourceCall(key, PickFileAsync(appId, key == ModKey ? null : key, key == ModKey ? PasswordText() : null));
        }
    }

    private async System.Threading.Tasks.Task<UpscalersResponse> PickFileAsync(string appId, string? dependency, string? password)
    {
        await HideOverlayAsync();
        return await client.PickFileAsync(appId, dependency, password, Experimental);
    }

    private Button ProtectionHistoryButton()
    {
        var open = new Button();
        Prepare(open, "UpscalersOpenProtectionHistory", (_, _) => OpenPage(new Uri(UpscalerPages.ProtectionHistory)));
        return open;
    }

    private string? PasswordText() => passwordBox.Visibility == Visibility.Visible && passwordBox.Password.Length > 0 ? passwordBox.Password : null;

    private async void SourceCall(string key, System.Threading.Tasks.Task<UpscalersResponse> call, bool removing = false)
    {
        if (selectedAppId is not { } appId || gameBusy)
        {
            return;
        }

        downloadGeneration++;
        var generation = selectionGeneration;
        sourceError = null;
        gameBusy = true;
        UpdateActionState();
        var response = await call;
        gameBusy = false;
        if (appId != selectedAppId || generation != selectionGeneration)
        {
            UpdateActionState();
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
            lockedFile = null;
            RenderView();
            if (!removing && !jobRunning && !loadingGame && !settingsBusy
                && UpscalerModNeed.Activation(game, selectedBuild, selectedQuality, selectedModel, selectedRoute, Experimental, AntiCheatConfirmed()) is { } request)
            {
                await RunActionAsync(request);
                return;
            }
            ShowResult(Localized(game.LaunchPending == true ? "UpscalersSteamPending" : "UpscalersApplied"), game.LaunchPending != true);
            RefreshSuggestions(appId);
            return;
        }

        if (response.ErrorCode is "mod_password" or "mod_password_wrong" or "mod_password_invalid")
        {
            passwordBox.Visibility = Visibility.Visible;
            lockedFile = attempted ?? (response.Path is { Length: > 0 } picked
                ? new UpscalerCandidate { Path = picked, Filename = System.IO.Path.GetFileName(picked) }
                : null);
        }

        var antivirus = response.ErrorCode == "antivirus";
        sourceError = (key, antivirus ? Localized("UpscalersErrModAntivirus") : ErrorMessage(response.ErrorCode ?? "upscalers_response_unavailable"), antivirus);
        ShowResult(string.Empty, false);
        RenderSources();
        RenderNeeds();
        UpdateActionState();
    }
}
