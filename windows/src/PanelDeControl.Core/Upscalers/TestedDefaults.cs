using PanelDeControl.Core.Data;

namespace PanelDeControl.Core.Upscalers;

/// <summary>What the Windows picker stars: a build and model confirmed in gameplay on this kind of machine.</summary>
public sealed class TestedDefault
{
    public TestedDefault(string build, string? model, string engine)
    {
        Build = build;
        Model = model;
        Engine = engine;
    }

    public string Build { get; }

    public string? Model { get; }

    /// <summary><c>optiscaler</c> or <c>dll</c>.</summary>
    public string Engine { get; }
}

/// <summary>A game's entry in <c>shared/upscalers/tested-profiles.json</c>, with the <c>windows</c> profile laid over it.</summary>
public sealed class UpscalerGuidance
{
    public string Name { get; internal set; } = "";

    public bool HasProfile { get; internal set; }

    public string? Gpu { get; internal set; }

    public string? Build { get; internal set; }

    public string? Model { get; internal set; }

    /// <summary>False when the profile does not name a model at all (the star needs the key, even as null).</summary>
    public bool HasModel { get; internal set; }

    public string? Input { get; internal set; }

    public string? MenuName { get; internal set; }

    public string? MenuEngine { get; internal set; }

    public string? Dependency { get; internal set; }

    public string? UserFile { get; internal set; }

    public string? Exe { get; internal set; }

    public bool FixedQuality { get; internal set; }

    public bool RequiresTemporalInput { get; internal set; }

    public bool RequiresDx12Config { get; internal set; }
}

/// <summary>
/// The Linux tested-build rule on Windows: <c>shared/upscalers/tested-profiles.json</c> is shared, and Windows reads the
/// profile keyed <c>windows</c>. Conditions Windows cannot observe (API, proxy, signed-only anti-cheat, mod release) are not checked.
/// </summary>
public static class TestedDefaults
{
    public const string ProfileKey = "windows";

    private const string Resource = "PanelDeControl.Core.Upscalers.tested-profiles.json";

    private static readonly string[] TemporalInputs = { "dlss", "fsr31", "fsr2", "xess" };

    private static readonly Lazy<IReadOnlyDictionary<string, UpscalerGuidance>> Table =
        new Lazy<IReadOnlyDictionary<string, UpscalerGuidance>>(() => Load(ReadEmbedded()));

    public static UpscalerGuidance? Guidance(string? steamAppId) =>
        steamAppId is not null && Table.Value.TryGetValue(steamAppId, out var guide) ? guide : null;

    public static IReadOnlyDictionary<string, UpscalerGuidance> Parse(string json) => Load(DataValue.Parse(json));

    public static IReadOnlyDictionary<string, UpscalerGuidance> Parse(byte[] utf8) => Load(DataValue.Parse(utf8));

    /// <summary>The exact game-menu option to pick before OptiScaler's output is used, when the game has one and its input was found.</summary>
    public static string? DetectedInput(UpscalerGuidance? guide, UpscalerGameDetail detail, UpscalerBuildEntry build)
    {
        if (guide?.MenuName is not { Length: > 0 } menu || string.IsNullOrEmpty(detail.Exe)
            || (build.Engine ?? "optiscaler") != (guide.MenuEngine ?? "optiscaler"))
        {
            return null;
        }

        return HasInput(guide, detail) ? menu : null;
    }

    /// <summary>The star: the profile's build and model, when this machine and game can run it as tested.</summary>
    public static TestedDefault? For(UpscalerGameDetail? detail, string gpu) => For(detail, gpu, Guidance(detail?.Game.AppId));

    public static TestedDefault? For(UpscalerGameDetail? detail, string gpu, UpscalerGuidance? guide)
    {
        if (detail is null || guide is not { HasProfile: true, HasModel: true, Build.Length: > 0 } || guide.Gpu != gpu
            || string.IsNullOrEmpty(detail.Exe) || RecipeBroken(detail))
        {
            return null;
        }

        var build = detail.Builds.FirstOrDefault(entry => entry.Id == guide.Build);
        if (build is null || (detail.Install is { } install && install.Build == build.Id && install.Status == UpscalerGameStates.Missing))
        {
            return null;
        }

        var engine = build.Engine ?? "optiscaler";
        if (engine is not ("optiscaler" or "dll"))
        {
            return null;
        }

        if (guide.Model is not null ? !build.Models.Contains(guide.Model) : build.Models.Length > 0)
        {
            return null;
        }

        if (!HasInput(guide, detail) || (guide.MenuName is not null && engine == "optiscaler" && DetectedInput(guide, detail, build) is null))
        {
            return null;
        }

        if (guide.Exe is not null && !string.Equals(FileName(detail.Exe!), guide.Exe, StringComparison.OrdinalIgnoreCase))
        {
            return null;
        }

        if (guide.UserFile is not null && detail.Recipe?.Dependencies?.Any(item => item.Id == guide.UserFile && item.UserState == "ready") != true)
        {
            return null;
        }

        if (guide.RequiresDx12Config && UpscalerNotices.ConfigPending(detail))
        {
            return null;
        }

        return new TestedDefault(build.Id, guide.Model, engine);
    }

