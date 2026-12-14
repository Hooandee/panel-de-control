using System;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;
using PanelDeControl.Core.Updates;
using Windows.System.UserProfile;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Automation;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Shapes;

namespace PanelDeControl.GameBar;

public sealed partial class ControlPanelWidget
{
    private readonly UpdatesClient updatesClient = new();
    private readonly SemaphoreSlim updateGate = new(1, 1);
    private DateTimeOffset nextUpdateRefresh;
    private UpdateResponse? updateStatus;
    private bool updateAutoApplying;
    private Ellipse? updateBadge;
    private bool updateNotesOpen;

    private void LocalizeUpdates()
    {
        UpdateTitle.Text = Localized("UpdateTitle");
        UpdateCheckButton.Content = Localized("UpdateCheck");
        UpdateInstallButton.Content = Localized("UpdateInstall");
        UpdateNotesButton.Content = Localized("UpdateNotes");
        UpdateAutoLabel.Text = Localized("UpdateAuto");
        AutomationProperties.SetName(UpdateAutoToggle, Localized("UpdateAuto"));
        ShowUpdateStatus();
    }

    private void AttachUpdateBadge(Panel tabContent)
    {
        updateBadge = new Ellipse
        {
            Style = Components.Style("PdcStatusDotStyle"),
            Visibility = Visibility.Collapsed,
        };
        tabContent.Children.Add(updateBadge);
    }

    private Task RefreshUpdatesAsync() => SendUpdateAsync(new UpdateRequest(UpdateCommand.Status));

    private static bool UpdateBusy(UpdatePhase phase) =>
        phase is UpdatePhase.Checking or UpdatePhase.Downloading or UpdatePhase.Installing;

    private async void UpdateCheck_Click(object sender, RoutedEventArgs args)
    {
        await SendUpdateAsync(new UpdateRequest(UpdateCommand.Check), UpdatePhase.Checking);
    }

    private async void UpdateInstall_Click(object sender, RoutedEventArgs args)
    {
        await SendUpdateAsync(new UpdateRequest(UpdateCommand.Install), UpdatePhase.Downloading);
    }

    private async void UpdateAutoToggle_Toggled(object sender, RoutedEventArgs args)
    {
        if (updateAutoApplying || updateStatus is null || UpdateAutoToggle.IsOn == updateStatus.Auto)
        {
            return;
        }

        await SendUpdateAsync(new UpdateRequest(UpdateCommand.SetAuto, UpdateAutoToggle.IsOn));
    }

    private async void UpdateNotes_Click(object sender, RoutedEventArgs args)
    {
        if (updateNotesOpen || updateStatus is not { Latest: { } latest } status)
        {
            return;
        }

        var language = GlobalizationPreferences.Languages.Count > 0 ? ReleaseNotes.LanguageFor(GlobalizationPreferences.Languages[0]) : null;
        var dialog = new ContentDialog
        {
            Title = string.Format(Localized("UpdateNotesTitle"), latest),
            Content = ReleaseNotesView(ReleaseNotes.ForLanguage(status.Notes, language)),
            PrimaryButtonText = Localized("UpdateInstall"),
            SecondaryButtonText = status.PageUrl is null ? string.Empty : Localized("UpdateNotesGitHub"),
            CloseButtonText = Localized("UpdateNotesClose"),
            // No DefaultButton: Windows would swap the primary button for its own accent style.
            DefaultButton = ContentDialogButton.None,
            Style = Components.Style("PdcDialogStyle"),
        };

        updateNotesOpen = true;
        ContentDialogResult result;
        try
        {
            result = await dialog.ShowAsync();
        }
        catch (Exception exception)
        {
            CrashLog.Write("updates.notes", exception);
            return;
        }
        finally
        {
            updateNotesOpen = false;
        }

        if (result == ContentDialogResult.Primary)
        {
            await SendUpdateAsync(new UpdateRequest(UpdateCommand.Install), UpdatePhase.Downloading);
        }
        else if (result == ContentDialogResult.Secondary && Uri.TryCreate(status.PageUrl, UriKind.Absolute, out var page))
        {
            try
            {
                await MinimizeOverlayAsync();
                await Windows.System.Launcher.LaunchUriAsync(page);
            }
            catch (Exception exception)
            {
                CrashLog.Write("updates.notes", exception);
            }
        }
    }

