using System;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Gaming.XboxGameBar;
using System.Collections.Generic;
using PanelDeControl.Core.Capabilities;
using PanelDeControl.Core.Controls;
using PanelDeControl.Core.Presentation;
using PanelDeControl.Core.Reports;
using PanelDeControl.Core.Telemetry;
using PanelDeControl.Core.Themes;
using Windows.Foundation;
using Windows.ApplicationModel.DataTransfer;
using Windows.ApplicationModel.Core;
using Windows.ApplicationModel.Resources;
using Windows.Storage;
using Windows.System;
using Windows.UI;
using Windows.UI.Core;
using Windows.UI.ViewManagement;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Automation;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Controls.Primitives;
using Windows.UI.Xaml.Media;
using Windows.UI.Xaml.Media.Animation;
using Windows.UI.Composition;
using Windows.UI.Xaml.Hosting;
using System.Numerics;
using Windows.UI.Xaml.Input;
using Windows.UI.Xaml.Navigation;
using Windows.UI.Xaml.Shapes;

namespace PanelDeControl.GameBar;

public sealed partial class ControlPanelWidget : Page, IDisposable
{
    private static readonly ResourceLoader Strings = ResourceLoader.GetForViewIndependentUse();
    private const string AccentSettingKey = "accent";
    private const string SectionSettingKey = "section";
    private const double ArcCenterX = 100;
    private const double ArcCenterY = 92;
    private const double ArcRadius = 78;

    private readonly DispatcherTimer refreshTimer = new()
    {
        Interval = TimeSpan.FromSeconds(2),
    };
    private readonly TelemetryClient telemetryClient = new();
    private readonly VolumeControlClient volumeClient = new();
    private readonly BrightnessControlClient brightnessClient = new();
    private readonly TdpControlClient tdpClient = new();
    private readonly RefreshRateClient refreshClient = new();
    private string? refreshScreen;
    private readonly CpuControlClient cpuClient = new();
    private readonly ThemesView themesView = new();
    private readonly UpscalersView upscalersView = new();
    private readonly ThemesClient steamHomeClient = new();
    private static readonly SemaphoreSlim AnalyticsGate = new(1, 1);
    private static event Action<ControlPanelWidget, ThemesResponse>? AnalyticsChanged;
    private static volatile ThemesResponse? latestPreference;
    private bool syncingAnalytics;

    private void AnalyticsToggle_Toggled(object sender, RoutedEventArgs e)
    {
        if (!syncingAnalytics && AnalyticsToggle.IsEnabled)
            _ = SyncAnalyticsAsync(AnalyticsToggle.IsOn);
    }

    private void AnalyticsDisable_Click(object sender, RoutedEventArgs e) => _ = SyncAnalyticsAsync(false);

    private void ShowPreference(ThemesResponse response)
    {
        AnalyticsToggle.Visibility = Visibility.Visible;
        AnalyticsToggle.IsEnabled = false;
        AnalyticsToggle.IsOn = response.UsageAnalytics == true;
        AnalyticsToggle.IsEnabled = response.UsageAnalytics.HasValue;
        AnalyticsError.Text = Localized("AnalyticsError");
        AnalyticsError.Visibility = response.Status == ThemesResponseStatus.Ok ? Visibility.Collapsed : Visibility.Visible;
        AnalyticsDisable.Visibility = response.PendingUsageAnalytics == false ? Visibility.Visible : Visibility.Collapsed;
    }

    private async void OnAnalyticsChanged(ControlPanelWidget source, ThemesResponse response)
    {
        if (ReferenceEquals(this, source)) return;
        try
        {
            await Dispatcher.RunAsync(CoreDispatcherPriority.Normal, () =>
            {
                if (!disposed && !syncingAnalytics && response == latestPreference) ShowPreference(response);
            });
        }
        catch (Exception)
        {
            // The other view may have closed while dispatching.
        }
    }

    private async Task SyncAnalyticsAsync(bool? change = null)
    {
        if (syncingAnalytics || disposed) return;
        syncingAnalytics = true;
        AnalyticsToggle.IsEnabled = false;
        AnalyticsDisable.IsEnabled = false;
        await AnalyticsGate.WaitAsync();
        try
        {
            var response = change.HasValue
                ? await steamHomeClient.SetUsageAnalyticsAsync(change.Value)
                : await steamHomeClient.GetUsageAnalyticsAsync();
            if (!response.UsageAnalytics.HasValue && (change.HasValue || response.Status != ThemesResponseStatus.Ok))
                throw new InvalidOperationException();
            latestPreference = response;
            AnalyticsChanged?.Invoke(this, response);
            if (!disposed) ShowPreference(response);
        }
        catch (Exception)
        {
            if (disposed) return;
            AnalyticsError.Text = Localized(change.HasValue ? "AnalyticsError" : "AnalyticsReadError");
            AnalyticsToggle.Visibility = Visibility.Collapsed;
            AnalyticsError.Visibility = Visibility.Visible;
            AnalyticsDisable.Visibility = Visibility.Visible;
        }
        finally
        {
            AnalyticsGate.Release();
            syncingAnalytics = false;
            if (!disposed) AnalyticsDisable.IsEnabled = true;
        }
    }
    private bool steamHomeRefreshInProgress;
    private bool reloadGameOnRefresh;
    private readonly DebouncedWrite cpuDebounce = new();
    private readonly LatestWrite volumeWrites = new();
    private readonly LatestWrite muteWrites = new();
    private readonly LatestWrite refreshWrites = new();
    private int cpuBoostChoice;
    private int cpuStateChoice;
    private readonly LatestWrite brightnessWrites = new();
    private string? cpuProfile;
    private bool cpuRefreshInProgress;
    private bool cpuWritePending;
    private bool cpuReady;
    private bool applyingCpuReadback;
    private long cpuGeneration;
    private bool refreshRefreshInProgress;
    private bool refreshWritePending;
    private long refreshControlGeneration;
    private int[] shownRefreshRates = Array.Empty<int>();
    private readonly InventoryClient inventoryClient = new();
    private XboxGameBarWidget? gameBarWidget;
    private readonly DebouncedWrite volumeDebounce = new();
    private readonly DebouncedWrite brightnessDebounce = new();
    private long refreshGeneration;
    private long volumeGeneration;
    private long muteGeneration;
    private long brightnessGeneration;
    private long tdpGeneration;
    private long inventoryGeneration;
    private bool snapshotRefreshInProgress;
    private bool volumeRefreshInProgress;
    private bool brightnessRefreshInProgress;
    private bool tdpRefreshInProgress;
    private bool applyingVolumeReadback;
    private bool applyingMuteReadback;
    private bool applyingBrightnessReadback;
    private bool applyingTdpReadback;
    private bool volumeReady;
    private string? volumeEndpoint;
    private bool muteReady;
    private bool brightnessReady;
    private bool tdpReady;
    private bool volumeWritePending;
    private bool muteWritePending;
    private bool brightnessWritePending;
    private bool tdpWritePending;
    private bool tdpConflict;
    private int tdpMinimumWatts;
    private int tdpMaximumWatts;
    private readonly TdpPresentationState tdpPresentation = new();
    private readonly DebouncedWrite tdpDebounce = new();
    private static readonly TimeSpan TdpDebounceDelay = TimeSpan.FromMilliseconds(350);
    private bool? confirmedExperimentalTdpEnabled;
    private bool? lastObservedMuted;
    private bool disposed;
    private readonly ReportClient reportClient = new();
    private ReportKind reportKind = ReportKind.Bug;
    private bool reportSending;
    private string? reportCode;
    private string? reportArea;
    private const int ReportMinimumLength = 20;

    public ControlPanelWidget()
    {
        InitializeComponent();
        ThemeLibraryHost.Content = themesView;
        UpscalersHost.Content = upscalersView;
        PowerArcTrack.Data = CreatePowerArcGeometry(1);
        SetHeroArc(0);
        if (Skins.Current == PdcSkin.Glass)
        {
            ApplyAccent(ReadSavedAccent());
        }

        BuildAccentSwatches();
        BuildSkinChoices();
        SectionTabs.GettingFocus += SectionTabs_GettingFocus;
        foreach (var slider in new[] { TdpSlider, VolumeSlider, BrightnessSlider, CpuMaximumStateSlider })
        {
            slider.PreviewKeyDown += Slider_PreviewKeyDown;
        }
        ApplySkinLayout();
        foreach (var line in new[]
        {
            PowerModeDetail, PowerDrawDetail, PowerStatus, CpuControlStatus, CpuControlNote, RefreshRateStatus,
            VolumeStatus, MuteStatus, BrightnessStatus, ReportResultText, HudStatus,
        })
        {
            CollapseWhenEmpty(line);
        }

        refreshTimer.Tick += OnRefreshTimerTick;
        Loaded += OnLoaded;
        Unloaded += OnUnloaded;
    }

    protected override void OnNavigatedTo(NavigationEventArgs args)
    {
        base.OnNavigatedTo(args);
        if (!layoutBuilt)
        {
            layoutBuilt = true;
            desktopLayout = args.Parameter is not XboxGameBarWidget;
            try
            {
                if (desktopLayout)
                {
                    EnterDesktopLayout();
                }

                BuildSections();
                var reopen = reopenSectionId is null ? -1 : sections.FindIndex(view => view.Definition.Id == reopenSectionId);
                reopenSectionId = null;
                SelectSection(reopen >= 0 ? reopen : ReadSavedSection());
            }
            catch (Exception exception)
            {
                CrashLog.Write(desktopLayout ? "desktop-layout" : "widget-layout", exception);
            }
        }

        if (args.Parameter is XboxGameBarWidget widget)
        {
            gameBarWidget = widget;
            upscalersView.HideOverlay = MinimizeOverlayAsync;
            gameBarWidget.VisibleChanged += OnWidgetVisibilityChanged;
            gameBarWidget.GameBarDisplayModeChanged += OnGameBarDisplayModeChanged;
            RefreshButton.Focus(FocusState.Programmatic);
        }
    }

    /// <summary>The file dialog and the browser open in their own windows: minimizing the widget keeps them from staying behind the Game Bar overlay.</summary>
    private async System.Threading.Tasks.Task MinimizeOverlayAsync()
    {
        if (gameBarWidget is { } widget)
        {
            await widget.MinimizeAsync();
        }
    }

    public void Dispose()
    {
        if (disposed)
        {
            return;
        }

        disposed = true;
        AnalyticsChanged -= OnAnalyticsChanged;
        UpdateAmbient(allowed: false);
        refreshTimer.Stop();
        heroTimer.Stop();
        InvalidatePendingOperations();
        refreshTimer.Tick -= OnRefreshTimerTick;
        if (gameBarWidget is not null)
        {
            gameBarWidget.VisibleChanged -= OnWidgetVisibilityChanged;
            gameBarWidget.GameBarDisplayModeChanged -= OnGameBarDisplayModeChanged;
            gameBarWidget = null;
        }

        Loaded -= OnLoaded;
        Unloaded -= OnUnloaded;
        if (desktopLayout)
        {
            // The view's title bar outlives this page, which a skin switch replaces.
            CoreApplication.GetCurrentView().TitleBar.LayoutMetricsChanged -= OnTitleBarMetricsChanged;
        }
    }

    private async void OnLoaded(object sender, RoutedEventArgs args)
    {
        AnalyticsChanged += OnAnalyticsChanged;
        UpdateAmbient();
        if (gameBarWidget is null || gameBarWidget.Visible)
        {
            refreshTimer.Start();
            reloadGameOnRefresh = true;
            await Task.WhenAll(RefreshAsync(), ApplySteamHomeAsync(), RefreshUpdatesAsync(), RefreshDisplayAsync());
        }
    }

    private void OnUnloaded(object sender, RoutedEventArgs args)
    {
        AnalyticsChanged -= OnAnalyticsChanged;
        UpdateAmbient(allowed: false);
        refreshTimer.Stop();
        heroTimer.Stop();
        InvalidatePendingOperations();
    }

    private async void OnRefreshTimerTick(object sender, object args)
    {
        if (DateTimeOffset.UtcNow >= nextUpdateRefresh)
        {
            _ = RefreshUpdatesAsync();
        }

        await Task.WhenAll(RefreshAsync(), RefreshDisplayAsync());
    }

    private async void OnWidgetVisibilityChanged(XboxGameBarWidget sender, object args)
    {
        if (!Dispatcher.HasThreadAccess)
        {
            await Dispatcher.RunAsync(
                CoreDispatcherPriority.Normal,
                () => OnWidgetVisibilityChanged(sender, args));
            return;
        }

        if (disposed)
        {
            return;
        }

        UpdateAmbient();
        if (sender.Visible)
        {
            refreshTimer.Start();
            reloadGameOnRefresh = true;
            await Task.WhenAll(RefreshAsync(), ApplySteamHomeAsync(), RefreshUpdatesAsync(), RefreshDisplayAsync());
        }
        else
        {
            refreshTimer.Stop();
            heroTimer.Stop();
            InvalidatePendingOperations();
        }
    }

    private async void RefreshButton_Click(object sender, RoutedEventArgs args)
    {
        Motion.Spin(RefreshIcon);
        nextDisplayRefresh = DateTimeOffset.MinValue;
        await Task.WhenAll(RefreshAsync(), RefreshDisplayAsync());
        if (DiagnosticsList.Visibility == Visibility.Visible)
        {
            await LoadInventoryAsync();
        }
    }

