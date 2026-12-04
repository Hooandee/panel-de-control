using System.Linq;
using PanelDeControl.Core.Upscalers;
using Windows.UI.Text;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Controls;

namespace PanelDeControl.GameBar;

/// <summary>Games that need a hand: checking the install now, cancelling a job and choosing the executable.</summary>
public sealed partial class UpscalersView
{
    private readonly Button verifyButton = new();
    private readonly Button adoptButton = new();
    private readonly Button restoreForeignButton = new();
    private readonly Button cancelButton = new();
    private readonly VisibleStackPanel exePanel = new() { Spacing = 6 };
    private readonly TextBox exeBox = new();
    private readonly Button exeSaveButton = new();
    private readonly Button exeAutoButton = new();
    private bool gameBusy;

    private UIElement BuildVerifyButton()
    {
        Prepare(verifyButton, "UpscalersVerify", VerifyButton_Click);
        return verifyButton;
    }

    private UIElement BuildForeignButtons()
    {
        Prepare(adoptButton, "UpscalersAdoptForeign", (_, _) => Foreign(true));
        Prepare(restoreForeignButton, "UpscalersRestoreForeign", (_, _) => Foreign(false));
        return new VisibleStackPanel { Spacing = 6, Children = { adoptButton, restoreForeignButton } };
    }

    private UIElement BuildCancelButton()
    {
        Prepare(cancelButton, "UpscalersCancel", CancelButton_Click);
        return cancelButton;
    }

    private UIElement BuildExeEditor()
    {
        var title = new TextBlock { Style = Resource<Style>("PdcBodyStyle"), FontWeight = FontWeights.SemiBold, Text = Localized("UpscalersExeLabel") };
        Prepare(exeSaveButton, "UpscalersExeSave", (_, _) => SetExe(exeBox.Text.Trim()));
        Prepare(exeAutoButton, "UpscalersExeAuto", (_, _) => SetExe(null));
        exePanel.Children.Add(title);
        exePanel.Children.Add(exeBox);
        exePanel.Children.Add(exeSaveButton);
        exePanel.Children.Add(exeAutoButton);
        return exePanel;
    }

    private void RenderGameExtras()
    {
        var idle = !gameBusy && !settingsBusy && !jobRunning && !loadingGame;
        verifyButton.Visibility = detail?.Install is { Build.Length: > 0 } ? Visibility.Visible : Visibility.Collapsed;
        verifyButton.IsEnabled = idle;
        var foreign = detail is not null && detail.Install is null && (detail.Foreign is not null || detail.Game.State == UpscalerGameStates.Foreign);
        adoptButton.Visibility = foreign && detail!.Foreign?.Engine != "helixsr" ? Visibility.Visible : Visibility.Collapsed;
        adoptButton.IsEnabled = idle;
        restoreForeignButton.Visibility = detail is { Install: null, ForeignBackup: not null } ? Visibility.Visible : Visibility.Collapsed;
        restoreForeignButton.IsEnabled = idle;
        cancelButton.Visibility = jobRunning ? Visibility.Visible : Visibility.Collapsed;
        cancelButton.IsEnabled = jobRunning;
        exePanel.Visibility = detail is not null ? Visibility.Visible : Visibility.Collapsed;
        exeSaveButton.IsEnabled = idle && exeBox.Text.Trim().Length > 0;
        exeAutoButton.IsEnabled = idle;
        if (detail?.Exe is { } exe && FocusState.Unfocused == exeBox.FocusState && exeBox.Text != exe)
        {
            exeBox.Text = exe;
        }
    }

    private async void VerifyButton_Click(object sender, RoutedEventArgs args)
    {
        if (selectedAppId is not { } appId || gameBusy)
        {
            return;
        }

        gameBusy = true;
        UpdateActionState();
        var response = await client.VerifyAsync(appId);
        gameBusy = false;
        if (appId != selectedAppId)
        {
            return;
        }

        if (response.Status == UpscalersResponseStatus.Ok && response.Verify is { } verdict)
        {
            if (detail?.Install is { } install)
            {
                install.Verdict = verdict.Result;
                install.Observed = verdict.Observed;
                install.Provider = verdict.Provider;
                RenderStatus();
            }

            ShowResult(string.Empty, true);
        }
        else
        {
            ShowResult(ErrorMessage(response.ErrorCode ?? "upscalers_response_unavailable"), false);
        }

        UpdateActionState();
    }

    private async void CancelButton_Click(object sender, RoutedEventArgs args)
    {
        cancelButton.IsEnabled = false;
        var response = await client.CancelAsync(Experimental);
        if (response.Status != UpscalersResponseStatus.Ok)
        {
            ShowResult(ErrorMessage(response.ErrorCode ?? "upscalers_response_unavailable"), false);
        }
    }

    /// <summary>Sets another tool's upscaler aside (kept, restorable) or puts it back, then reloads the game.</summary>
    private async void Foreign(bool adopt)
    {
        if (selectedAppId is not { } appId || gameBusy)
        {
            return;
        }

        gameBusy = true;
        UpdateActionState();
        var response = adopt ? await client.AdoptForeignAsync(appId, Experimental) : await client.RestoreForeignAsync(appId, Experimental);
        gameBusy = false;
        if (appId != selectedAppId)
        {
            return;
        }

        if (response.Status == UpscalersResponseStatus.Ok)
        {
            await LoadGameAsync();
            var kept = response.Kept is { Length: > 0 } ? " · " + Localized("UpscalersForeignKept") + ": " + string.Join(", ", response.Kept) : string.Empty;
            ShowResult(Localized(adopt ? "UpscalersAdoptedForeign" : "UpscalersRestoredForeign") + kept, response.Kept is not { Length: > 0 });
        }
        else
        {
            ShowResult(ErrorMessage(response.ErrorCode ?? "upscalers_response_unavailable"), false);
            UpdateActionState();
        }
    }

    private async void SetExe(string? exe)
    {
        if (selectedAppId is not { } appId || gameBusy)
        {
            return;
        }

        gameBusy = true;
        UpdateActionState();
        var response = await client.SetExeAsync(appId, exe, Experimental);
        gameBusy = false;
        if (appId != selectedAppId)
        {
            return;
        }

        if (response.Status == UpscalersResponseStatus.Ok && response.Job is { State: UpscalerJobStates.Running } job)
        {
            jobRunning = true;
            jobKind = "install";
            jobAppId = appId;
            ShowProgress(job);
            UpdateActionState();
            StartPolling();
            return;
        }

        if (response.Status == UpscalersResponseStatus.Ok && response.Game is { } game)
        {
            detail = game;
            exeBox.Text = game.Exe ?? string.Empty;
            ShowResult(Localized("UpscalersApplied"), true);
            RenderView();
        }
        else
        {
            ShowResult(ErrorMessage(response.ErrorCode ?? "upscalers_response_unavailable"), false);
            UpdateActionState();
        }
    }
}
