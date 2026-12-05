namespace PanelDeControl.Core.Upscalers;

/// <summary>One frame generation path: what OptiScaler reads (<c>FGInput</c>) and what it produces (<c>FGOutput</c>).</summary>
public sealed class FrameGenRoute
{
    public FrameGenRoute(string input, string output, bool followsGame, string source, bool experimental, string? provider = null)
    {
        Provider = provider;
        Input = input;
        Output = output;
        FollowsGame = followsGame;
        Source = source;
        Experimental = experimental;
    }

    public string Input { get; }

    public string Output { get; }

    public bool FollowsGame { get; }

    /// <summary><c>game</c> for the game's own generator, <c>optiscaler</c> for OptiFG.</summary>
    public string Source { get; }

    public bool Experimental { get; }

    /// <summary>The DLSS-G replacement OptiScaler loads for this route (ANR), or null.</summary>
    public string? Provider { get; }
}

/// <summary>The chosen route plus every route the game offers, in the order the Linux backend lists them.</summary>
public sealed class FrameGenPlan
{
    public FrameGenPlan(string route, IReadOnlyList<KeyValuePair<string, FrameGenRoute>> routes)
    {
        Route = route;
        Routes = routes;
        Selected = routes.First(pair => pair.Key == route).Value;
    }

    public string Route { get; }

    public FrameGenRoute Selected { get; }

    public IReadOnlyList<KeyValuePair<string, FrameGenRoute>> Routes { get; }

    public bool Has(string? route) => route is not null && Routes.Any(pair => pair.Key == route);
}

public sealed class BuildDescription
{
    internal BuildDescription()
    {
    }

    public string Id { get; internal set; } = "";
    public string Family { get; internal set; } = "";
    public string Version { get; internal set; } = "";
    public long Image { get; internal set; }
    public long Cost { get; internal set; }
    public bool Available { get; internal set; }
    public string Channel { get; internal set; } = "";
    public bool Supported { get; internal set; }
    public long DownloadBytes { get; internal set; }
    public IReadOnlyList<string> Models { get; internal set; } = Array.Empty<string>();
    public IReadOnlyList<string> DllNames { get; internal set; } = Array.Empty<string>();
    public IReadOnlyList<string> DllLegacyNames { get; internal set; } = Array.Empty<string>();
    public string Engine { get; internal set; } = "";
    public string? Way { get; internal set; }
    public string? MayFallback { get; internal set; }
    public bool Anr { get; internal set; }
}

/// <summary>
/// Which build a GPU gets, how a game reshapes it and which frame generation it can use: the same decisions as
/// <c>py_modules/upscalers/catalog.py</c>, checked against <c>shared/fixtures/upscalers/plan_parity.json</c>.
/// </summary>
public static class UpscalerPlanner
{
    // Device rules the Linux backend keeps in code next to the catalog.
    private static readonly HashSet<string> RdnaThreeIgpuDevices = new(StringComparer.Ordinal) { "rog_ally", "rog_ally_x", "legion_go", "legion_go_s" };
    private static readonly HashSet<string> SteamDecks = new(StringComparer.Ordinal) { "steam_deck_lcd", "steam_deck_oled" };
    // AMD's FP8 SDK providers ship their own FSR 3.1.6 and use it when the GPU can't run FP8 FSR 4.
    private static readonly HashSet<string> Fp8Sdk = new(StringComparer.Ordinal) { "fsr-4.1.2-dll", "fsr-4.1.1-dll" };
    private static readonly HashSet<string> DgpuCyboman = new(StringComparer.Ordinal) { "fsr-4.1.2-lite-dgpu-dll", "fsr-4.1.2-lite-dgpu-lossy-dll" };
    // Builds a game that only takes signed code may also run on these GPUs.
    private static readonly Dictionary<string, string[]> SignedOnlyGpus = new(StringComparer.Ordinal) { ["fsr-4.1.1"] = new[] { "rdna2" } };