    private async void DiagnosticsToggle_Click(object sender, RoutedEventArgs args)
    {
        if (DiagnosticsList.Visibility == Visibility.Visible)
        {
            inventoryGeneration++;
            DiagnosticsList.Visibility = Visibility.Collapsed;
            return;
        }

        DiagnosticsList.Visibility = Visibility.Visible;
        await LoadInventoryAsync();
    }

    private async Task LoadInventoryAsync()
    {
        var generation = ++inventoryGeneration;
        ShowDiagnosticsLines(new[] { Localized("DiagnosticsLoading") });
        var inventory = await inventoryClient.GetInventoryAsync();
        if (disposed || generation != inventoryGeneration)
        {
            return;
        }

        ShowDiagnosticsLines(inventory is null
            ? new[] { Localized("DiagnosticsUnavailable") }
            : inventory.Entries.Select(FormatCapability).ToArray());
    }

    private void ShowDiagnosticsLines(IReadOnlyList<string> lines)
    {
        DiagnosticsList.Children.Clear();
        foreach (var line in lines)
        {
            DiagnosticsList.Children.Add(new TextBlock
            {
                Text = line,
                Margin = new Thickness(0, 4, 0, 0),
                TextWrapping = TextWrapping.Wrap,
                Style = Components.Style("PdcLabelStyle"),
            });
        }
    }

    private static readonly Dictionary<string, string> CapabilityLabelKeys = new()
    {
        ["sensor.pawnio"] = "CapabilitySensorDriver",
        ["asus.atkacpi"] = "CapabilityAsusAtkacpi",
        ["lenovo.wmi.gamezone"] = "CapabilityLenovoGameZone",
        ["lenovo.wmi.other"] = "CapabilityLenovoOther",
        ["lenovo.wmi.fan"] = "CapabilityLenovoFan",
        ["msi.wmi.acpi"] = "CapabilityMsiAcpi",
        ["rival.asus.armourycrate"] = "CapabilityRivalArmoury",
        ["rival.lenovo.legionspace"] = "CapabilityRivalLegionSpace",
        ["rival.msi.center"] = "CapabilityRivalMsiCenter",
        ["rival.intel.dtt"] = "CapabilityRivalIntelDtt",
        ["service"] = "CapabilityService",
    };

    private static string FormatCapability(CapabilityEntry entry)
    {
        var label = CapabilityLabelKeys.TryGetValue(entry.Id, out var key) ? Localized(key) : entry.Id;
        return string.Format(Localized("CapabilityRowFormat"), label, CapabilityStatusText(entry));
    }

    private static string CapabilityStatusText(CapabilityEntry entry)
    {
        switch (entry.ErrorCode)
        {
            case "service_not_running":
                return Localized("ReadingServiceNotRunning");
            case "service_unavailable":
                return Localized("ReadingServiceUnavailable");
        }

        var isRival = entry.Id.StartsWith("rival.", StringComparison.Ordinal);
        return entry.Status switch
        {
            CapabilityStatus.Present => Localized(isRival ? "RivalRunning" : "CapabilityPresent"),
            CapabilityStatus.Absent => Localized(isRival ? "RivalNotRunning" : "CapabilityAbsent"),
            CapabilityStatus.PermissionRequired => Localized("ReadingPermission"),
            _ => Localized("ReadingFault"),
        };
    }

    private async Task RefreshAsync()
    {
        if (disposed)
        {
            return;
        }

        var currentRefreshGeneration = refreshGeneration;
        await Task.WhenAll(
            ApplySnapshotWhenReadyAsync(currentRefreshGeneration),
            ApplyVolumeWhenReadyAsync(currentRefreshGeneration),
            ApplyBrightnessWhenReadyAsync(currentRefreshGeneration),
            ApplyTdpWhenReadyAsync(currentRefreshGeneration),
            ApplyRefreshRateWhenReadyAsync(currentRefreshGeneration),
            ApplyCpuWhenReadyAsync(currentRefreshGeneration),
            RefreshHudWhenShownAsync(),
            RefreshThemesWhenShownAsync());
    }

    // Over a game the Xbox button opens Game Bar for itself: Steam's Home is one press away here while a theme's Home
    // is mounted (pressing the button twice also gets there). Asked when Game Bar or the widget comes up, not on the
    // refresh timer, which runs as long as the widget is pinned.
    private async Task ApplySteamHomeAsync()
    {
        if (gameBarWidget is null || steamHomeRefreshInProgress || disposed)
        {
            return;
        }

        steamHomeRefreshInProgress = true;
        try
        {
            var response = await steamHomeClient.GetAsync(sections.Count > selectedSection ? sections[selectedSection].Definition.Id : null);
            if (!disposed)
            {
                var offered = response.Status == ThemesResponseStatus.Ok
                    && response.GameRunning
                    && response.Themes.Any(theme => theme.RuntimeMounted);
                SteamHomeButton.Visibility = offered ? Visibility.Visible : Visibility.Collapsed;
            }
        }
        finally
        {
            steamHomeRefreshInProgress = false;
        }
    }

    private async void SteamHomeButton_Click(object sender, RoutedEventArgs args)
    {
        var widget = gameBarWidget;
        SteamHomeButton.IsEnabled = false;
        try
        {
            // Launching through Game Bar closes it; the Home request goes out once it has closed (App).
            App.ExpectGameBarCloseForHome();
            var launched = widget is not null && await widget.LaunchUriAsync(new Uri("steam://open/bigpicture"));
            if (launched)
            {
                await Task.Delay(TimeSpan.FromSeconds(2));
            }

            if (App.TakeHomeStillPending())
            {
                await steamHomeClient.SteamHomeAsync();
            }
        }
        catch (Exception exception)
        {
            App.TakeHomeStillPending();
            CrashLog.Write("steam-home-button", exception);
        }
        finally
        {
            SteamHomeButton.IsEnabled = true;
        }
    }

    private async void OnGameBarDisplayModeChanged(XboxGameBarWidget sender, object args)
    {
        if (!Dispatcher.HasThreadAccess)
        {
            await Dispatcher.RunAsync(CoreDispatcherPriority.Normal, () => OnGameBarDisplayModeChanged(sender, args));
            return;
        }

        if (disposed)
        {
            return;
        }

        UpdateAmbient();
        if (sender.GameBarDisplayMode == XboxGameBarDisplayMode.Foreground)
        {
            await Task.WhenAll(ApplySteamHomeAsync(), RefreshHudWhenShownAsync());
        }
    }

    private bool ambientRunning;

    // Breathing and the aurora loop forever; a pinned widget over a game or a hidden one must not keep the
    // compositor busy, so they run only while the widget is in front.
    private void UpdateAmbient(bool allowed = true)
    {
        var shown = allowed && !disposed && (gameBarWidget is null ||
            (gameBarWidget.Visible && gameBarWidget.GameBarDisplayMode == XboxGameBarDisplayMode.Foreground));
        if (shown == ambientRunning)
        {
            return;
        }

        ambientRunning = shown;
        aurora?.Run(shown);
        if (shown)
        {
            Motion.Breathe(LiveHalo, 0.08f, 0.45f, TimeSpan.FromSeconds(2.4));
            if (Skins.Current == PdcSkin.Glass)
            {
                Motion.Breathe(HeroGlowHost, 0.6f, 1f, TimeSpan.FromSeconds(4.5));
            }
        }
        else
        {
            Motion.StopBreathing(LiveHalo);
            Motion.StopBreathing(HeroGlowHost);
        }
    }

    private Task RefreshThemesWhenShownAsync()
    {
        var reloadGame = reloadGameOnRefresh;
        reloadGameOnRefresh = false;
        var shown = sections.Count > selectedSection ? sections[selectedSection].Definition.Id : null;
        return shown switch
        {
            "themes" => themesView.RefreshAsync(),
            "upscalers" => reloadGame ? upscalersView.RefreshAsync() : upscalersView.RefreshListAsync(),
            _ => Task.CompletedTask,
        };
    }

    private async Task ApplySnapshotWhenReadyAsync(
        long currentRefreshGeneration)
    {
        if (snapshotRefreshInProgress || disposed)
        {
            return;
        }

        snapshotRefreshInProgress = true;
        try
        {
            var snapshot = await telemetryClient.GetSnapshotAsync();
            if (!disposed && currentRefreshGeneration == refreshGeneration)
            {
                ApplySnapshot(snapshot);
            }
        }
        finally
        {
            if (currentRefreshGeneration == refreshGeneration)
            {
                snapshotRefreshInProgress = false;
            }
        }
    }

    private async Task ApplyVolumeWhenReadyAsync(
        long currentRefreshGeneration)
    {
        if (volumeRefreshInProgress || disposed)
        {
            return;
        }

        volumeRefreshInProgress = true;
        var volumeRefreshGeneration = volumeGeneration;
        var muteRefreshGeneration = muteGeneration;
        var volumeWriteWasPendingAtRefreshStart = volumeWritePending;
        var muteWriteWasPendingAtRefreshStart = muteWritePending;
        try
        {
            var volume = await volumeClient.GetAsync();
            if (disposed || currentRefreshGeneration != refreshGeneration)
            {
                return;
            }

            if (!volumeWriteWasPendingAtRefreshStart &&
                !volumeWritePending &&
                volumeRefreshGeneration == volumeGeneration)
            {
                volumeEndpoint = volume.Endpoint;
                ApplyVolumeResponse(volume);
            }

            if (!muteWriteWasPendingAtRefreshStart &&
                !muteWritePending &&
                muteRefreshGeneration == muteGeneration)
            {
                ApplyMuteResponse(volume);
            }
        }
        finally
        {
            if (currentRefreshGeneration == refreshGeneration)
            {
                volumeRefreshInProgress = false;
            }
        }
    }

    private async Task ApplyBrightnessWhenReadyAsync(
        long currentRefreshGeneration)
    {
        if (brightnessRefreshInProgress || disposed)
        {
            return;
        }

        brightnessRefreshInProgress = true;
        var brightnessRefreshGeneration = brightnessGeneration;
        var brightnessWriteWasPendingAtRefreshStart =
            brightnessWritePending;
        try
        {
            var brightness = await brightnessClient.GetAsync();
            if (!disposed &&
                currentRefreshGeneration == refreshGeneration &&
                !brightnessWriteWasPendingAtRefreshStart &&
                !brightnessWritePending &&
                brightnessRefreshGeneration == brightnessGeneration)
            {
                ApplyBrightnessResponse(brightness, writeAttempted: false);
            }
        }
        finally
        {
            if (currentRefreshGeneration == refreshGeneration)
            {
                brightnessRefreshInProgress = false;
            }
        }
    }

    private async Task ApplyTdpWhenReadyAsync(
        long currentRefreshGeneration)
    {
        if (tdpRefreshInProgress || disposed)
        {
            return;
        }

        tdpRefreshInProgress = true;
        var controlGeneration = tdpGeneration;
        var writeWasPendingAtRefreshStart = tdpWritePending;
        try
        {
            var response = await tdpClient.GetAsync();
            if (!disposed &&
                currentRefreshGeneration == refreshGeneration &&
                !writeWasPendingAtRefreshStart &&
                !tdpWritePending &&
                !tdpDebounce.IsWaiting &&
                controlGeneration == tdpGeneration)
            {
                ApplyTdpResponse(response);
            }
        }
        finally
        {
            if (currentRefreshGeneration == refreshGeneration)
            {
                tdpRefreshInProgress = false;
            }
        }
    }

    private async Task ApplyRefreshRateWhenReadyAsync(long currentRefreshGeneration)
    {
        if (refreshRefreshInProgress || refreshWritePending || disposed)
        {
            return;
        }

        refreshRefreshInProgress = true;
        var generation = refreshControlGeneration;
        try
        {
            var response = await refreshClient.GetAsync();
            if (!disposed &&
                currentRefreshGeneration == refreshGeneration &&
                !refreshWritePending &&
                generation == refreshControlGeneration)
            {
                ApplyRefreshRateResponse(response);
            }
        }
        finally
        {
            if (currentRefreshGeneration == refreshGeneration)
            {
                refreshRefreshInProgress = false;
            }
        }
    }

    private async Task ApplyCpuWhenReadyAsync(long currentRefreshGeneration)
    {
        if (cpuRefreshInProgress || cpuWritePending || disposed)
        {
            return;
        }

        cpuRefreshInProgress = true;
        var generation = cpuGeneration;
        try
        {
            var response = await cpuClient.GetAsync();
            if (!disposed &&
                currentRefreshGeneration == refreshGeneration &&
                !cpuWritePending &&
                !cpuDebounce.IsWaiting &&
                generation == cpuGeneration)
            {
                ApplyCpuResponse(response);
            }
        }
        finally
        {
            if (currentRefreshGeneration == refreshGeneration)
            {
                cpuRefreshInProgress = false;
            }
        }
    }

    private void ApplyCpuResponse(CpuControlResponse response)
    {
        cpuReady = response.BoostEnabled.HasValue && response.MaximumStatePercent.HasValue;
        cpuProfile = response.Profile ?? cpuProfile;
        applyingCpuReadback = true;
        try
        {
            if (response.BoostEnabled is bool boost)
            {
                CpuBoostToggle.IsOn = boost;
            }

            if (response.MaximumStatePercent is int percent)
            {
                CpuMaximumStateSlider.Value = percent;
                CpuMaximumStateValue.Text = $"{percent} %";
            }
            else
            {
                CpuMaximumStateValue.Text = "—";
            }
        }
        finally
        {
            applyingCpuReadback = false;
        }

        CpuBoostToggle.IsEnabled = cpuReady;
        CpuMaximumStateSlider.IsEnabled = cpuReady;
        CpuControlStatus.Text = response.Status switch
        {
            ControlStatus.Available => string.Empty,
            ControlStatus.Applied => Localized("StatusVerified"),
            ControlStatus.Unverifiable => Localized("StatusNotVerified"),
            ControlStatus.PermissionRequired => Localized("CpuPermissionRequired"),
            ControlStatus.Rejected => Localized("StatusRejected"),
            _ => Localized("CpuUnavailable"),
        };
    }

