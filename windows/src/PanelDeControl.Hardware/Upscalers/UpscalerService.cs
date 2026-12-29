using System.Diagnostics;
using PanelDeControl.Core.FileSystem;
using PanelDeControl.Core.Steam;
using PanelDeControl.Core.Upscalers;

namespace PanelDeControl.Hardware.Upscalers;

public interface IUpscalersController
{
    Task<UpscalersResponse> HandleAsync(UpscalersRequest request, CancellationToken cancellationToken);
}

/// <summary>
/// What the widget asks of upscalers: reads answer at once, install and uninstall start the one background job the
/// widget then polls. Everything reported is read back from the game's manifest, never taken from what was asked.
/// </summary>
public sealed partial class UpscalerService : IUpscalersController
{
    public static readonly TimeSpan OverviewScanBudget = TimeSpan.FromSeconds(3);

    private const string Platform = "windows";
    private const string Arch = "amd64";

    private readonly UpscalerData data;
    private readonly UpscalerStateStore store;
    private readonly AssetCache cache;
    private readonly IReadOnlyFileSystem fileSystem;
    private readonly SteamGames steam;
    private readonly Func<IReadOnlyList<string>> runningImages;
    private readonly Func<GpuFamilyResult> readGpu;
    private readonly Func<string?> readDevice;
    private readonly Func<double> clock;
    private readonly Action<string, string> log;
    private readonly UpscalerJobTracker jobs = new();
    private readonly object scanLock = new();
    private readonly Dictionary<string, (long Stamp, GameAnalysis Analysis)> scans = new(StringComparer.Ordinal);
    private readonly Lazy<GpuFamilyResult> gpu;
    private readonly Lazy<string?> device;
    private readonly Func<Func<Task>, Task> start;
    private readonly Func<byte[], int, ScaledCover?> scaleCover;
    private readonly ISteamLaunchOptions? launchOptions;
    private int retrying;
    private readonly Func<string?> vcRuntime;
    private readonly Action<Uri> openPage;
    private readonly LatestReleases? latest;
    private readonly HelixSr? helix;
    private readonly Dictionary<string, (double Until, UpscalerCover? Cover)> covers = new(StringComparer.Ordinal);
    private readonly object coverLock = new();
    private readonly Dictionary<string, GameCarry> carries = new(StringComparer.OrdinalIgnoreCase);

    /// <param name="start">Starts the background job; replaceable so a test can run it inline.</param>
    public UpscalerService(
        UpscalerData data,
        UpscalerStateStore store,
        AssetCache cache,
        IReadOnlyFileSystem fileSystem,
        SteamGames steam,
        Func<IReadOnlyList<string>> runningImages,
        Func<GpuFamilyResult> readGpu,
        Func<string?> readDevice,
        Func<double>? clock = null,
        Action<string, string>? log = null,
        Func<Func<Task>, Task>? start = null,
        Func<byte[], int, ScaledCover?>? scaleCover = null,
        ISteamLaunchOptions? launchOptions = null,
        Func<string?>? vcRuntime = null,
        HelixSr? helix = null,
        IUserArchive? userArchive = null,
        Func<IReadOnlyList<string>>? downloadFolders = null,
        string? profile = null,
        LatestReleases? latest = null,
        Action<Uri>? openPage = null,
        IFilePicker? filePicker = null)
    {
        picker = filePicker ?? new NativeFilePicker();
        this.latest = latest;
        this.openPage = openPage ?? OpenInBrowser;
        this.data = data;
        this.store = store;
        this.cache = cache;
        this.fileSystem = fileSystem;
        this.steam = steam;
        this.runningImages = runningImages;
        this.readGpu = readGpu;
        this.readDevice = readDevice;
        this.clock = clock ?? (() => DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() / 1000.0);
        this.log = log ?? ((step, detail) => CompanionLog.Write(step, detail));
        this.start = start ?? (job => Task.Run(job));
        this.scaleCover = scaleCover ?? CoverImages.Scale;
        this.launchOptions = launchOptions;
        this.vcRuntime = vcRuntime ?? (() => null);
        this.helix = helix;
        InitializeUserSources(userArchive, downloadFolders, profile);
        gpu = new Lazy<GpuFamilyResult>(() => this.readGpu());
        device = new Lazy<string?>(() => this.readDevice());
    }

    public UpscalerJobStatus? Job => jobs.Snapshot();

    public GpuFamilyResult Gpu => gpu.Value;

    public string? Device => device.Value;

    public async Task<UpscalersResponse> HandleAsync(UpscalersRequest request, CancellationToken cancellationToken)
    {
        var watch = Stopwatch.StartNew();
        var sparking = request.AppId == SparkingId && request.Operation is UpscalersOperation.Game
            or UpscalersOperation.AddMod or UpscalersOperation.PickFile or UpscalersOperation.RemoveMod or UpscalersOperation.Uninstall;
        if (sparking) await sparkingLock.WaitAsync(cancellationToken).ConfigureAwait(false);
        UpscalersResponse response;
        try
        {
            response = await HandleCoreAsync(request, cancellationToken).ConfigureAwait(false);
            if (sparking && response.Game is { } game && store.Install(SparkingId) is null)
            {
                await SyncSparkingLaunchAsync(game).ConfigureAwait(false);
            }
        }
        finally
        {
            if (sparking) sparkingLock.Release();
        }
        LogRequest(request, response, watch.ElapsedMilliseconds);
        return response;
    }

    private async Task<UpscalersResponse> HandleCoreAsync(UpscalersRequest request, CancellationToken cancellationToken)
    {
        try
        {
            if (request.AppId is { } appId && MutatesGame(request.Operation) && steam.Find(appId) is { IsProtected: true } protectedApp
                && (request.Operation != UpscalersOperation.Uninstall || OriginalInstall(protectedApp) is null))
            {
                return UpscalersResponse.Rejected("protected_folder", jobs.Snapshot());
            }

            switch (request.Operation)
            {
                case UpscalersOperation.Overview:
                    return Ok(overview: await Task.Run(Overview, cancellationToken).ConfigureAwait(false));
                case UpscalersOperation.Job:
                    return Ok();
                case UpscalersOperation.InGame:
                    if (request.Mode is not null)
                    {
                        await Task.Run(() => store.SetInGameMode(request.Mode), cancellationToken).ConfigureAwait(false);
                    }

                    var ok = Ok();
                    ok.InGame = store.InGameMode;
                    return ok;
                case UpscalersOperation.Cover:
                    return Ok(cover: await Task.Run(() => Cover(request.AppId!), cancellationToken).ConfigureAwait(false)
                        ?? throw new UpscalerException("no_cover"));
                case UpscalersOperation.Game:
                    return Ok(game: await Task.Run(() => Game(request.AppId!), cancellationToken).ConfigureAwait(false));
                case UpscalersOperation.Install:
                    if (!request.ExperimentalEnabled)
                    {
                        return UpscalersResponse.Rejected("experimental_required", jobs.Snapshot());
                    }

                    return await Task.Run(() => BeginInstall(request), cancellationToken).ConfigureAwait(false);
                case UpscalersOperation.Uninstall:
                    if (!request.ExperimentalEnabled)
                    {
                        return UpscalersResponse.Rejected("experimental_required", jobs.Snapshot());
                    }

                    return await Task.Run(() => BeginUninstall(request.AppId!), cancellationToken).ConfigureAwait(false);
                case UpscalersOperation.Ini:
                    return await Task.Run(() => IniSchema(request.AppId!), cancellationToken).ConfigureAwait(false);
                case UpscalersOperation.Image:
                    return await Task.Run(() => ImageSettingsOf(request.AppId!), cancellationToken).ConfigureAwait(false);
                case UpscalersOperation.Verify:
                    return await Task.Run(() => Verify(request.AppId!), cancellationToken).ConfigureAwait(false);
                case UpscalersOperation.Diagnose:
                    return await Task.Run(() => Diagnose(request.AppId!), cancellationToken).ConfigureAwait(false);
                case UpscalersOperation.OpenPage:
                    return await Task.Run(() => OpenPage(request.AppId!, request.Url!), cancellationToken).ConfigureAwait(false);
                case UpscalersOperation.Compat:
                    return await Task.Run(() => Compat(request.Appids!), cancellationToken).ConfigureAwait(false);
                case UpscalersOperation.ModCandidates:
                    return await Task.Run(ModCandidates, cancellationToken).ConfigureAwait(false);
                case UpscalersOperation.SuggestFile:
                    return await Task.Run(() => SuggestFile(request.AppId!, request.Dependency), cancellationToken).ConfigureAwait(false);
                case UpscalersOperation.UserFileCandidates:
                    return await Task.Run(() => UserFileCandidates(request.Dependency!), cancellationToken).ConfigureAwait(false);
                case UpscalersOperation.Configure or UpscalersOperation.SetIni or UpscalersOperation.SetImage or UpscalersOperation.RestoreImage
                    or UpscalersOperation.SetExe or UpscalersOperation.Cancel or UpscalersOperation.AdoptForeign or UpscalersOperation.RestoreForeign
                    or UpscalersOperation.PickFile or UpscalersOperation.AddMod or UpscalersOperation.RemoveMod or UpscalersOperation.AddUserFile or UpscalersOperation.RemoveUserFile:
                    if (!request.ExperimentalEnabled)
                    {
                        return UpscalersResponse.Rejected("experimental_required", jobs.Snapshot());
                    }

                    return await Task.Run(() => request.Operation switch
                    {
                        UpscalersOperation.Configure => Configure(request),
                        UpscalersOperation.SetIni => SetIni(request.AppId!, request.Key!, request.Value!),
                        UpscalersOperation.SetImage => SetImage(request),
                        UpscalersOperation.SetExe => SetExe(request.AppId!, request.Exe),
                        UpscalersOperation.Cancel => Cancel(),
                        UpscalersOperation.AdoptForeign => AdoptForeign(request.AppId!),
                        UpscalersOperation.RestoreForeign => RestoreForeign(request.AppId!),
                        UpscalersOperation.PickFile => PickFile(request.AppId!, request.Dependency, request.Password),
                        UpscalersOperation.AddMod => AddMod(request.AppId!, request.Path!, request.Password),
                        UpscalersOperation.RemoveMod => RemoveMod(request.AppId!),
                        UpscalersOperation.AddUserFile => AddUserFile(request.AppId!, request.Dependency!, request.Path!),
                        UpscalersOperation.RemoveUserFile => RemoveUserFile(request.AppId!, request.Dependency!),
                        _ => RestoreImage(request.AppId!),
                    }, cancellationToken).ConfigureAwait(false);
                default:
                    return UpscalersResponse.Rejected("unsupported_operation", jobs.Snapshot());
            }
        }
        catch (UpscalerException exception)
        {
            return UpscalersResponse.Rejected(exception.Code, jobs.Snapshot());
        }
        catch (AssetException exception)
        {
            return UpscalersResponse.Rejected(exception.Code, jobs.Snapshot());
        }
        catch (Exception exception) when (exception is not OperationCanceledException || !cancellationToken.IsCancellationRequested)
        {
            log($"upscalers.{request.Operation}", exception.ToString());
            return UpscalersResponse.Fault(exception is IOException or UnauthorizedAccessException ? "upscalers_storage_failed" : "upscalers_failed", jobs.Snapshot());
        }
    }