    /// <summary>
    /// The build to recommend: a recipe's pick, else the GPU's default; signed ones when the game's protection asks for
    /// them (or merely likes them), and never one that already closed this game early.
    /// </summary>
    public static string PreferredBuild(BuildCatalog catalog, string gpu, string? recommendedBuild, string device = "",
        bool requireSigned = false, bool preferSigned = false, IReadOnlyCollection<string>? failed = null)
    {
        failed ??= Array.Empty<string>();
        bool Signed(UpscalerBuild build) => BuildSigned(catalog, SignedBuild(catalog, build, requireSigned));
        bool Usable(UpscalerBuild? build) => build is { Available: true } && !failed.Contains(build.Id)
            && BuildSupported(build, gpu, device, requireSigned) && (!requireSigned || Signed(build));

        var fallback = catalog.Preferred.TryGetValue(gpu, out var preferred) ? preferred : "fsr-3.1";
        var chosen = new[] { recommendedBuild is null ? null : catalog.Build(recommendedBuild), catalog.Build(fallback) }
            .Where(Usable).Select(build => build!).ToList();
        var pool = catalog.Builds.Where(build => build.Engine == "optiscaler" && Usable(build)).ToList();
        var family = catalog.Build(fallback)?.Family ?? "";

        string Best(IEnumerable<UpscalerBuild> builds)
        {
            UpscalerBuild? best = null;
            (bool, bool, long, long) bestKey = default;
            foreach (var build in builds)
            {
                var key = (requireSigned && Signed(build), build.Family == family, build.Image, -build.Cost);
                if (best is null || Compare(key, bestKey) > 0)
                {
                    (best, bestKey) = (build, key);
                }
            }
            return best!.Id;
        }

        if (preferSigned && chosen.Count > 0)
        {
            var top = chosen[0];
            var peers = chosen.Concat(pool).Where(build => build.Family == top.Family && build.Image == top.Image && Signed(build)).ToList();
            if (peers.Count > 0 && !Signed(top))
            {
                return Best(peers);
            }
        }
        if (chosen.Count > 0)
        {
            return chosen[0].Id;
        }
        if ((requireSigned || failed.Count > 0) && pool.Count > 0)
        {
            return Best(pool);
        }
        return requireSigned ? "" : fallback;
    }

    private static int Compare((bool, bool, long, long) left, (bool, bool, long, long) right)
    {
        var order = left.Item1.CompareTo(right.Item1);
        order = order != 0 ? order : left.Item2.CompareTo(right.Item2);
        order = order != 0 ? order : left.Item3.CompareTo(right.Item3);
        return order != 0 ? order : left.Item4.CompareTo(right.Item4);
    }

    /// <summary>Whether every binary the build writes into the game is signed: engines that write nothing qualify.</summary>
    public static bool BuildSigned(BuildCatalog catalog, UpscalerBuild build)
    {
        if (build.Engine == "proton")
        {
            return true;
        }
        if (build.Engine != "optiscaler")
        {
            return false;
        }
        var ids = new[] { build.Archive }.Concat(build.Assets).Concat(build.Replace.Values)
            .Concat(build.Injector is { Length: > 0 } injector ? new[] { injector } : Array.Empty<string>());
        return ids.All(id => catalog.Asset(id)?.Signed == true);
    }

    public static bool BuildSupported(UpscalerBuild build, string gpu, string device = "", bool requireSigned = false)
    {
        if (requireSigned && SignedOnlyGpus.TryGetValue(build.Id, out var signedGpus) && signedGpus.Contains(gpu))
        {
            return true;
        }
        if (DgpuCyboman.Contains(build.Id))
        {
            return gpu == "rdna3" && device == "steam_machine";
        }
        if (build.Id == "fsr-4.1.2-lite-igpu-dll")
        {
            return gpu == "rdna3" && RdnaThreeIgpuDevices.Contains(device);
        }
        if (build.Id == "fsr-4.1.2-dll" && SteamDecks.Contains(device))
        {
            return false;
        }
        return build.Gpus.Contains(gpu);
    }

    public static string? MayFallback(UpscalerBuild build, string gpu) => Fp8Sdk.Contains(build.Id) && gpu != "rdna4" ? "3.1.6" : null;

    public static IReadOnlyList<UpscalerAsset> BuildAssets(BuildCatalog catalog, UpscalerBuild build)
    {
        IEnumerable<string> ids = build.Engine switch
        {
            "dll" => build.Assets.Concat(build.Replace.Values).Concat(build.LegacyReplace.Values),
            "helixsr" => new[] { build.Archive },
            "proton" => Array.Empty<string>(),
            _ => new[] { build.Archive }.Concat(build.Assets).Concat(build.Replace.Values)
                .Concat(build.Injector is { Length: > 0 } injector ? new[] { injector } : Array.Empty<string>()),
        };
        return ids.Distinct(StringComparer.Ordinal).Select(id => catalog.Asset(id)!).ToList();
    }