    private async void CpuBoostToggle_Toggled(object sender, RoutedEventArgs args)
    {
        if (disposed || applyingCpuReadback || !cpuReady)
        {
            return;
        }

        var enable = CpuBoostToggle.IsOn;
        var profile = cpuProfile;
        var choice = ++cpuBoostChoice;
        await WriteCpuAsync(() => cpuClient.SetBoostAsync(enable, profile), () => choice == cpuBoostChoice);
    }

    private async void CpuMaximumStateSlider_ValueChanged(object sender, RangeBaseValueChangedEventArgs args)
    {
        if (disposed || applyingCpuReadback || !cpuReady)
        {
            return;
        }

        var percent = (int)Math.Round(args.NewValue);
        var profile = cpuProfile;
        CpuMaximumStateValue.Text = $"{percent} %";
        if (!await cpuDebounce.SettleAsync(TimeSpan.FromMilliseconds(250)))
        {
            return;
        }

        var choice = ++cpuStateChoice;
        await WriteCpuAsync(() => cpuClient.SetMaximumStateAsync(percent, profile), () => choice == cpuStateChoice);
    }

    /// <param name="stillWanted">Whether nothing newer was chosen while an earlier change was being written.</param>
    private async Task WriteCpuAsync(Func<Task<CpuControlResponse>> write, Func<bool> stillWanted)
    {
        while (cpuWritePending)
        {
            await Task.Delay(50);
        }

        if (disposed || !stillWanted())
        {
            return;
        }

        cpuWritePending = true;
        var generation = ++cpuGeneration;

        // The controls stay enabled while it is written: turning them off would take the focus away from the gamepad.
        CpuControlStatus.Text = Localized("StatusApplying");
        try
        {
            var response = await write();
            if (!disposed && generation == cpuGeneration)
            {
                cpuWritePending = false;
                ApplyCpuResponse(response);
            }
        }
        finally
        {
            if (generation == cpuGeneration)
            {
                cpuWritePending = false;
            }
        }
    }

    private void ApplyRefreshRateResponse(RefreshRateResponse response)
    {
        refreshScreen = response.Screen ?? refreshScreen;
        var rates = response.Supported.ToArray();
        if (!rates.SequenceEqual(shownRefreshRates))
        {
            shownRefreshRates = rates;
            RefreshRateChips.Children.Clear();
            RefreshRateChips.ColumnDefinitions.Clear();
            foreach (var hertz in rates)
            {
                RefreshRateChips.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
                var chip = new Button
                {
                    Content = $"{hertz} Hz",
                    Tag = hertz,
                    Style = Components.Style("PdcSegmentButtonStyle"),
                };
                Grid.SetColumn(chip, RefreshRateChips.ColumnDefinitions.Count - 1);
                AutomationProperties.SetName(chip, string.Format(Localized("RefreshRateAutomation"), hertz));
                chip.Click += RefreshRateChip_Click;
                RefreshRateChips.Children.Add(chip);
            }
        }

        foreach (var chip in RefreshRateChips.Children.OfType<Button>())
        {
            var active = Equals(chip.Tag, response.ObservedHertz);
            Components.MarkChoice(chip, active);
        }

        RefreshRateStatus.Text = response.Status switch
        {
            ControlStatus.Available => string.Empty,
            ControlStatus.Applied => Localized("StatusVerified"),
            ControlStatus.Unverifiable => Localized("StatusNotVerified"),
            ControlStatus.Rejected => Localized("StatusRejected"),
            _ => Localized("RefreshRateUnavailable"),
        };
    }

    private async void RefreshRateChip_Click(object sender, RoutedEventArgs args)
    {
        if (disposed || sender is not Button { Tag: int hertz })
        {
            return;
        }

        refreshWritePending = true;
        var generation = ++refreshControlGeneration;
        RefreshRateStatus.Text = Localized("StatusApplying");
        try
        {
            var screen = refreshScreen;
            var response = await refreshWrites.SendAsync(() => refreshClient.SetAsync(hertz, screen));
            if (response is not null && !disposed && generation == refreshControlGeneration)
            {
                refreshWritePending = false;
                ApplyRefreshRateResponse(response);
            }
        }
        finally
        {
            if (generation == refreshControlGeneration)
            {
                refreshWritePending = false;
            }
        }
    }

    private void ApplySnapshot(HardwareSnapshot snapshot)
    {
        DeviceName.Text = snapshot.DeviceModel;
        BatteryValue.Text = Format(snapshot, "battery.level", "0", "%");
        TileCpuValue.Text = Format(snapshot, "cpu.load", "0", "%");
        TileGpuValue.Text = Format(snapshot, "gpu.load", "0", "%");
        var battery = FindReading(snapshot, "battery.level");
        var batteryColor = BatteryColor(battery);
        var cpuColor = ResourceBrush("PdcAccentBrush").Color;
        var gpuColor = ToColor(AccentPalette.Resolve("mint").Argb);
        SetRing(BatteryRing, battery, batteryColor, RingOuterSize);
        SetRing(CpuRing, FindReading(snapshot, "cpu.load"), cpuColor, RingOuterSize - (2 * RingInset));
        SetRing(GpuRing, FindReading(snapshot, "gpu.load"), gpuColor, RingOuterSize - (4 * RingInset));
        ShowReading(BatteryValue, battery, batteryColor);
        ShowReading(TileCpuValue, FindReading(snapshot, "cpu.load"), cpuColor);
        ShowReading(TileGpuValue, FindReading(snapshot, "gpu.load"), gpuColor);
        ApplyEnergy(snapshot);
        PowerSourceValue.Text = FormatPowerSource(snapshot);
        SystemBatteryValue.Text = Format(snapshot, "battery.level", "0", "%");
        ShowReading(SystemBatteryValue, battery, batteryColor);
        SystemBatteryDetail.Text = PowerDrawDetail.Text;
        ApplyBatteryHealth(snapshot);
        ApplyFan(FanOneValue, snapshot, "fan.cpu.rpm");
        ApplyFan(FanTwoValue, snapshot, "fan.gpu.rpm");
        FanTwoPanel.Visibility = FindReading(snapshot, "fan.gpu.rpm") is null ? Visibility.Collapsed : Visibility.Visible;
        ApplyTemperature(CpuTemperatureValue, snapshot, "cpu.temperature");
        CpuLoadValue.Text = string.Format(Localized("LoadFormat"), Format(snapshot, "cpu.load", "0", "%"));
        ApplyTemperature(GpuTemperatureValue, snapshot, "gpu.temperature");
        GpuLoadValue.Text = string.Format(Localized("LoadFormat"), Format(snapshot, "gpu.load", "0", "%"));
        SetRing(CpuLoadRing, FindReading(snapshot, "cpu.load"), cpuColor, LoadRingSize, LoadRingStroke);
        SetRing(GpuLoadRing, FindReading(snapshot, "gpu.load"), gpuColor, LoadRingSize, LoadRingStroke);

        var available = snapshot.Readings.Any(
            reading => reading.Status == ReadingStatus.Available);
        var unsupported = snapshot.Readings.Any(
            reading => reading.ErrorCode == "device_not_supported");
        var healthy = available && !unsupported;
        ConnectionStatus.Text = unsupported
            ? Localized("DeviceUnrecognized")
            : healthy
                ? string.Empty
                : StatusText(snapshot.Readings.FirstOrDefault());
        ConnectionStatus.Visibility = healthy ? Visibility.Collapsed : Visibility.Visible;
        var live = ResourceBrush(healthy ? "PdcOkBrush" : "PdcWarnBrush");
        LiveDot.Fill = live;
        LiveHalo.Fill = live;
    }

    private async void VolumeSlider_ValueChanged(
        object sender,
        Windows.UI.Xaml.Controls.Primitives.RangeBaseValueChangedEventArgs args)
    {
        if (disposed || applyingVolumeReadback || !volumeReady)
        {
            return;
        }

        VolumeValue.Text = $"{Math.Round(args.NewValue):0} %";
        VolumeStatus.Text = Localized("StatusApplying");

        var endpoint = volumeEndpoint;
        var generation = ++volumeGeneration;
        volumeWritePending = true;

        try
        {
            if (!await volumeDebounce.SettleAsync(TimeSpan.FromMilliseconds(150)))
            {
                return;
            }

            var response = await volumeWrites.SendAsync(() => volumeClient.SetAsync(args.NewValue / 100, endpoint));
            if (response is not null && !disposed && generation == volumeGeneration)
            {
                ApplyVolumeResponse(response);
            }
        }
        finally
        {
            if (generation == volumeGeneration)
            {
                volumeWritePending = false;
            }
        }
    }

    private async void MuteToggle_Toggled(
        object sender,
        RoutedEventArgs args)
    {
        if (disposed ||
            applyingMuteReadback ||
            !muteReady)
        {
            return;
        }

        var requestedMuted = MuteToggle.IsOn;
        MuteStatus.Text = Localized("StatusApplying");
        var generation = ++muteGeneration;
        muteWritePending = true;

        try
        {
            var endpoint = volumeEndpoint;
            var response = await muteWrites.SendAsync(() => volumeClient.SetMuteAsync(requestedMuted, endpoint));
            if (response is not null && !disposed && generation == muteGeneration)
            {
                ApplyMuteResponse(response);
            }
        }
        finally
        {
            if (generation == muteGeneration)
            {
                muteWritePending = false;
                MuteToggle.IsEnabled = muteReady;
            }
        }
    }

    private async void BrightnessSlider_ValueChanged(
        object sender,
        Windows.UI.Xaml.Controls.Primitives.RangeBaseValueChangedEventArgs args)
    {
        if (disposed || applyingBrightnessReadback || !brightnessReady)
        {
            return;
        }

        BrightnessStatus.Text = Localized("StatusApplying");
        var generation = ++brightnessGeneration;
        brightnessWritePending = true;

        try
        {
            if (!await brightnessDebounce.SettleAsync(TimeSpan.FromMilliseconds(150)))
            {
                return;
            }

            var requestedPercentage = (int)Math.Round(args.NewValue);
            var response = await brightnessWrites.SendAsync(() => brightnessClient.SetAsync(requestedPercentage));
            if (response is not null && !disposed && generation == brightnessGeneration)
            {
                ApplyBrightnessResponse(response, writeAttempted: true);
            }
        }
        finally
        {
            if (generation == brightnessGeneration)
            {
                brightnessWritePending = false;
            }
        }
    }

    private async void ExperimentalTdpToggle_Toggled(
        object sender,
        RoutedEventArgs args)
    {
        if (disposed || applyingTdpReadback || !tdpReady || tdpWritePending)
        {
            return;
        }

        var enable = ExperimentalTdpToggle.IsOn;
        PowerStatus.Text = Localized("StatusApplying");
        var generation = ++tdpGeneration;
        tdpWritePending = true;
        UpdateTdpControlAvailability();
        try
        {
            var response = enable
                ? await tdpClient.EnableExperimentalAsync()
                : await tdpClient.DisableExperimentalAsync();
            if (!disposed && generation == tdpGeneration)
            {
                ApplyTdpResponse(response);
            }
        }
        finally
        {
            if (generation == tdpGeneration)
            {
                tdpWritePending = false;
                UpdateTdpControlAvailability();
            }
        }
    }

    private async void TdpSlider_ValueChanged(object sender, RangeBaseValueChangedEventArgs args)
    {
        if (disposed || applyingTdpReadback || !tdpReady)
        {
            return;
        }

        var watts = (int)Math.Round(args.NewValue);
        tdpPresentation.Select(watts, tdpMinimumWatts, tdpMaximumWatts);
        UpdatePowerArc();
        var allowed = !tdpConflict && ExperimentalTdpToggle.IsOn;
        var selected = tdpPresentation.SelectedWatts;
        if (!await tdpDebounce.SettleAsync(TdpDebounceDelay))
        {
            return;
        }

        if (tdpReady)
        {
            await ApplyTdpSelectionAsync(watts);
        }
        else if (allowed)
        {
            // The panel closed while the slider settled: its controls are already reset, the choice still counts.
            await tdpClient.SetAsync(selected);
        }
    }

    private async void TdpPresetButton_Click(
        object sender,
        RoutedEventArgs args)
    {
        if (sender is Button { Tag: int watts })
        {
            await ApplyTdpSelectionAsync(watts);
        }
    }

    private async Task ApplyTdpSelectionAsync(int requestedWatts)
    {
        if (disposed ||
            !tdpReady ||
            tdpWritePending ||
            tdpConflict ||
            !ExperimentalTdpToggle.IsOn)
        {
            return;
        }

        tdpDebounce.Cancel();
        tdpPresentation.Select(requestedWatts, tdpMinimumWatts, tdpMaximumWatts);
        SetTdpSliderValue(tdpPresentation.SelectedWatts);
        UpdatePowerArc();
        PowerStatus.Text = Localized("StatusApplying");
        var generation = ++tdpGeneration;
        tdpWritePending = true;
        UpdateTdpControlAvailability();
        try
        {
            var response = await tdpClient.SetAsync(tdpPresentation.SelectedWatts);
            if (!disposed && generation == tdpGeneration)
            {
                ApplyTdpResponse(response);
            }
        }
        finally
        {
            if (generation == tdpGeneration)
            {
                tdpWritePending = false;
                UpdateTdpControlAvailability();
            }
        }
    }

