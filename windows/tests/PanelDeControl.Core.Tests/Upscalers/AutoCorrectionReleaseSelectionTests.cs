using System.Text.Json;
using System.Text.Json.Nodes;
using PanelDeControl.Core.Data;
using PanelDeControl.Core.Upscalers;
using PanelDeControl.TestSupport;
using Xunit;

namespace PanelDeControl.Core.Tests.Upscalers;

public sealed class AutoCorrectionReleaseSelectionTests : IDisposable
{
    private static readonly JsonDocument Fixture = JsonDocument.Parse(File.ReadAllBytes(Path.Combine(AppContext.BaseDirectory,
        "Fixtures", "Upscalers", "auto_correction.json")));
    private static readonly BuildCatalog Catalog = BuildCatalog.Parse(File.ReadAllBytes(Path.Combine(AppContext.BaseDirectory,
        "Data", "Upscalers", "catalog.json")));
    private readonly string _root = Path.Combine(Path.GetTempPath(), "pdc-correction-release-" + Guid.NewGuid().ToString("N"));
    private readonly AssetCache _cache;

    public AutoCorrectionReleaseSelectionTests() => _cache = new AssetCache(Path.Combine(_root, "cache"), "tar",
        new NoNetwork(), _ => long.MaxValue, new[] { TimeSpan.Zero });

    public static IEnumerable<object[]> Cases() => Fixture.RootElement.GetProperty("fg_release_cases").EnumerateArray()
        .Select(item => new object[] { item.GetProperty("name").GetString()!, item.GetRawText() }).ToArray();

    [Theory]
    [MemberData(nameof(Cases))]
    public void ReleaseEligibilityAndCorrectionUseTheRealInstallerSelection(string name, string json)
    {
        var item = JsonNode.Parse(json)!;
        var input = item["input"]!;
        var options = input["options"]!;
        var analysisJson = input["analysis"]!;
        var analysisInputs = analysisJson["inputs"]!.AsObject().Select(pair =>
            new KeyValuePair<string, IReadOnlyList<string>>(pair.Key,
                pair.Value!.AsArray().Select(path => path!.GetValue<string>()).ToArray())).ToArray();
        var analysis = new GameAnalysis(Array.Empty<ExeCandidate>(), "Game.exe",
            Strings(analysisJson["apis"]!), manual: false, target: "Binaries/Win64", analysisInputs,
            Array.Empty<string>(), analysisJson["streamline"]?.GetValue<int>(), antiCheat: false, foreign: false, foreignIdentity: null);
        var choice = new UpscalerChoice
        {
            OptiScalerRelease = options["optiscaler_release"]?.GetValue<string>(),
            FrameGen = options["fg"]!.GetValue<bool>(),
            FrameGenRoute = options["fg_route"]?.GetValue<string>(),
            FrameGenMultiplier = options["fg_multiplier"]?.GetValue<int?>(),
        };

        var gpu = input["gpu"]!.GetValue<string>();
        var installer = new OptiScalerInstaller(Catalog, _cache, gpu, arcMfg: input["arc_mfg"]!.GetValue<bool>());
        var build = Catalog.Build(input["build"]!.GetValue<string>())!;
        var effectiveGenerations = new JsonObject();
        var eligibility = new Dictionary<string, bool>(StringComparer.Ordinal);
        bool AllowsRelease(string release)
        {
            if (eligibility.TryGetValue(release, out var cached))
            {
                return cached;
            }
            try
            {
                var effective = installer.SelectRelease(analysis, null, build, choice, release == "recommended" ? null : release,
                    dependenciesReady: false);
                effectiveGenerations[release] = Catalog.Asset(effective.Archive)!.Generation;
                eligibility[release] = true;
                return true;
            }
            catch (UpscalerException error) when (error.Code is "optiscaler_release_unsupported" or "helixsr_fg_build"
                or "anr_build" or "fg_route_unavailable" or "xemfg_unavailable")
            {
                eligibility[release] = false;
                return false;
            }
        }

        var actualEligibility = new JsonObject();
        foreach (var release in item["release_eligibility"]!.AsObject().Select(pair => pair.Key))
        {
            actualEligibility[release] = AllowsRelease(release);
        }
        Assert.True(JsonNode.DeepEquals(item["release_eligibility"], actualEligibility),
            $"{name}: expected eligibility {item["release_eligibility"]}, got {actualEligibility}");
        if (input["effective_generation_by_release"] is { } expectedGenerationByRelease)
        {
            var supportedGenerations = new JsonObject();
            foreach (var pair in item["release_eligibility"]!.AsObject().Where(pair => pair.Value!.GetValue<bool>()))
            {
                supportedGenerations[pair.Key] = expectedGenerationByRelease[pair.Key]!.DeepClone();
            }
            Assert.True(JsonNode.DeepEquals(supportedGenerations, effectiveGenerations),
                $"{name}: expected selected generations {supportedGenerations}, got {effectiveGenerations}");
        }

        var correctionAddon = input["addon"]?.GetValue<string>()
            ?? (UpscalerPlanner.IsFrameGenAddon(choice.FrameGenRoute) ? choice.FrameGenRoute : null);
        var correction = UpscalerAutoCorrection.Decide(input["engine"]!.GetValue<string>(), input["protected"]!.GetValue<bool>(),
            correctionAddon, input["generation"]?.GetValue<int>() ?? input["base_generation"]!.GetValue<int>(),
            new UpscalerCorrectionOptions(options["optiscaler_release"]?.GetValue<string>(),
                options["vulkan_native"]?.GetValue<bool>() ?? false), input["failed"]!.GetValue<bool>(),
            input["fallback"]?.GetValue<string>(), input["vulkan_native_available"]?.GetValue<bool>() ?? false,
            Strings(input["attempted"]!), AllowsRelease);
        var actual = correction is null ? null : new JsonObject
        {
            ["from"] = new JsonObject
            {
                ["optiscaler_release"] = correction.From.OptiScalerRelease,
                ["vulkan_native"] = correction.From.VulkanNative,
            },
            ["to"] = new JsonObject
            {
                ["optiscaler_release"] = correction.To.OptiScalerRelease,
                ["vulkan_native"] = correction.To.VulkanNative,
            },
            ["reason"] = correction.Reason,
            ["state"] = correction.State,
        };
        Assert.True(JsonNode.DeepEquals(item["expected"], actual), $"{name}: expected {item["expected"]}, got {actual}");
    }

    public void Dispose()
    {
        if (Directory.Exists(_root))
        {
            Directory.Delete(_root, recursive: true);
        }
    }

    private static string[] Strings(JsonNode items) => items.AsArray().Select(item => item!.GetValue<string>()).ToArray();
}