    private static bool MutatesGame(UpscalersOperation operation) => operation is
        UpscalersOperation.Install or UpscalersOperation.Uninstall or UpscalersOperation.Configure
        or UpscalersOperation.SetIni or UpscalersOperation.SetImage or UpscalersOperation.RestoreImage
        or UpscalersOperation.SetExe or UpscalersOperation.AdoptForeign or UpscalersOperation.RestoreForeign
        or UpscalersOperation.PickFile or UpscalersOperation.AddMod or UpscalersOperation.RemoveMod
        or UpscalersOperation.AddUserFile or UpscalersOperation.RemoveUserFile;

    public UpscalersOverview Overview()
    {
        var result = Gpu;
        var libraries = steam.Libraries();
        IReadOnlyList<string>? images = null;
        try
        {
            images = runningImages();
        }
        catch (UpscalerException)
        {
        }

        var clockWatch = Stopwatch.StartNew();
        var rows = new List<UpscalerGameSummary>();
        var seen = new HashSet<string>(StringComparer.Ordinal);
        var shortcutCount = 0;
        var xboxCount = 0;
        var protectedCount = 0;
        foreach (var app in steam.All())
        {
            if (app.IsShortcut)
            {
                shortcutCount++;
            }

            if (app.IsXbox)
            {
                xboxCount++;
                if (app.IsProtected)
                {
                    protectedCount++;
                }
            }

            seen.Add(app.AppId);
            var row = Summary(app, images);
            if (row.State == UpscalerGameStates.None)
            {
                if (clockWatch.Elapsed > OverviewScanBudget)
                {
                    row.Scanned = false;
                }
                else
                {
                    var analysis = Scan(app, null);
                    if (Recover(app, analysis) is { } recovered)
                    {
                        row = recovered == UpscalerGameStates.Installed ? Summary(app, images) : WithState(row, recovered);
                    }
                    else if (analysis.Foreign)
                    {
                        row.State = UpscalerGameStates.Foreign;
                    }
                }
            }

            if (clockWatch.Elapsed <= OverviewScanBudget && CanSuggestCorrection(row) && store.Install(app.AppId) is { } stored
                && stored.Install.Engine == "optiscaler" && stored.Install.Build.StartsWith("fsr-4", StringComparison.Ordinal))
            {
                row.AutoCorrection = Correction(app, stored.Install, UpscalerVerdict.Read(stored.Install, stored.InstalledAt)?.FallbackReason);
            }
            rows.Add(row);
        }

        foreach (var appId in store.InstalledAppIds.Where(id => !seen.Contains(id)))
        {
            var install = store.Install(appId)!.Install;
            rows.Add(new UpscalerGameSummary
            {
                AppId = appId,
                Name = appId,
                State = UpscalerGameStates.Missing,
                Build = install.Build,
                Version = UpscalerLabel.ConfiguredVersion(data.Catalog, install),
                Label = UpscalerLabel.Badge(data.Catalog, install),
            });
        }

        log("upscalers.inventory", $"steam_libraries={libraries.Count} steam_games={seen.Count - shortcutCount - xboxCount} shortcuts={shortcutCount} xbox_games={xboxCount} xbox_protected={protectedCount} missing_records={rows.Count - seen.Count}");

        return new UpscalersOverview
        {
            Gpu = result.Generation,
            GpuSource = result.Source,
            Device = Device,
            GpuName = result.Name,
            SteamFound = libraries.Count > 0,
            Games = rows.ToArray(),
            InGame = store.InGameMode,
        };
    }

    public UpscalerGameDetail Game(string appId)
    {
        var app = steam.Find(appId) ?? throw new UpscalerException("not_installed");
        if (app.IsProtected)
        {
            return new UpscalerGameDetail { Game = Summary(app, null), Install = OriginalInstall(app) is { } original ? InstallEntry(original, null) : null };
        }
        if (launchOptions is not null && (store.AppsWithStrandedArgs.Count > 0 || appId != SparkingId && store.SparkingLaunch == "removing")
            && Interlocked.CompareExchange(ref retrying, 1, 0) == 0)
        {
            _ = Task.Run(async () =>
            {
                try
                {
                    await RetryStrandedArgsAsync().ConfigureAwait(false);
                }
                catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
                {
                    log("upscalers.launch", exception.GetType().Name);
                }
                finally
                {
                    Interlocked.Exchange(ref retrying, 0);
                }
            });
        }

        IReadOnlyList<string>? images = null;
        try
        {
            images = runningImages();
        }
        catch (UpscalerException)
        {
        }

        var recipe = Recipe(app);
        var analysis = Scan(app, recipe, force: true);
        var summary = Summary(app, images);
        if (summary.State == UpscalerGameStates.None)
        {
            if (Recover(app, analysis) is { } recovered)
            {
                summary = recovered == UpscalerGameStates.Installed ? Summary(app, images) : WithState(summary, recovered);
            }
            else if (analysis.Foreign)
            {
                summary.State = UpscalerGameStates.Foreign;
            }
        }

        var generation = Gpu.Generation;
        var wiki = Resolved(app, "optiscaler");
        var requireSigned = UpscalerPlanner.RequiresSigned(analysis, wiki);
        var addonBuild = data.Catalog.Build(UpscalerPlanner.AnrBuild(data.Catalog, generation) ?? "");
        var addonRoutes = addonBuild is null ? null : new OptiScalerInstaller(data.Catalog, cache, generation)
            .FrameGenSolution(analysis, wiki, addonBuild).OfferedFrameGenPlan?.Routes
            .Select(pair => pair.Key).Where(UpscalerPlanner.IsFrameGenAddon).ToArray();
        var builds = UpscalerPlanner.Describe(data.Catalog, generation, Device ?? "", requireSigned, wiki?.Dependencies)
            .Where(build => build.Available && (build.Engine == "optiscaler"
                || (build.Engine == "helixsr" && OffersHelix(analysis))
                || (build.Engine == "dll" && data.Catalog.Build(build.Id) is { } dll
                    && UpscalerPlanner.SupportsDllTargets(dll, DllInstaller.Targets(analysis, Resolved(app, "dll")?.LegacyFfxSwap ?? true)))))
            .Select(build => new UpscalerBuildEntry
            {
                Id = build.Id,
                Family = build.Family,
                Version = build.Version,
                Channel = build.Channel,
                DownloadBytes = build.DownloadBytes + PlatformBytes(build.Id),
                Models = build.Models.ToArray(),
                Supported = build.Supported,
                FgAddonCapable = build.Anr,
                Engine = build.Engine is "dll" or "helixsr" ? build.Engine : null,
            })
            .ToArray();
        var stored = store.Install(appId);
        var verdict = stored is null ? null : UpscalerVerdict.Read(stored.Install, stored.InstalledAt);
        var install = stored is not null ? InstallEntry(stored, verdict) : null;
        var targetMismatch = stored?.Install.Engine == "optiscaler" && recipe?.Exe is { } recipeExe
            && !analysis.Manual && string.Equals(analysis.Exe, recipeExe, StringComparison.OrdinalIgnoreCase)
            && analysis.Target is { } expected && !SamePath(stored.Install.Target, expected);
        if (targetMismatch && install is not null)
        {
            install.Verdict = "broken";
        }
        else if (stored is not null && install?.Verdict is { } verdictState && verdictState != OptiScalerLog.NotRun)
        {
            try
            {
                store.SettleHistory(appId, stored.Install.Build, verdictState, install.Observed);
            }
            catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
            {
                log("upscalers.history", exception.GetType().Name);
            }
        }

        var sparking = SparkingManifest(app);
        var history = store.History(appId)
            .Select(item => new UpscalerHistoryEntry
            {
                Build = item.Build,
                At = (long)item.At,
                Result = item.Result,
                Label = UpscalerLabel.Badge(data.Catalog.Build(item.Build), item.Model),
                Observed = item.Observed,
            })
            .ToArray();
        return new UpscalerGameDetail
        {
            History = history.Length > 0 ? history : null,
            Game = summary,
            AutoCorrection = !targetMismatch && stored is not null && CanSuggestCorrection(summary)
                ? Correction(app, stored.Install, verdict?.FallbackReason, analysis, wiki) : null,
            Exe = analysis.Exe,
            Apis = analysis.Apis.ToArray(),
            Inputs = analysis.Inputs.Select(input => new UpscalerInput { Kind = input.Key, Files = input.Value.ToArray() }).ToArray(),
            AntiCheat = analysis.AntiCheat,
            Foreign = analysis.Foreign && analysis.ForeignIdentity is { } identity
                ? new UpscalerForeignSummary { Engine = identity.Engine, Variant = identity.Variant, ManifestError = identity.ManifestError }
                : null,
            Recipe = recipe is null
                ? null
                : new UpscalerRecipeStatus
                {
                    Status = recipe.Status,
                    Installable = AutomaticRecipe.Installable(data.Recipes, recipe),
                    Revision = recipe.Revision,
                    RecommendedBuild = recipe.RecommendedBuild,
                    Dependencies = Dependencies(recipe),
                    Args = recipe.Args.Count > 0 ? recipe.Args.ToArray() : null,
                    GameConfig = recipe.GameConfig.Count > 0 ? true : null,
                    GameSettings = UpscalerGameSetting.From(recipe.GameSettings),
                    AnrSettings = UpscalerGameSetting.From(recipe.AnrSettings),
                    Needs = RecipeNeeds(wiki, Dependencies(recipe), recipe.ReframeworkUpscaler),
                    Page = string.IsNullOrEmpty(wiki?.Page) ? null : wiki.Page,
                    Inject = recipe.Inject,
                },
            Preferred = NoAutomaticRecommendation(appId) ? "" : UpscalerPlanner.PreferredBuild(data.Catalog, generation, recipe?.RecommendedBuild, requireSigned: requireSigned),
            Builds = builds,
            FgAddonBuild = addonRoutes is { Length: > 0 } ? addonBuild?.Id : null,
            FgAddonRoutes = addonRoutes is { Length: > 0 } ? addonRoutes : null,
            Install = install is not null
                ? install
                : summary.State == UpscalerGameStates.PanelUnknown
                    ? new UpscalerInstallEntry { Proxy = "", Status = UpscalerGameStates.Installed }
                    : null,
            ForeignBackup = ForeignBackupReport(app, analysis.Target),
            Mod = sparking is null ? ModStatus(appId, stored?.Install) : new UpscalerModStatus
            {
                Filename = "DBSZ Upscaler 1.4.0", Count = sparking.Files.Count,
                Applied = !sparking.Incomplete && SparkingFilesMatch(SparkingTarget(app), sparking),
            },
            ModDownload = appId == SparkingId && (sparking is not null || app.BuildId == SparkingRecipe.Value.GetProperty("build").ToString())
                ? UpscalerModNeed.SparkingDownload : UserMods.Downloads.TryGetValue(appId, out var download) ? download : null,
        };
    }

