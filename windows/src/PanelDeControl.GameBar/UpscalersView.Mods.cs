using System;
using System.Linq;
using PanelDeControl.Core.Upscalers;
using Windows.UI.Text;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Media;

namespace PanelDeControl.GameBar;

/// <summary>Files the user brings: a game mod and the files a recipe cannot download, picked from Downloads or by path.</summary>
public sealed partial class UpscalersView
{
    private readonly StackPanel sourcesPanel = new() { Spacing = 6 };
    private readonly StackPanel modPanel = new() { Spacing = 6 };
    private readonly StackPanel modHost = new() { Spacing = 6, Visibility = Visibility.Collapsed };
    private readonly TextBlock modNeedText = new();
    private readonly Button modOpenButton = new();
    private readonly TextBlock modStatus = new();
    private readonly StackPanel candidateList = new() { Spacing = 4 };
    private readonly TextBox sourcePathBox = new();
    private readonly PasswordBox passwordBox = new() { Visibility = Visibility.Collapsed };
    private readonly Button addModButton = new();
    private readonly Button removeModButton = new();
    private readonly StackPanel dependencyButtons = new() { Spacing = 4 };
    private string? sourcesAppId;

    private UIElement BuildSourcesEditor()
    {
        var title = new TextBlock { Style = Resource<Style>("PdcBodyStyle"), FontWeight = FontWeights.SemiBold, Text = Localized("UpscalersSourcesTitle") };
        modStatus.Style = Resource<Style>("PdcCaptionStyle");
        modStatus.TextWrapping = TextWrapping.WrapWholeWords;
        CollapseWhenEmpty(modStatus);
        modNeedText.Style = Resource<Style>("PdcCaptionStyle");
        modNeedText.TextWrapping = TextWrapping.WrapWholeWords;
        modNeedText.Foreground = Resource<Brush>("PdcWarnBrush");
        Prepare(modOpenButton, "UpscalersNeedOpen", (_, _) => OpenPage(modOpenButton.Tag as Uri));
        sourcePathBox.Header = Localized("UpscalersSourcePath");
        sourcePathBox.TextChanged += (_, _) => UpdateActionState();
        passwordBox.Header = Localized("UpscalersModPassword");
        Prepare(addModButton, "UpscalersModAdd", (_, _) => AddMod());
        Prepare(removeModButton, "UpscalersModRemove", (_, _) => SourceCall(client.RemoveModAsync(selectedAppId!, Experimental)));
        sourcesPanel.Children.Add(title);
        modPanel.Children.Add(modNeedText);
        modPanel.Children.Add(modOpenButton);
        modPanel.Children.Add(modStatus);
        modPanel.Children.Add(candidateList);
        modPanel.Children.Add(sourcePathBox);
        modPanel.Children.Add(passwordBox);
        modPanel.Children.Add(addModButton);
        modPanel.Children.Add(removeModButton);
        sourcesPanel.Children.Add(modPanel);
        sourcesPanel.Children.Add(dependencyButtons);
        return sourcesPanel;
    }