    public static IReadOnlyList<BuildDescription> Describe(BuildCatalog catalog, string gpu, string device = "", bool requireSigned = false,
        IReadOnlyCollection<string>? recipeDependencies = null)
    {
        var inputs = new Dictionary<string, IReadOnlyList<string>>();
        var dependencies = recipeDependencies ?? Array.Empty<string>();
        return catalog.Builds.Select(build =>
        {
            var effective = ForGame(catalog, build, inputs, gpu, dependencies, requireSigned);
            return new BuildDescription
            {
                Id = build.Id,
                Family = build.Family,
                Version = effective.Version,
                Image = build.Image,
                Cost = build.Cost,
                Available = build.Available,
                Channel = build.Channel,
                Supported = BuildSupported(build, gpu, device, requireSigned),
                DownloadBytes = build.Available
                    ? BuildAssets(catalog, effective).GroupBy(asset => asset.Sha256, StringComparer.Ordinal).Sum(group => group.Last().Size)
                    : 0,
                Models = build.Models.Select(model => model.Id).ToList(),
                DllNames = build.Engine == "dll" ? build.Replace.Keys.ToList() : new List<string>(),
                DllLegacyNames = build.Engine == "dll" ? build.LegacyReplace.Keys.ToList() : new List<string>(),
                Engine = build.Engine,
                Way = build.Way.Length > 0 ? build.Way : null,
                MayFallback = MayFallback(build, gpu),
                Anr = AnrCapable(catalog, build, gpu),
            };
        }).ToList();
    }

    /// <summary>
    /// Whether a DLL-mode build has a replacement for every FidelityFX library the game ships (Linux's
    /// <c>supportsDllTargets</c>): the selector only offers those.
    /// </summary>
    public static bool SupportsDllTargets(UpscalerBuild build, IReadOnlyList<string> targets)
    {
        const string provider = "amd_fidelityfx_upscaler_dx12.dll";
        const string loader = "amd_fidelityfx_loader_dx12.dll";
        var files = build.Replace.Keys.ToList();
        if (targets.Count == 0 || !files.Contains(provider))
        {
            return false;
        }
        var legacyFiles = new HashSet<string>(files.Concat(build.LegacyReplace.Keys), StringComparer.Ordinal);
        var entries = targets.Select(path =>
        {
            var separator = path.LastIndexOf('/');
            return (Directory: path.Substring(0, separator + 1), Name: path.Substring(separator + 1).ToLowerInvariant());
        }).ToList();
        var providerDirectories = new HashSet<string>(
            entries.Where(entry => entry.Name is provider or "amd_fidelityfx_dx12.dll").Select(entry => entry.Directory), StringComparer.Ordinal);
        return entries.All(entry => entry.Name switch
        {
            "amd_fidelityfx_dx12.dll" => legacyFiles.Contains(loader) && legacyFiles.Contains("amd_fidelityfx_framegeneration_dx12.dll"),
            loader => files.Contains(loader) || providerDirectories.Contains(entry.Directory),
            _ => files.Contains(entry.Name),
        });
    }

    public const string HelixFgRoute = "helixsr-fg";
    public const string HelixFgProvider = "HelixSR-FG";

    public static bool IsFrameGenAddon(string? route) => route is "anr" or HelixFgRoute;

    public static bool AnrCapable(BuildCatalog catalog, UpscalerBuild? build, string gpu) =>
        build is { Engine: "optiscaler", Available: true } && catalog.AnrBuilds.ContainsKey(gpu) && build.Gpus.Contains(gpu)
        && (catalog.Asset(build.Archive)?.Generation ?? 0) >= 10;

    /// <summary>The build ANR FG goes in with when the game isn't already on OptiScaler 10.</summary>
    public static string? AnrBuild(BuildCatalog catalog, string gpu) =>
        catalog.AnrBuilds.TryGetValue(gpu, out var name) && AnrCapable(catalog, catalog.Build(name), gpu) ? name : null;

    public static IReadOnlyDictionary<string, string> ModelOverrides(UpscalerBuild? build, string? model)
    {
        if (build is null || build.Models.Count == 0)
        {
            return new Dictionary<string, string>();
        }
        var chosen = build.Models.FirstOrDefault(entry => entry.Id == model) ?? build.Models[0];
        return new Dictionary<string, string>(chosen.Ini.ToDictionary(pair => pair.Key, pair => pair.Value), StringComparer.Ordinal);
    }