    private static string[]? RecipeNeeds(ResolvedRecipe? wiki, UpscalerDependencyStatus[]? dependencies, bool installsReframework)
    {
        var needs = wiki?.Needs.Where(need => need switch
        {
            "mod" => dependencies?.Any(dependency => dependency.State == "user_file") != true,
            "reframework" => !installsReframework,
            _ => true,
        }).ToArray();
        return needs is { Length: > 0 } ? needs : null;
    }

    private UpscalersResponse BeginInstall(UpscalersRequest request, bool changeExe = false, string? selectedExe = null)
    {
        var appId = request.AppId!;
        var build = data.Catalog.Build(request.Build!);
        if (build is null || !build.Available)
        {
            throw new UpscalerException("unknown_build");
        }

        if (build.Engine is not ("optiscaler" or "dll") && !(build.Engine == "helixsr" && helix is not null))
        {
            throw new UpscalerException("engine_unsupported");
        }

        if (request.Quality is not null && !data.Catalog.QualityRatios.ContainsKey(request.Quality))
        {
            throw new UpscalerException("invalid_quality");
        }

        if (request.Model is not null && build.Models.All(model => model.Id != request.Model))
        {
            throw new UpscalerException("invalid_model");
        }

        if (request.Sharpness is not null && !data.Catalog.Sharpness.ContainsKey(request.Sharpness))
        {
            throw new UpscalerException("invalid_sharpness");
        }

        var release = build.Engine == "optiscaler" ? request.OptiScalerRelease : null;
        if (request.FrameGen == true && UpscalerPlanner.IsFrameGenAddon(request.FrameGenRoute)
            && release != "stable" && (release != "nightly" || !data.Catalog.AnrBuilds.ContainsKey(Gpu.Generation))
            && !UpscalerPlanner.AnrCapable(data.Catalog, build, Gpu.Generation))
        {
            throw new UpscalerException("anr_build");
        }

        var app = steam.Find(appId) ?? throw new UpscalerException("not_installed");
        var recipe = Recipe(app);
        var automatic = build.Engine == "optiscaler" ? AutomaticRecipe.Plan(data.Recipes, recipe) : null;
        var resolved = Resolved(app, build.Engine);
        if (app.IsXbox && (resolved?.Args.Count > 0 || resolved?.ModLaunchExe is not null))
        {
            throw new UpscalerException("engine_unsupported");
        }
        if (build.Engine == "helixsr" && !OffersHelix(changeExe ? Analyze(app, recipe?.Exe, selectedExe) : Scan(app, recipe)))
        {
            throw new UpscalerException("helixsr_no_fsr");
        }

        // Everything that can refuse the request runs before the job starts: a job is only ever left by Finish or Fail.
        GameGuards.EnsureCanInstall(app, runningImages());
        UpscalerJobStatus job;
        CancellationTokenSource cancel;
        lock (settingsLock)
        {
            if (SparkingManifest(app) is not null)
            {
                throw new UpscalerException("dll_conflict");
            }
            if (automatic?.Recipe.ReframeworkUpscaler == true && UpscalerModNeed.NeedsUpscalerBase(Dependencies(automatic.Recipe)))
            {
                throw new UpscalerException("user_file_required");
            }

            if (!changeExe)
            {
                selectedExe = store.Exe(appId);
            }

            job = jobs.Begin("install", appId);
            cancel = NewJobCancel();
        }

        var choice = new UpscalerChoice
        {
            Quality = request.Quality,
            Model = request.Model,
            Sharpness = request.Sharpness,
            FrameGen = request.FrameGen == true,
            FrameGenRoute = request.FrameGenRoute,
            OptiScalerRelease = build.Engine == "optiscaler" ? request.OptiScalerRelease : null,
        };
        _ = start(async () =>
        {
            try
            {
                await RunInstallAsync(app, build.Id, choice, resolved, automatic, request.AntiCheatConfirmed, cancel.Token,
                    selectedExe, changeExe).ConfigureAwait(false);
            }
            finally
            {
                ReleaseJobCancel(cancel);
            }
        });
        return Ok(job: job);
    }

    private StoredUpscaler? OriginalInstall(SteamApp app)
    {
        var stored = store.Install(app.AppId);
        if (!app.IsXbox || stored is null || !IsInstalled(stored.Install)) return null;
        var target = Path.GetFullPath(stored.Install.Target).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
        var blocked = Path.GetFullPath(app.Root).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
        if (target.Split('\\', '/').Contains("WindowsApps", StringComparer.OrdinalIgnoreCase)
            || target.StartsWith(blocked, StringComparison.OrdinalIgnoreCase)
            || blocked.StartsWith(target, StringComparison.OrdinalIgnoreCase)) return null;
        return stored;
    }

    private void EnsureRemovalSafe(string? root, string target)
    {
        var images = runningImages();
        if (GameGuards.IsRunningUnder(target, images) || (root is not null && GameGuards.IsRunningUnder(root, images)))
        {
            throw new UpscalerException("running");
        }
    }

    private UpscalersResponse BeginUninstall(string appId)
    {
        var app = steam.Find(appId);
        if (app is not null && SparkingManifest(app) is not null && store.Install(appId) is null)
        {
            return ChangeSparking(null);
        }
        var stored = store.Install(appId) ?? FromManifest(app) ?? throw new UpscalerException("not_patched");
        EnsureRemovalSafe(app?.Root, stored.Install.Target);

        UpscalerJobStatus job;
        CancellationTokenSource cancel;
        lock (settingsLock)
        {
            job = jobs.Begin("uninstall", appId);
            cancel = NewJobCancel();
        }

        _ = start(async () =>
        {
            try
            {
                await RunUninstallAsync(appId, stored, cancel.Token).ConfigureAwait(false);
            }
            finally
            {
                ReleaseJobCancel(cancel);
            }
        });
        return Ok(job: job);
    }

