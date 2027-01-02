using System;
using System.Threading.Tasks;
using Microsoft.Gaming.XboxGameBar;
using Windows.ApplicationModel.Resources.Core;
using Windows.UI.Xaml;

namespace PanelDeControl.GameBar;

public sealed partial class ControlPanelWidget
{
    private bool hudRefreshing;
    private bool hudCommandInProgress;
    private bool? confirmedHudEnabled;
    private long hudCommandGeneration;

    private async Task RefreshHudWhenShownAsync()
    {
        if (disposed || hudRefreshing || hudCommandInProgress || selectedSection >= sections.Count
            || sections[selectedSection].Definition.Id != "hud"
            || !desktopLayout && gameBarWidget is null
            || gameBarWidget is { } widget && (!widget.Visible || widget.GameBarDisplayMode != XboxGameBarDisplayMode.Foreground))
        {
            return;
        }

        hudRefreshing = true;
        var generation = hudCommandGeneration;
        try
        {
            var enabled = await HudClient.SendAsync("get");
            if (!disposed && generation == hudCommandGeneration)
            {
                ApplyHudReadback(enabled);
                if (HudStatus.Text != Localized("HudCommandFailed"))
                {
                    HudStatus.Text = enabled.HasValue ? string.Empty : Localized("HudUnavailable");
                }
            }
        }
        finally
        {
            hudRefreshing = false;
        }
    }

    private async void HudToggle_Toggled(object sender, RoutedEventArgs args)
    {
        if (!hudCommandInProgress && confirmedHudEnabled.HasValue
            && HudToggle.IsOn != confirmedHudEnabled.Value)
        {
            await RunHudCommandAsync(HudToggle.IsOn ? "on" : "off");
        }
    }

    private async void HudEdit_Click(object sender, RoutedEventArgs args)
    {
        await RunHudCommandAsync("edit " + HudLanguage(), openEditor: true);
    }

    private async Task RunHudCommandAsync(string command, bool openEditor = false)
    {
        if (disposed || hudCommandInProgress)
        {
            return;
        }

        hudCommandInProgress = true;
        hudCommandGeneration++;
        HudStatus.Text = string.Empty;
        UpdateHudControls();

        try
        {
            if (openEditor)
            {
                await MinimizeOverlayAsync();
            }
            var enabled = await HudClient.SendAsync(command);
            if (disposed)
            {
                return;
            }

            ApplyHudReadback(enabled ?? confirmedHudEnabled);
            HudStatus.Text = enabled.HasValue ? string.Empty : Localized("HudCommandFailed");
        }
        catch (Exception exception)
        {
            CrashLog.Write("hud-command", exception);
            if (!disposed)
            {
                ApplyHudReadback(confirmedHudEnabled);
                HudStatus.Text = Localized("HudCommandFailed");
            }
        }
        finally
        {
            hudCommandInProgress = false;
            if (!disposed)
            {
                UpdateHudControls();
            }
        }
    }

    private void ApplyHudReadback(bool? enabled)
    {
        confirmedHudEnabled = enabled;
        if (enabled is { } value)
        {
            HudToggle.IsOn = value;
        }
        UpdateHudControls();
    }

    private void UpdateHudControls()
    {
        HudToggle.Visibility = confirmedHudEnabled.HasValue ? Visibility.Visible : Visibility.Collapsed;
        HudToggle.IsEnabled = confirmedHudEnabled.HasValue && !hudCommandInProgress;
        HudEdit.IsEnabled = !hudCommandInProgress;
    }

    private static string HudLanguage()
    {
        try
        {
            var language = ResourceContext.GetForViewIndependentUse().QualifierValues["Language"].Split(';')[0];
            return string.IsNullOrEmpty(language) ? "en-US" : language!;
        }
        catch
        {
            return "en-US";
        }
    }
}
