namespace PanelDeControl.Core.Upscalers;

/// <summary>A game page's upscaler engines (OptiScaler, DLL mode, HelixSR) and the build each one starts on.</summary>
public static class UpscalerEngines
{
    public const string OptiScaler = "optiscaler";
    public const string Dll = "dll";
    public const string HelixSr = "helixsr";

    private static readonly string[] Order = { OptiScaler, Dll, HelixSr };

    public static string Of(UpscalerBuildEntry build) => build.Engine ?? OptiScaler;

    /// <summary>The engines the game offers builds for, in the dropdown's order.</summary>
    public static IReadOnlyList<string> Available(IEnumerable<UpscalerBuildEntry> builds)
    {
        var present = new HashSet<string>(builds.Select(Of), StringComparer.Ordinal);
        return Order.Where(present.Contains).ToList();
    }

    public static IReadOnlyList<UpscalerBuildEntry> BuildsOf(IEnumerable<UpscalerBuildEntry> builds, string engine) =>
        builds.Where(build => Of(build) == engine).ToList();

    /// <summary>The engine of the build the page is on, or of the first build when none is.</summary>
    public static string? Current(UpscalerGameDetail detail, string? build) =>
        detail.Builds.FirstOrDefault(entry => entry.Id == build) is { } selected ? Of(selected)
            : detail.Builds.Length > 0 ? Of(detail.Builds[0]) : null;

    /// <summary>
    /// The build an engine starts on: the tested one, else the recommended one, else the first it offers (supported first).
    /// The model is the tested one for the tested build, else the build's first.
    /// </summary>
    public static (string Build, string? Model)? Recommended(UpscalerGameDetail detail, string engine, TestedDefault? tested)
    {
        if (detail.RequiresManualBuild)
        {
            return null;
        }

        var offered = BuildsOf(detail.Builds, engine);
        var build = offered.FirstOrDefault(entry => entry.Id == tested?.Build)
            ?? offered.FirstOrDefault(entry => entry.Id == detail.Preferred)
            ?? offered.OrderByDescending(entry => entry.Supported).FirstOrDefault();
        if (build is null)
        {
            return null;
        }

        var model = tested?.Build == build.Id && tested.Model is { } testedModel && build.Models.Contains(testedModel)
            ? testedModel
            : build.Models.FirstOrDefault();
        return (build.Id, model);
    }
}
