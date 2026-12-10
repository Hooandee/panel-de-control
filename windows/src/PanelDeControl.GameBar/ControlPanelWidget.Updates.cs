using System;
using System.Threading.Tasks;
using PanelDeControl.Core.Updates;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Automation;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Shapes;

namespace PanelDeControl.GameBar;

// Ajustes > Actualizaciones: the companion checks GitHub, downloads and verifies Setup and runs it; the widget only asks.
public sealed partial class ControlPanelWidget
{
    private static readonly TimeSpan UpdatePollInterval = TimeSpan.FromSeconds(1);

    private readonly UpdatesClient updatesClient = new();
    private UpdateResponse? updateStatus;
    private bool updateRequestRunning;
    private bool updatePolling;
    private bool updateAutoApplying;
    private Ellipse? updateBadge;

    private void LocalizeUpdates()
    {
        UpdateTitle.Text = Localized("UpdateTitle");
        UpdateCheckButton.Content = Localized("UpdateCheck");
        UpdateInstallButton.Content = Localized("UpdateInstall");
        UpdateNotesButton.Content = Localized("UpdateNotes");
        UpdateAutoLabel.Text = Localized("UpdateAuto");
        AutomationProperties.SetName(UpdateAutoToggle, Localized("UpdateAuto"));
        UpdateNote.Text = Localized("UpdateNote");
        ShowUpdateStatus();
    }

    private void AttachUpdateBadge(Panel tabContent)
    {
        updateBadge = new Ellipse
        {
            Width = 8,
            Height = 8,
            VerticalAlignment = VerticalAlignment.Top,
            Fill = ResourceBrush("PdcAccentBrush"),
            Visibility = Visibility.Collapsed,
        };
        tabContent.Children.Add(updateBadge);
    }

    private Task RefreshUpdatesAsync() => SendUpdateAsync(new UpdateRequest(UpdateCommand.Status));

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
        if (updateStatus?.PageUrl is not { } url || !Uri.TryCreate(url, UriKind.Absolute, out var page))
        {
            return;
        }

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

    private async Task SendUpdateAsync(UpdateRequest request, UpdatePhase? showWhileWaiting = null)
    {
        if (disposed || updateRequestRunning)
        {
            return;
        }

        updateRequestRunning = true;
        if (showWhileWaiting is { } waiting)
        {
            ShowUpdateStatus(waiting);
        }

        UpdateResponse response;
        try
        {
            response = await updatesClient.SendAsync(request);
        }
        catch (Exception exception)
        {
            CrashLog.Write("updates", exception);
            response = UpdateResponse.Rejected("update_failed");
        }

        updateRequestRunning = false;
        if (disposed)
        {
            return;
        }

        // A companion that did not answer keeps the last known state and shows why.
        updateStatus = response.Current is null && updateStatus is not null && response.ErrorCode is { } failure
            ? new UpdateResponse(updateStatus.Phase == UpdatePhase.Checking ? UpdatePhase.Idle : updateStatus.Phase, updateStatus.Current, updateStatus.Latest, updateStatus.PageUrl, updateStatus.Auto, updateStatus.LastCheck, updateStatus.Progress, failure, null)
            : response;
        ShowUpdateStatus();
        if (updateStatus.Phase is UpdatePhase.Downloading or UpdatePhase.Installing)
        {
            _ = PollUpdateAsync();
        }
    }

    // Follows a download until Setup takes over; Setup then closes the widget itself.
    private async Task PollUpdateAsync()
    {
        if (updatePolling)
        {
            return;
        }

        updatePolling = true;
        try
        {
            while (!disposed && updateStatus?.Phase is UpdatePhase.Downloading or UpdatePhase.Installing)
            {
                await Task.Delay(UpdatePollInterval);
                await RefreshUpdatesAsync();
            }
        }
        finally
        {
            updatePolling = false;
        }
    }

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
            _ when status?.LastCheck is not null => Localized("UpdateLatest"),
            _ => string.Empty,
        };
        UpdateStatusText.Visibility = UpdateStatusText.Text.Length == 0 ? Visibility.Collapsed : Visibility.Visible;

        var busy = phase is UpdatePhase.Checking or UpdatePhase.Downloading or UpdatePhase.Installing;
        UpdateInstallButton.Visibility = available && phase is UpdatePhase.Idle or UpdatePhase.Available ? Visibility.Visible : Visibility.Collapsed;
        UpdateInstallButton.IsEnabled = !busy;
        UpdateCheckButton.IsEnabled = !busy && status is not null;
        UpdateNotesButton.Visibility = available && status?.PageUrl is not null ? Visibility.Visible : Visibility.Collapsed;
        UpdateNote.Visibility = available || phase is UpdatePhase.Downloading or UpdatePhase.Installing ? Visibility.Visible : Visibility.Collapsed;

        updateAutoApplying = true;
        UpdateAutoToggle.IsOn = status?.Auto ?? true;
        updateAutoApplying = false;
        // Only a companion that answered knows the saved choice.
        UpdateAutoToggle.IsEnabled = status?.Current is not null;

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
        "update_none" => Localized("UpdateLatest"),
        _ => Localized("UpdateErrorCheck"),
    };
}