    private async Task RunInstallAsync(SteamApp app, string buildId, UpscalerChoice choice, ResolvedRecipe? recipe, AutomaticRecipe? automatic, bool confirmAntiCheat, CancellationToken cancel,
        string? selectedExe, bool changeExe)
    {
        var appId = app.AppId;
        Record(appId, "install", "started", buildId, null);
        try
        {
            jobs.Stage("prepare");
            var catalog = data.Catalog;
            var plan = catalog.Build(buildId)!;
            var previous = store.Install(appId);
            GameAnalysis AnalyzeSelection() => Analyze(app, recipe?.Exe, selectedExe);
            if (app.IsShortcut && AnalyzeSelection().Target is { } shortcutTarget
                && store.InstalledAppIds.Any(other => other != appId && SamePath(store.Install(other)?.Install.Target, shortcutTarget)))
            {
                throw new UpscalerException("foreign");
            }
            var effective = plan;
            var requireSigned = false;
            if (plan.Engine == "optiscaler" && previous is not null)
            {
                var analysis = AnalyzeSelection();
                requireSigned = UpscalerPlanner.RequiresSigned(analysis, recipe);
                var installer = new OptiScalerInstaller(catalog, cache, Gpu.Generation, arcMfg: Gpu.ArcMfg);
                var release = installer.ReleaseForInstall(analysis, recipe, plan, choice, previous.Install, automatic is not null);
                effective = installer.SelectRelease(analysis, recipe, plan, choice, release, automatic is not null);
            }

            if (previous is not null)
            {
                var before = previous.Install.Target;
                var wrappers = previous.Install.Wrappers;
                InstallRelocation.Apply(previous.Install, app.Root);
                if (!string.Equals(before, previous.Install.Target, StringComparison.OrdinalIgnoreCase))
                {
                    await RelocateWrappersAsync(appId, previous.Install, wrappers, previous.InstalledAt).ConfigureAwait(false);
                    store.SetInstall(appId, previous.Install, previous.InstalledAt);
                }
                FinishExecutableMove(app.Root, appId, previous);
            }

            var helixRemoved = false;
            if (previous?.Install.Engine == "helixsr" && plan.Engine != "helixsr")
            {
                // Everything is downloaded first, so a cancel or a failed download never leaves the game without HelixSR and without the new build.
                var assets = UpscalerPlanner.BuildAssets(catalog, effective).Concat(automatic?.Assets() ?? Array.Empty<UpscalerAsset>()).ToList();
                bool Pinned(UpscalerAsset asset) => requireSigned && asset.Id == catalog.Archives["optiscaler_signed"];
                jobs.Stage("resolve");
                var resolvedFirst = new List<UpscalerAsset>();
                foreach (var asset in assets)
                {
                    resolvedFirst.Add(await LatestAssets.ResolveAsync(latest, asset, Pinned(asset), cancel).ConfigureAwait(false));
                }

                jobs.Stage("download", resolvedFirst.GroupBy(asset => asset.Sha256, StringComparer.Ordinal).Sum(group => group.Last().Size));
                foreach (var asset in assets)
                {
                    await LatestAssets.EnsureAsync(cache, latest, asset, Pinned(asset), null, cancel).ConfigureAwait(false);
                }

                cancel.ThrowIfCancellationRequested();
                // HelixSR comes out before the switch; the arguments Panel added stay recorded so the new install or a later removal takes them out.
                await RemoveInstallAsync(app.Root, previous.Install).ConfigureAwait(false);
                if (previous.Install.AddedArgs.Count > 0)
                {
                    store.SetStrandedArgs(appId, previous.Install.AddedArgs.Union(store.StrandedArgs(appId), StringComparer.Ordinal).ToList());
                }

                store.ClearInstall(appId);
                previous = null;
                helixRemoved = true;
            }

            // Once HelixSR is out nothing may stop halfway: the game would be left with no upscaler at all.
            var installCancel = helixRemoved ? CancellationToken.None : cancel;
            var install = plan.Engine == "helixsr"
                ? await InstallHelixAsync(app, plan, choice, AnalyzeSelection, previous?.Install, confirmAntiCheat, installCancel).ConfigureAwait(false)
                : await InstallOptiScalerAsync(app, plan, choice, recipe, automatic, AnalyzeSelection, previous?.Install, changeExe, confirmAntiCheat, installCancel).ConfigureAwait(false);
            install.AddedArgs = previous?.Install.AddedArgs ?? Array.Empty<string>();
            KeepCarry(install.Target, null);
            install.Wrappers = LaunchWrappers(app, install, recipe);
            var saved = new StoredUpscaler(install, clock());
            try
            {
                if (!IsInstalled(install))
                {
                    throw new UpscalerException("install_unverified");
                }
                WroteIni(install, app.Root);
                store.SaveInstallation(appId, saved, selectedExe);
            }
            catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or UpscalerException)
            {
                if (install.PreviousTarget is not null)
                {
                    GameFiles.Remove(install.Target, final: true);
                }
                else
                {
                    await RemoveInstallAsync(app.Root, install).ConfigureAwait(false);
                }
                if (exception is UpscalerException)
                {
                    throw;
                }
                throw new UpscalerException("state_save_failed", exception.GetType().Name);
            }

            WriteRecord(install, saved.InstalledAt);
            FinishExecutableMove(app.Root, appId, saved);
            jobs.Stage("launch");
            await ApplyLaunchArgsAsync(appId, install).ConfigureAwait(false);
            StartInstallHistory(appId, install);
            Record(appId, "install", "done", install.Build, null);
            jobs.Finish();
        }
        catch (Exception exception)
        {
            Fail(appId, "install", buildId, exception);
        }
    }

    private void FinishExecutableMove(string root, string appId, StoredUpscaler stored)
    {
        if (stored.Install.PreviousTarget is not { } oldTarget)
        {
            return;
        }

        var relative = Path.GetRelativePath(root, oldTarget);
        if (Path.IsPathRooted(relative) || relative.Split(Path.DirectorySeparatorChar).Contains("..")
            || HasLink(root, relative.Replace(Path.DirectorySeparatorChar, '/')) || SamePath(oldTarget, stored.Install.Target)
            || store.InstalledAppIds.Any(other => other != appId && SamePath(store.Install(other)?.Install.Target, oldTarget)))
        {
            throw new UpscalerException("unsafe_folder");
        }

        // Game-wide settings belong to the new install. Only retire the old folder's files.
        GameFiles.RecoverOrphan(oldTarget, _ => false, final: true);
        stored.Install.PreviousTarget = null;
        store.SetInstall(appId, stored.Install, stored.InstalledAt);
        WriteRecord(stored.Install, stored.InstalledAt);
    }

    private void StartInstallHistory(string appId, InstalledUpscaler install)
    {
        try
        {
            store.AddHistory(appId, new UpscalerHistoryItem(clock(), install.Build, install.Proxy.Length > 0 ? install.Proxy : null,
                install.Engine == "dll" ? "not_run" : "pending", install.Exe, install.Options.Model));
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
            log("upscalers.history", exception.GetType().Name);
        }
    }

    private async Task<InstalledUpscaler> InstallOptiScalerAsync(SteamApp app, UpscalerBuild plan, UpscalerChoice choice, ResolvedRecipe? recipe, AutomaticRecipe? automatic, Func<GameAnalysis> analyze, InstalledUpscaler? previous, bool changeExe, bool confirmAntiCheat, CancellationToken cancel)
    {
        var catalog = data.Catalog;
        var buildId = plan.Id;
        jobs.Stage("resolve");
        long total = 0;
        if (plan.Engine == "dll")
        {
            var assets = UpscalerPlanner.BuildAssets(catalog, plan);
            total = assets.GroupBy(asset => asset.Sha256, StringComparer.Ordinal).Sum(group => group.Last().Size);
            jobs.Stage(assets.Any(asset => !cache.Ready(asset)) ? "download" : "install", total);
        }

        var progress = new Progress<long>(done =>
        {
            jobs.Progress(done);
            if (done >= total)
            {
                jobs.Stage("install");
            }
        });
        return plan.Engine == "dll"
            ? await new DllInstaller(catalog, cache).InstallAsync(
                buildId,
                app.Root,
                analyze,
                recipe?.LegacyFfxSwap ?? true,
                previous,
                confirmAntiCheat,
                progress,
                cancel,
                folder => store.InstalledAppIds.Any(other => SamePath(store.Install(other)?.Install.Target, folder)),
                CarriedIn,
                carry => PreviousRemoved(app.AppId, previous!, carry)).ConfigureAwait(false)
            : await new OptiScalerInstaller(catalog, cache, Gpu.Generation, latest: latest, arcMfg: Gpu.ArcMfg).InstallAsync(
                analyze,
                recipe,
                new OptiScalerInstallRequest { Build = buildId, Choice = choice, ConfirmAntiCheat = confirmAntiCheat, MoveExecutable = changeExe },
                previous,
                folder => store.InstalledAppIds.Any(other => SamePath(store.Install(other)?.Install.Target, folder)),
                progress,
                cancel,
                automatic,
                ModFor(app),
                dependency => userFiles.Sources(dependency),
                (size, downloading) =>
                {
                    total = size;
                    jobs.Stage(downloading ? "download" : "install", size);
                },
                CarriedIn,
                carry => PreviousRemoved(app.AppId, previous!, carry)).ConfigureAwait(false);
    }

    /// <summary>The previous install is out of the game: a failure from here on must not leave it recorded, nor its launch arguments unowned.</summary>
    private void PreviousRemoved(string appId, InstalledUpscaler previous, GameCarry? carry)
    {
        if (carry is not null)
        {
            KeepCarry(previous.Target, carry);
        }

        try
        {
            if (previous.AddedArgs.Count > 0)
            {
                store.SetStrandedArgs(appId, previous.AddedArgs.Union(store.StrandedArgs(appId), StringComparer.Ordinal).ToList());
            }

            store.ClearInstall(appId);
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
            throw new UpscalerException("state_save_failed", exception.GetType().Name);
        }
    }

    private async Task RunUninstallAsync(string appId, StoredUpscaler stored, CancellationToken cancel)
    {
        Record(appId, "uninstall", "started", stored.Install.Build, null);
        try
        {
            jobs.Stage("restore");
            cancel.ThrowIfCancellationRequested();
            var moved = steam.Find(appId);
            var runningRoot = moved?.Root;
            if (moved?.IsProtected == true)
            {
                if (OriginalInstall(moved) is null) throw new UpscalerException("protected_folder");
                moved = null;
            }
            EnsureRemovalSafe(runningRoot, stored.Install.Target);
            if (moved is not null)
            {
                var wrappers = stored.Install.Wrappers;
                InstallRelocation.Apply(stored.Install, moved.Root);
                FinishExecutableMove(moved.Root, appId, stored);
                await RelocateWrappersAsync(appId, stored.Install, wrappers, stored.InstalledAt).ConfigureAwait(false);
            }

            EnsureRemovalSafe(runningRoot, stored.Install.Target);
            var kept = await RemoveInstallAsync(moved?.Root, stored.Install, true).ConfigureAwait(false);
            if (kept.Count > 0)
            {
                log("upscalers.uninstall", $"{appId} kept={string.Join(",", kept)}");
            }
            if (stored.Install.Engine == "helixsr" ? HelixSr.HasMarker(stored.Install.Target) : ManifestCheck.Presence(stored.Install.Target).Present)
            {
                throw new UpscalerException("files_kept", kept.Count.ToString(System.Globalization.CultureInfo.InvariantCulture));
            }

            var added = stored.Install.AddedArgs.Union(store.StrandedArgs(appId), StringComparer.Ordinal).ToList();
            if (added.Count > 0 && !await RevertLaunchArgsAsync(appId, added).ConfigureAwait(false))
            {
                // Kept apart from the install so a later look at the game, or the next install, still takes them out.
                store.SetStrandedArgs(appId, added);
                Record(appId, "launch", "error", stored.Install.Build, "launch_args_kept");
            }
            else if (added.Count > 0)
            {
                store.SetStrandedArgs(appId, Array.Empty<string>());
            }

            store.ClearInstall(appId);
            Record(appId, "uninstall", "done", stored.Install.Build, null);
            jobs.Finish();
        }
        catch (Exception exception)
        {
            Fail(appId, "uninstall", stored.Install.Build, exception);
        }
    }

    /// <summary>
    /// Puts the recipe's arguments in Steam's launch options, keeping whatever the user wrote, and remembers which ones
    /// Panel added. The install stands either way: without Steam's debugging port the game page says what to add by hand.
    /// </summary>
    private async Task ApplyLaunchArgsAsync(string appId, InstalledUpscaler install)
    {
        if (XboxGameInventory.IsSyntheticAppId(appId))
        {
            if (install.Args.Count > 0 || install.Wrappers.Count > 0)
            {
                log("upscalers.launch", $"appid={appId} source=xbox result=missing reason=no_steam_launch_options");
            }

            return;
        }

        var stranded = store.StrandedArgs(appId);
        if (stranded.Count > 0)
        {
            install.AddedArgs = install.AddedArgs.Union(stranded, StringComparer.Ordinal).ToList();
        }

        if ((install.Args.Count == 0 && install.Wrappers.Count == 0 && install.AddedArgs.Count == 0) || launchOptions is null || !long.TryParse(appId, out var id))
        {
            return;
        }

        var read = await launchOptions.ReadAsync(id, CancellationToken.None).ConfigureAwait(false);
        if (!read.Succeeded)
        {
            log("upscalers.launch", $"appid={appId} result=missing step=read outcome={read.Outcome} reason={read.Reason}");
            return;
        }

        var current = read.Value ?? "";
        var plan = LaunchOptionsComposer.Replace(current, install.AddedArgs, install.Args, install.Wrappers);
        if (plan is null)
        {
            log("upscalers.launch", $"appid={appId} result=missing step=compose reason=ambiguous");
            return;
        }

        var installedAt = store.Install(appId)?.InstalledAt ?? clock();
        if (plan.Value != current)
        {
            var before = install.AddedArgs;
            // Saved before Steam is touched: if the companion dies mid-write, a later removal still takes them out.
            install.AddedArgs = before.Union(plan.Added, StringComparer.Ordinal).ToList();
            store.SetInstall(appId, install, installedAt);
            var written = await launchOptions.WriteAsync(id, plan.Value, steam.Find(appId)?.IsShortcut == true, CancellationToken.None).ConfigureAwait(false);
            if (written.Outcome != SteamLaunchOptionsOutcome.Written)
            {
                // Unconfirmed may still have reached Steam: the union stays recorded so removal can take it out.
                log("upscalers.launch", $"appid={appId} result=missing step=write outcome={written.Outcome} reason={written.Reason}");
                return;
            }
        }

        install.AddedArgs = plan.Added;
        store.SetInstall(appId, install, installedAt);
        log("upscalers.launch", $"appid={appId} result=applied added={plan.Added.Count} changed={(plan.Value != current ? "yes" : "no")}");
        if (stranded.Count > 0)
        {
            store.SetStrandedArgs(appId, Array.Empty<string>());
        }

        WriteRecord(install, installedAt);
    }

    /// <summary>
    /// With the user's mod and a recipe that names the game's own exe, Steam starts that exe instead of the anti-cheat launcher
    /// (a quoted exe path before %command%). Both files must be real files inside the game folder.
    /// </summary>
    private IReadOnlyList<string> LaunchWrappers(SteamApp app, InstalledUpscaler install, ResolvedRecipe? recipe)
    {
        if (app.IsXbox || install.Mod is null || recipe?.ModLaunchExe is not { } swap || swap.Key != Path.GetFileName(swap.Key) || swap.Value != Path.GetFileName(swap.Value))
        {
            return Array.Empty<string>();
        }

        var root = Path.GetFullPath(app.Root).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar) + Path.DirectorySeparatorChar;
        foreach (var folder in new[] { install.Target, app.Root })
        {
            var launcher = Path.GetFullPath(Path.Combine(folder, swap.Key));
            var exe = Path.GetFullPath(Path.Combine(folder, swap.Value));
            if (exe.StartsWith(root, StringComparison.OrdinalIgnoreCase) && fileSystem.IsFile(launcher) && fileSystem.IsFile(exe)
                && !fileSystem.IsSymbolicLink(launcher) && !fileSystem.IsSymbolicLink(exe))
            {
                return LaunchOptionsComposer.SwapWrapper(exe) is { } wrapper ? new[] { wrapper } : Array.Empty<string>();
            }
        }

        return Array.Empty<string>();
    }

    /// <summary>
    /// A game that moved to another library keeps Panel's launch wrapper pointing at the old folder: the old token in Steam's
    /// launch options becomes the new one, but only when Panel's token is still there. Otherwise nothing is written and the
    /// new wrapper shows as missing, like any argument the user took out.
    /// </summary>
    private async Task RelocateWrappersAsync(string appId, InstalledUpscaler install, IReadOnlyList<string> before, double installedAt)
    {
        var moved = before.Zip(install.Wrappers, (old, now) => (Old: old, Now: now)).Where(pair => pair.Old != pair.Now).ToList();
        if (moved.Count == 0)
        {
            return;
        }

        var olds = moved.Select(pair => pair.Old).ToList();
        var news = moved.Select(pair => pair.Now).ToList();
        var added = install.AddedArgs.ToList();
        if (olds.Any(added.Contains) && !XboxGameInventory.IsSyntheticAppId(appId) && launchOptions is not null && long.TryParse(appId, out var id))
        {
            var read = await launchOptions.ReadAsync(id, CancellationToken.None).ConfigureAwait(false);
            var current = read.Value ?? "";
            var reverted = read.Succeeded ? LaunchOptionsComposer.Revert(current, olds) : null;
            if (reverted is not null && reverted != current && LaunchOptionsComposer.Apply(reverted, Array.Empty<string>(), news) is { } plan)
            {
                // Saved with both tokens before Steam is touched, so a failed write still lets a later removal find the old one.
                install.AddedArgs = added.Union(news, StringComparer.Ordinal).ToList();
                store.SetInstall(appId, install, installedAt);
                var written = await launchOptions.WriteAsync(id, plan.Value, steam.Find(appId)?.IsShortcut == true, CancellationToken.None).ConfigureAwait(false);
                if (written.Outcome == SteamLaunchOptionsOutcome.Written)
                {
                    install.AddedArgs = added.Where(arg => !olds.Contains(arg)).Union(news, StringComparer.Ordinal).ToList();
                }
                else
                {
                    log("upscalers.launch", $"appid={appId} result=missing step=relocate outcome={written.Outcome} reason={written.Reason}");
                }

                return;
            }
        }

        install.AddedArgs = added.Where(arg => !olds.Contains(arg)).ToList();
    }

    /// <summary>Takes out arguments a removal left in Steam, once Steam can be reached again.</summary>
    private async Task RetryStrandedArgsAsync()
    {
        if (store.SparkingLaunch == "removing" && await sparkingLock.WaitAsync(0).ConfigureAwait(false))
        {
            try
            {
                if (store.Install(SparkingId) is null && steam.Find(SparkingId) is { } app && SparkingManifest(app) is null)
                {
                    await SyncSparkingLaunchAsync(null).ConfigureAwait(false);
                }
            }
            finally
            {
                sparkingLock.Release();
            }
        }
        foreach (var appId in store.AppsWithStrandedArgs)
        {
            if (store.Install(appId) is not null || jobs.Snapshot()?.State == UpscalerJobStates.Running)
            {
                continue;
            }

            var stranded = store.StrandedArgs(appId);
            if (await RevertLaunchArgsAsync(appId, stranded).ConfigureAwait(false))
            {
                store.SetStrandedArgs(appId, Array.Empty<string>());
                log("upscalers.launch", $"appid={appId} result=removed step=stranded");
            }
        }
    }

    private async Task<bool> RevertLaunchArgsAsync(string appId, IReadOnlyList<string> added)
    {
        if (XboxGameInventory.IsSyntheticAppId(appId) || launchOptions is null || !long.TryParse(appId, out var id))
        {
            return false;
        }

        var read = await launchOptions.ReadAsync(id, CancellationToken.None).ConfigureAwait(false);
        var current = read.Value ?? "";
        if (!read.Succeeded || LaunchOptionsComposer.Revert(current, added) is not { } value)
        {
            return false;
        }

        return value == current
            || (await launchOptions.WriteAsync(id, value, steam.Find(appId)?.IsShortcut == true, CancellationToken.None).ConfigureAwait(false)).Outcome == SteamLaunchOptionsOutcome.Written;
    }

    private UpscalerDependencyStatus[]? Dependencies(GameRecipe recipe)
    {
        if (recipe.Dependencies.Count == 0 || data.Recipes is null)
        {
            return null;
        }

        var brought = new Dictionary<string, string?>(StringComparer.Ordinal);
        var named = new Dictionary<string, string?>(StringComparer.Ordinal);
        foreach (var dependency in data.Recipes.DependencyOrder(recipe.Dependencies).Where(dependency => dependency.Kind == "user_files"))
        {
            if (userFiles.Status(dependency) is { State: not "missing" } status)
            {
                brought[dependency.Id] = status.InstalledVersion;
                named[dependency.Id] = status.Filename;
            }
        }

        var plan = RecipeDependencyPlan.Build(data.Recipes, recipe, component => component == "vc14_x64" ? vcRuntime() : null, brought);
        var entries = plan.Entries
            .Where(entry => entry.Outcome != DependencyOutcome.NotApplicable)
            .Select(entry => new UpscalerDependencyStatus
            {
                Id = entry.Id,
                Kind = entry.Kind,
                State = entry.Outcome switch
                {
                    DependencyOutcome.InstallFromAsset => "install",
                    DependencyOutcome.RedistSatisfied => "satisfied",
                    DependencyOutcome.RedistMissing => "missing",
                    DependencyOutcome.RedistOutdated => "outdated",
                    _ => "user_file",
                },
                Name = entry.Name,
                Installed = entry.InstalledVersion,
                Required = entry.RequiredVersion,
                Url = entry.Url,
                UserState = entry.Outcome switch
                {
                    DependencyOutcome.NeedsUserFile => "missing",
                    DependencyOutcome.UserFileReady => "ready",
                    DependencyOutcome.UserFileOtherVersion => "other_version",
                    DependencyOutcome.UserFileAvoid => "avoid",
                    _ => null,
                },
                Filename = named.TryGetValue(entry.Id, out var brought) ? brought : null,
            })
            .ToArray();
        return entries.Length > 0 ? entries : null;
    }

    private void Fail(string appId, string action, string build, Exception exception)
    {
        string code;
        string? detail = null;
        switch (exception)
        {
            case UpscalerException upscaler:
                code = upscaler.Code;
                detail = upscaler.Detail.Length > 0 ? upscaler.Detail : null;
                break;
            case AssetException asset:
                code = asset.Code;
                detail = asset.Detail.Length > 0 ? asset.Detail : null;
                break;
            case OperationCanceledException:
                code = "cancelled";
                break;
            default:
                code = "internal_error";
                log($"upscalers.{action}", exception.ToString());
                break;
        }

        log($"upscalers.{action}", $"{appId} {build} {code} {detail}");
        jobs.Fail(code, detail);
        try
        {
            Record(appId, action, "error", build, code);
        }
        catch (Exception recordFailure) when (recordFailure is IOException or UnauthorizedAccessException)
        {
            log("upscalers.journal", recordFailure.GetType().Name);
        }
    }

    private void Record(string appId, string action, string state, string? build, string? error)
    {
        LogOperation(appId, action, state, build, error);
        try
        {
            store.Record(new UpscalerAction(clock(), appId, action, state, build, error));
            NotifyInstallsChanged(action, state);
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
            log("upscalers.journal", exception.GetType().Name);
        }
    }

    private void WriteRecord(InstalledUpscaler install, double installedAt)
    {
        try
        {
            var owner = store.InstalledAppIds.FirstOrDefault(id => SamePath(store.Install(id)?.Install.Target, install.Target));
            var receipt = owner is null ? null : store.ImageReceipt(owner);
            PanelInstallRecord.Write(install.Target, new StoredUpscaler(install, installedAt),
                receipt is not null && SamePath(Path.GetDirectoryName(receipt.Target), install.Target) ? receipt : null,
                owner is null ? null : store.Exe(owner));
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
            log("upscalers.record", exception.GetType().Name);
        }
    }

    private bool OffersHelix(GameAnalysis analysis) => helix is not null && analysis.Inputs.Any(input => input.Key == "fsr31");

    private long PlatformBytes(string buildId) =>
        data.Catalog.Build(buildId) is { Available: true } build
            ? build.AssetsFor(Platform).Select(id => data.Catalog.Asset(id)!).GroupBy(asset => asset.Sha256, StringComparer.Ordinal).Sum(group => group.Last().Size)
            : 0;

    /// <summary>HelixSR's record and marker are what say it is in the game; every other engine has its manifest.</summary>
    internal static bool IsInstalled(InstalledUpscaler install) =>
        install.Engine == "helixsr"
            ? HelixSr.HasMarker(install.Target) && install.HelixFile.Length > 0 && File.Exists(install.HelixFile)
            : ManifestCheck.Presence(install.Target).Installed
                && (!install.Options.FrameGen || install.Options.FrameGenRoute != UpscalerPlanner.HelixFgRoute
                    || HelixFrameGenReady(install.Target));

    private async Task<InstalledUpscaler> InstallHelixAsync(SteamApp app, UpscalerBuild build, UpscalerChoice choice, Func<GameAnalysis> analyze, InstalledUpscaler? previous, bool confirmAntiCheat, CancellationToken cancel)
    {
        var runner = helix ?? throw new UpscalerException("engine_unsupported");
        var analysis = analyze();
        var target = analysis.Target ?? throw new UpscalerException("no_exe");
        if (analysis.AntiCheat && !confirmAntiCheat)
        {
            throw new UpscalerException("anti_cheat");
        }

        if (!OffersHelix(analysis))
        {
            throw new UpscalerException("helixsr_no_fsr");
        }

        await EnsureHelixAsync(runner, build, cancel).ConfigureAwait(false);
        cancel.ThrowIfCancellationRequested();
        GameFiles.RecoverOrphan(target, folder => store.InstalledAppIds.Any(other => SamePath(store.Install(other)?.Install.Target, folder)));
        if (previous is not null)
        {
            await RemoveInstallAsync(app.Root, previous).ConfigureAwait(false);
            store.ClearInstall(app.AppId);
            if (previous.AddedArgs.Count > 0)
            {
                store.SetStrandedArgs(app.AppId, previous.AddedArgs.Union(store.StrandedArgs(app.AppId), StringComparer.Ordinal).ToList());
            }

            GameFiles.RecoverOrphan(target, _ => false);
            analysis = analyze();
            target = analysis.Target ?? throw new UpscalerException("no_exe");
        }

        if (analysis.Foreign)
        {
            throw new UpscalerException("foreign");
        }

        jobs.Stage("install");
        HelixGame game;
        try
        {
            game = await runner.InstallAsync(app.Root, CancellationToken.None).ConfigureAwait(false);
        }
        catch (UpscalerException)
        {
            await UndoHelixAsync(runner, app.Root, target).ConfigureAwait(false);
            throw;
        }

        var exeFolder = game.ExeFolder ?? target;
        var log = game.LogPath ?? Path.Combine(exeFolder, "helixsr.log");
        try
        {
            HelixSr.WriteMarker(target, build.Way, runner.ReleaseName);
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or UpscalerException)
        {
            await UndoHelixAsync(runner, app.Root, target).ConfigureAwait(false);
            throw exception is UpscalerException known ? known : new UpscalerException("state_save_failed", exception.GetType().Name);
        }

        var archive = data.Catalog.Asset(build.Archive)!;
        return new InstalledUpscaler
        {
            Build = build.Id,
            Archive = build.Archive,
            Engine = "helixsr",
            Way = build.Way,
            Target = target,
            Exe = analysis.Exe,
            ExeFolder = exeFolder,
            Log = log,
            HelixFile = Path.Combine(Path.GetDirectoryName(log) ?? exeFolder, HelixRestore.Record),
            Options = new UpscalerChoice { Quality = choice.Quality, Sharpness = choice.Sharpness, Model = choice.Model },
            AntiCheatAccepted = analysis.AntiCheat && confirmAntiCheat,
            Components = new[] { new KeyValuePair<string, string>(archive.Id, runner.Digest ?? archive.Sha256) },
        };
    }

    /// <summary>A failed install may have swapped DLLs before it failed: the bridge takes them out, else the recorded swaps are undone by hand.</summary>
    private async Task UndoHelixAsync(HelixSr runner, string root, string folder)
    {
        try
        {
            await runner.RemoveAsync(root, CancellationToken.None).ConfigureAwait(false);
            return;
        }
        catch (UpscalerException)
        {
        }

        try
        {
            HelixRestore.ByHand(folder);
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
            log("upscalers.helix", "undo after a failed install: " + exception.GetType().Name);
        }
    }

    /// <summary>Python first, then HelixSR's release: each is downloaded and unpacked once and kept until the catalog pins another.</summary>
    private async Task EnsureHelixAsync(HelixSr runner, UpscalerBuild build, CancellationToken cancel)
    {
        var catalog = data.Catalog;
        foreach (var python in build.AssetsFor(Platform).Select(id => catalog.Asset(id)!))
        {
            if (runner.PythonIs(python.Sha256))
            {
                continue;
            }

            jobs.Stage(HelixSr.PythonStage, python.Size);
            var file = await cache.EnsureAsync(python, new Progress<long>(jobs.Progress), cancel).ConfigureAwait(false);
            runner.UnpackPython(file, python.Sha256);
            Discard(python);
        }

        var pinned = catalog.Asset(build.Archive)!;
        jobs.Stage("resolve");
        var newest = await LatestAssets.ResolveAsync(latest, pinned, false, cancel).ConfigureAwait(false);
        if (runner.ReleaseReady && (runner.Digest ?? pinned.Sha256) == newest.Sha256)
        {
            return;
        }

        jobs.Stage("download", newest.Size);
        var (archive, chosen) = await LatestAssets.EnsureAsync(cache, latest, pinned, false, new Progress<long>(jobs.Progress), cancel).ConfigureAwait(false);
        jobs.Stage(HelixSr.UnpackStage);
        try
        {
            runner.UnpackRelease(archive, chosen.Sha256);
        }
        catch (UpscalerException) when (chosen.Sha256 != pinned.Sha256)
        {
            // A newer release this bridge cannot unpack: the catalog's own, before the game is touched.
            latest?.Reject(chosen.Sha256);
            Discard(chosen);
            archive = await cache.EnsureAsync(pinned, new Progress<long>(jobs.Progress), cancel).ConfigureAwait(false);
            runner.UnpackRelease(archive, pinned.Sha256);
            return;
        }

        Discard(chosen);
    }

    /// <summary>The downloaded archive is only a means to the unpacked folder; its copy in the cache goes.</summary>
    private void Discard(UpscalerAsset asset)
    {
        try
        {
            var folder = Path.GetDirectoryName(cache.FilePath(asset));
            if (folder is not null && Directory.Exists(folder))
            {
                Directory.Delete(folder, true);
            }
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
            log("upscalers.cache", exception.GetType().Name);
        }
    }

    private async Task<IReadOnlyList<string>> RemoveInstallAsync(string? root, InstalledUpscaler install, bool final = false)
    {
        if (install.Engine != "helixsr")
        {
            var removed = OptiScalerInstaller.Uninstall(install, final, out var carry);
            KeepCarry(install.Target, removed.Count == 0 ? carry : null);
            return removed;
        }

        await RemoveHelixAsync(root, install).ConfigureAwait(false);
        if (final)
        {
            KeepCarry(install.Target, null);
        }

        return Array.Empty<string>();
    }

    private GameCarry? CarriedIn(string target)
    {
        lock (carries)
        {
            return carries.TryGetValue(target, out var carry) ? carry : null;
        }
    }

    private void KeepCarry(string target, GameCarry? carry)
    {
        lock (carries)
        {
            if (carry is null)
            {
                carries.Remove(target);
            }
            else
            {
                carries[target] = carry;
            }
        }
    }

    /// <summary>The bridge decides; when its DLL is already gone, or HelixSR cannot run, the recorded swaps are undone by hand.</summary>
    private async Task RemoveHelixAsync(string? root, InstalledUpscaler install)
    {
        var runner = helix;
        var record = install.HelixFile;
        var recorded = record.Length > 0 && File.Exists(record);
        var bridge = runner is { Ready: true } && root is not null;
        if (!recorded)
        {
            if (!bridge)
            {
                throw new UpscalerException("helixsr_missing");
            }

            try
            {
                await runner!.RemoveAsync(root!, CancellationToken.None).ConfigureAwait(false);
            }
            catch (UpscalerException error) when (HelixBridge.NotInstalled(error.Detail))
            {
            }

            log("upscalers.helix", "record_missing");
        }
        else if (bridge)
        {
            try
            {
                await runner!.RemoveAsync(root!, CancellationToken.None).ConfigureAwait(false);
            }
            catch (UpscalerException error) when (HelixBridge.NotInstalled(error.Detail))
            {
                RestoreHelixByHand(Path.GetDirectoryName(record)!, "bridge_not_installed");
            }
        }
        else
        {
            RestoreHelixByHand(Path.GetDirectoryName(record)!, "release_missing");
        }

        GameConfigFiles.Restore(install.GameConfig);
        foreach (var generated in new[] { install.Log, install.Log.Length > 0 ? Path.Combine(Path.GetDirectoryName(install.Log) ?? "", HelixLog.FileName) : "" })
        {
            DeleteFile(generated);
        }

        var meta = Path.Combine(install.Target, GameManifest.Folder);
        if (Directory.Exists(meta) && (File.GetAttributes(meta) & FileAttributes.ReparsePoint) == 0)
        {
            Directory.Delete(meta, true);
        }
    }

    private void RestoreHelixByHand(string folder, string reason)
    {
        if (!HelixRestore.ByHand(folder))
        {
            log("upscalers.helix", "removal by hand left a HelixSR DLL with no backup (" + reason + ")");
            throw new UpscalerException(HelixBridge.FailedCode, "HelixSR's DLL has no backup of the game's file");
        }

        log("upscalers.helix", "taken out without its bridge (" + reason + ")");
    }

    private static void DeleteFile(string path)
    {
        if (path.Length == 0 || !File.Exists(path))
        {
            return;
        }

        var attributes = File.GetAttributes(path);
        if ((attributes & FileAttributes.ReadOnly) != 0)
        {
            File.SetAttributes(path, attributes & ~FileAttributes.ReadOnly);
        }

        File.Delete(path);
    }

    /// <summary>
    /// A game whose Panel state was lost (the package was reinstalled) but whose folder still holds a complete Panel
    /// manifest: adopted from the record beside it, or reported as Panel's with an unknown build. Null when nothing is there.
    /// </summary>
    private string? Recover(SteamApp app, GameAnalysis analysis)
    {
        var target = PanelFolder(app, analysis);
        if (target is null || store.Install(app.AppId) is not null
            || store.InstalledAppIds.Any(other => SamePath(store.Install(other)?.Install.Target, target)))
        {
            return null;
        }

        if (PanelInstallRecord.Read(target) is { } record && SamePath(record.Install.Target, target))
        {
            try
            {
                store.SetInstall(app.AppId, record.Install, record.InstalledAt);
                if (PanelInstallRecord.ReadReceipt(target) is { } receipt)
                {
                    store.SetImageReceipt(app.AppId, receipt);
                }

                if (store.Exe(app.AppId) is null && PanelInstallRecord.ReadExeOverride(target) is { } exe
                    && ExeOverride.Relative(app.Root, exe) is { } relative
                    && fileSystem.IsFile(Path.Combine(app.Root, relative.Replace('/', Path.DirectorySeparatorChar)))
                    && !HasLink(app.Root, relative))
                {
                    store.SetExe(app.AppId, relative);
                }

                log("upscalers.recovered", app.AppId);
                return UpscalerGameStates.Installed;
            }
            catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
            {
                log("upscalers.recover", exception.GetType().Name);
            }
        }

        return UpscalerGameStates.PanelUnknown;
    }

    private static GameManifest? ManifestOf(string target) =>
        GameFiles.ReadManifest(target) is { Incomplete: false } manifest && manifest.Engine != "dll" ? manifest : null;

    /// <summary>Where a complete Panel manifest sits in this game: OptiScaler beside the exe, the DLL mode at the root.</summary>
    private static string? PanelFolder(SteamApp app, GameAnalysis analysis)
    {
        if (analysis.Target is { } target && (ManifestOf(target) is not null || HelixSr.HasMarker(target)))
        {
            return target;
        }

        return GameFiles.ReadManifest(app.Root) is { Incomplete: false, Engine: "dll" } ? app.Root : null;
    }

    private StoredUpscaler? FromManifest(SteamApp? app)
    {
        if (app is null || PanelFolder(app, Scan(app, null)) is not { } target)
        {
            return null;
        }

        var engine = HelixSr.HasMarker(target) ? "helixsr" : GameFiles.ReadManifest(target)?.Engine ?? "optiscaler";
        return new StoredUpscaler(new InstalledUpscaler { Target = target, Engine = engine }, 0);
    }

    private static UpscalerGameSummary WithState(UpscalerGameSummary row, string state)
    {
        row.State = state;
        return row;
    }

    private UpscalerGameSummary Summary(SteamApp app, IReadOnlyList<string>? images)
    {
        var row = new UpscalerGameSummary
        {
            AppId = app.AppId,
            Name = app.Name,
            Source = app.IsXbox ? "xbox" : app.IsShortcut ? "steam_shortcut" : "steam_manifest",
            Updating = app.UpdateState is not null,
            Running = images is null ? null : GameGuards.IsRunningUnder(app.Root, images),
        };
        if (app.IsProtected)
        {
            row.State = UpscalerGameStates.Protected;
            return row;
        }
        if (store.Install(app.AppId) is { } stored)
        {
            row.State = IsInstalled(stored.Install) ? UpscalerGameStates.Installed : UpscalerGameStates.Missing;
            row.Build = stored.Install.Build;
            row.Version = UpscalerLabel.ConfiguredVersion(data.Catalog, stored.Install);
            row.Label = UpscalerLabel.Badge(data.Catalog, stored.Install);
        }

        return row;
    }

    private static bool CanSuggestCorrection(UpscalerGameSummary game) =>
        game.State == UpscalerGameStates.Installed && game.Running == false && !game.Updating;

    private UpscalerAutoCorrection? Correction(SteamApp app, InstalledUpscaler install, string? fallback,
        GameAnalysis? analysis = null, ResolvedRecipe? recipe = null)
    {
        if (fallback is not ("fsr3_active" or "backend_changed") || data.Catalog.Build(install.Build) is not { Available: true } build)
        {
            return null;
        }

        analysis ??= Scan(app, Recipe(app));
        recipe ??= Resolved(app, "optiscaler");
        var generation = data.Catalog.Asset(string.IsNullOrEmpty(install.Archive) ? build.Archive : install.Archive)?.Generation ?? 9;
        var protectedGame = analysis.Target is null || install.AntiCheatAccepted || analysis.AntiCheat || UpscalerPlanner.RequiresSigned(analysis, recipe);
        var addon = UpscalerPlanner.IsFrameGenAddon(install.Options.FrameGenRoute) ? install.Options.FrameGenRoute : install.InstalledFgProvider;
        return UpscalerAutoCorrection.Decide(install.Engine, protectedGame, addon, generation,
            new UpscalerCorrectionOptions(install.Options.OptiScalerRelease), failed: false, fallback,
            vulkanNativeAvailable: false, Array.Empty<string>(), AllowsRelease);

        bool AllowsRelease(string release)
        {
            try
            {
                new OptiScalerInstaller(data.Catalog, cache, Gpu.Generation, arcMfg: Gpu.ArcMfg)
                    .SelectRelease(analysis, recipe, build, install.Options, release, dependenciesReady: false);
                return true;
            }
            catch (UpscalerException error) when (error.Code is "optiscaler_release_unsupported" or "fg_route_unavailable" or "xemfg_unavailable"
                or "anr_build" or "helixsr_fg_build")
            {
                return false;
            }
        }
    }

    private UpscalerInstallEntry InstallEntry(StoredUpscaler stored, UpscalerVerdict? verdict)
    {
        var install = stored.Install;
        return new UpscalerInstallEntry
        {
            Verdict = verdict?.Verdict,
            Observed = verdict?.Observed,
            Provider = verdict?.Provider,
            Fallback = verdict?.Fallback,
            Build = install.Build,
            Version = UpscalerLabel.ConfiguredVersion(data.Catalog, install),
            Sharpness = install.Options.Sharpness,
            FrameGen = install.Options.FrameGen ? true : null,
            FrameGenRoute = install.Options.FrameGenRoute,
            OptiScalerRelease = install.Options.OptiScalerRelease,
            Engine = install.Engine,
            Anr = install.Anr ? true : null,
            FgProvider = install.InstalledFgProvider,
            AntiCheatAccepted = install.AntiCheatAccepted ? true : null,
            GameConfig = install.GameConfig.Count > 0
                ? install.GameConfig.Select(item => new UpscalerGameConfigState { Tag = item.Tag, State = item.State }).ToArray()
                : null,
            Proxy = install.Proxy,
            Exe = install.Exe,
            Quality = install.Options.Quality,
            Model = install.Options.Model,
            InstalledAt = (long)stored.InstalledAt,
            Status = IsInstalled(install) ? UpscalerGameStates.Installed : UpscalerGameStates.Missing,
            Label = UpscalerLabel.Badge(data.Catalog, install),
            AddedArgs = install.AddedArgs.Count > 0 ? install.AddedArgs.ToArray() : null,
            MissingArgs = install.Args.Concat(install.Wrappers).Except(install.AddedArgs, StringComparer.Ordinal).ToArray() is { Length: > 0 } missing ? missing : null,
        };
    }

    private static readonly TimeSpan MissingCoverMemory = TimeSpan.FromSeconds(60);
    private const int MaximumCachedCovers = 512;

    /// <summary>The game's cached artwork shrunk to a list thumbnail, kept in memory; null when Steam has none.</summary>
    public UpscalerCover? Cover(string appId)
    {
        var now = clock();
        lock (coverLock)
        {
            if (covers.TryGetValue(appId, out var known) && (known.Cover is not null || known.Until > now))
            {
                return known.Cover;
            }
        }

        UpscalerCover? cover = null;
        if (CoverFiles.Find(fileSystem, steam.Roots(), appId) is { } source && scaleCover(source, UpscalersWireCodec.MaximumCoverWidth) is { } scaled)
        {
            cover = new UpscalerCover { Mime = scaled.Mime, Data = Convert.ToBase64String(scaled.Data) };
        }

        lock (coverLock)
        {
            if (covers.Count >= MaximumCachedCovers)
            {
                covers.Clear();
            }

            covers[appId] = (now + MissingCoverMemory.TotalSeconds, cover);
        }

        return cover;
    }

    private UpscalersResponse OpenPage(string appId, string url)
    {
        var page = UpscalerPages.Accept(url, Game(appId)) ?? throw new UpscalerException("page_not_allowed");
        try
        {
            var started = DateTimeOffset.FromUnixTimeMilliseconds((long)(clock() * 1000)).UtcDateTime;
            openPage(page);
            lock (pagesOpened)
            {
                pagesOpened[appId] = started;
            }
        }
        catch (Exception exception) when (exception is System.ComponentModel.Win32Exception or InvalidOperationException)
        {
            throw new UpscalerException("page_open_failed");
        }

        return Ok();
    }

    private static void OpenInBrowser(Uri page)
    {
        System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(page.AbsoluteUri) { UseShellExecute = true })?.Dispose();
        if (OperatingSystem.IsWindows())
        {
            PageWindowRaiser.RaiseInBackground(page);
        }
    }

    private GameRecipe? Recipe(SteamApp app) => data.Recipes?.Match(app.AppId, "optiscaler", Platform, Arch, app.BuildId);

    private bool NoAutomaticRecommendation(string appId) => data.Recipes is { } catalog
        && catalog.Games.TryGetValue(appId, out var game)
        && game.Statuses.TryGetValue(Platform, out var status)
        && status == "not_applicable";

    private ResolvedRecipe? Resolved(SteamApp app, string engine) =>
        data.Resolver.Resolve(app.AppId, engine, Platform, Arch, app.BuildId, fileSystem, app.Root);

    private GameAnalysis Analyze(SteamApp app, string? exe) => Analyze(app, exe, store.Exe(app.AppId));

    private GameAnalysis Analyze(SteamApp app, string? exe, string? selectedExe)
    {
        var analysis = GameFolder.Analyze(fileSystem, app.Root, selectedExe, app.ShortcutExe ?? exe);
        return Resolved(app, "optiscaler")?.AntiCheat == true ? analysis.WithRecipeAntiCheat() : analysis;
    }

    // The scan reads executables: it is kept per game until the folder or Steam's state changes.
    private GameAnalysis Scan(SteamApp app, GameRecipe? recipe, bool force = false)
    {
        var stamp = Stamp(app) ^ ((store.Exe(app.AppId) ?? app.ShortcutExe) is { } chosen ? StringComparer.OrdinalIgnoreCase.GetHashCode(chosen) : 0);
        lock (scanLock)
        {
            if (!force && scans.TryGetValue(app.AppId, out var cached) && cached.Stamp == stamp)
            {
                return cached.Analysis;
            }
        }

        var analysis = Analyze(app, (recipe ?? Recipe(app))?.Exe);
        lock (scanLock)
        {
            scans[app.AppId] = (stamp, analysis);
        }

        return analysis;
    }

    private static long Stamp(SteamApp app)
    {
        try
        {
            return Directory.GetLastWriteTimeUtc(app.Root).Ticks ^ app.StateFlags;
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
            return 0;
        }
    }

    private static bool SamePath(string? left, string right) =>
        left is not null && string.Equals(
            left.Replace('/', '\\').TrimEnd('\\'),
            right.Replace('/', '\\').TrimEnd('\\'),
            StringComparison.OrdinalIgnoreCase);

    private UpscalersResponse Ok(UpscalersOverview? overview = null, UpscalerGameDetail? game = null, UpscalerJobStatus? job = null, UpscalerCover? cover = null,
        UpscalerOptions? options = null, UpscalerIniSection[]? ini = null, UpscalerImageSettings? image = null, UpscalerIniEdit? iniEdit = null,
        UpscalerVerification? verify = null, string[]? moved = null, string[]? restored = null, string[]? kept = null,
        UpscalerCandidates? candidates = null, UpscalerDiagnosis? diagnosis = null, UpscalerCompat? compat = null) =>
        new()
        {
            Diagnosis = diagnosis, Compat = compat,
            Moved = moved, Restored = restored, Kept = kept, Candidates = candidates,
            Status = UpscalersResponseStatus.Ok, Overview = overview, Game = game, Job = job ?? jobs.Snapshot(), Cover = cover,
            Options = options, Ini = ini, Image = image, IniEdit = iniEdit, Verify = verify,
        };
}