    private const string Fsr411Provider = "amdxcffx64-4.1.1";

    public static UpscalerBuild ForInstall(BuildCatalog catalog, UpscalerBuild build, IReadOnlyDictionary<string, IReadOnlyList<string>> inputs,
        string gpu, IReadOnlyCollection<string> recipeDependencies, bool requireSigned = false, string? optiScalerRelease = null)
    {
        if (build.Engine != "optiscaler")
        {
            return build;
        }
        if (requireSigned)
        {
            if (catalog.Asset(build.Archive)?.Generation >= 10 || (build.Id == "fsr-4.1.1"
                && recipeDependencies.Any(dependency => dependency.StartsWith("luma-", StringComparison.Ordinal))))
            {
                throw new UpscalerException("optiscaler_release_unsupported");
            }
            return ForGame(catalog, build, inputs, gpu, recipeDependencies, requireSigned);
        }
        var effective = ForGame(catalog, build, inputs, gpu, recipeDependencies);

        var generation = catalog.Asset(effective.Archive)!.Generation;
        if (optiScalerRelease == "stable" && generation >= 10)
        {
            throw new UpscalerException("optiscaler_release_unsupported");
        }
        if (optiScalerRelease != "nightly")
        {
            return effective;
        }

        var ini = effective.Ini.Where(pair => pair.Key is not ("FSR.Fsr4Update" or "FSR.Fsr4ForceEnableInt8"))
            .ToDictionary(pair => pair.Key, pair => pair.Value switch
            {
                "fsr31" when pair.Key is "Upscalers.Dx12Upscaler" or "Upscalers.VulkanUpscaler" => "ffx",
                "fsr31_12" when pair.Key.StartsWith("Upscalers.", StringComparison.Ordinal) => "ffx_12",
                _ => pair.Value,
            }, StringComparer.Ordinal);
        if (effective.Id == "fsr-3.1" && !ini.ContainsKey("FSR.Fsr4GpuSupport"))
        {
            ini["FSR.UpscalerIndex"] = "1";
        }
        else if (effective.Id is "fsr-4.1.1" or "fsr-4.0.2c")
        {
            ini["FSR.UpscalerIndex"] = "0";
            if (effective.Id == "fsr-4.1.1" && gpu == "rdna4")
            {
                ini.Remove("FSR.Fsr4GpuSupport");
            }
            else
            {
                ini["FSR.Fsr4GpuSupport"] = "2";
            }
        }
        return Reshaped(effective, catalog.Archives["optiscaler_beta"], "OptiScaler", ini);
    }

    /// <summary>
    /// The build as this game needs it. OptiScaler 0.9 never sees FSR calls made through the FidelityFX SDK 2 loader,
    /// so XeSS, and FSR 3.1 away from AMD, move to OptiScaler 10 there; Luma's FSR 4.1.1 also needs 10.
    /// </summary>
    public static UpscalerBuild ForGame(BuildCatalog catalog, UpscalerBuild build, IReadOnlyDictionary<string, IReadOnlyList<string>> inputs,
        string gpu, IReadOnlyCollection<string> recipeDependencies, bool requireSigned = false)
    {
        if (requireSigned)
        {
            return SignedBuild(catalog, build, true);
        }
        var beta = catalog.Archives["optiscaler_beta"];
        if (build.Id == "fsr-4.1.1" && recipeDependencies.Any(dependency => dependency.StartsWith("luma-", StringComparison.Ordinal)))
        {
            return Reshaped(build, beta, "OptiScaler", new Dictionary<string, string>(StringComparer.Ordinal)
            {
                ["Upscalers.Dx12Upscaler"] = "ffx",
                ["Upscalers.Dx11Upscaler"] = "ffx_12",
                ["Upscalers.VulkanUpscaler"] = "ffx_12",
                ["FSR.Fsr4GpuSupport"] = "2",
                ["FSR.UpscalerIndex"] = "1",
            }, version: "4.1.1", assets: build.Assets.Append(Fsr411Provider).ToArray());
        }
        if (build.Archive != catalog.Archives["optiscaler"] || !(build.Id == "xess" || (build.Id == "fsr-3.1" && !catalog.Amd.Contains(gpu))))
        {
            return build;
        }
        var fsr31 = inputs.TryGetValue("fsr31", out var paths) ? paths : Array.Empty<string>();
        if (!fsr31.Any(path => FileName(path).ToLowerInvariant() == catalog.FfxLoader))
        {
            return build;
        }
        // The loader only hands the game's FSR to OptiScaler when OptiScaler offers an FSR 4 model it prefers.
        var ini = build.Ini.Where(pair => pair.Key != "FSR.Fsr4Update").ToDictionary(pair => pair.Key, pair => pair.Value, StringComparer.Ordinal);
        if (ini.TryGetValue("Upscalers.VulkanUpscaler", out var vulkan) && vulkan == "fsr31")
        {
            ini["Upscalers.VulkanUpscaler"] = "ffx";
        }
        ini["FSR.Fsr4GpuSupport"] = "4";
        return Reshaped(build, beta, "OptiScaler", ini);
    }