    private void RenderSources()
    {
        var idle = !gameBusy && !settingsBusy && !jobRunning && !loadingGame;
        var needsMod = UpscalerModNeed.Missing(detail);
        var modParent = needsMod ? modHost : sourcesPanel;
        if (modPanel.Parent != modParent)
        {
            (modPanel.Parent as Panel)?.Children.Remove(modPanel);
            modParent.Children.Insert(needsMod ? 0 : 1, modPanel);
        }

        sourcesPanel.Visibility = detail is not null && advancedOpen && (UpscalerModNeed.Known(detail) || detail.Recipe?.Dependencies?.Any(dependency => dependency.State == "user_file") == true || detail.Mod is not null) ? Visibility.Visible : Visibility.Collapsed;
        modHost.Visibility = needsMod ? Visibility.Visible : Visibility.Collapsed;
        modPanel.Visibility = needsMod || sourcesPanel.Visibility == Visibility.Visible ? Visibility.Visible : Visibility.Collapsed;
        var modName = UpscalerModNeed.Name(detail);
        modNeedText.Text = needsMod ? Localized("UpscalersNeedMod") + (modName is null ? string.Empty : " (" + modName + ")") : string.Empty;
        modNeedText.Visibility = needsMod ? Visibility.Visible : Visibility.Collapsed;
        modOpenButton.Tag = needsMod && Uri.TryCreate(UpscalerModNeed.Download(detail), UriKind.Absolute, out var modPage) && modPage.Scheme == Uri.UriSchemeHttps ? modPage : null;
        modOpenButton.Visibility = modOpenButton.Tag is null ? Visibility.Collapsed : Visibility.Visible;
        var mod = detail?.Mod is { Removed: not true } stored ? stored : null;
        modStatus.Text = mod is null
            ? !needsMod && detail?.ModDownload is { } page ? Localized("UpscalersModWhere") + " " + page : string.Empty
            : string.Format(Localized("UpscalersModStored"), mod.Filename, mod.Count) + (mod.Applied ? " · " + Localized("UpscalersModApplied") : string.Empty);
        addModButton.IsEnabled = idle && sourcePathBox.Text.Trim().Length > 0;
        removeModButton.Visibility = mod is not null ? Visibility.Visible : Visibility.Collapsed;
        removeModButton.IsEnabled = idle;
        var files = detail?.Recipe?.Dependencies?.Where(dependency => dependency.State == "user_file").ToList() ?? new();
        if (dependencyButtons.Children.Count != files.Count * 2 || dependencyButtons.Tag as string != detail?.Game.AppId)
        {
            dependencyButtons.Children.Clear();
            dependencyButtons.Tag = detail?.Game.AppId;
            foreach (var dependency in files)
            {
                var use = new Button { Tag = dependency.Id };
                Prepare(use, "UpscalersUserFileAdd", (_, _) => AddUserFile(dependency.Id));
                use.Content = string.Format(Localized("UpscalersUserFileAdd"), dependency.Name ?? dependency.Id);
                var remove = new Button { Tag = dependency.Id };
                Prepare(remove, "UpscalersUserFileRemove", (_, _) => SourceCall(client.RemoveUserFileAsync(selectedAppId!, dependency.Id, Experimental)));
                remove.Content = string.Format(Localized("UpscalersUserFileRemove"), dependency.Name ?? dependency.Id);
                dependencyButtons.Children.Add(use);
                dependencyButtons.Children.Add(remove);
            }
        }

        foreach (var button in dependencyButtons.Children.OfType<Button>())
        {
            var dependency = files.FirstOrDefault(item => item.Id == button.Tag as string);
            var removing = dependencyButtons.Children.IndexOf(button) % 2 == 1;
            button.Visibility = removing && dependency?.UserState is not ("ready" or "other_version" or "avoid") ? Visibility.Collapsed : Visibility.Visible;
            button.IsEnabled = idle && (removing || sourcePathBox.Text.Trim().Length > 0);
        }

        if (modPanel.Visibility == Visibility.Visible && detail is not null && sourcesAppId != detail.Game.AppId)
        {
            sourcesAppId = detail.Game.AppId;
            LoadCandidates(detail.Game.AppId);
        }
    }

    private async void LoadCandidates(string appId)
    {
        candidateList.Children.Clear();
        var response = await client.ModCandidatesAsync(appId);
        if (appId != selectedAppId || response.Candidates is not { } found)
        {
            return;
        }

        foreach (var candidate in found.Candidates)
        {
            var pick = new Button { Tag = candidate.Path };
            Prepare(pick, "UpscalersSourcePath", (_, _) =>
            {
                sourcePathBox.Text = candidate.Path;
                UpdateActionState();
            });
            pick.Content = candidate.Filename;
            candidateList.Children.Add(pick);
        }
    }

    private void AddMod()
    {
        var password = passwordBox.Visibility == Visibility.Visible && passwordBox.Password.Length > 0 ? passwordBox.Password : null;
        SourceCall(client.AddModAsync(selectedAppId!, sourcePathBox.Text.Trim(), password, Experimental));
    }

    private void AddUserFile(string dependency, string? path = null) =>
        SourceCall(client.AddUserFileAsync(selectedAppId!, dependency, path ?? sourcePathBox.Text.Trim(), Experimental));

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

        if (response.Status == UpscalersResponseStatus.Ok && response.Game is { } game)
        {
            detail = game;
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
