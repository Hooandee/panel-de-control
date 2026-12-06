using System.IO.Compression;
using System.Text;
using static PanelDeControl.Core.Upscalers.InstallPaths;

namespace PanelDeControl.Core.Upscalers;

/// <summary>What Panel left in a game, kept by the caller so it can replace or remove it later.</summary>
/// <summary>Whether a tracked component is its newest verified release or the catalog's pinned one, and why.</summary>
public sealed class ComponentOrigin
{
    public ComponentOrigin(string source, string? version, string? fallback)
    {
        Source = source;
        Version = version;
        Fallback = fallback;
    }

    public string Source { get; }

    public string? Version { get; }

    public string? Fallback { get; }
}

public sealed class InstalledUpscaler
{
    public string Build { get; set; } = "";

    public string Archive { get; set; } = "";

    public string Engine { get; set; } = "optiscaler";

    public string Proxy { get; set; } = "";

    public string Target { get; set; } = "";

    public string? Exe { get; set; }

    public string? PreviousTarget { get; set; }

    public UpscalerChoice Options { get; set; } = new();

    public string? FrameGenRoute { get; set; }

    /// <summary>The game libraries the DLL mode swapped, relative to <see cref="Target"/>.</summary>
    public IReadOnlyList<string> DllTargets { get; set; } = Array.Empty<string>();

    /// <summary>Whether the Apex Neural Rendering FG add-on went in beside OptiScaler.</summary>
    public bool Anr { get; set; }

    public string? FgProvider { get; set; }

    public string? HelixHudlessBefore { get; set; }

    public string? InstalledFgProvider => FgProvider ?? (Anr ? "anr" : null);

    /// <summary>The user confirmed installing on a game with anti-cheat.</summary>
    public bool AntiCheatAccepted { get; set; }

    /// <summary>Launch arguments the game's recipe asks for on Windows.</summary>
    public IReadOnlyList<string> Args { get; set; } = Array.Empty<string>();

    /// <summary>Programs the install wants before <c>%command%</c> in Steam's launch options (the game's exe instead of its anti-cheat launcher); only with the user's mod.</summary>
    public IReadOnlyList<string> Wrappers { get; set; } = Array.Empty<string>();

    /// <summary>The arguments Panel itself added to Steam's launch options, and only those come out on removal.</summary>
    public IReadOnlyList<string> AddedArgs { get; set; } = Array.Empty<string>();

    /// <summary>OptiScaler.ini keys Panel owns, sorted as Linux stores them.</summary>
    public IReadOnlyList<string> Managed { get; set; } = Array.Empty<string>();

    public IReadOnlyList<KeyValuePair<string, string>> Components { get; set; } = Array.Empty<KeyValuePair<string, string>>();

    /// <summary>Where a tracked component came from, by asset id: <c>latest</c> with its release tag, or <c>pinned</c> with the reason.</summary>
    public IReadOnlyDictionary<string, ComponentOrigin> Origins { get; set; } = new Dictionary<string, ComponentOrigin>();

    /// <summary>Settings Panel changed in the game's own config under the user's profile, so removal can put them back.</summary>
    public IReadOnlyList<GameConfigRecord> GameConfig { get; set; } = Array.Empty<GameConfigRecord>();

    public int Files { get; set; }

    /// <summary>The user's mod that went in with this install, as <c>filename</c> and <c>id</c>.</summary>
    public KeyValuePair<string, string>? Mod { get; set; }

    /// <summary>HelixSR's route inside its bridge; only the FSR drop-in exists.</summary>
    public string Way { get; set; } = "";

    /// <summary>Where HelixSR's bridge put its DLLs and record, which can differ from <see cref="Target"/>.</summary>
    public string ExeFolder { get; set; } = "";

    public string Log { get; set; } = "";

    /// <summary>HelixSR's install record, the file whose presence says HelixSR is still in the game.</summary>
    public string HelixFile { get; set; } = "";

    /// <summary>OptiScaler.ini keys the user changed in the advanced editor; they survive a repair or a new version.</summary>
    public IReadOnlyList<KeyValuePair<string, string>> Edited { get; set; } = Array.Empty<KeyValuePair<string, string>>();

    /// <summary>Sharpness keys the image controls own, so a new quality or a reinstall keeps them.</summary>
    public IReadOnlyList<KeyValuePair<string, string>> ImageOverrides { get; set; } = Array.Empty<KeyValuePair<string, string>>();

    /// <summary>What Panel left in OptiScaler.ini the last time it wrote it; a report compares it with the file as it is now.</summary>
    public IniWritten? IniWritten { get; set; }

    /// <summary>When a new model went in without a reinstall: the log only counts from then on (Unix seconds).</summary>
    public double? VerificationSince { get; set; }

    /// <summary>Set by an install that kept the image controls' sharpness, for the caller to store; never saved with the install.</summary>
    public ImageSettingsReceipt? ImageReceipt { get; set; }
}

/// <summary>The user's mod for a game as an install needs it; <see cref="Sources"/> are the stored copies by destination beside the exe.</summary>
public sealed class UserModInstall
{
    public string Filename { get; set; } = "";

    public string Id { get; set; } = "";

    /// <summary>The exe's folder relative to the game folder when the mod was added, '/' separated.</summary>
    public string Target { get; set; } = "";

    public string GameRoot { get; set; } = "";

    public IReadOnlyList<KeyValuePair<string, string>> Sources { get; set; } = Array.Empty<KeyValuePair<string, string>>();
}

public sealed class OptiScalerInstallRequest
{
    public bool MoveExecutable { get; set; }
    public string Build { get; set; } = "";

    public string? Proxy { get; set; }

    public UpscalerChoice Choice { get; set; } = new();

    public bool ConfirmAntiCheat { get; set; }
}