    public static string? CleanOptiScalerRelease(string? release) =>
        release is "recommended" or "stable" or "nightly" ? release : null;

    public static bool RequiresSigned(GameAnalysis analysis, ResolvedRecipe? recipe) =>
        recipe?.SignedOnly == true || analysis.AntiCheatKind == "signed_only";

    private static UpscalerBuild SignedBuild(BuildCatalog catalog, UpscalerBuild build, bool required)
    {
        if (!required || build.Archive != catalog.Archives["optiscaler"])
        {
            return build;
        }
        var archive = catalog.Archives["optiscaler_signed"];
        return build.Id == "fsr-4.1.1"
            ? Reshaped(build, archive, build.ExtraDir, build.Ini, "4.1.1", build.Assets.Append(Fsr411Provider).ToArray())
            : Reshaped(build, archive, build.ExtraDir, build.Ini);
    }

    /// <summary>
    /// Every frame generation path this game, GPU and OptiScaler generation can take. DLSSG via Streamline ranks
    /// first, then the game's FSR/Xe FG, then OptiFG; OptiFG and XeFG are DX12 only.
    /// </summary>
    public static IReadOnlyList<KeyValuePair<string, FrameGenRoute>> FrameGenRoutes(BuildCatalog catalog, string gpu,
        IReadOnlyDictionary<string, IReadOnlyList<string>> inputs, IReadOnlyCollection<string> apis, int? streamline, int generation)
    {
        var output = gpu == "intel" ? "xefg" : "fsrfg";
        var dx12 = apis.Count == 0 || apis.Contains("d3d12");
        var candidates = new List<(string Input, string Output, bool FollowsGame)>();
        if (inputs.ContainsKey("dlssg"))
        {
            if (generation >= 10)
            {
                candidates.Add(("dlssg", output, (streamline ?? 0) >= 2));
            }
            else if ((streamline ?? 0) >= 2)
            {
                candidates.Add(("dlssg", output, false));
            }
            else
            {
                candidates.Add(("nukems", "nukems", false));
            }
        }
        var native = new List<(string Input, string Output, bool FollowsGame)>();
        if (inputs.ContainsKey("fsrfg") && dx12)
        {
            native.Add(("fsrfg", output, false));
        }
        if (inputs.ContainsKey("xefg") && dx12 && generation >= 10)
        {
            native.Insert(gpu == "intel" ? 0 : native.Count, ("xefg", output, false));
        }
        // Off NVIDIA, DLSSG only appears through spoofing the game may refuse; the game's own generator needs none.
        candidates = gpu != "nvidia" ? native.Concat(candidates).ToList() : candidates.Concat(native).ToList();
        var routes = new List<KeyValuePair<string, FrameGenRoute>>();
        if (candidates.Count > 0)
        {
            var game = candidates[0];
            if (output == "xefg" && !dx12)
            {
                game.Output = "fsrfg";
            }
            routes.Add(new("game", new FrameGenRoute(game.Input, game.Output, game.FollowsGame, "game", false)));
        }
        if (dx12)
        {
            routes.Add(new("optiscaler", new FrameGenRoute("upscaler", output, false, "optiscaler", true)));
        }
        // Offered whatever the build: choosing it moves the game to OptiScaler 10 (AnrBuild).
        if (inputs.ContainsKey("dlssg") && dx12 && AnrBuild(catalog, gpu) is not null)
        {
            routes.Add(new("anr", new FrameGenRoute("nvngxfg", "auto", true, "anr", true, catalog.AnrProvider)));
            routes.Add(new(HelixFgRoute, new FrameGenRoute("nvngxfg", "auto", true, HelixFgRoute, true, HelixFgProvider)));
        }
        return routes;
    }

