using System.Text.Json;
using System.Text.Json.Nodes;
using PanelDeControl.Core.Upscalers;
using Xunit;

namespace PanelDeControl.Core.Tests.Upscalers;

public sealed class AutoCorrectionParityTests
{
    public static IEnumerable<object[]> Cases()
    {
        using var fixture = JsonDocument.Parse(File.ReadAllBytes(Path.Combine(AppContext.BaseDirectory, "Fixtures", "Upscalers", "auto_correction.json")));
        return fixture.RootElement.GetProperty("cases").EnumerateArray()
            .Select(item => new object[] { item.GetProperty("name").GetString()!, item.GetRawText() }).ToArray();
    }

    [Theory]
    [MemberData(nameof(Cases))]
    public void DecisionMatchesPython(string name, string json)
    {
        var entry = JsonNode.Parse(json)!;
        var input = entry["input"]!;
        var options = input["options"]!;
        var allowed = Strings(input["allowed_releases"]!);
        var actual = UpscalerAutoCorrection.Decide(input["engine"]!.GetValue<string>(), input["protected"]!.GetValue<bool>(),
            input["addon"]?.GetValue<string>(), input["generation"]!.GetValue<int>(),
            new UpscalerCorrectionOptions(options["optiscaler_release"]?.GetValue<string>(), options["vulkan_native"]?.GetValue<bool>() ?? false),
            input["failed"]!.GetValue<bool>(), input["fallback"]?.GetValue<string>(),
            input["vulkan_native_available"]!.GetValue<bool>(), Strings(input["attempted"]!), allowed.Contains);
        var answer = actual is null ? null : Result(actual);
        Assert.True(JsonNode.DeepEquals(entry["expected"], answer), $"{name}: expected {entry["expected"]}, got {answer}");
    }

    private static HashSet<string> Strings(JsonNode items) =>
        new(items.AsArray().Select(item => item!.GetValue<string>()), StringComparer.Ordinal);

    private static JsonObject Result(UpscalerAutoCorrection correction) => new()
    {
        ["from"] = Options(correction.From),
        ["to"] = Options(correction.To),
        ["reason"] = correction.Reason,
        ["state"] = correction.State,
    };

    private static JsonObject Options(UpscalerCorrectionOptions options) => new()
    {
        ["optiscaler_release"] = options.OptiScalerRelease,
        ["vulkan_native"] = options.VulkanNative,
    };
}