    private void ApplyTdpResponse(TdpControlResponse response)
    {
        tdpReady = response.MinimumWatts.HasValue &&
            response.MaximumWatts.HasValue;
        tdpConflict = response.ErrorCode == "armoury_crate_running";
        applyingTdpReadback = true;
        try
        {
            if (response.ExperimentalStateKnown)
            {
                confirmedExperimentalTdpEnabled =
                    response.ExperimentalEnabled;
                ExperimentalTdpToggle.IsOn = response.ExperimentalEnabled;
            }
            else if (confirmedExperimentalTdpEnabled.HasValue)
            {
                ExperimentalTdpToggle.IsOn =
                    confirmedExperimentalTdpEnabled.Value;
            }
        }
        finally
        {
            applyingTdpReadback = false;
        }

        tdpPresentation.Observe(response);

        if (tdpReady)
        {
            tdpMinimumWatts = response.MinimumWatts!.Value;
            tdpMaximumWatts = response.MaximumWatts!.Value;
            applyingTdpReadback = true;
            try
            {
                TdpSlider.Minimum = tdpMinimumWatts;
                TdpSlider.Maximum = tdpMaximumWatts;
                TdpSlider.Value = tdpPresentation.SelectedWatts;
            }
            finally
            {
                applyingTdpReadback = false;
            }

            TdpControls.Visibility = Visibility.Visible;
            PowerValue.Visibility = Visibility.Visible;
            PowerLimits.Visibility = Visibility.Visible;
            PowerReadbackHint.Visibility = Visibility.Visible;
            UpdatePowerArc();
            UpdateTdpPresetButtons(response.PresetWatts);
        }
        else
        {
            PowerValue.Text = "—";
            TdpControls.Visibility = Visibility.Collapsed;
            PowerValue.Visibility = Visibility.Collapsed;
            PowerLimits.Visibility = Visibility.Collapsed;
            PowerReadbackHint.Visibility = Visibility.Collapsed;
            HideTdpPresetButtons();
        }

        ManufacturerRecoveryHint.Visibility =
            response.ManufacturerRecoveryUnverified
                ? Visibility.Visible
                : Visibility.Collapsed;
        PowerStatus.Text = response.Status switch
        {
            ControlStatus.Available => response.ExperimentalEnabled
                ? Localized("PowerAvailable")
                : Localized("PowerOptInDisabled"),
            ControlStatus.Applied => Localized("PowerApplied"),
            ControlStatus.Unverifiable => Localized("PowerUnverifiable"),
            ControlStatus.Rejected when tdpConflict =>
                Localized("PowerArmouryConflict"),
            ControlStatus.Rejected when
                response.ErrorCode == "experimental_tdp_disabled" =>
                Localized("PowerOptInDisabled"),
            ControlStatus.Rejected => Localized("PowerRejected"),
            ControlStatus.Unavailable when
                response.ErrorCode == "tdp_profile_unsupported" =>
                Localized("PowerUnsupported"),
            ControlStatus.Unavailable when
                response.ErrorCode == "power_source_unknown" =>
                Localized("PowerSourceUnknown"),
            _ => Localized("PowerServiceUnavailable"),
        };
        UpdateTdpControlAvailability();
        UpdateHero();
    }

    private void SetTdpSliderValue(int watts)
    {
        applyingTdpReadback = true;
        try
        {
            TdpSlider.Value = watts;
        }
        finally
        {
            applyingTdpReadback = false;
        }
    }

    private void UpdatePowerArc()
    {
        PowerValue.Text = tdpPresentation.AppliedWatts is int watts ? $"{watts} W" : "—";
        PowerLimits.Text = string.Format(
            Localized("PowerLimitsFormat"),
            tdpMinimumWatts,
            tdpMaximumWatts);
        UpdateHero();
    }


    private void UpdateTdpPresetButtons(IReadOnlyList<int> presets)
    {
        var available = presets
            .Where(watts =>
                watts >= tdpMinimumWatts && watts <= tdpMaximumWatts)
            .Distinct()
            .Take(TdpPresetButtons.Count)
            .ToArray();
        TdpPresetGrid.ColumnDefinitions.Clear();
        for (var column = 0; column < Math.Max(available.Length, 1); column++)
        {
            TdpPresetGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        }

        for (var index = 0; index < TdpPresetButtons.Count; index++)
        {
            var button = TdpPresetButtons[index];
            if (index >= available.Length)
            {
                button.Visibility = Visibility.Collapsed;
                button.Tag = null;
                continue;
            }

            var watts = available[index];
            button.Visibility = Visibility.Visible;
            button.Tag = watts;
            button.Content = $"{watts} W";
            AutomationProperties.SetName(
                button,
                string.Format(Localized("PowerPresetAutomation"), watts));
        }
    }

    private void HideTdpPresetButtons()
    {
        foreach (var button in TdpPresetButtons)
        {
            button.Visibility = Visibility.Collapsed;
            button.IsEnabled = false;
            button.Tag = null;
        }
    }

    private void UpdateTdpControlAvailability()
    {
        ExperimentalTdpToggle.IsEnabled = tdpReady && !tdpWritePending;
        var canWrite = tdpReady &&
            ExperimentalTdpToggle.IsOn &&
            !tdpWritePending &&
            !tdpConflict;
        TdpSlider.IsEnabled = canWrite;
        foreach (var button in TdpPresetButtons)
        {
            button.IsEnabled = canWrite &&
                button.Visibility == Visibility.Visible;
        }
    }

    private IReadOnlyList<Button> TdpPresetButtons => new[]
    {
        TdpPreset1,
        TdpPreset2,
        TdpPreset3,
        TdpPreset4,
    };

    private static PathGeometry CreatePowerArcGeometry(double fraction)
    {
        return CreateArcSegmentGeometry(0, fraction);
    }

    private double heroFraction;

    private void SetHeroArc(double fraction)
    {
        heroFraction = fraction;
        PowerArcFill.Data = CreatePowerArcGeometry(fraction);
        LinearHeroFill.Width = Math.Max(0, fraction * LinearHero.ActualWidth);
    }

    private void LinearHero_SizeChanged(object sender, SizeChangedEventArgs args) =>
        LinearHeroFill.Width = Math.Max(0, heroFraction * args.NewSize.Width);

    private static PathGeometry CreateArcTicksGeometry()
    {
        var geometry = new PathGeometry();
        for (var step = 0; step <= 10; step++)
        {
            var inner = PowerArc.PointAt(step / 10.0, ArcCenterX, ArcCenterY, ArcRadius + 7);
            var outer = PowerArc.PointAt(step / 10.0, ArcCenterX, ArcCenterY, ArcRadius + (step % 5 == 0 ? 15 : 11));
            var figure = new PathFigure { StartPoint = new Point(inner.X, inner.Y) };
            figure.Segments.Add(new LineSegment { Point = new Point(outer.X, outer.Y) });
            geometry.Figures.Add(figure);
        }

        return geometry;
    }

    private void ApplySkinLayout()
    {
        var skin = Skins.Current;
        var glass = skin == PdcSkin.Glass;
        AuroraHost.Visibility = glass ? Visibility.Visible : Visibility.Collapsed;
        HeroGlowHost.Visibility = glass ? Visibility.Visible : Visibility.Collapsed;
        if (glass)
        {
            CreateHeroGlow();
            CreateAurora();
            PowerArcShine.Data = CreateArcSegmentGeometry(0.02, 0.98, ArcRadius - 3.5);
            PowerArcShine.Visibility = Visibility.Visible;
        }

        if (skin == PdcSkin.Instrument)
        {
            PowerArcTicks.Data = CreateArcTicksGeometry();
            PowerArcTicks.Visibility = Visibility.Visible;
            PowerArcTrack.StrokeStartLineCap = PenLineCap.Flat;
            PowerArcTrack.StrokeEndLineCap = PenLineCap.Flat;
            PowerArcFill.StrokeStartLineCap = PenLineCap.Flat;
            PowerArcFill.StrokeEndLineCap = PenLineCap.Flat;
        }

        if (skin == PdcSkin.Editorial)
        {
            PowerArcView.Visibility = Visibility.Collapsed;
            LinearHero.Visibility = Visibility.Visible;
            PowerDrawValue.FontWeight = Windows.UI.Text.FontWeights.Bold;
            PowerDrawValue.FontStretch = Windows.UI.Text.FontStretch.Condensed;
            // The unit sits on the number's baseline; a 132 px line leaves far more room below it than 60 px.
            HeroWattsUnit.Margin = new Thickness(6, 0, 0, 34);
            HeroPercentUnit.Margin = new Thickness(6, 0, 0, 34);
            TabIndicator.VerticalAlignment = VerticalAlignment.Bottom;
            TabIndicator.Height = 3;
            TabIndicator.BorderThickness = new Thickness(0);
        }

        AccentTitle.Visibility = glass ? Visibility.Visible : Visibility.Collapsed;
        AccentSwatches.Visibility = glass ? Visibility.Visible : Visibility.Collapsed;
        SkinAccentNote.Visibility = glass ? Visibility.Collapsed : Visibility.Visible;
    }

    private static string? reopenSectionId;

    private void BuildSkinChoices()
    {
        SkinLabel.Text = Localized("SkinLabel");
        SkinAccentNote.Text = Localized("SkinOwnAccent");
        for (var index = 0; index < Skins.All.Count; index++)
        {
            var skin = Skins.All[index];
            var choice = new Button
            {
                Content = Localized("Skin" + skin),
                Tag = skin,
                Style = Components.Style("PdcSegmentButtonStyle"),
            };
            Components.MarkChoice(choice, skin == Skins.Current);
            choice.Click += SkinChoice_Click;
            Grid.SetColumn(choice, index);
            SkinChoices.Children.Add(choice);
        }
    }

    // Skin values are read when elements are built, so the page is built again on the new skin.
    private void SkinChoice_Click(object sender, RoutedEventArgs args)
    {
        if (sender is not Button { Tag: PdcSkin skin } || skin == Skins.Current || Frame is not Frame frame)
        {
            return;
        }

        var parameter = (object?)gameBarWidget;
        var previous = Skins.Current;
        reopenSectionId = "themes";
        Skins.Choose(skin);
        try
        {
            // The old page stays alive until the new one is built, so a failure leaves a working widget.
            frame.Navigate(typeof(ControlPanelWidget), parameter);
            frame.BackStack.Clear();
            Dispose();
        }
        catch (Exception exception)
        {
            CrashLog.Write("skin-switch", exception);
            reopenSectionId = null;
            Skins.Choose(previous);
        }
    }

    private static PathGeometry CreateArcSegmentGeometry(double from, double to, double radius = ArcRadius)
    {
        var start = PowerArc.PointAt(from, ArcCenterX, ArcCenterY, radius);
        var figure = new PathFigure
        {
            StartPoint = new Point(start.X, start.Y),
            IsClosed = false,
        };
        if (to > from)
        {
            var end = PowerArc.PointAt(to, ArcCenterX, ArcCenterY, radius);
            figure.Segments.Add(new ArcSegment
            {
                Point = new Point(end.X, end.Y),
                Size = new Size(radius, radius),
                IsLargeArc = PowerArc.IsLargeArc(to - from),
                SweepDirection = SweepDirection.Clockwise,
            });
        }

        var geometry = new PathGeometry();
        geometry.Figures.Add(figure);
        return geometry;
    }


    private void Page_KeyDown(object sender, KeyRoutedEventArgs args)
    {
        var controlDown = Window.Current.CoreWindow
            .GetKeyState(VirtualKey.Control)
            .HasFlag(CoreVirtualKeyStates.Down);
        var shiftDown = Window.Current.CoreWindow
            .GetKeyState(VirtualKey.Shift)
            .HasFlag(CoreVirtualKeyStates.Down);
        var step = args.Key switch
        {
            VirtualKey.GamepadLeftShoulder => -1,
            VirtualKey.GamepadRightShoulder => 1,
            VirtualKey.Tab when controlDown => shiftDown ? -1 : 1,
            _ => 0,
        };
        if (step == 0)
        {
            return;
        }

        SelectSection((selectedSection + step + sections.Count) % sections.Count);
        args.Handled = true;
    }

    private const double DesktopTwoColumnWidth = 980;
    private const double DesktopContentMaxWidth = 1180;
    private const string PinnedSectionId = "settings";
    private readonly List<SectionView> sections = new();
    private int selectedSection;
    private bool layoutBuilt;
    private bool desktopLayout;
    private int desktopColumns;

    private sealed class SectionView
    {
        public SectionView(SectionDefinition definition, Button tab, TextBlock label, Panel panel, IReadOnlyList<FrameworkElement> blocks)
        {
            Definition = definition;
            Tab = tab;
            Label = label;
            Panel = panel;
            Blocks = blocks;
        }

        public SectionDefinition Definition { get; }

        public Button Tab { get; }

        public TextBlock Label { get; }

        public Panel Panel { get; }

        public IReadOnlyList<FrameworkElement> Blocks { get; }
    }