/// <summary>
/// Installs verified assets through <see cref="GameFiles"/>. The caller checks whether Steam or the game is running.
/// </summary>
public sealed class OptiScalerInstaller
{
    private const string DefaultProxy = "dxgi.dll";
    private static readonly string[] GraphicsProxies = { DefaultProxy, "d3d11.dll" };
    private static readonly string[] AlternateProxies = { "winmm.dll", "version.dll" };
    public const string InjectedName = "OptiScaler.dll";
    private readonly BuildCatalog _catalog;
    private readonly AssetCache _cache;
    private readonly string _gpu;
    private readonly bool _arcMfg;
    private readonly string? _profile;
    private readonly string? _documents;
    private readonly LatestReleases? _latest;

    /// <param name="profile">The user's profile folder, where a recipe's game settings live; the real one when omitted.</param>
    /// <param name="documents">The Documents folder for settings under <c>Documents/</c>; the real one (OneDrive included) when no profile is given, else <c>profile/Documents</c>.</param>
    /// <param name="latest">Resolves each tracked asset to its newest verified release; the catalog's pinned asset when it is null or cannot.</param>
    public OptiScalerInstaller(BuildCatalog catalog, AssetCache cache, string gpu, string? profile = null, string? documents = null,
        LatestReleases? latest = null, bool arcMfg = false)
    {
        _latest = latest;
        _catalog = catalog;
        _cache = cache;
        _gpu = gpu;
        _arcMfg = gpu == "intel" && arcMfg;
        _profile = profile ?? Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        _documents = documents ?? (profile is null ? Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments) : null);
    }

    /// <param name="analyze">Reads the game folder; called again once the previous install is out.</param>
    /// <param name="claimed">Whether some other install of Panel's owns a folder.</param>
    /// <param name="automatic">The recipe's dependency packages and configuration, from <see cref="AutomaticRecipe.Plan"/>.</param>
    /// <param name="previousRemoved">Called once <paramref name="previous"/> is out of the game, with what it left for the next install, so a later failure does not leave it recorded as installed.</param>
    public async Task<InstalledUpscaler> InstallAsync(Func<GameAnalysis> analyze, ResolvedRecipe? recipe, OptiScalerInstallRequest request,
        InstalledUpscaler? previous, Func<string, bool> claimed, IProgress<long>? progress, CancellationToken cancel,
        AutomaticRecipe? automatic = null, UserModInstall? mod = null, Func<RecipeDependency, IReadOnlyDictionary<string, string>>? userFiles = null,
        Action<long, bool>? plan = null, Func<string, GameCarry?>? carriedIn = null, Action<GameCarry?>? previousRemoved = null)
    {
        var build = _catalog.Build(request.Build);
        if (build is null || !build.Available)
        {
            throw new UpscalerException("unknown_build");
        }
        if (build.Engine != "optiscaler")
        {
            throw new UpscalerException("engine_unsupported", build.Engine);
        }
        if (request.Proxy is not null && !_catalog.Proxies.Contains(request.Proxy))
        {
            throw new UpscalerException("invalid_proxy");
        }
        var analysis = analyze();
        if (analysis.Target is null)
        {
            throw new UpscalerException("no_exe");
        }
        if (analysis.AntiCheat && !request.ConfirmAntiCheat)
        {
            throw new UpscalerException("anti_cheat");
        }
        var release = ReleaseForInstall(analysis, recipe, build, request.Choice, previous, automatic is not null);
        var effective = SelectRelease(analysis, recipe, build, request.Choice, release, automatic is not null);
        var route = request.Choice.FrameGen ? request.Choice.FrameGenRoute : null;
        var addonRoute = UpscalerPlanner.IsFrameGenAddon(route) ? route : null;
        var addon = addonRoute switch
        {
            "anr" => _catalog.Asset(_catalog.AnrFrameGen),
            UpscalerPlanner.HelixFgRoute => _catalog.Asset(_catalog.Archives["helixsr"]),
            _ => null,
        };
        if (addonRoute is not null && addon is null)
        {
            throw new UpscalerException(addonRoute == UpscalerPlanner.HelixFgRoute ? "helixsr_fg_build" : "anr_build");
        }
        var requireSigned = UpscalerPlanner.RequiresSigned(analysis, recipe);
        var target = analysis.Target;
        var moving = request.MoveExecutable && previous is { Engine: "optiscaler" }
            && !string.Equals(Path.GetFullPath(previous.Target), Path.GetFullPath(target), StringComparison.OrdinalIgnoreCase);
        if (moving && claimed(target))
        {
            throw new UpscalerException("foreign");
        }

        // Everything is downloaded before the current install comes out: a failed or cancelled download leaves the
        // game exactly as it was.
        var replacingTarget = previous is not null && string.Equals(previous.Target, target, StringComparison.OrdinalIgnoreCase);
        if (!replacingTarget)
        {
            GameFiles.RecoverOrphan(target, claimed);
        }
        var pinnedOnly = new HashSet<string>(StringComparer.Ordinal);
        if (requireSigned)
        {
            pinnedOnly.Add(_catalog.Archives["optiscaler_signed"]);
        }
        if (addonRoute == UpscalerPlanner.HelixFgRoute && addon is not null)
        {
            pinnedOnly.Add(addon.Id);
        }
        var chosen = new Dictionary<string, UpscalerAsset>(StringComparer.Ordinal);
        var first = Needed(effective, addon, recipe, automatic);
        var paths = await FetchAsync(first, pinnedOnly, chosen, progress, cancel, plan).ConfigureAwait(false);
        var releaseAsset = _catalog.Asset(effective.Archive)!;
        try
        {
            OptiScalerSources(paths[releaseAsset.Id], releaseAsset.Generation);
        }
        catch (UpscalerException) when (Newer(chosen, releaseAsset.Id))
        {
            // A newer OptiScaler laid out differently: the catalog's own release, before the game is touched.
            Reject(chosen, releaseAsset.Id);
            pinnedOnly.Add(releaseAsset.Id);
            paths = await FetchAsync(first, pinnedOnly, chosen, progress, cancel).ConfigureAwait(false);
            OptiScalerSources(paths[releaseAsset.Id], releaseAsset.Generation);
        }
        using var preparedHelix = addonRoute == UpscalerPlanner.HelixFgRoute && addon is not null
            ? PrepareHelixAddon(paths[addon.Id], effective.ExtraDir) : null;
        if (preparedHelix is not null)
        {
            EnsureHelixAddonDestinations(target, preparedHelix.Sources);
        }
        else if (addon is not null)
        {
            try
            {
                AnrSources(paths[addon.Id], effective.ExtraDir);
            }
            catch (UpscalerException) when (Newer(chosen, addon.Id))
            {
                // A newer add-on laid out differently: the catalog's own release, before the game is touched.
                Reject(chosen, addon.Id);
                pinnedOnly.Add(addon.Id);
                paths = await FetchAsync(first, pinnedOnly, chosen, progress, cancel).ConfigureAwait(false);
                AnrSources(paths[addon.Id], effective.ExtraDir);
            }
        }
        IReadOnlyList<KeyValuePair<string, string>>? dependencySources;
        try
        {
            dependencySources = automatic?.Sources(paths, userFiles);
        }
        catch (UpscalerException) when (automatic is not null && automatic.Assets().Any(asset => Newer(chosen, asset.Id)))
        {
            foreach (var asset in automatic.Assets())
            {
                Reject(chosen, asset.Id);
                pinnedOnly.Add(asset.Id);
            }
            paths = await FetchAsync(first, pinnedOnly, chosen, progress, cancel).ConfigureAwait(false);
            dependencySources = automatic.Sources(paths, userFiles);
        }
        if (mod is { Sources.Count: > 0 } && !string.Equals(mod.Target, RelativeTo(mod.GameRoot, target), StringComparison.OrdinalIgnoreCase))
        {
            throw new UpscalerException("mod_moved");
        }
        cancel.ThrowIfCancellationRequested();
        // The mod's settings as the user left them: the old install takes those files away with it.
        var keptSettings = new Dictionary<string, string>(StringComparer.Ordinal);
        foreach (var relative in mod is { Sources.Count: > 0 } && recipe is not null ? recipe.ModSettings.Keys : Enumerable.Empty<string>())
        {
            keptSettings[relative] = SmallText(Path.Combine(target, relative.Replace('/', Path.DirectorySeparatorChar)));
        }
        var optiScalerBefore = previous is not null && previous.Engine == "optiscaler";
        var edited = optiScalerBefore ? previous!.Edited : Array.Empty<KeyValuePair<string, string>>();
        var imageKept = optiScalerBefore && previous!.ImageOverrides.Count > 0 && ReadIni(previous.Target) is { } oldIni
            ? UpscalerSettings.ImageOverrides(previous, oldIni)
            : Array.Empty<KeyValuePair<string, string>>();
        var helixColorBefore = previous?.HelixHudlessBefore;
        var liveHudless = optiScalerBefore && (addonRoute == UpscalerPlanner.HelixFgRoute && recipe?.HelixSrFgUseFinalImage == true
            || helixColorBefore is not null) && ReadIni(previous!.Target) is { } liveIni
            ? IniText.Read(liveIni, UpscalerSettings.DisableHudless) : null;
        var requestedProxy = request.Proxy ?? (recipe?.Proxy is { } named && _catalog.Proxies.Contains(named) ? named : null) ?? DefaultProxy;
        var modSources = mod?.Sources ?? Array.Empty<KeyValuePair<string, string>>();
        var modNames = modSources.Select(pair => pair.Key).ToList();
        if (recipe?.Inject is not null)
        {
            if (modNames.Contains(InjectedName, StringComparer.OrdinalIgnoreCase))
            {
                throw new UpscalerException("mod_conflict");
            }
            requestedProxy = InjectedName;
        }
        if (modNames.Contains(GameFiles.IniName, StringComparer.OrdinalIgnoreCase))
        {
            throw new UpscalerException("mod_conflict");
        }
        var modSettings = modNames.Count > 0 && recipe is not null ? recipe.ModSettings.Keys : Enumerable.Empty<string>();
        var firstPrefix = string.IsNullOrEmpty(effective.ExtraDir) ? "" : effective.ExtraDir + "/";
        var packageNames = OptiScalerSources(paths[releaseAsset.Id], releaseAsset.Generation).Keys
            .Concat(effective.Replace.Keys.Select(name => firstPrefix + name))
            .Concat(effective.Assets.Select(id => firstPrefix + _catalog.Asset(id)!.FileName))
            .Concat(dependencySources?.Select(pair => pair.Key) ?? Enumerable.Empty<string>())
            .Concat(recipe?.Files.Keys ?? Enumerable.Empty<string>()).ToList();
        var rootFiles = firstPrefix.Length > 0 && recipe is not null
            ? recipe.OptiScalerRootFiles.Where(name => packageNames.Contains(firstPrefix + name, StringComparer.Ordinal))
            : Enumerable.Empty<string>();
        SelectProxy(target, requestedProxy, packageNames.Concat(modSettings).Concat(rootFiles), modNames, replacingTarget);

        GameCarry? panelLeft = null;
        if (previous is not null && !moving)
        {
            Uninstall(previous, false, out panelLeft);
            // Files the game replaced since (an update) stayed behind with stale backups: those copies go, the game's stay.
            GameFiles.RecoverOrphan(target, _ => false);
            previousRemoved?.Invoke(panelLeft);
            analysis = analyze();
            target = analysis.Target ?? throw new UpscalerException("no_exe");
        }
        if (analysis.Foreign)
        {
            throw new UpscalerException("foreign");
        }
        if (requireSigned || release is not ("stable" or "nightly"))
        {
            effective = !requireSigned && request.Choice.FrameGen && _gpu == "intel"
                ? SelectRelease(analysis, recipe, build, request.Choice, release, automatic is not null)
                : UpscalerPlanner.ForGame(_catalog, build, Inputs(analysis), _gpu, recipe?.Dependencies ?? Array.Empty<string>(), requireSigned);
        }
        var assets = Needed(effective, addon, recipe, automatic);
        if (assets.Any(asset => !paths.ContainsKey(asset.Id)))
        {
            // The previous install is already out of the game: this fetch finishes the swap.
            paths = await FetchAsync(assets, pinnedOnly, chosen, progress, CancellationToken.None).ConfigureAwait(false);
        }
        var archive = _catalog.Asset(effective.Archive)!;
        var sources = OptiScalerSources(paths[archive.Id], archive.Generation);
        var iniPath = sources[GameFiles.IniName];
        var injector = sources["OptiScaler.dll"];
        var baseIni = File.ReadAllText(iniPath, new UTF8Encoding(false, false));
        sources.Remove(GameFiles.IniName);
        sources.Remove("OptiScaler.dll");
        if (!string.IsNullOrEmpty(effective.Injector))
        {
            injector = paths[effective.Injector!];
        }
        var ordered = automatic is null ? new List<KeyValuePair<string, string>>() : automatic.Sources(paths, userFiles).ToList();
        foreach (var pair in sources)
        {
            Put(ordered, pair.Key, pair.Value);
        }
        var prefix = string.IsNullOrEmpty(effective.ExtraDir) ? "" : effective.ExtraDir + "/";
        foreach (var pair in effective.Replace)
        {
            Put(ordered, prefix + pair.Key, paths[pair.Value]);
        }
        foreach (var id in effective.Assets)
        {
            Put(ordered, prefix + _catalog.Asset(id)!.FileName, paths[id]);
        }
        if (recipe is not null)
        {
            foreach (var pair in recipe.Files)
            {
                Put(ordered, pair.Key, paths[pair.Value]);
            }
            if (recipe.OptiPatcher && OptiPatcher() is { } optiPatcher)
            {
                Put(ordered, prefix + "plugins/OptiPatcher.asi", paths[optiPatcher.Id]);
            }
            foreach (var name in recipe.OptiScalerRootFiles)
            {
                var source = ordered.FirstOrDefault(pair => pair.Key == prefix + name);
                if (prefix.Length > 0 && source.Key is not null && !ordered.Any(pair => pair.Key == name))
                {
                    Put(ordered, name, source.Value);
                }
            }
        }

        IReadOnlyList<KeyValuePair<string, string>> addonSources = (IReadOnlyList<KeyValuePair<string, string>>?)preparedHelix?.Sources ?? (addon is null
            ? Array.Empty<KeyValuePair<string, string>>() : AnrSources(paths[addon.Id], effective.ExtraDir));
        if (preparedHelix is not null)
        {
            EnsureHelixAddonDestinations(target, addonSources);
        }
        foreach (var pair in addonSources)
        {
            Put(ordered, pair.Key, pair.Value);
        }

        var proxy = SelectProxy(target, requestedProxy, ordered.Select(pair => pair.Key).Concat(modSettings), modNames);
        Put(ordered, proxy, injector);
        var owned = new List<string>();
        if (modSources.Count > 0)
        {
            if (modSources.Any(pair => ordered.Any(known => GameManifest.PathComparer.Equals(known.Key, pair.Key))))
            {
                throw new UpscalerException("mod_conflict");
            }
            ordered.InsertRange(0, modSources);
            owned.AddRange(modSources.Select(pair => pair.Key));
        }

        var frameGen = RequestedFrameGen(analysis, recipe, effective, request.Choice, automatic is not null);
        var panel = PanelIni.Compute(_catalog, effective, recipe?.Ini, recipe?.OptiPatcher == true, request.Choice, frameGen,
            previous?.InstalledFgProvider is not null);
        var pickedArchive = chosen.TryGetValue(archive.Id, out var resolvedArchive) ? resolvedArchive : archive;
        panel = PanelIni.Int8ForRelease(panel, _latest?.Version(pickedArchive), pickedArchive.FileName);
        var helixColor = UpscalerSettings.HelixUsesFinalImage(recipe, frameGen, request.Choice.FrameGen);
        if (helixColor || helixColorBefore is not null)
        {
            var currentHudless = liveHudless ?? edited.FirstOrDefault(pair => pair.Key == UpscalerSettings.DisableHudless).Value
                ?? IniText.Read(baseIni, UpscalerSettings.DisableHudless);
            panel = UpscalerSettings.HelixColorOverrides(panel, helixColor, currentHudless, helixColorBefore, out helixColorBefore);
        }
        // Hand edits from the advanced editor survive a repair or a new version; Panel's own keys win over them.
        var carried = UpscalerSettings.CarriedEdits(edited, panel.Select(pair => pair.Key));
        var beforeImage = IniText.Apply(IniText.Apply(baseIni, panel), carried);
        var image = imageKept.Where(pair => IniText.Read(baseIni, pair.Key) is not null).ToList();
        var ini = IniText.Apply(beforeImage, image);
        var receipt = image.Count == 0 ? null : new ImageSettingsReceipt
        {
            Target = Path.Combine(target, GameFiles.IniName),
            Original = image.Select(pair => new KeyValuePair<string, string>(pair.Key, IniText.Read(beforeImage, pair.Key)!)).ToList(),
            Applied = image.ToList(),
        };
        var seeds = Path.Combine(_cache.Root, ".recipe-" + Guid.NewGuid().ToString("N"));
        GameManifest manifest;
        try
        {
            if (automatic is not null && automatic.Configuration.Count > 0)
            {
                Directory.CreateDirectory(seeds);
                foreach (var pair in automatic.ConfiguredSources(target, seeds))
                {
                    Put(ordered, pair.Key, pair.Value);
                }
            }
            if (recipe is not null && (recipe.Files.Values.Contains(ReframeworkConfig.Asset) || automatic?.PlacedFiles.Any(name => string.Equals(name, "dinput8.dll", StringComparison.OrdinalIgnoreCase)) == true))
            {
                Put(ordered, ReframeworkConfig.FileName, SeedReframework(target, seeds, recipe, request.Choice));
            }
            foreach (var settings in modSources.Count > 0 && recipe is not null ? recipe.ModSettings : new Dictionary<string, IReadOnlyDictionary<string, string>>())
            {
                var text = keptSettings.TryGetValue(settings.Key, out var kept) && kept.Length > 0
                    ? kept
                    : SmallText(Path.Combine(target, settings.Key.Replace('/', Path.DirectorySeparatorChar)));
                var seed = Path.Combine(seeds, "mod-settings", settings.Key.Replace('/', Path.DirectorySeparatorChar));
                Directory.CreateDirectory(Path.GetDirectoryName(seed)!);
                File.WriteAllText(seed, IniText.Apply(text, settings.Value), new UTF8Encoding(false));
                Put(ordered, settings.Key, seed);
                owned.Add(settings.Key);
            }
            manifest = GameFiles.Apply(target, ordered, ini, protect: recipe?.ProtectDlls == true,
                configuration: automatic?.Configuration, owned: owned, carry: panelLeft ?? carriedIn?.Invoke(target));
        }
        finally
        {
            try
            {
                if (Directory.Exists(seeds))
                {
                    Directory.Delete(seeds, true);
                }
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException)
            {
            }
        }
        return new InstalledUpscaler
        {
            Build = effective.Id,
            Archive = effective.Archive,
            Proxy = proxy,
            Target = target,
            PreviousTarget = moving ? previous!.Target : null,
            Exe = analysis.Exe,
            Options = Clean(request.Choice, release),
            FrameGenRoute = frameGen?.Route,
            Anr = addonRoute == "anr",
            FgProvider = addonRoute,
            HelixHudlessBefore = helixColorBefore,
            AntiCheatAccepted = analysis.AntiCheat && request.ConfirmAntiCheat,
            Args = recipe?.Args ?? Array.Empty<string>(),
            Managed = panel.Select(pair => pair.Key).OrderBy(key => key, StringComparer.Ordinal).ToList(),
            Components = assets.Select(asset => new KeyValuePair<string, string>(asset.Id, chosen.TryGetValue(asset.Id, out var picked) ? picked.Sha256 : asset.Sha256)).ToList(),
            Origins = Origins(assets, chosen, pinnedOnly),
            GameConfig = moving ? previous!.GameConfig : recipe is { GameConfig.Count: > 0 } ? GameConfigFiles.Carry(previous?.GameConfig, GameConfigFiles.Apply(_profile, recipe.GameConfig, _documents)).ToList() : Array.Empty<GameConfigRecord>(),
            Files = manifest.Files.Count,
            Mod = mod is { Sources.Count: > 0 } ? new KeyValuePair<string, string>(mod.Filename, mod.Id) : null,
            Edited = carried,
            ImageOverrides = image,
            ImageReceipt = receipt,
        };
    }

    /// <summary>Takes an install out; returns the files kept because the game replaced them since.</summary>
    public static IReadOnlyList<string> Uninstall(InstalledUpscaler install, bool final = false) => Uninstall(install, final, out _);

    public static IReadOnlyList<string> Uninstall(InstalledUpscaler install, bool final, out GameCarry? carry)
    {
        var kept = GameFiles.Remove(install.Target, final, out carry);
        // Settings go back only once the files are out: a refused removal leaves both as they were.
        if (GameFiles.ReadManifest(install.Target) is null)
        {
            GameConfigFiles.Restore(install.GameConfig);
        }
        return kept;
    }

    /// <summary>REFramework's config with its menu closed (and its upscaler on Panel's quality), written beside the game's own.</summary>
    private static string SeedReframework(string target, string seeds, ResolvedRecipe recipe, UpscalerChoice choice)
    {
        var existing = Path.Combine(target, ReframeworkConfig.FileName);
        var current = "";
        try
        {
            var info = new FileInfo(existing);
            if (info.Exists && (info.Attributes & FileAttributes.ReparsePoint) == 0 && info.Length < ReframeworkConfig.MaximumBytes)
            {
                current = File.ReadAllText(existing, new UTF8Encoding(false, false));
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
        }
        var values = ReframeworkConfig.Closed.Select(pair => new KeyValuePair<string, string?>(pair.Key, pair.Value)).ToList();
        if (recipe.ReframeworkUpscaler)
        {
            values.AddRange(ReframeworkConfig.Upscaler(choice.Quality));
        }
        Directory.CreateDirectory(seeds);
        var seed = Path.Combine(seeds, ReframeworkConfig.FileName);
        File.WriteAllText(seed, ReframeworkConfig.WithKeys(current, values), new UTF8Encoding(false));
        return seed;
    }

    private static string SmallText(string path)
    {
        try
        {
            var info = new FileInfo(path);
            return info.Exists && (info.Attributes & FileAttributes.ReparsePoint) == 0 && info.Length < ReframeworkConfig.MaximumBytes
                ? File.ReadAllText(path, new UTF8Encoding(false, false))
                : "";
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            return "";
        }
    }

    private static string RelativeTo(string root, string folder)
    {
        var separators = new[] { Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar };
        var full = Path.GetFullPath(folder).TrimEnd(separators);
        var start = Path.GetFullPath(root).TrimEnd(separators);
        return full.Length > start.Length && full.StartsWith(start, StringComparison.OrdinalIgnoreCase)
            ? full.Substring(start.Length + 1).Replace(Path.DirectorySeparatorChar, '/')
            : "";
    }

    private static string? ReadIni(string target)
    {
        try
        {
            var info = new FileInfo(Path.Combine(target, GameFiles.IniName));
            return info.Exists && (info.Attributes & FileAttributes.ReparsePoint) == 0 && info.Length <= ImageSettings.MaximumBytes
                ? File.ReadAllText(info.FullName, new UTF8Encoding(false, false))
                : null;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            return null;
        }
    }

    private UpscalerAsset? OptiPatcher() =>
        _catalog.Archives.TryGetValue("optipatcher", out var id) ? _catalog.Asset(id) : null;

    public string? ReleaseForInstall(GameAnalysis analysis, ResolvedRecipe? recipe, UpscalerBuild build, UpscalerChoice choice,
        InstalledUpscaler? previous, bool dependenciesReady)
    {
        var requested = UpscalerPlanner.CleanOptiScalerRelease(choice.OptiScalerRelease);
        var inherited = UpscalerPlanner.CleanOptiScalerRelease(previous?.Options.OptiScalerRelease);
        if (requested is not null || inherited is null)
        {
            return requested;
        }
        if (previous?.Build != build.Id || (choice.FrameGen && UpscalerPlanner.IsFrameGenAddon(choice.FrameGenRoute)))
        {
            return "recommended";
        }

        var recommended = UpscalerPlanner.ForGame(_catalog, build, Inputs(analysis), _gpu,
            recipe?.Dependencies ?? Array.Empty<string>(), UpscalerPlanner.RequiresSigned(analysis, recipe));
        return _catalog.Asset(recommended.Archive)!.Generation < 10 && !RequiresXeFgV10(analysis, recipe, recommended, choice, dependenciesReady)
            ? inherited : "recommended";
    }

    private bool RequiresXeFgV10(GameAnalysis analysis, ResolvedRecipe? recipe, UpscalerBuild build, UpscalerChoice choice, bool dependenciesReady)
    {
        if (!choice.FrameGen || _gpu != "intel")
        {
            return false;
        }
        var plan = FrameGenSolution(analysis, recipe, build, choice.FrameGenRoute, dependenciesReady, installedGeneration: 10);
        var route = SolutionPlan.RequestedFrameGen(plan, true, choice.FrameGenRoute)?.Selected;
        return route?.Input == "xefg" || (route?.Output == "xefg" && _arcMfg && choice.FrameGenMultiplier is 2 or 3 or 4);
    }

    public UpscalerBuild SelectRelease(GameAnalysis analysis, ResolvedRecipe? recipe, UpscalerBuild build, UpscalerChoice choice,
        string? release, bool dependenciesReady)
    {
        var signed = UpscalerPlanner.RequiresSigned(analysis, recipe);
        var inputs = Inputs(analysis);
        var dependencies = recipe?.Dependencies ?? Array.Empty<string>();
        var effective = UpscalerPlanner.ForInstall(_catalog, build, inputs, _gpu, dependencies, signed, release);
        if (choice.FrameGen && UpscalerPlanner.IsFrameGenAddon(choice.FrameGenRoute))
        {
            if (signed || release == "stable")
            {
                throw new UpscalerException("optiscaler_release_unsupported");
            }
            var helix = choice.FrameGenRoute == UpscalerPlanner.HelixFgRoute;
            if (!UpscalerPlanner.AnrCapable(_catalog, release == "nightly" ? effective : build, _gpu)
                || (helix && !UpscalerPlanner.AnrCapable(_catalog, effective, _gpu)))
            {
                throw new UpscalerException(helix ? "helixsr_fg_build" : "anr_build");
            }
        }
        if (RequiresXeFgV10(analysis, recipe, effective, choice, dependenciesReady))
        {
            if (signed || release == "stable")
            {
                throw new UpscalerException("optiscaler_release_unsupported");
            }
            if (release is (null or "recommended") && _catalog.Asset(effective.Archive)!.Generation < 10)
            {
                effective = UpscalerPlanner.ForInstall(_catalog, build, inputs, _gpu, dependencies, optiScalerRelease: "nightly");
            }
        }
        RequestedFrameGen(analysis, recipe, effective, choice, dependenciesReady);
        return effective;
    }

    /// <summary>The frame generation route this game can take for the choice; <c>fg_route_unavailable</c> when it asks for one it cannot.</summary>
    public FrameGenPlan? RequestedFrameGen(GameAnalysis analysis, ResolvedRecipe? recipe, UpscalerBuild effective, UpscalerChoice choice,
        bool dependenciesReady, int? installedGeneration = null)
    {
        var plan = FrameGenSolution(analysis, recipe, effective, choice.FrameGenRoute, dependenciesReady, installedGeneration);
        var requested = SolutionPlan.RequestedFrameGen(plan, choice.FrameGen, choice.FrameGenRoute);
        if (choice.FrameGen && requested is null)
        {
            throw new UpscalerException("fg_route_unavailable");
        }
        if (choice.FrameGenMultiplier is { } multiplier
            && (multiplier is not (2 or 3 or 4) || !_arcMfg || requested?.Selected.Output != "xefg"))
        {
            throw new UpscalerException("xemfg_unavailable");
        }
        return requested;
    }

    public SolutionPlanResult FrameGenSolution(GameAnalysis analysis, ResolvedRecipe? recipe, UpscalerBuild effective, string? route = null,
        bool dependenciesReady = false, int? installedGeneration = null)
    {
        var generation = installedGeneration ?? _catalog.Asset(effective.Archive)!.Generation;
        return SolutionPlan.Resolve(_catalog, _gpu, new PlanAnalysis { Apis = analysis.Apis, Inputs = Inputs(analysis), Streamline = analysis.Streamline },
            recipe is null ? null : new PlanRecipe
            {
                Args = recipe.Args,
                EffectiveApi = recipe.EffectiveApi,
                QualityOwner = recipe.QualityOwner,
                RecommendedInput = recipe.RecommendedInput,
                Dependencies = recipe.Dependencies,
                OptiScalerFrameGen = recipe.OptiScalerFrameGeneration,
            },
            generation, effective.Engine, route, dependenciesReady);
    }

    private IReadOnlyList<UpscalerAsset> Needed(UpscalerBuild build, UpscalerAsset? addOn, ResolvedRecipe? recipe, AutomaticRecipe? automatic)
    {
        var assets = UpscalerPlanner.BuildAssets(_catalog, build).ToList();
        foreach (var id in recipe?.Files.Values.Distinct(StringComparer.Ordinal) ?? Enumerable.Empty<string>())
        {
            var asset = _catalog.Asset(id) ?? throw new UpscalerException("recipe_unsupported", "unknown recipe asset " + id);
            if (!assets.Contains(asset))
            {
                assets.Add(asset);
            }
        }
        if (recipe?.OptiPatcher == true && OptiPatcher() is { } optiPatcher && !assets.Contains(optiPatcher))
        {
            assets.Add(optiPatcher);
        }
        if (addOn is not null && !assets.Contains(addOn))
        {
            assets.Add(addOn);
        }
        foreach (var asset in automatic?.Assets() ?? Array.Empty<UpscalerAsset>())
        {
            if (assets.All(known => known.Id != asset.Id))
            {
                assets.Add(asset);
            }
        }
        return assets;
    }

    private IReadOnlyList<KeyValuePair<string, string>> AnrSources(string unpacked, string extraDir)
    {
        var prefix = extraDir.Length > 0 ? extraDir + "/" : "";
        var root = Path.Combine(unpacked, _catalog.AnrProvider);
        if (!File.Exists(Path.Combine(root, "dlssg", "nvngx_dlssg.dll")))
        {
            throw new UpscalerException("anr_layout");
        }
        return Directory.EnumerateFiles(root, "*", SearchOption.AllDirectories)
            .OrderBy(path => path, StringComparer.Ordinal)
            .Select(path => new KeyValuePair<string, string>(
                prefix + "custom/" + _catalog.AnrProvider + "/" + path.Substring(root.Length + 1).Replace(Path.DirectorySeparatorChar, '/'), path))
            .ToList();
    }

    private static PreparedHelixAddon PrepareHelixAddon(string path, string extraDir)
    {
        var prepared = new PreparedHelixAddon();
        try
        {
            Directory.CreateDirectory(prepared.DirectoryPath);
            using var zip = ZipFile.OpenRead(path);
            var relative = "custom/" + UpscalerPlanner.HelixFgProvider + "/dlssg/";
            var prefix = extraDir.Length > 0 ? extraDir + "/" : "";
            var input = Path.GetFileNameWithoutExtension(path) + "/helixsr-scaler/OptiScaler/" + relative;
            foreach (var (name, maximumBytes) in new[] { ("nvngx_dlssg.dll", 16 * 1024 * 1024), ("helixsr.ini", 64 * 1024) })
            {
                var entries = zip.Entries.Where(entry => entry.FullName == input + name).ToArray();
                if (entries.Length != 1 || entries[0].Length <= 0 || entries[0].Length > maximumBytes)
                {
                    throw new UpscalerException("helixsr_fg_layout");
                }
                var destination = Path.Combine(prepared.DirectoryPath, name);
                using (var source = entries[0].Open())
                using (var extracted = new FileStream(destination, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                {
                    source.CopyTo(extracted);
                }
                if (name == "helixsr.ini")
                {
                    var text = File.ReadAllText(destination, new UTF8Encoding(false, false));
                    File.WriteAllText(destination, IniText.Apply(text, new[]
                    {
                        new KeyValuePair<string, string>("DlssFrameGeneration.MaxGeneratedFrames", "1"),
                    }), new UTF8Encoding(false));
                }
                prepared.Sources.Add(new KeyValuePair<string, string>(prefix + relative + name, destination));
            }
            return prepared;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidDataException or UpscalerException)
        {
            prepared.Dispose();
            throw new UpscalerException("helixsr_fg_layout");
        }
    }

    private sealed class PreparedHelixAddon : IDisposable
    {
        public string DirectoryPath { get; } = Path.Combine(Path.GetTempPath(), "pdc-helix-fg-" + Guid.NewGuid().ToString("N"));

        public List<KeyValuePair<string, string>> Sources { get; } = new();

        public void Dispose()
        {
            try
            {
                Directory.Delete(DirectoryPath, true);
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException)
            {
            }
        }
    }

    private static void EnsureHelixAddonDestinations(string target, IReadOnlyList<KeyValuePair<string, string>> sources)
    {
        var manifest = GameFiles.ReadManifest(target);
        foreach (var pair in sources)
        {
            var destination = Path.Combine(target, pair.Key.Replace('/', Path.DirectorySeparatorChar));
            if (Directory.Exists(destination) || IsLink(destination)
                || (File.Exists(destination) && (manifest?.Hash(pair.Key) is not { } expected || GameFiles.Sha256(destination) != expected)))
            {
                throw new UpscalerException("helixsr_fg_conflict");
            }
        }
    }

    private async Task<Dictionary<string, string>> FetchAsync(IReadOnlyList<UpscalerAsset> assets, ISet<string> pinnedOnly, IDictionary<string, UpscalerAsset> chosen,
        IProgress<long>? progress, CancellationToken cancel, Action<long, bool>? plan = null)
    {
        var paths = new Dictionary<string, string>(StringComparer.Ordinal);
        var offset = 0L;
        if (plan is not null)
        {
            var resolved = new List<UpscalerAsset>();
            foreach (var asset in assets)
            {
                resolved.Add(await LatestAssets.ResolveAsync(_latest, asset, pinnedOnly.Contains(asset.Id), cancel).ConfigureAwait(false));
            }

            plan(resolved.GroupBy(asset => asset.Sha256, StringComparer.Ordinal).Sum(group => group.Last().Size), resolved.Any(asset => !_cache.Ready(asset)));
        }
        foreach (var asset in assets)
        {
            var start = offset;
            var step = progress is null ? null : new Progress<long>(done => progress.Report(start + done));
            var (path, picked) = await LatestAssets.EnsureAsync(_cache, _latest, asset, pinnedOnly.Contains(asset.Id), step, cancel).ConfigureAwait(false);
            paths[asset.Id] = path;
            chosen[asset.Id] = picked;
            offset += picked.Size;
        }
        return paths;
    }

    private Dictionary<string, ComponentOrigin> Origins(IEnumerable<UpscalerAsset> assets, IDictionary<string, UpscalerAsset> chosen, ISet<string> pinnedOnly)
    {
        var origins = new Dictionary<string, ComponentOrigin>(StringComparer.Ordinal);
        foreach (var asset in assets)
        {
            if (_latest is null || !_latest.Tracked(asset))
            {
                continue;
            }

            var version = chosen.TryGetValue(asset.Id, out var picked) && picked.Sha256 != asset.Sha256 ? _latest.Version(picked) : null;
            origins[asset.Id] = version is not null
                ? new ComponentOrigin("latest", version, null)
                : new ComponentOrigin("pinned", null, pinnedOnly.Contains(asset.Id) ? "layout" : "unresolved");
        }

        return origins;
    }

    internal static bool IsProtectedProxy(string name) =>
        GraphicsProxies.Contains(name, StringComparer.OrdinalIgnoreCase) || AlternateProxies.Contains(name, StringComparer.OrdinalIgnoreCase);

    private string SelectProxy(string target, string requested, IEnumerable<string> package, IReadOnlyList<string> mods,
        bool replacing = false)
    {
        var comparer = StringComparer.OrdinalIgnoreCase;
        var payload = new HashSet<string>(package.Concat(mods), comparer);
        var manifest = replacing ? GameFiles.ReadManifest(target) : null;
        // Removing the previous install can uncover the game's original DLL.
        var occupied = new HashSet<string>(manifest?.Backups ?? Enumerable.Empty<string>(), comparer);
        var candidates = new HashSet<string>(_catalog.Proxies.Concat(GraphicsProxies), comparer) { InjectedName };
        foreach (var path in Directory.EnumerateFileSystemEntries(target))
        {
            var name = Path.GetFileName(path);
            if (!candidates.Contains(name) || occupied.Contains(name))
            {
                continue;
            }
            var hash = manifest is { Incomplete: false } ? manifest.Hash(name) : null;
            try
            {
                if (hash is not null && (File.GetAttributes(path) & (FileAttributes.Directory | FileAttributes.ReparsePoint)) == 0
                    && GameFiles.Sha256(path) == hash)
                {
                    continue;
                }
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException)
            {
            }
            occupied.Add(name);
        }

        var graphicsOccupied = GraphicsProxies.Where(occupied.Contains).ToList();
        var conflicts = graphicsOccupied.Where(payload.Contains).ToList();
        if (conflicts.Count > 0)
        {
            throw new UpscalerException("dll_conflict", string.Join(", ", conflicts));
        }
        if (requested == InjectedName)
        {
            return !occupied.Contains(requested) ? requested : throw new UpscalerException("dll_conflict", requested);
        }
        bool Free(string name) => !occupied.Contains(name) && !payload.Contains(name);
        var alternateRequested = AlternateProxies.Contains(requested, comparer);
        if (alternateRequested && Free(requested))
        {
            return requested;
        }
        if (graphicsOccupied.Count > 0 || occupied.Contains(requested) || alternateRequested)
        {
            return AlternateProxies.FirstOrDefault(Free) ?? throw new UpscalerException("dll_conflict", string.Join(", ", AlternateProxies));
        }
        return !mods.Contains(requested, comparer) ? requested
            : _catalog.Proxies.FirstOrDefault(name => name != "d3d12.dll" && Free(name)) ?? throw new UpscalerException("mod_conflict");
    }

    private static Dictionary<string, string> OptiScalerSources(string unpacked, int generation)
    {
        var sources = OptiScalerRelease.Sources(unpacked, generation);
        if (!sources.ContainsKey(GameFiles.IniName) || !sources.ContainsKey("OptiScaler.dll"))
        {
            throw new UpscalerException("unpack_failed", "release without OptiScaler.dll or OptiScaler.ini");
        }
        return sources;
    }

    private void Reject(IDictionary<string, UpscalerAsset> chosen, string id)
    {
        if (Newer(chosen, id))
        {
            _latest?.Reject(chosen[id].Sha256);
        }
    }

    private bool Newer(IDictionary<string, UpscalerAsset> chosen, string id) =>
        chosen.TryGetValue(id, out var picked) && _catalog.Asset(id) is { } pinned && picked.Sha256 != pinned.Sha256;

    private UpscalerChoice Clean(UpscalerChoice choice, string? release) => new()
    {
        Quality = choice.Quality is not null && _catalog.QualityRatios.ContainsKey(choice.Quality) ? choice.Quality : null,
        Sharpness = choice.Sharpness is not null && _catalog.Sharpness.ContainsKey(choice.Sharpness) ? choice.Sharpness : null,
        FrameGen = choice.FrameGen,
        FrameGenRoute = choice.FrameGenRoute is "game" or "optiscaler" or "anr" or UpscalerPlanner.HelixFgRoute ? choice.FrameGenRoute : null,
        FrameGenMultiplier = choice.FrameGenMultiplier,
        Model = string.IsNullOrEmpty(choice.Model) ? null : choice.Model,
        OptiScalerRelease = release,
    };

    private static IReadOnlyDictionary<string, IReadOnlyList<string>> Inputs(GameAnalysis analysis) =>
        analysis.Inputs.ToDictionary(pair => pair.Key, pair => pair.Value, StringComparer.Ordinal);
}