    public static FrameGenPlan? FrameGenPlanFor(BuildCatalog catalog, string gpu, IReadOnlyDictionary<string, IReadOnlyList<string>> inputs,
        RecipeFrameGen? recipeFrameGen, int generation, IReadOnlyCollection<string> apis, int? streamline, string? route)
    {
        var routes = FrameGenRoutes(catalog, gpu, inputs, apis, streamline, generation).ToList();
        if (recipeFrameGen is not null && generation == 9)
        {
            var game = new FrameGenRoute(recipeFrameGen.Input, recipeFrameGen.Output ?? "fsrfg", false, "game", false);
            var at = routes.FindIndex(pair => pair.Key == "game");
            if (at >= 0)
            {
                routes[at] = new("game", game);
            }
            else
            {
                routes.Add(new("game", game));
            }
        }
        if (routes.Count == 0)
        {
            return null;
        }
        var name = route is not null && routes.Any(pair => pair.Key == route) ? route
            : routes.Any(pair => pair.Key == "game") ? "game" : "optiscaler";
        return new FrameGenPlan(name, routes);
    }

    /// <summary>The stored plan switched to another of its routes, without re-scanning the game.</summary>
    public static FrameGenPlan? FrameGenRoutePlan(FrameGenPlan? plan, string? route) =>
        plan is null || !plan.Has(route) ? plan : new FrameGenPlan(route!, plan.Routes);

    public static IReadOnlyDictionary<string, string> FrameGenOverrides(FrameGenPlan? plan, bool enabled, bool anrFiles = false)
    {
        var provider = enabled ? plan?.Selected.Provider : null;
        Dictionary<string, string> overrides;
        if (!enabled || plan is null)
        {
            overrides = new Dictionary<string, string>(StringComparer.Ordinal)
            {
                ["FrameGen.Enabled"] = "false",
                ["FrameGen.FGInput"] = "nofg",
                ["FrameGen.FGOutput"] = "nofg",
            };
            AddAddonReplacement(overrides, provider, anrFiles);
            return overrides;
        }
        overrides = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["FrameGen.Enabled"] = plan.Selected.FollowsGame ? "auto" : "true",
            ["FrameGen.FGInput"] = plan.Selected.Input,
            ["FrameGen.FGOutput"] = plan.Selected.Output,
        };
        AddAddonReplacement(overrides, provider, anrFiles);
        if (plan.Selected.Input == "upscaler")
        {
            overrides["OptiFG.HUDFix"] = "true";
        }
        return overrides;
    }

    private static void AddAddonReplacement(Dictionary<string, string> overrides, string? provider, bool addonFiles)
    {
        if (provider is null && !addonFiles)
        {
            return;
        }

        overrides["FrameGen.FGNvngxReplacement"] = provider ?? "auto";
        // ANR draws the HUD itself and needs the HUD-less colour left intact.
        overrides["FrameGen.DisableHudless"] = provider is not null && provider != HelixFgProvider ? "false" : "auto";
    }

    private static string FileName(string path)
    {
        var slash = path.LastIndexOf('/');
        return slash >= 0 ? path.Substring(slash + 1) : path;
    }

    private static UpscalerBuild Reshaped(UpscalerBuild build, string archive, string extraDir, IReadOnlyDictionary<string, string> ini,
        string? version = null, IReadOnlyList<string>? assets = null) => new()
    {
        Id = build.Id,
        Family = build.Family,
        Version = version ?? build.Version,
        Gpus = build.Gpus,
        Image = build.Image,
        Cost = build.Cost,
        Assets = assets ?? build.Assets,
        Replace = build.Replace,
        Ini = ini,
        Injector = build.Injector,
        Available = build.Available,
        Archive = archive,
        Channel = build.Channel,
        ExtraDir = extraDir,
        Models = build.Models,
        Engine = build.Engine,
        Way = build.Way,
        LegacyReplace = build.LegacyReplace,
        PlatformAssets = build.PlatformAssets,
    };
}

/// <summary>A recipe's own frame generation, as the curated recipe or the wiki states it.</summary>
public sealed class RecipeFrameGen
{
    public RecipeFrameGen(string input, string? output = null)
    {
        Input = input;
        Output = output;
    }

    public string Input { get; }

    public string? Output { get; }
}