    private static FrameworkElement ReleaseNotesView(IReadOnlyList<ReleaseNotesSection> sections)
    {
        var body = new StackPanel { Spacing = 8, Margin = new Thickness(4, 4, 16, 4) };
        if (sections.Count == 0)
        {
            body.Children.Add(new TextBlock { Text = Localized("UpdateNotesEmpty"), Style = Components.Style("PdcMutedStyle") });
        }

        foreach (var section in sections)
        {
            if (section.Heading is { } heading)
            {
                body.Children.Add(new TextBlock { Text = heading, Margin = new Thickness(0, body.Children.Count == 0 ? 0 : 10, 0, 0), Style = Components.Style("PdcTitleStyle") });
            }

            foreach (var line in section.Lines)
            {
                var text = new TextBlock { Text = line.Text, TextWrapping = TextWrapping.WrapWholeWords, Style = Components.Style("PdcBodyStyle") };
                if (!line.Bullet)
                {
                    body.Children.Add(text);
                    continue;
                }

                var row = new Grid { ColumnSpacing = 8 };
                row.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
                row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
                row.Children.Add(new TextBlock { Text = "•", Style = Components.Style("PdcBodyStyle") });
                Grid.SetColumn(text, 1);
                row.Children.Add(text);
                body.Children.Add(row);
            }
        }

        return new ScrollViewer { Content = body, Style = Components.Style("PdcNotesScrollStyle") };
    }

    private async Task SendUpdateAsync(UpdateRequest request, UpdatePhase? showWhileWaiting = null)
    {
        if (request.Command == UpdateCommand.Status)
        {
            if (!updateGate.Wait(0))
            {
                return;
            }
        }
        else
        {
            await updateGate.WaitAsync();
        }

        UpdateResponse response;
        try
        {
            if (disposed)
            {
                return;
            }

            if (showWhileWaiting is { } waiting)
            {
                ShowUpdateStatus(waiting);
            }

            response = await updatesClient.SendAsync(request);
        }
        catch (Exception exception)
        {
            CrashLog.Write("updates", exception);
            response = UpdateResponse.Rejected("update_failed");
        }

        finally
        {
            updateGate.Release();
        }

        if (disposed)
        {
            return;
        }

        updateStatus = response.Current is null && updateStatus is { } known && response.ErrorCode is { } failure
            ? KeepLastKnown(known, failure)
            : response;
        nextUpdateRefresh = UpdateBusy(updateStatus.Phase) ? DateTimeOffset.MinValue : DateTimeOffset.UtcNow.AddSeconds(30);
        ShowUpdateStatus();
    }

    private static UpdateResponse KeepLastKnown(UpdateResponse known, string failure) => new(
        UpdatePhase.Idle,
        known.Current,
        known.Latest,
        known.PageUrl,
        known.Auto,
        known.LastCheck,
        known.Progress,
        failure,
        null,
        known.Notes);

    private void ShowUpdateStatus(UpdatePhase? waiting = null)
    {
        var status = updateStatus;
        var phase = waiting ?? status?.Phase ?? UpdatePhase.Idle;
        UpdateVersionText.Text = status?.Current is { } current
            ? string.Format(Localized("UpdateVersion"), current)
            : status is null ? string.Empty : Localized("UpdateVersionUnknown");

        var available = status?.Latest is not null;
        UpdateStatusText.Text = phase switch
        {
            UpdatePhase.Checking => Localized("UpdateChecking"),
            UpdatePhase.Downloading => string.Format(Localized("UpdateDownloading"), status?.Progress ?? 0),
            UpdatePhase.Installing => Localized("UpdateInstalling"),
            _ when status?.ErrorCode is { } error => UpdateErrorText(error),
            _ when available => string.Format(Localized("UpdateAvailable"), status!.Latest),
            _ when status?.InstalledFrom is { } previous => string.Format(Localized("UpdateInstalled"), previous),
            _ when status?.Current is not null && status.LastCheck is not null => Localized("UpdateLatest"),
            _ => string.Empty,
        };
        UpdateStatusText.Visibility = UpdateStatusText.Text.Length == 0 ? Visibility.Collapsed : Visibility.Visible;

        var busy = UpdateBusy(phase);
        UpdateInstallButton.Visibility = available && !busy ? Visibility.Visible : Visibility.Collapsed;
        UpdateCheckButton.IsEnabled = !busy && status is not null;
        UpdateNotesButton.Visibility = available ? Visibility.Visible : Visibility.Collapsed;
        UpdateNotesButton.IsEnabled = !busy;

        updateAutoApplying = true;
        UpdateAutoToggle.IsOn = status?.Auto ?? true;
        updateAutoApplying = false;
        UpdateAutoToggle.IsEnabled = !busy && status?.Current is not null;

        if (updateBadge is not null)
        {
            updateBadge.Visibility = available ? Visibility.Visible : Visibility.Collapsed;
        }
    }

    private static string UpdateErrorText(string errorCode) => errorCode switch
    {
        "update_no_digest" => Localized("UpdateErrorUnverified"),
        "update_download_failed" => Localized("UpdateErrorDownload"),
        "update_hash_mismatch" => Localized("UpdateErrorMismatch"),
        "update_cancelled" => Localized("UpdateErrorCancelled"),
        "update_install_failed" => Localized("UpdateErrorInstall"),
        "update_state_failed" => Localized("UpdateErrorSave"),
        "update_none" => Localized("UpdateLatest"),
        _ => Localized("UpdateErrorCheck"),
    };
}
