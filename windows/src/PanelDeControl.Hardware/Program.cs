using PanelDeControl.Core.FileSystem;
using PanelDeControl.Core.Steam;
using PanelDeControl.Core.Upscalers;
using PanelDeControl.Hardware.Cleaner;
using PanelDeControl.Hardware.Display;
using PanelDeControl.Hardware.Hud;
using PanelDeControl.Hardware.Reports;
using PanelDeControl.Hardware.Themes;
using PanelDeControl.Hardware.Updates;
using PanelDeControl.Hardware.Upscalers;

namespace PanelDeControl.Hardware;

public static class Program
{
    public static async Task<int> Main(string[] args)
    {
        if (!OperatingSystem.IsWindows())
        {
            return 1;
        }

        if (args is ["--release-macro-buttons"])
        {
            new AllyMacroButtons().Release();
            return 0;
        }

        // The companion starts both at sign-in (themes) and from the widget; one copy owns the pipes.
        using var singleInstance = new Mutex(initiallyOwned: true, @"Local\PanelDeControl.Companion", out var ownsInstance);
        if (!ownsInstance)
        {
            return 0;
        }

        CompanionLog.Write("start", string.Join(' ', args));
        try
        {
            // Process teardown owns cleanup because a timed-out hardware poll may still be active.
            var clock = new SystemClock();
            var localCollector = new SnapshotCollector(
                clock,
                new DeviceIdentityReader(DeviceCatalogResource.TryLoad()),
                new LibreHardwareReader(),
                new PowerStatusReader(),
                new WindowsSensorAccessProbe());
            var serviceClient = new ServiceSnapshotClient();
            var collector = new ServiceBackedSnapshotProvider(
                localCollector,
                serviceClient,
                clock);
            var snapshotServer = new SnapshotPipeServer(
                SnapshotPipeServer.PackagedPipeName,
                collector,
                PackageNamedPipeServerFactory.Create,
                inventoryProvider: new ServiceInventoryProvider(serviceClient, clock));
            var volumeController = new CoreAudioVolumeController(
                new CoreAudioEndpointVolumeProvider());
            var volumeServer = new VolumeControlPipeServer(
                VolumeControlPipeServer.PackagedPipeName,
                volumeController,
                PackageNamedPipeServerFactory.CreateControl);
            var brightnessController = new IntegratedDisplayBrightnessController(
                new WmiDisplayBrightnessProvider());
            var brightnessServer = new BrightnessControlPipeServer(
                BrightnessControlPipeServer.PackagedPipeName,
                brightnessController,
                PackageNamedPipeServerFactory.CreateControl);
            var refreshServer = new RefreshRatePipeServer(
                RefreshRatePipeServer.PackagedPipeName,
                new RefreshRateController(new PrimaryDisplayModeProvider()),
                PackageNamedPipeServerFactory.CreateControl);
            var cpuServer = new CpuControlPipeServer(
                CpuControlPipeServer.PackagedPipeName,
                new CpuController(new ActiveSchemeProcessorPowerSettings(), Path.Combine(PanelData.Folder("cpu"), "boost")),
                PackageNamedPipeServerFactory.CreateControl);
            var tdpServer = new TdpControlPipeServer(
                TdpControlPipeServer.PackagedPipeName,
                new ServiceTdpClient(),
                new PackagedWidgetClientValidator(),
                PackageNamedPipeServerFactory.CreateControl);

            using var screenColor = new MagnificationColorEffect();
            var displayService = new DisplayService(new WindowsHdrScreens(), screenColor, Path.Combine(PanelData.Folder("display"), "settings.json"), () => DateTime.Now, oledPanel: new DeviceIdentityReader(DeviceCatalogResource.TryLoad()).Read().Profile?.HasOledPanel == true);
            var displayServer = new DisplayPipeServer(
                DisplayPipeServer.PackagedPipeName,
                displayService,
                PackageNamedPipeServerFactory.CreateControl);

            using var steamDevTools = new SteamDevTools();
            using var themeChannel = new OfficialThemeCatalogSource();
            using var classTable = new ClassTableSource(ThemeLibrary.DefaultRoot);
            var steam = new SteamInstallation();
            var gameMixer = new CoreAudioGameMixer();
            // Made here, under the Windows check: the analyzer does not carry it into the supervised lambdas.
            Func<IReadOnlyDictionary<int, ProcessEntry>> gameProcesses = gameMixer.Processes;
            var gameSuspender = new NtGameProcessSuspender();
            var themeData = Path.GetDirectoryName(ThemeLibrary.DefaultRoot)!;
            using var connect = new ConnectClient(ConnectClient.Origin, Path.Combine(themeData, "connect-session.json"));
            var panelVersion = PackageVersion.Read();
            var themeChannels = new ThemeChannelService(
                themeChannel,
                connect,
                new ChannelChoices(Path.Combine(themeData, "theme-channels.json")),
                new NewestReleaseList(Path.Combine(themeData, "theme-releases.json"), ReleaseSignature.Keys),
                new ThemeAccessRecord(Path.Combine(themeData, "theme-access.json")),
                new ThemeKeeps(Path.Combine(themeData, "theme-keeps.json"), Path.Combine(themeData, "theme-copies")),
                () => panelVersion,
                () => localCollector.CachedProfile is { IsGeneric: false } profile ? profile.DisplayName : null);
            var themeService = new ThemeService(ThemeLibrary.DefaultRoot, themeChannel, steam, PackageTempFolder.ResolveOrUnavailable(), themeChannels);
            var themeEngine = new SteamThemeEngine(
                steamDevTools,
                steam,
                themeService.EngineInputs,
                SteamThemeHostBundle.Read,
                classTable,
                new ThemeStorageStore(ThemeLibrary.DefaultRoot),
                readProfileKey: () => localCollector.ProfileKey,
                clock: clock);
            var focusReturner = new GameBarFocusReturner(themeEngine);
            var analytics = ProductAnalytics.FromEnvironment(themeData, () => localCollector.CachedProfile);
            var themesServer = new ThemesPipeServer(
                ThemesPipeServer.PackagedPipeName,
                new ThemesController(themeService, themeEngine, focusReturner),
                PackageNamedPipeServerFactory.CreateControl) { Analytics = analytics };

            var upscalerData = UpscalerData.LoadEmbedded();
            var upscalerStore = new UpscalerStateStore(UpscalerPaths.StateFile);
            var steamRoots = new SteamRootSource(steam);
            Func<IReadOnlyList<string>> steamRootList = steamRoots.Roots;
            Func<IReadOnlyList<string>> runningImages = RunningImages.Read;
            var xboxInventory = new XboxGameInventory(PhysicalFileSystem.Instance);
            _ = xboxInventory.WarmUp();
            var upscalerGames = new SteamGames(PhysicalFileSystem.Instance, steamRootList, xboxInventory.All, steamRoots.ActiveProfile);
            var cleanerServer = new CleanerPipeServer(
                CleanerPipeServer.PackagedPipeName,
                new CacheCleanerService(
                    Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "AppData", "LocalLow"),
                    upscalerGames.Libraries,
                    upscalerGames.Find,
                    () => OperatingSystem.IsWindows() && (steam.GameRunning || XboxGameRunning(xboxInventory.All(), runningImages))),
                PackageNamedPipeServerFactory.CreateControl);
            var upscalerIdentity = new DeviceIdentityReader(DeviceCatalogResource.TryLoad());
            var upscalerService = new UpscalerService(
                upscalerData,
                upscalerStore,
                new AssetCache(UpscalerPaths.CacheRoot, UpscalerPaths.Tar),
                PhysicalFileSystem.Instance,
                upscalerGames,
                runningImages,
                () => GpuFamilyReader.Read(upscalerData.GpuRules),
                () => upscalerIdentity.Read().Profile?.Key,
                launchOptions: new SteamLaunchOptions(steamDevTools),
                vcRuntime: new VcRuntimeProbe().InstalledVersion,
                helix: HelixSr.ForCatalog(upscalerData.Catalog, UpscalerPaths.Root),
                latest: new LatestReleases(upscalerData.Catalog.Tracks, Path.Combine(UpscalerPaths.Root, "latest-releases.json")));
            // The first overview adopts existing installs so the badge knows them before the widget opens.
            _ = Task.Run(() =>
            {
                try
                {
                    _ = upscalerService.Gpu;
                    upscalerService.Overview();
                }
                catch (Exception exception)
                {
                    CompanionLog.Write("upscalers.startup", exception.GetType().Name);
                }
            });
            var upscalerInjector = new UpscalerInjector(upscalerService.InjectTargets);
            upscalerService.InstallsChanged += upscalerInjector.Refresh;
            var upscalersServer = new UpscalersPipeServer(
                UpscalersPipeServer.PackagedPipeName,
                upscalerService,
                PackageNamedPipeServerFactory.CreateConcurrentControl);

            Func<IReadOnlyDictionary<string, string>> installedRoots = () => upscalerStore.InstalledAppIds
                .Select(appId => (AppId: appId, Root: XboxGameInventory.IsSyntheticAppId(appId)
                    ? upscalerStore.Install(appId)?.Install.Target : upscalerGames.Find(appId)?.Root))
                .Where(game => game.Root is not null)
                .ToDictionary(game => game.AppId, game => game.Root!, StringComparer.Ordinal);
            var hud = new HudController(new HudSettingsStore(HudSettingsStore.DefaultPath()),
                new HudGameReader(upscalerGames, steamRoots),
                new HudFrameGen(upscalerStore, installedRoots, new InGameFactsReader(UpscalerService.IsInstalled, upscalerData.Catalog.AnrProvider),
                    InGameBadgeService.ProcessStart),
                new HudBackgrounds(upscalerGames, steamRootList, steamRoots.ActiveProfile),
                () => focusReturner.GameBarOpen);
            Func<CancellationToken, Task> runHud = hud.RunAsync;
            Func<CancellationToken, Task> serveHud = hud.ServeAsync;
            using var inGameOverlay = new InGameOverlayWindow();
            var inGameBadge = new InGameBadgeService(
                upscalerStore,
                upscalerData,
                installedRoots,
                inGameOverlay,
                ForegroundProcessReader.Read,
                new InGameFactsReader(UpscalerService.IsInstalled, upscalerData.Catalog.AnrProvider));

            using var reportHttp = new HttpClient { Timeout = Timeout.InfiniteTimeSpan };
            var reportServer = new ReportPipeServer(
                ReportPipeServer.PackagedPipeName,
                new ReportController(
                    () => ThemesResponseBuilder.Build(themeService.Catalog, themeService.Library(), themeService.Settings(), themeEngine.Status, channels: themeChannels, report: true),
                    () => serviceClient.ReadInventory(clock),
                    new DeviceIdentityReader(DeviceCatalogResource.TryLoad()),
                    new ReportSender(
                        reportHttp,
                        new Uri(Environment.GetEnvironmentVariable("PDC_REPORT_URL") ?? ReportSender.DefaultServiceUrl),
                        ReportSender.DefaultOfflineFolder),
                    ReportController.DefaultLogs,
                    appId => UpscalersReportSection.Build(
                        upscalerStore,
                        upscalerService.Gpu,
                        upscalerData.Recipes?.CatalogVersion,
                        upscalerService.Device,
                        appId,
                        game => System.Text.Json.Nodes.JsonNode.Parse(UpscalersWireCodec.SerializeResponse(
                            upscalerService.HandleAsync(UpscalersRequest.Diagnose(game), CancellationToken.None).GetAwaiter().GetResult()))?["diagnosis"],
                        upscalerGames.Census))
                { Analytics = analytics, SteamPath = () => OperatingSystem.IsWindows() ? steam.SteamPath : null },
                PackageNamedPipeServerFactory.CreateControl);

            using var updateHttp = new HttpClient { Timeout = Timeout.InfiniteTimeSpan };
            var updateService = new UpdateService(updateHttp, PanelData.Folder("updates"), PackageVersion.Read(), new ElevatedSetupLauncher());
            var updatesServer = new UpdatesPipeServer(
                UpdatesPipeServer.PackagedPipeName,
                updateService,
                PackageNamedPipeServerFactory.CreateControl);

            using var brokerLifetime = new CancellationTokenSource();
            var token = brokerLifetime.Token;
            await Task.WhenAll(
                SuperviseAsync("hud", () => runHud(token), token),
                SuperviseAsync("hud.pipe", () => serveHud(token), token),
                SuperviseAsync("snapshot", () => snapshotServer.RunAsync(token), token),
                SuperviseAsync("volume", () => volumeServer.RunUntilCancelledAsync(token), token),
                SuperviseAsync("brightness", () => brightnessServer.RunUntilCancelledAsync(token), token),
                SuperviseAsync("tdp", () => tdpServer.RunUntilCancelledAsync(token), token),
                SuperviseAsync("refresh", () => refreshServer.RunUntilCancelledAsync(token), token),
                SuperviseAsync("display", () => displayServer.RunUntilCancelledAsync(token), token),
                SuperviseAsync("cleaner", () => cleanerServer.RunUntilCancelledAsync(token), token),
                SuperviseAsync("display.keep", () => displayService.RunAsync(token), token),
                SuperviseAsync("cpu", () => cpuServer.RunUntilCancelledAsync(token), token),
                SuperviseAsync("reports", () => reportServer.RunUntilCancelledAsync(token), token),
                SuperviseAsync("updates", () => updatesServer.RunUntilCancelledAsync(token), token),
                SuperviseAsync("updates.schedule", () => updateService.RunAsync(token), token),
                SuperviseAsync("upscalers", () => upscalersServer.RunUntilCancelledAsync(token), token),
                SuperviseAsync("upscalers.ingame", () => inGameBadge.RunAsync(token), token),
                SuperviseAsync("upscalers.inject", () => upscalerInjector.RunAsync(token), token),
                SuperviseAsync("themes.review", () => themeService.RunReviewAsync(token), token),
                SuperviseAsync("themes.engine", () => themeEngine.RunAsync(token), token),
                SuperviseAsync("themes.pipe", () => themesServer.RunUntilCancelledAsync(token), token),
                SuperviseAsync("themes.focus", () => focusReturner.RunAsync(token), token),
                SuperviseAsync("themes.game_raise", () => new GameWindowRaiser(steamDevTools, gameProcesses, focusReturner, () => themeEngine.Status.Host.Present ? themeEngine.Status.Host.GameRunning : null).RunAsync(token), token),
                SuperviseAsync("themes.game_audio", () => new GameAudioSilencer(
                    steamDevTools,
                    gameMixer,
                    new GameAudioPolicy(GameAudioSilencer.DefaultStatePath),
                    GameAudioSilencer.ForegroundIsBigPicture).RunAsync(token), token),
                SuperviseAsync("themes.game_freeze", () => new GameFreezer(
                    steamDevTools,
                    gameProcesses,
                    new GameFreezePolicy(GameFreezer.DefaultStatePath, gameSuspender),
                    GameAudioSilencer.ForegroundIsBigPicture).RunAsync(token), token))
                .ConfigureAwait(false);
            return 0;
        }
        catch (Exception exception)
        {
            CompanionLog.Write("fatal", exception);
            return 1;
        }
    }

    // One broken pipe or idle snapshot server must not take the whole companion down: it also keeps
    // Steam themed while Game Bar is closed, so every server restarts on its own.
    [System.Runtime.Versioning.SupportedOSPlatform("windows")]
    private static bool XboxGameRunning(IReadOnlyList<SteamApp> games, Func<IReadOnlyList<string>> runningImages)
    {
        if (games.Count == 0)
        {
            return false;
        }

        var images = runningImages();
        return games.Any(game => GameGuards.IsRunningUnder(game.Root, images));
    }

    private static async Task SuperviseAsync(string name, Func<Task> run, CancellationToken cancellationToken)
    {
        var failures = 0;
        while (!cancellationToken.IsCancellationRequested)
        {
            try
            {
                await run().ConfigureAwait(false);
                failures = 0;
            }
            catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)
            {
                return;
            }
            catch (Exception exception)
            {
                CompanionLog.Write($"server.{name}", exception);
                failures = Math.Min(failures + 1, 6);
            }

            try
            {
                await Task.Delay(TimeSpan.FromMilliseconds(250 << failures), cancellationToken).ConfigureAwait(false);
            }
            catch (OperationCanceledException)
            {
                return;
            }
        }
    }
}