    /// <summary>A fresh page starts on the recommended build, or on the tested Lite one when that is the recommended FSR 4.1 family.</summary>
    public static string InitialBuild(string preferred, TestedDefault? tested)
    {
        if (tested is not { Model: "lite" })
        {
            return preferred;
        }

        var lite = preferred is "fsr-4.1.1" or "fsr-4.1.2-beta";
        return lite && tested.Build.StartsWith("fsr-4.1.2", StringComparison.Ordinal) ? tested.Build : preferred;
    }

    /// <summary>The build a game page opens on: the installed one, then the user's pick, then the recommended or tested one.</summary>
    public static string? OpenBuild(UpscalerGameDetail detail, string? picked, TestedDefault? tested)
    {
        bool Offered(string? id) => id is not null && detail.Builds.Any(entry => entry.Id == id);
        if (detail.Install is { } install && Offered(install.Build))
        {
            return install.Build;
        }

        if (Offered(picked))
        {
            return picked;
        }

        if (detail.RequiresManualBuild)
        {
            return null;
        }

        var initial = detail.Preferred is { } preferred ? InitialBuild(preferred, tested) : null;
        return Offered(initial) ? initial : detail.Builds.FirstOrDefault()?.Id;
    }

    private static bool RecipeBroken(UpscalerGameDetail detail) =>
        detail.Recipe is { } recipe && (!recipe.Installable || recipe.Status == "broken");

    private static bool HasInput(UpscalerGuidance guide, UpscalerGameDetail detail)
    {
        if (guide.Dependency is not null
            && !(detail.Recipe?.Dependencies?.Any(item => item.Id == guide.Dependency && item.State is "install" or "satisfied") ?? false))
        {
            return false;
        }

        bool Found(Func<string, bool> kind) => detail.Inputs.Any(input => input.Files.Length > 0 && kind(input.Kind));
        if (guide.RequiresTemporalInput && !Found(kind => TemporalInputs.Contains(kind)))
        {
            return false;
        }

        return guide.Input is null || Found(kind => kind == guide.Input);
    }

    private static string FileName(string path) => path.Substring(path.LastIndexOfAny(new[] { '/', '\\' }) + 1);

    private static DataValue ReadEmbedded()
    {
        using var stream = typeof(TestedDefaults).Assembly.GetManifestResourceStream(Resource)
            ?? throw new InvalidOperationException(Resource);
        using var buffer = new MemoryStream();
        stream.CopyTo(buffer);
        return DataValue.Parse(buffer.ToArray());
    }

    private static IReadOnlyDictionary<string, UpscalerGuidance> Load(DataValue root)
    {
        var table = new Dictionary<string, UpscalerGuidance>(StringComparer.Ordinal);
        foreach (var game in ((DataObject)root).Members)
        {
            if (game.Value is not DataObject entry)
            {
                continue;
            }

            var guide = new UpscalerGuidance();
            Apply(guide, entry);
            if (entry.Get("profiles") is DataObject profiles && profiles.Get(ProfileKey) is DataObject profile)
            {
                guide.HasProfile = true;
                Apply(guide, profile);
                guide.Gpu = Text(profile, "gpu");
                guide.Build = Text(profile, "build");
                guide.HasModel = profile.Has("model");
                guide.Model = Text(profile, "model");
            }

            table[game.Key] = guide;
        }

        return table;
    }

    private static void Apply(UpscalerGuidance guide, DataObject source)
    {
        guide.Name = Text(source, "name") ?? guide.Name;
        guide.Input = Text(source, "input") ?? guide.Input;
        guide.MenuName = Text(source, "menuName") ?? guide.MenuName;
        guide.MenuEngine = Text(source, "menuEngine") ?? guide.MenuEngine;
        guide.Dependency = Text(source, "dependency") ?? guide.Dependency;
        guide.UserFile = Text(source, "userFile") ?? guide.UserFile;
        guide.Exe = Text(source, "exe") ?? guide.Exe;
        guide.FixedQuality = Flag(source, "fixedQuality") ?? guide.FixedQuality;
        guide.RequiresTemporalInput = Flag(source, "requiresTemporalInput") ?? guide.RequiresTemporalInput;
        guide.RequiresDx12Config = Flag(source, "requiresDx12Config") ?? guide.RequiresDx12Config;
    }

    private static string? Text(DataObject source, string key) => source.Get(key) is DataString text ? text.Value : null;

    private static bool? Flag(DataObject source, string key) => source.Get(key) is DataBool flag ? flag.Value : (bool?)null;
}