    private void EnterDesktopLayout()
    {
        WidgetShell.Visibility = Visibility.Collapsed;
        DesktopShell.Visibility = Visibility.Visible;
        WidgetShell.Children.Remove(HeaderBlock);
        WidgetShell.Children.Remove(StatusBlock);
        WidgetShell.Children.Remove(SectionHeaderBlock);
        WidgetScroller.Content = null;
        DesktopHeaderSlot.Children.Add(HeaderBlock);
        DesktopHeaderSlot.Children.Add(StatusBlock);
        DesktopContent.Children.Add(SectionHeaderBlock);
        DesktopContent.Children.Add(SectionHost);
        HeaderDetail.Orientation = Orientation.Vertical;
        foreach (var pill in HeaderDetail.Children.OfType<FrameworkElement>())
        {
            pill.HorizontalAlignment = HorizontalAlignment.Left;
        }
        SectionHeaderBlock.Margin = new Thickness(0, 0, 0, 24);
        SectionHeaderBlock.Visibility = Visibility.Visible;
        SectionTitle.Style = Components.Style("PdcDisplayTitleStyle");
        SectionDescription.Style = Components.Style("PdcLeadStyle");
        DesktopScroller.SizeChanged += (_, _) =>
        {
            CenterDesktopContent();
            ReflowDesktopColumns();
        };
        ExtendIntoTitleBar();
    }

    private void ExtendIntoTitleBar()
    {
        try
        {
            var core = CoreApplication.GetCurrentView().TitleBar;
            core.ExtendViewIntoTitleBar = true;
            Components.StyleTitleBar(ApplicationView.GetForCurrentView().TitleBar);
            DesktopTitleText.Text = Windows.ApplicationModel.Package.Current.DisplayName;
            core.LayoutMetricsChanged += OnTitleBarMetricsChanged;
            OnTitleBarMetricsChanged(core, null);
            Window.Current.SetTitleBar(DesktopTitleBar);
        }
        catch (Exception exception)
        {
            CrashLog.Write("desktop-titlebar", exception);
        }
    }

    private void OnTitleBarMetricsChanged(CoreApplicationViewTitleBar core, object? args)
    {
        DesktopTitleBar.Height = core.Height;
        DesktopScroller.Margin = new Thickness(0, core.Height, 0, 0);
    }

    // Centred by hand: with MaxWidth the ScrollViewer centred the page in a slot wider than the viewport, so a wide
    // window pushed the right column off screen.
    private void CenterDesktopContent()
    {
        var available = DesktopScroller.ViewportWidth > 0 ? DesktopScroller.ViewportWidth : DesktopScroller.ActualWidth;
        var width = Math.Min(DesktopContentMaxWidth, available);
        DesktopContent.Width = width;
        DesktopContent.Margin = new Thickness(Math.Max(0, (available - width) / 2), 0, 0, 0);
    }

    private void ReflowDesktopColumns()
    {
        var columns = DesktopScroller.ActualWidth >= DesktopTwoColumnWidth ? 2 : 1;
        if (!desktopLayout || columns == desktopColumns)
        {
            return;
        }

        desktopColumns = columns;
        foreach (var view in sections)
        {
            var grid = (Grid)view.Panel;
            var stacks = grid.Children.OfType<StackPanel>().ToArray();
            foreach (var stack in stacks)
            {
                stack.Children.Clear();
            }

            var split = columns == 2 && view.Blocks.Count > 1;
            grid.ColumnDefinitions[1].Width = split
                ? new GridLength(1, GridUnitType.Star)
                : new GridLength(0);
            for (var index = 0; index < view.Blocks.Count; index++)
            {
                stacks[split ? index % 2 : 0].Children.Add(view.Blocks[index]);
            }
        }

        if (sections.Count > selectedSection)
        {
            ScheduleDesktopBalance(sections[selectedSection]);
        }
    }

    private void ScheduleDesktopBalance(SectionView view) =>
        _ = Dispatcher.RunIdleAsync(_ => BalanceDesktopColumns(view));

    // Heights are only known once a section has been laid out, so the first pass alternates and this one
    // keeps the block order while sending each block to the shorter column.
    private void BalanceDesktopColumns(SectionView view)
    {
        if (!desktopLayout || desktopColumns != 2 || view.Blocks.Count < 2 || view.Panel.Visibility != Visibility.Visible)
        {
            return;
        }

        var stacks = ((Grid)view.Panel).Children.OfType<StackPanel>().ToArray();
        var heights = new double[2];
        var targets = new int[view.Blocks.Count];
        for (var index = 0; index < view.Blocks.Count; index++)
        {
            var height = view.Blocks[index].ActualHeight;
            if (height <= 0 && view.Blocks[index].Visibility == Visibility.Visible)
            {
                return;
            }

            targets[index] = heights[0] <= heights[1] ? 0 : 1;
            heights[targets[index]] += height;
        }

        var unchanged = Enumerable.Range(0, view.Blocks.Count)
            .All(index => stacks[targets[index]].Children.Contains(view.Blocks[index]));
        if (unchanged)
        {
            return;
        }

        foreach (var stack in stacks)
        {
            stack.Children.Clear();
        }

        for (var index = 0; index < view.Blocks.Count; index++)
        {
            stacks[targets[index]].Children.Add(view.Blocks[index]);
        }
    }

    private Panel CreateSectionPanel()
    {
        if (!desktopLayout)
        {
            var stack = new StackPanel { Visibility = Visibility.Collapsed };
            stack.ChildrenTransitions = new TransitionCollection
            {
                new EntranceThemeTransition { FromVerticalOffset = 12 },
            };
            return stack;
        }

        var grid = new Grid { Visibility = Visibility.Collapsed, ColumnSpacing = 20 };
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(0) });
        for (var column = 0; column < 2; column++)
        {
            var stack = new StackPanel();
            stack.ChildrenTransitions = new TransitionCollection
            {
                new EntranceThemeTransition { FromVerticalOffset = 12 },
            };
            Grid.SetColumn(stack, column);
            grid.Children.Add(stack);
        }

        return grid;
    }

    // Above the blocks and outside them, so the desktop column balancing never moves it.
    private static void AddSectionNote(Panel panel, string text)
    {
        var note = new TextBlock { Text = text, Style = Components.Style("PdcSectionNoteStyle") };
        if (panel is not Grid grid)
        {
            panel.Children.Insert(0, note);
            return;
        }

        grid.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        grid.RowDefinitions.Add(new RowDefinition());
        foreach (var column in grid.Children)
        {
            Grid.SetRow((FrameworkElement)column, 1);
        }

        Grid.SetColumnSpan(note, 2);
        grid.Children.Add(note);
    }

    private void BuildSections()
    {
        HudTitle.Text = Localized("BlockHudOverlayTitle");
        HudDescription.Text = Localized("BlockHudOverlayDesc");
        EnergyTitle.Text = Localized("BlockEnergyTitle");
        SystemBatteryTitle.Text = Localized("BlockBatteryTitle");
        BatteryHealthLabel.Text = Localized("BatteryHealthLabel");
        BatteryCapacityLabel.Text = Localized("BatteryCapacityLabel");
        BatteryCyclesLabel.Text = Localized("BatteryCyclesLabel");
        PerformanceTitle.Text = Localized("BlockSteamPerformanceTitle");
        RefreshRateLabel.Text = Localized("RefreshRateLabel");
        CpuControlTitle.Text = Localized("BlockCpuTitle");
        CpuControlNote.Text = Localized("CpuWindowsNote");
        FanTitle.Text = Localized("BlockFanRpmTitle");
        FanOneLabel.Text = Localized("FanOne");
        FanTwoLabel.Text = Localized("FanTwo");
        EarlyBadgeText.Text = Localized("EarlyBadge");
        ReportTitle.Text = Localized("ReportTitle");
        AnalyticsTitle.Text = Localized("BlockAnalyticsTitle");
        AnalyticsDescription.Text = Localized("BlockAnalyticsDesc");
        AnalyticsDisable.Content = Localized("AnalyticsDisable");
        ReportKindLabel.Text = Localized("ReportKindLabel");
        ReportKindBug.Content = Localized("ReportKindBug");
        ReportKindFeature.Content = Localized("ReportKindFeature");
        ReportAreaLabel.Text = Localized("ReportAreaLabel");
        ReportAreaThemes.Content = Localized("NavThemes");
        ReportAreaUpscalers.Content = Localized("NavUpscalers");
        ReportPrivacyPublic.Text = Localized("ReportPrivacyPublic");
        ReportPrivacyPrivate.Text = Localized("ReportPrivacyPrivate");
        ReportSendButton.Content = Localized("ReportSend");
        UpdateReportForm();
        LocalizeUpdates();
        BuildDisplayBlocks();
        BuildCleanerBlock();
        var library = BlockLibrary.Children
            .OfType<FrameworkElement>()
            .Where(element => element.Tag is string)
            .ToDictionary(element => (string)element.Tag);
        foreach (var section in WindowsPreview.VisibleSections(SectionCatalog.All))
        {
            var panel = CreateSectionPanel();
            var blocks = new List<FrameworkElement>();
            foreach (var block in WindowsPreview.VisibleBlocks(section))
            {
                if (library.TryGetValue(section.Id + "." + block.Id, out var element))
                {
                    BlockLibrary.Children.Remove(element);
                    blocks.Add(WindowsPreview.IsReadOnly(section, block) ? ReadOnlyBlock(element) : element);
                }
                else
                {
                    blocks.Add(CreatePendingBlock(section, block));
                }
            }

            var target = desktopLayout ? (Panel)((Grid)panel).Children[0] : panel;
            foreach (var block in blocks)
            {
                target.Children.Add(block);
            }

            if (WindowsPreview.VisibleBlocks(section).Any(block => WindowsPreview.IsReadOnly(section, block)))
            {
                AddSectionNote(panel, Localized("ReadOnlyNote"));
            }

            SectionHost.Children.Add(panel);
            var label = new TextBlock
            {
                Text = Localized("Nav" + section.ResourceStem),
                Style = Components.Style("PdcTabLabelStyle"),
                Visibility = desktopLayout ? Visibility.Visible : Visibility.Collapsed,
            };
            var content = new StackPanel { Orientation = Orientation.Horizontal, Spacing = desktopLayout ? 12 : 7 };
            content.Children.Add(new FontIcon { Glyph = section.Glyph, Style = Components.Style("PdcIconNavStyle") });
            content.Children.Add(label);
            if (section.Id == "settings")
            {
                AttachUpdateBadge(content);
            }
            var tab = new Button
            {
                Style = Components.Style(desktopLayout ? "PdcNavButtonStyle" : "PdcTabButtonStyle"),
                Content = content,
                Tag = sections.Count,
            };
            AutomationProperties.SetName(tab, Localized("Nav" + section.ResourceStem));
            tab.Click += SectionTab_Click;
            tab.GotFocus += SectionTab_GotFocus;
            var tabHost = !desktopLayout
                ? (Panel)SectionTabs
                : section.Id == PinnedSectionId ? DesktopNavPinned : DesktopNav;
            if (!desktopLayout)
            {
                SectionTabs.ColumnDefinitions.Add(new ColumnDefinition());
                Grid.SetColumn(tab, SectionTabs.ColumnDefinitions.Count - 1);
            }

            tabHost.Children.Add(tab);
            sections.Add(new SectionView(section, tab, label, panel, blocks));
        }
    }

    // A disabled host disables every control inside it, including ones the readings later re-enable. The outer
    // host stays enabled and focusable so a controller can still move through, and scroll, a section of readings.
    private static FrameworkElement ReadOnlyBlock(FrameworkElement block)
    {
        var inert = new ContentControl
        {
            Content = block,
            IsEnabled = false,
            IsTabStop = false,
            HorizontalContentAlignment = HorizontalAlignment.Stretch,
            VerticalContentAlignment = VerticalAlignment.Stretch,
        };
        Components.MarkReadOnly(inert);
        return new Button { Style = Components.Style("PdcFocusableBlockStyle"), Content = inert };
    }

    private static Border CreatePendingBlock(SectionDefinition section, BlockDefinition block)
    {
        var accent = Lighten(ToColor(section.AccentArgb));
        var layout = new Grid { ColumnSpacing = 14 };
        layout.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        layout.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        layout.Children.Add(new Border
        {
            Style = Components.Style("PdcIconTileStyle"),
            VerticalAlignment = VerticalAlignment.Top,
            Background = new SolidColorBrush(WithAlpha(accent, 0x30)),
            Child = new FontIcon { Glyph = block.Glyph, Style = Components.Style("PdcIconNavStyle"), Foreground = new SolidColorBrush(accent) },
        });
        var text = new StackPanel();
        text.Children.Add(new TextBlock
        {
            Text = Localized(block.ResourceStem + "Title"),
            Style = Components.Style("PdcTitleStyle"),
        });
        text.Children.Add(new TextBlock
        {
            Text = Localized(block.ResourceStem + "Desc"),
            Margin = new Thickness(0, 3, 0, 0),
            Style = Components.Style("PdcMutedStyle"),
        });
        text.Children.Add(new TextBlock
        {
            Text = Localized("BlockPending"),
            Margin = new Thickness(0, 8, 0, 0),
            Foreground = new SolidColorBrush(accent),
            Style = Components.Style("PdcFineStyle"),
        });
        Grid.SetColumn(text, 1);
        layout.Children.Add(text);
        return new Border
        {
            Style = Components.Style("PdcCardStyle"),
            Child = layout,
        };
    }

    private static Color Lighten(Color color)
    {
        byte Mix(byte channel) => (byte)(channel + ((255 - channel) * 0.35));
        return Color.FromArgb(color.A, Mix(color.R), Mix(color.G), Mix(color.B));
    }

    // Focus that comes into the bar from the header or the content goes to the open section's tab, so leaving the
    // content never switches section by itself.
    private void SectionTabs_GettingFocus(UIElement sender, GettingFocusEventArgs args)
    {
        if (desktopLayout || sections.Count <= selectedSection || args.FocusState != FocusState.Keyboard ||
            args.NewFocusedElement is not Button || IsInside(args.OldFocusedElement, SectionTabs))
        {
            return;
        }

        var open = sections[selectedSection].Tab;
        if (!ReferenceEquals(args.NewFocusedElement, open))
        {
            args.TrySetNewFocusedElement(open);
        }
    }

    // A horizontal slider takes all four arrows; with arrows as the way around (compact Game Bar has no Tab),
    // Up and Down must move on instead of writing a new value.
    private static void Slider_PreviewKeyDown(object sender, KeyRoutedEventArgs args)
    {
        var direction = args.Key switch
        {
            VirtualKey.Up => FocusNavigationDirection.Up,
            VirtualKey.Down => FocusNavigationDirection.Down,
            _ => FocusNavigationDirection.None,
        };
        if (direction != FocusNavigationDirection.None)
        {
            FocusManager.TryMoveFocus(direction);
            args.Handled = true;
        }
    }

    private static bool IsInside(DependencyObject? element, DependencyObject container)
    {
        for (var node = element; node is not null; node = VisualTreeHelper.GetParent(node))
        {
            if (ReferenceEquals(node, container))
            {
                return true;
            }
        }

        return false;
    }

    // Inside the Game Bar bar the section follows the focus, so D-pad or arrows left and right change section
    // without depending on LB/RB. Pointer focus leaves selection to the click.
    private void SectionTab_GotFocus(object sender, RoutedEventArgs args)
    {
        if (!desktopLayout && sender is Button { Tag: int index, FocusState: FocusState.Keyboard } && index != selectedSection)
        {
            SelectSection(index);
        }
    }

    private void SectionTab_Click(object sender, RoutedEventArgs args)
    {
        if (sender is Button { Tag: int index })
        {
            SelectSection(index);
        }
    }

    // Fills the bar when the tabs fit; when they do not, the grid grows past it and the bar scrolls.
    private void SectionTabsScroller_SizeChanged(object sender, SizeChangedEventArgs args)
    {
        SectionTabs.MinWidth = args.NewSize.Width;
        _ = Dispatcher.RunAsync(CoreDispatcherPriority.Low, () => PlaceTabIndicator(animate: false));
    }

    private void PlaceTabIndicator(bool animate)
    {
        if (desktopLayout || sections.Count <= selectedSection)
        {
            return;
        }

        SectionTabsLayer.UpdateLayout();
        var tab = sections[selectedSection].Tab;
        if (tab.ActualWidth <= 0)
        {
            return;
        }

        var origin = tab.TransformToVisual(SectionTabsLayer).TransformPoint(new Point(0, 0));
        Motion.Glide(TabIndicator, TabIndicatorShift, origin.X, tab.ActualWidth, animate);
    }

    private void SelectSection(int index)
    {
        var previousIndex = selectedSection;
        var previous = sections.Count > selectedSection ? sections[selectedSection].Definition.Id : null;
        selectedSection = index;
        var next = sections[index].Definition.Id;
        if (next is "themes" or "upscalers" && !reportSending)
        {
            reportArea = next;
            UpdateReportForm();
        }

        if (previous != next && next == "themes")
        {
            _ = themesView.RefreshAsync();
        }
        else if (previous != next && next == "upscalers")
        {
            _ = upscalersView.RefreshAsync();
        }
        else if (previous != next && next == "cleaner")
        {
            _ = ScanCachesAsync();
        }
        else if (previous != next && next == "hud")
        {
            _ = RefreshHudWhenShownAsync();
        }
        else if (next == "settings")
        {
            if (previous != next) _ = RefreshUpdatesAsync();
            if (previous != next || !AnalyticsToggle.IsEnabled) _ = SyncAnalyticsAsync();
        }

        var current = sections[index].Definition;
        SaveSection(next);
        var accent = ToColor(current.AccentArgb);
        var glass = Skins.Current == PdcSkin.Glass;
        Brush sectionFill = glass ? new SolidColorBrush(WithAlpha(Lighten(accent), 0x48)) : ResourceBrush("PdcTabIndicatorBrush");
        Brush sectionRim = glass ? new SolidColorBrush(WithAlpha(Lighten(accent), 0xB0)) : ResourceBrush("PdcTabIndicatorRimBrush");
        // A lime block behind light text does not read in the Editorial side menu; it gets a quiet layer instead.
        var desktopFill = Skins.Current == PdcSkin.Editorial ? ResourceBrush("PdcLayerStrongBrush") : sectionFill;
        for (var position = 0; position < sections.Count; position++)
        {
            var view = sections[position];
            var selected = position == index;
            if (selected && view.Panel.Visibility != Visibility.Visible)
            {
                Motion.PrepareEntrance(view.Panel, Math.Sign(index - previousIndex));
            }

            view.Panel.Visibility = selected ? Visibility.Visible : Visibility.Collapsed;
            view.Label.Visibility = selected || desktopLayout ? Visibility.Visible : Visibility.Collapsed;
            Components.MarkTab(view.Tab, selected, desktopLayout, desktopFill, sectionRim);
            if (!desktopLayout)
            {
                SectionTabs.ColumnDefinitions[position].Width = selected ? GridLength.Auto : new GridLength(1, GridUnitType.Star);
            }
        }

        if (!desktopLayout)
        {
            TabIndicator.Background = sectionFill;
            TabIndicator.BorderBrush = sectionRim;
            PlaceTabIndicator(animate: true);
            sections[index].Tab.StartBringIntoView();
        }

        if (desktopLayout)
        {
            ScheduleDesktopBalance(sections[index]);
        }

        SectionTitle.Text = Localized("Nav" + current.ResourceStem);
        SectionDescription.Text = Localized("Nav" + current.ResourceStem + "Desc");

        aurora?.Tint(WithAlpha(Lighten(accent), 0x80), WithAlpha(ResourceBrush("PdcAccentBrush").Color, 0x50));
    }


    private static Color WithAlpha(Color color, byte alpha)
    {
        return Color.FromArgb(alpha, color.R, color.G, color.B);
    }

    private const double DefaultHeroScaleWatts = 40;
    private static readonly TimeSpan HeroAnimationLength = TimeSpan.FromMilliseconds(450);
    private readonly DispatcherTimer heroTimer = new() { Interval = TimeSpan.FromMilliseconds(16) };
    private double heroScaleWatts = DefaultHeroScaleWatts;
    private double heroShownWatts;
    private double heroFromWatts;
    private double heroTargetWatts;
    private DateTimeOffset heroAnimationStart;
    private PowerZone? heroZone;
    private bool heroScaleFromDevice;
    private HeroMode heroMode;
    private LinearGradientBrush? heroGradient;
    private double? lastDrawWatts;
    private double? lastBatteryLevel;
    private bool lastDrawOnAc;

    private enum HeroMode
    {
        Draw,
        Charge,
        Tdp,
    }

    private void UpdateHero()
    {
        HeroMode mode;
        double? value;
        if (tdpReady)
        {
            mode = HeroMode.Tdp;
            value = tdpPresentation.AppliedWatts ?? tdpPresentation.SelectedWatts;
        }
        else if (lastDrawOnAc && lastBatteryLevel is double level)
        {
            mode = HeroMode.Charge;
            value = level;
        }
        else
        {
            mode = HeroMode.Draw;
            value = lastDrawWatts;
        }

        if (mode != heroMode)
        {
            heroMode = mode;
            heroZone = null;
            heroShownWatts = 0;
        }

        var batteryInVitals = mode == HeroMode.Charge ? Visibility.Collapsed : Visibility.Visible;
        BatteryTrack.Visibility = batteryInVitals;
        BatteryRing.Visibility = batteryInVitals;
        BatteryRow.Visibility = batteryInVitals;
        HeroWattsUnit.Visibility = mode == HeroMode.Charge ? Visibility.Collapsed : Visibility.Visible;
        HeroPercentUnit.Visibility = mode == HeroMode.Charge ? Visibility.Visible : Visibility.Collapsed;
        AnimateHero(value);
        UpdateTdpDecorations();
    }

    private void AnimateHero(double? watts)
    {
        if (watts is not double target)
        {
            heroTimer.Stop();
            heroShownWatts = 0;
            PowerDrawValue.Text = "—";
            heroZone = null;
            PowerZoneLabel.Text = string.Empty;
            SetHeroGlow(null);
            SetHeroArc(0);
            return;
        }

        heroFromWatts = heroShownWatts;
        heroTargetWatts = target;
        heroAnimationStart = DateTimeOffset.UtcNow;
        if (!heroTimer.IsEnabled)
        {
            heroTimer.Tick -= OnHeroTick;
            heroTimer.Tick += OnHeroTick;
            heroTimer.Start();
        }
    }

    private void OnHeroTick(object sender, object args)
    {
        var progress = Math.Min(1, (DateTimeOffset.UtcNow - heroAnimationStart).TotalMilliseconds / HeroAnimationLength.TotalMilliseconds);
        var eased = 1 - Math.Pow(1 - progress, 3);
        heroShownWatts = heroFromWatts + ((heroTargetWatts - heroFromWatts) * eased);
        RenderHero(heroShownWatts);
        if (progress >= 1)
        {
            heroTimer.Stop();
        }
    }

    private void RenderHero(double watts)
    {
        if (heroMode == HeroMode.Charge)
        {
            RenderChargeHero(watts);
            return;
        }

        if (heroMode == HeroMode.Tdp)
        {
            RenderTdpHero(watts);
            return;
        }

        var fraction = PowerArc.Fraction(watts, 0, heroScaleWatts);
        PowerDrawValue.Text = watts.ToString("0.0");
        SetHeroArc(fraction);
        PowerArcFill.Stroke = heroGradient ??= HeroGradient();
        if (!heroScaleFromDevice)
        {
            PowerZoneLabel.Text = string.Empty;
            SetHeroGlow(null);
            return;
        }

        var zone = PowerArc.ZoneFor(fraction);
        if (zone == heroZone)
        {
            return;
        }

        heroZone = zone;
        var zoneColor = ToColor(PowerArc.ColorFor(fraction));
        PowerZoneLabel.Text = Localized("PowerZone" + zone);
        Motion.Pop(PowerZoneLabel);
        PowerZoneLabel.Foreground = new SolidColorBrush(zoneColor);
        SetHeroGlow(zoneColor);
    }

    private void RenderTdpHero(double watts)
    {
        var scaleMaximum = TdpScaleMaximum();
        var fraction = PowerArc.Fraction(watts, tdpMinimumWatts, scaleMaximum);
        var color = ToColor(PowerArc.ColorFor(fraction));
        PowerDrawValue.Text = watts.ToString("0");
        SetHeroArc(tdpPresentation.AppliedWatts.HasValue ? fraction : 0);
        PowerArcFill.Stroke = new SolidColorBrush(color);
        if (tdpPresentation.AppliedWatts is null)
        {
            PowerZoneLabel.Text = Localized("TdpUnconfirmed");
            PowerZoneLabel.Foreground = ResourceBrush("PdcTextMutedBrush");
            SetHeroGlow(null);
            return;
        }

        PowerZoneLabel.Text = Localized("PowerZone" + PowerArc.ZoneFor(fraction));
        PowerZoneLabel.Foreground = new SolidColorBrush(color);
        SetHeroGlow(color);
    }

    private double TdpScaleMaximum()
    {
        return heroScaleFromDevice ? Math.Max(heroScaleWatts, tdpMaximumWatts) : tdpMaximumWatts;
    }

    private void UpdateTdpDecorations()
    {
        if (heroMode != HeroMode.Tdp || tdpMaximumWatts <= tdpMinimumWatts)
        {
            ChargerBand.Data = null;
            TdpMarker.Visibility = Visibility.Collapsed;
            LinearHeroMarker.Visibility = Visibility.Collapsed;
            return;
        }

        var scaleMaximum = TdpScaleMaximum();
        double FractionOf(double watts) => PowerArc.Fraction(watts, tdpMinimumWatts, scaleMaximum);
        ChargerBand.Data = scaleMaximum > tdpMaximumWatts
            ? CreateArcSegmentGeometry(FractionOf(tdpMaximumWatts), 1)
            : null;
        if (tdpPresentation.AppliedWatts == tdpPresentation.SelectedWatts)
        {
            TdpMarker.Visibility = Visibility.Collapsed;
            LinearHeroMarker.Visibility = Visibility.Collapsed;
            return;
        }

        LinearHeroMarker.Margin = new Thickness(Math.Max(0, (FractionOf(tdpPresentation.SelectedWatts) * LinearHero.ActualWidth) - 1.5), 0, 0, 0);
        LinearHeroMarker.Visibility = Visibility.Visible;
        var point = PowerArc.PointAt(FractionOf(tdpPresentation.SelectedWatts), ArcCenterX, ArcCenterY, ArcRadius);
        Canvas.SetLeft(TdpMarker, point.X - (TdpMarker.Width / 2));
        Canvas.SetTop(TdpMarker, point.Y - (TdpMarker.Height / 2));
        TdpMarker.Visibility = Visibility.Visible;
    }

    private void RenderChargeHero(double level)
    {
        var fraction = Math.Min(Math.Max(level, 0), 100) / 100;
        var color = BatteryColorFor(level);
        PowerDrawValue.Text = level.ToString("0");
        SetHeroArc(fraction);
        PowerArcFill.Stroke = new SolidColorBrush(color);
        PowerZoneLabel.Text = Localized("HeroBattery");
        PowerZoneLabel.Foreground = new SolidColorBrush(color);
        SetHeroGlow(color);
    }

    private void SetHeroGlow(Color? color)
    {
        if (heroGlowStop is not null)
        {
            heroGlowStop.Color = color is Color value ? WithAlpha(value, 0x42) : Colors.Transparent;
        }
    }

    private static LinearGradientBrush HeroGradient()
    {
        var gradient = new LinearGradientBrush
        {
            MappingMode = BrushMappingMode.Absolute,
            StartPoint = new Point(ArcCenterX - ArcRadius, 0),
            EndPoint = new Point(ArcCenterX + ArcRadius, 0),
        };
        foreach (var offset in new[] { 0.0, 0.5, 1.0 })
        {
            gradient.GradientStops.Add(new GradientStop { Offset = offset, Color = ToColor(PowerArc.ColorFor(offset)) });
        }

        return gradient;
    }

    private const double RingOuterSize = 132;
    private const double RingInset = 15;
    private const double RingStroke = 11;
    private const double LoadRingSize = 30;
    private const double LoadRingStroke = 4;

    private static void SetRing(Path ring, TelemetryReading? reading, Color color, double size, double stroke = RingStroke)
    {
        var fraction = reading?.Status == ReadingStatus.Available && reading.Value is double value
            ? Math.Min(Math.Max(value, 0), 100) / 100
            : 0;
        ring.Stroke = new SolidColorBrush(color);
        ring.Data = CreateRingGeometry(fraction, size, stroke);
    }

    private static PathGeometry CreateRingGeometry(double fraction, double size, double stroke)
    {
        var radius = (size - stroke) / 2;
        var center = size / 2;
        var geometry = new PathGeometry();
        if (fraction <= 0)
        {
            return geometry;
        }

        var sweep = Math.Min(fraction, 0.9999) * 360;
        Point At(double degrees)
        {
            var radians = (degrees - 90) * Math.PI / 180;
            return new Point(center + (radius * Math.Cos(radians)), center + (radius * Math.Sin(radians)));
        }

        var figure = new PathFigure { StartPoint = At(0), IsClosed = false };
        figure.Segments.Add(new ArcSegment
        {
            Point = At(sweep),
            Size = new Size(radius, radius),
            IsLargeArc = sweep > 180,
            SweepDirection = SweepDirection.Clockwise,
        });
        geometry.Figures.Add(figure);
        return geometry;
    }

    private void ApplyBatteryHealth(HardwareSnapshot snapshot)
    {
        var health = FindReading(snapshot, BatteryHealth.HealthId);
        BatteryHealthValue.Text = Format(snapshot, BatteryHealth.HealthId, "0", "%");
        BatteryHealthValue.Foreground = health?.Status == ReadingStatus.Available && health.Value is double percent
            ? new SolidColorBrush(BatteryColorFor(percent))
            : ResourceBrush("PdcTextMutedBrush");
        var full = FindReading(snapshot, BatteryHealth.FullCapacityId);
        var design = FindReading(snapshot, BatteryHealth.DesignCapacityId);
        BatteryCapacityValue.Text = full?.Value is double charged && design?.Value is double designed &&
            full.Status == ReadingStatus.Available && design.Status == ReadingStatus.Available
                ? string.Format(Localized("BatteryCapacityFormat"), charged / 1000, designed / 1000)
                : StatusText(full);
        var cycles = FindReading(snapshot, BatteryHealth.CyclesId);
        BatteryCyclesValue.Text = cycles?.Status == ReadingStatus.Available && cycles.Value is double count
            ? count.ToString("0")
            : StatusText(cycles);
        foreach (var value in new[] { BatteryHealthValue, BatteryCapacityValue, BatteryCyclesValue })
        {
            value.Style = Components.Style(value.Text.Any(char.IsDigit) ? "PdcValueSmallStyle" : "PdcLabelStyle");
        }
    }

    private static void ShowReading(TextBlock target, TelemetryReading? reading, Color color)
    {
        var available = reading?.Status == ReadingStatus.Available && reading.Value.HasValue;
        StyleReading(target, available, "PdcValueMediumStyle");
        if (available)
        {
            target.Foreground = new SolidColorBrush(color);
        }
        else
        {
            target.ClearValue(TextBlock.ForegroundProperty);
        }
    }

    // A status text (no sensor, unsupported device) takes the fallback style, which fits where a short number goes.
    private static void StyleReading(TextBlock target, bool available, string valueStyle) =>
        target.Style = Components.Style(available ? valueStyle : "PdcValueFallbackStyle");

    private static void ApplyFan(TextBlock target, HardwareSnapshot snapshot, string id)
    {
        var reading = FindReading(snapshot, id);
        var available = reading?.Status == ReadingStatus.Available && reading.Value.HasValue;
        target.Text = Format(snapshot, id, "0", "RPM");
        StyleReading(target, available, "PdcValueLargeStyle");
    }

    private static void ApplyTemperature(TextBlock target, HardwareSnapshot snapshot, string id)
    {
        var reading = FindReading(snapshot, id);
        var celsius = reading?.Status == ReadingStatus.Available ? reading.Value : null;
        target.Text = Format(snapshot, id, "0", "°C");
        StyleReading(target, celsius.HasValue, "PdcValueHugeStyle");
        if (celsius >= 70)
        {
            target.Foreground = ResourceBrush(celsius >= 85 ? "PdcDangerBrush" : "PdcWarnBrush");
        }
        else
        {
            target.ClearValue(TextBlock.ForegroundProperty);
        }
    }

    private static Color BatteryColor(TelemetryReading? battery)
    {
        return BatteryColorFor(battery?.Value ?? 100);
    }

    private static Color BatteryColorFor(double level)
    {
        return ResourceBrush(level < 20 ? "PdcDangerBrush" : level < 50 ? "PdcWarnBrush" : "PdcOkBrush").Color;
    }

    private CompositionColorGradientStop? heroGlowStop;
    private Motion.Aurora? aurora;

    private void CreateAurora()
    {
        try
        {
            aurora = new Motion.Aurora(AuroraHost);
        }
        catch (Exception exception)
        {
            CrashLog.Write("aurora", exception);
        }
    }

    private void CreateHeroGlow()
    {
        try
        {
            var compositor = ElementCompositionPreview.GetElementVisual(HeroGlowHost).Compositor;
            var brush = compositor.CreateRadialGradientBrush();
            heroGlowStop = compositor.CreateColorGradientStop(0, Colors.Transparent);
            brush.ColorStops.Add(heroGlowStop);
            brush.ColorStops.Add(compositor.CreateColorGradientStop(1, Colors.Transparent));
            var visual = compositor.CreateSpriteVisual();
            visual.Size = new Vector2((float)HeroGlowHost.Width, (float)HeroGlowHost.Height);
            visual.Brush = brush;
            ElementCompositionPreview.SetElementChildVisual(HeroGlowHost, visual);
        }
        catch (Exception exception)
        {
            CrashLog.Write("hero-glow", exception);
        }
    }

    private void ReportKind_Click(object sender, RoutedEventArgs args)
    {
        if (reportSending)
        {
            return;
        }

        reportKind = ReferenceEquals(sender, ReportKindFeature) ? ReportKind.Feature : ReportKind.Bug;
        UpdateReportForm();
    }

    private void ReportArea_Click(object sender, RoutedEventArgs args)
    {
        if (reportSending)
        {
            return;
        }

        reportArea = ReferenceEquals(sender, ReportAreaUpscalers) ? "upscalers" : "themes";
        UpdateReportForm();
    }

    private void ReportText_TextChanged(object sender, TextChangedEventArgs args) => UpdateReportForm();

    private bool ReportTextLongEnough => ReportText.Text.Trim().Length >= ReportMinimumLength;

    private void UpdateReportForm()
    {
        var feature = reportKind == ReportKind.Feature;
        ReportIntro.Text = Localized(feature ? "ReportIntroFeature" : "ReportIntro");
        ReportTextLabel.Text = Localized(feature ? "ReportDescribeFeature" : "ReportDescribe");
        ReportText.PlaceholderText = Localized(
            feature ? "ReportDescribeHintFeature" : reportArea == "upscalers" ? "ReportDescribeHintUpscalers" : "ReportDescribeHint");
        foreach (var (chip, active) in new[] { (ReportAreaThemes, reportArea == "themes"), (ReportAreaUpscalers, reportArea == "upscalers") })
        {
            Components.MarkOption(chip, active);
            chip.IsEnabled = !reportSending;
        }

        var tooShort = ReportText.Text.Length > 0 && !ReportTextLongEnough;
        ReportShortNote.Text = tooShort ? string.Format(Localized("ReportTooShort"), ReportMinimumLength) : string.Empty;
        ReportShortNote.Visibility = tooShort ? Visibility.Visible : Visibility.Collapsed;
        foreach (var (chip, active) in new[] { (ReportKindBug, !feature), (ReportKindFeature, feature) })
        {
            Components.MarkChoice(chip, active);
            chip.IsEnabled = !reportSending;
        }

        ReportText.IsEnabled = !reportSending;
        ReportSendButton.IsEnabled = !reportSending && reportArea is not null && ReportTextLongEnough;
    }

    private async void ReportSend_Click(object sender, RoutedEventArgs args)
    {
        if (disposed || reportSending || reportArea is null || !ReportTextLongEnough)
        {
            return;
        }

        reportSending = true;
        reportCode = null;
        ReportCopyButton.Visibility = Visibility.Collapsed;
        ReportResultText.Text = string.Empty;
        ReportSendButton.Content = Localized("ReportSending");
        UpdateReportForm();

        ReportResponse response;
        try
        {
            response = await reportClient.SendAsync(
                new ReportRequest(
                    reportKind,
                    new[] { reportArea },
                    ReportText.Text.Trim(),
                    reportArea == "upscalers" ? upscalersView.CurrentAppId : null));
        }
        catch (Exception exception)
        {
            CrashLog.Write("report", exception);
            response = ReportResponse.Rejected("report_failed");
        }

        if (disposed)
        {
            return;
        }

        reportSending = false;
        ReportSendButton.Content = Localized("ReportSend");
        switch (response.Status)
        {
            case ReportStatus.Sent:
                reportCode = response.Code;
                ReportResultText.Text = string.Format(Localized("ReportSent"), response.Code);
                ReportCopyButton.Content = Localized("ReportCopy");
                ReportCopyButton.Visibility = Visibility.Visible;
                ReportText.Text = string.Empty;
                break;
            case ReportStatus.Saved when response.SavedPath is not null:
                ReportResultText.Text = string.Format(Localized("ReportSaved"), response.SavedPath);
                break;
            default:
                ReportResultText.Text = Localized("ReportFailed");
                break;
        }

        UpdateReportForm();
    }

    private void ReportCopy_Click(object sender, RoutedEventArgs args)
    {
        if (reportCode is null)
        {
            return;
        }

        var data = new DataPackage();
        data.SetText(reportCode);
        Clipboard.SetContent(data);
        ReportCopyButton.Content = Localized("ReportCopied");
    }

    private static void CollapseWhenEmpty(TextBlock line)
    {
        void Update() => line.Visibility = string.IsNullOrEmpty(line.Text) ? Visibility.Collapsed : Visibility.Visible;
        line.RegisterPropertyChangedCallback(TextBlock.TextProperty, (_, _) => Update());
        Update();
    }

    private void BuildAccentSwatches()
    {
        const int SwatchesPerRow = 8;
        for (var column = 0; column < SwatchesPerRow; column++)
        {
            AccentSwatches.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        }

        for (var row = 0; row < (AccentPalette.All.Count + SwatchesPerRow - 1) / SwatchesPerRow; row++)
        {
            AccentSwatches.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        }

        var index = 0;
        foreach (var accent in AccentPalette.All)
        {
            index++;
            var swatch = new Button
            {
                Tag = accent.Id,
                Style = Components.Style("PdcSwatchButtonStyle"),
                Content = new Ellipse
                {
                    Width = 26,
                    Height = 26,
                    Fill = new SolidColorBrush(ToColor(accent.Argb)),
                },
            };
            AutomationProperties.SetName(
                swatch,
                string.Format(Localized("AccentSwatchAutomation"), index, AccentPalette.All.Count));
            swatch.Click += AccentSwatch_Click;
            Grid.SetRow(swatch, (index - 1) / SwatchesPerRow);
            Grid.SetColumn(swatch, (index - 1) % SwatchesPerRow);
            AccentSwatches.Children.Add(swatch);
        }

        MarkSelectedSwatch(ReadSavedAccent().Id);
    }

    private void MarkSelectedSwatch(string id)
    {
        foreach (var swatch in AccentSwatches.Children.OfType<Button>())
        {
            Components.MarkSwatch(swatch, Equals(swatch.Tag, id));
        }
    }

    private void AccentSwatch_Click(object sender, RoutedEventArgs args)
    {
        if (sender is Button { Tag: string id })
        {
            ApplyAccent(AccentPalette.Resolve(id));
            MarkSelectedSwatch(id);
            Motion.Pop((FrameworkElement)sender);
            SelectSection(selectedSection);
            try
            {
                ApplicationData.Current.LocalSettings.Values[AccentSettingKey] = id;
            }
            catch
            {
            }
        }
    }

    private int ReadSavedSection()
    {
        try
        {
            if (ApplicationData.Current.LocalSettings.Values[SectionSettingKey] is string id)
            {
                var index = sections.FindIndex(section => section.Definition.Id == id);
                return index >= 0 ? index : 0;
            }
        }
        catch
        {
        }

        return 0;
    }

    private static void SaveSection(string id)
    {
        try
        {
            ApplicationData.Current.LocalSettings.Values[SectionSettingKey] = id;
        }
        catch
        {
        }
    }

    private static AccentColor ReadSavedAccent()
    {
        try
        {
            return AccentPalette.Resolve(ApplicationData.Current.LocalSettings.Values[AccentSettingKey] as string);
        }
        catch
        {
            return AccentPalette.Resolve(null);
        }
    }

    // Brushes of the Glass skin that carry the user's accent at their own opacity.
    private static readonly string[] AccentDerivedBrushes =
    {
        "PdcAccentSoftBrush",
        "PdcAccentRimBrush",
        "PdcIconTileBrush",
    };

    private static void ApplyAccent(AccentColor accent)
    {
        if (Application.Current.Resources["PdcAccentBrush"] is SolidColorBrush brush)
        {
            brush.Color = ToColor(accent.Argb);
            foreach (var key in AccentDerivedBrushes)
            {
                if (Application.Current.Resources[key] is SolidColorBrush derived)
                {
                    derived.Color = brush.Color;
                }
            }
        }
    }

    private static SolidColorBrush ResourceBrush(string key)
    {
        return (SolidColorBrush)Application.Current.Resources[key];
    }

    private static Color ToColor(uint argb)
    {
        return Color.FromArgb((byte)(argb >> 24), (byte)(argb >> 16), (byte)(argb >> 8), (byte)argb);
    }

    private void ApplyVolumeResponse(VolumeControlResponse response)
    {
        switch (response.Status)
        {
            case ControlStatus.Available:
            case ControlStatus.Applied:
                ApplyObservedVolume(response.ObservedLevel!.Value);
                VolumeSlider.IsEnabled = true;
                volumeReady = true;
                VolumeStatus.Text = response.Status == ControlStatus.Applied
                    ? Localized("StatusVerified")
                    : Localized("VolumeAvailable");
                break;
            case ControlStatus.Unverifiable:
                if (response.ObservedLevel.HasValue)
                {
                    ApplyObservedVolume(response.ObservedLevel.Value);
                }

                VolumeSlider.IsEnabled = true;
                volumeReady = true;
                VolumeStatus.Text = Localized("StatusNotVerified");
                break;
            case ControlStatus.PermissionRequired:
                DisableVolumeControl(Localized("VolumePermission"));
                break;
            case ControlStatus.Unavailable:
                DisableVolumeControl(Localized("AudioNoDefault"));
                break;
            case ControlStatus.Rejected:
                VolumeStatus.Text = Localized("StatusRejected");
                break;
            default:
                DisableVolumeControl(Localized("AudioConnectFailed"));
                break;
        }
    }

    private void ApplyMuteResponse(VolumeControlResponse response)
    {
        switch (response.Status)
        {
            case ControlStatus.Available:
            case ControlStatus.Applied:
                if (!response.ObservedMuted.HasValue)
                {
                    DisableMuteControl(Localized("MuteReadFailed"));
                    break;
                }

                ApplyObservedMute(response.ObservedMuted.Value);
                muteReady = true;
                MuteToggle.IsEnabled = true;
                MuteStatus.Text = response.Status == ControlStatus.Applied
                    ? Localized("StatusVerified")
                    : Localized("MuteAvailable");
                break;
            case ControlStatus.Unverifiable:
                RestoreKnownMuteState(response.ObservedMuted);
                MuteStatus.Text = Localized("StatusNotVerified");
                break;
            case ControlStatus.PermissionRequired:
                DisableMuteControl(Localized("MutePermission"));
                break;
            case ControlStatus.Unavailable:
                DisableMuteControl(Localized("AudioNoDefault"));
                break;
            case ControlStatus.Rejected:
                RestoreKnownMuteState(null);
                MuteStatus.Text = Localized("StatusRejected");
                break;
            default:
                DisableMuteControl(Localized("AudioConnectFailed"));
                break;
        }
    }

    private void ApplyBrightnessResponse(
        BrightnessControlResponse response,
        bool writeAttempted)
    {
        switch (response.Status)
        {
            case ControlStatus.Available:
            case ControlStatus.Applied:
                ApplyObservedBrightness(response.ObservedPercentage!.Value);
                BrightnessSlider.IsEnabled = true;
                brightnessReady = true;
                BrightnessStatus.Text = response.Status == ControlStatus.Applied
                    ? Localized("StatusVerified")
                    : Localized("BrightnessAvailable");
                break;
            case ControlStatus.Unverifiable:
                if (response.ObservedPercentage.HasValue)
                {
                    ApplyObservedBrightness(response.ObservedPercentage.Value);
                    BrightnessSlider.IsEnabled = true;
                    brightnessReady = true;
                    BrightnessStatus.Text = Localized("BrightnessMismatch");
                }
                else
                {
                    DisableBrightnessControl(Localized("StatusNotVerified"));
                }

                break;
            case ControlStatus.PermissionRequired:
                DisableBrightnessControl(
                    Localized("BrightnessPermission"));
                break;
            case ControlStatus.Unavailable:
                DisableBrightnessControl(
                    Localized("BrightnessUnavailable"));
                break;
            case ControlStatus.Rejected:
                BrightnessStatus.Text = Localized("StatusRejected");
                break;
            default:
                DisableBrightnessControl(
                    writeAttempted
                        ? Localized("BrightnessControlFailed")
                        : Localized("BrightnessReadFailed"));
                break;
        }
    }

    private void ApplyObservedVolume(double level)
    {
        applyingVolumeReadback = true;
        try
        {
            var percentage = Math.Round(level * 100);
            VolumeSlider.Value = percentage;
            VolumeValue.Text = $"{percentage:0} %";
        }
        finally
        {
            applyingVolumeReadback = false;
        }
    }

    private void ApplyObservedMute(bool muted)
    {
        lastObservedMuted = muted;
        applyingMuteReadback = true;
        try
        {
            MuteToggle.IsOn = muted;
        }
        finally
        {
            applyingMuteReadback = false;
        }
    }

    private void ApplyObservedBrightness(int percentage)
    {
        applyingBrightnessReadback = true;
        try
        {
            BrightnessSlider.Value = percentage;
            BrightnessValue.Text = $"{percentage} %";
        }
        finally
        {
            applyingBrightnessReadback = false;
        }
    }

    private void RestoreKnownMuteState(bool? observedMuted)
    {
        if (observedMuted.HasValue)
        {
            ApplyObservedMute(observedMuted.Value);
        }
        else if (lastObservedMuted.HasValue)
        {
            ApplyObservedMute(lastObservedMuted.Value);
        }

        muteReady = lastObservedMuted.HasValue;
        MuteToggle.IsEnabled = muteReady;
    }

    private void DisableVolumeControl(string status)
    {
        volumeReady = false;
        VolumeSlider.IsEnabled = false;
        VolumeStatus.Text = status;
    }

    private void DisableMuteControl(string status)
    {
        if (lastObservedMuted.HasValue)
        {
            ApplyObservedMute(lastObservedMuted.Value);
        }

        muteReady = false;
        MuteToggle.IsEnabled = false;
        MuteStatus.Text = status;
    }

    private void DisableBrightnessControl(string status)
    {
        brightnessReady = false;
        BrightnessSlider.IsEnabled = false;
        BrightnessValue.Text = "—";
        BrightnessStatus.Text = status;
    }

    private void InvalidatePendingOperations()
    {
        refreshGeneration++;
        snapshotRefreshInProgress = false;
        volumeRefreshInProgress = false;
        brightnessRefreshInProgress = false;
        tdpRefreshInProgress = false;
        refreshRefreshInProgress = false;
        refreshWritePending = false;
        refreshControlGeneration++;
        cpuRefreshInProgress = false;
        cpuWritePending = false;
        cpuGeneration++;
        cpuDebounce.Flush();
        FlushDisplay();
        CancelPendingVolumeWrite();
        CancelPendingMuteWrite();
        CancelPendingBrightnessWrite();
        CancelPendingTdpWrite();
    }

    private void CancelPendingVolumeWrite()
    {
        volumeGeneration++;
        volumeWritePending = false;
        volumeDebounce.Flush();
    }

    private void CancelPendingMuteWrite()
    {
        muteGeneration++;
        muteWritePending = false;
        muteReady = false;
        MuteToggle.IsEnabled = false;
        MuteStatus.Text = Localized("MuteChecking");
    }

    private void CancelPendingBrightnessWrite()
    {
        brightnessGeneration++;
        brightnessWritePending = false;
        brightnessReady = false;
        brightnessDebounce.Flush();
        BrightnessSlider.IsEnabled = false;
        BrightnessValue.Text = "—";
        BrightnessStatus.Text = Localized("BrightnessChecking");
    }

    private void CancelPendingTdpWrite()
    {
        tdpGeneration++;
        tdpWritePending = false;
        tdpReady = false;
        tdpConflict = false;
        ExperimentalTdpToggle.IsEnabled = false;
        TdpSlider.IsEnabled = false;
        tdpDebounce.Flush();
        foreach (var button in TdpPresetButtons)
        {
            button.IsEnabled = false;
        }

        PowerStatus.Text = Localized("PowerChecking");
    }

    private static string Format(
        HardwareSnapshot snapshot,
        string id,
        string format,
        string unit)
    {
        var reading = snapshot.Readings.FirstOrDefault(candidate => candidate.Id == id);
        return reading?.Status == ReadingStatus.Available && reading.Value.HasValue
            ? $"{reading.Value.Value.ToString(format)} {unit}"
            : StatusText(reading);
    }

    private void ApplyEnergy(HardwareSnapshot snapshot)
    {
        var draw = FindReading(snapshot, "power.draw");
        heroScaleFromDevice = snapshot.DeviceMaxWatts.HasValue;
        heroScaleWatts = snapshot.DeviceMaxWatts ?? DefaultHeroScaleWatts;
        if (!heroScaleFromDevice)
        {
            heroZone = null;
        }
        var battery = FindReading(snapshot, "battery.level");
        lastDrawWatts = draw?.Status == ReadingStatus.Available ? draw.Value : null;
        lastDrawOnAc = draw?.ErrorCode == "power_draw_on_ac";
        lastBatteryLevel = battery?.Status == ReadingStatus.Available ? battery.Value : null;
        UpdateHero();
        var remaining = FindReading(snapshot, "battery.time_remaining");
        PowerDrawDetail.Text = draw?.ErrorCode switch
        {
            "power_draw_on_ac" => Localized("PowerDrawOnAc"),
            "power_draw_pending" => Localized("PowerDrawPending"),
            _ when remaining?.Status == ReadingStatus.Available && remaining.Value.HasValue =>
                string.Format(
                    Localized("PowerDrawRemainingFormat"),
                    (int)(remaining.Value.Value / 60),
                    (int)(remaining.Value.Value % 60)),
            _ when draw?.Status == ReadingStatus.Available && tdpReady =>
                string.Format(Localized("PowerDrawNowFormat"), draw.Value!.Value),
            _ when draw?.Status == ReadingStatus.Available => Localized("PowerDrawOnBattery"),
            _ => StatusText(draw),
        };

        var mode = FindReading(snapshot, "power.mode");
        var effective = FindReading(snapshot, "power.mode_effective");
        PowerModeValue.Text = ModeName(mode) ?? "—";
        PowerModeDetail.Text = mode?.Value is double selected &&
            effective?.Value is double active &&
            (int)selected != (int)active
                ? string.Format(Localized("PowerModeEffectiveFormat"), ModeName(effective))
                : string.Empty;
    }

    private static string? ModeName(TelemetryReading? reading)
    {
        return reading?.Status == ReadingStatus.Available && reading.Value.HasValue &&
            Enum.IsDefined(typeof(PowerMode), (int)reading.Value.Value)
                ? Localized("PowerMode" + (PowerMode)(int)reading.Value.Value)
                : null;
    }

    private static TelemetryReading? FindReading(HardwareSnapshot snapshot, string id)
    {
        return snapshot.Readings.FirstOrDefault(candidate => candidate.Id == id);
    }

    private static string FormatPowerSource(HardwareSnapshot snapshot)
    {
        var reading = snapshot.Readings.FirstOrDefault(
            candidate => candidate.Id == "power.ac");
        return reading?.Status == ReadingStatus.Available && reading.Value.HasValue
            ? reading.Value.Value >= 1
                ? Localized("PowerAc")
                : Localized("PowerBattery")
            : StatusText(reading);
    }

    private static string StatusText(TelemetryReading? reading)
    {
        if (reading?.ErrorCode == "device_not_supported")
        {
            return Localized("DeviceUnrecognized");
        }

        return reading?.ErrorCode switch
        {
            "sensor_driver_missing" => Localized("ReadingDriverMissing"),
            "sensor_elevation_required" => Localized("ReadingElevation"),
            "service_not_running" => Localized("ReadingServiceNotRunning"),
            "service_unavailable" => Localized("ReadingServiceUnavailable"),
            _ => ReadingStatusText(reading?.Status),
        };
    }

    private static string ReadingStatusText(ReadingStatus? status)
    {
        return status switch
        {
            ReadingStatus.PermissionRequired => Localized("ReadingPermission"),
            ReadingStatus.Fault => Localized("ReadingFault"),
            _ => Localized("ReadingNoData"),
        };
    }

    private static string Localized(string key)
    {
        return Strings.GetString(key);
    }
}
