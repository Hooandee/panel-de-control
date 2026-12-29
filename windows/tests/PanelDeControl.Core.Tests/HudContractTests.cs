using System.Text.Json;
using System.Text.Json.Nodes;
using PanelDeControl.Core.Data;
using PanelDeControl.Core.Hud;
using PanelDeControl.Core.Telemetry;
using Xunit;

namespace PanelDeControl.Core.Tests;

public sealed class HudContractTests
{
    private const string Defaults =
        """{"version":1,"enabled":false,"mode":"classic","active":"gallery:nitido","rateHz":2,"layouts":{}}""";

    public static IEnumerable<object[]> NormalizationCases() => Cases("normalization-cases.json");

    public static IEnumerable<object[]> FrameCases() => Cases("frame-cases.json");

    [Fact]
    public void StrixPointLimitsMatchRyzenAdj()
    {
        var path = Path.Combine(AppContext.BaseDirectory, "Fixtures", "Hud", "ryzen-power.json");
        using var document = JsonDocument.Parse(File.ReadAllText(path));
        var item = document.RootElement;
        var expected = item.GetProperty("limits");
        var version = Convert.ToUInt32(item.GetProperty("version").GetString(), 16);
        var fields = item.GetProperty("fields").Deserialize<float[]>()!;
        var limits = RyzenPowerLimits.Decode(version, fields);
        Assert.NotNull(limits);
        Assert.Equal(expected.GetProperty("stapm").GetSingle(), limits.Stapm);
        Assert.Equal(expected.GetProperty("fast").GetSingle(), limits.Fast);
        Assert.Equal(expected.GetProperty("slow").GetSingle(), limits.Slow);
        Assert.Null(RyzenPowerLimits.Decode(0, fields));
        Assert.Null(RyzenPowerLimits.Decode(version, fields[..4]));
        fields[0] = 0;
        Assert.Null(RyzenPowerLimits.Decode(version, fields));
        fields[0] = float.NaN;
        Assert.Null(RyzenPowerLimits.Decode(version, fields));
    }

    [Theory]
    [MemberData(nameof(NormalizationCases))]
    public void NormalizesSharedSettings(string name, string json)
    {
        using var document = JsonDocument.Parse(json);
        var item = document.RootElement;
        var expected = item.GetProperty("expect");
        var normalized = HudModel.Normalize(item.GetProperty("input").GetRawText());

        var expectedJson = Comparable(expected.ValueKind == JsonValueKind.String ? Defaults : expected.GetRawText());
        Assert.True(JsonNode.DeepEquals(JsonNode.Parse(expectedJson), JsonNode.Parse(normalized)), $"{name}: expected {expectedJson}, got {normalized}");
        Assert.Equal(normalized, HudModel.Normalize(normalized));
    }

    [Fact]
    public void KeepsEveryMetricOfTheSharedSchema()
    {
        using var schema = JsonDocument.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "Fixtures", "Hud", "settings.schema.json")));
        var metrics = schema.RootElement.GetProperty("$defs").GetProperty("piece").GetProperty("properties")
            .GetProperty("metric").GetProperty("enum").EnumerateArray().Select(item => item.GetString()!).ToArray();
        var input = JsonSerializer.Serialize(new
        {
            layouts = new { all = new { name = "All", pieces = metrics.Select(metric => new { id = metric, kind = "metric", shape = "pill", metric }) } },
        });
        using var normalized = JsonDocument.Parse(HudModel.Normalize(input));

        Assert.Equal(metrics, normalized.RootElement.GetProperty("layouts").GetProperty("all").GetProperty("pieces")
            .EnumerateArray().Select(piece => piece.GetProperty("metric").GetString()));
    }

    [Theory]
    [MemberData(nameof(FrameCases))]
    public void CalculatesSharedFrameStatistics(string name, string json)
    {
        using var document = JsonDocument.Parse(json);
        var item = document.RootElement;
        var samples = item.GetProperty("times").EnumerateArray()
            .SelectMany(run => Enumerable.Repeat(run[0].GetDouble(), run[1].GetInt32())).ToArray();
        var expected = item.GetProperty("stats");
        var stats = HudFrames.Stats(samples);

        MatchStat(name, expected, "fps", stats.Fps);
        MatchStat(name, expected, "low1", stats.Low1);
        MatchStat(name, expected, "frametime_ms", stats.FrametimeMs);
        Assert.Equal(
            item.GetProperty("downsample").EnumerateArray().Select(value => value.GetDouble()),
            HudFrames.Downsample(samples, item.GetProperty("limit").GetInt32()));
    }

    [Theory]
    [InlineData(null)]
    [InlineData("")]
    [InlineData("{")]
    [InlineData("[]")]
    [InlineData("""{"version":null,"enabled":true}""")]
    public void InvalidSettingsYieldDefaults(string? json) =>
        Assert.Equal(Comparable(Defaults), HudModel.Normalize(json));

    [Fact]
    public void TruncationCountsUnicodeCodePoints()
    {
        var prefix = new string('a', 39) + char.ConvertFromUtf32(0x1F3AE);
        var longId = prefix + "b";
        var text = new string('x', 59) + char.ConvertFromUtf32(0x1F579);
        var settings = JsonSerializer.Serialize(new
        {
            active = prefix,
            layouts = new Dictionary<string, object>
            {
                [longId] = new
                {
                    name = longId,
                    pieces = new[] { new { id = longId, kind = "text", shape = "text", text = text + "y", pairWith = longId } },
                },
            },
        });
        using var document = JsonDocument.Parse(HudModel.Normalize(settings));
        var root = document.RootElement;
        var layoutProperty = Assert.Single(root.GetProperty("layouts").EnumerateObject());
        Assert.Equal(prefix, layoutProperty.Name);
        var layout = layoutProperty.Value;
        var piece = layout.GetProperty("pieces")[0];

        Assert.Equal(prefix, root.GetProperty("active").GetString());
        Assert.Equal(prefix, layout.GetProperty("id").GetString());
        Assert.Equal(prefix, layout.GetProperty("name").GetString());
        Assert.Equal(prefix, piece.GetProperty("id").GetString());
        Assert.Equal(prefix, piece.GetProperty("pairWith").GetString());
        Assert.Equal(text, piece.GetProperty("text").GetString());
    }

    [Theory]
    [InlineData("Ctrl+Alt+Shift+Meta+F24", true)]
    [InlineData("Shift+Ctrl+F24", false)]
    [InlineData("Numpad0", true)]
    [InlineData("F25", false)]
    [InlineData("Pad:M1/M2", true)]
    [InlineData("Pad:X+M1/M2", true)]
    [InlineData("Pad:RightPad+Steam+Extra40", true)]
    [InlineData("Pad:Extra41", false)]
    public void RecognizesSharedShortcutSyntax(string shortcut, bool valid)
    {
        var input = JsonSerializer.Serialize(new { shortcut });
        using var document = JsonDocument.Parse(HudModel.Normalize(input));
        Assert.Equal(valid, document.RootElement.TryGetProperty("shortcut", out _));
    }

    [Fact]
    public void KeepsFirstSixValidColorStopsAndSortsThemStably()
    {
        var stops = new[]
        {
            new { at = (object)false, color = "#ffffff" },
            new { at = (object)3, color = "#CCCCCC" },
            new { at = (object)1, color = "#AAAAAA" },
            new { at = (object)2, color = "#BBBBBB" },
            new { at = (object)3, color = "#dddddd" },
            new { at = (object)4, color = "#eeeeee" },
            new { at = (object)5, color = "#ffffff" },
            new { at = (object)0, color = "#000000" },
        };
        var input = JsonSerializer.Serialize(new
        {
            layouts = new
            {
                a = new
                {
                    pieces = new[]
                    {
                        new { id = "metric", kind = "metric", shape = "pill", metric = "fps", style = new { colorRule = new { stops } } },
                    },
                },
            },
        });
        using var document = JsonDocument.Parse(HudModel.Normalize(input));
        var normalizedStops = document.RootElement.GetProperty("layouts").GetProperty("a")
            .GetProperty("pieces")[0].GetProperty("style").GetProperty("colorRule").GetProperty("stops");

        Assert.Equal(new[] { "#aaaaaa", "#bbbbbb", "#cccccc", "#dddddd", "#eeeeee", "#ffffff" },
            normalizedStops.EnumerateArray().Select(stop => stop.GetProperty("color").GetString()));
    }

    [Fact]
    public void LimitsValidEntriesAndReplacesCollidingTruncatedIds()
    {
        var prefix = new string('a', 40);
        var pieces = Enumerable.Range(0, 41)
            .Select(index => new { id = "piece" + index, kind = "text", shape = "text", text = "" }).ToArray();
        var layouts = new Dictionary<string, object?>
        {
            ["invalid"] = false,
            [prefix + "1"] = new { name = "First" },
            [prefix + "2"] = new { name = "Second", pieces },
        };
        for (var index = 0; index < 30; index++)
        {
            layouts["layout" + index] = new { name = "Other" };
        }
        using var document = JsonDocument.Parse(HudModel.Normalize(JsonSerializer.Serialize(new { layouts })));
        var normalized = document.RootElement.GetProperty("layouts");

        Assert.Equal(30, normalized.EnumerateObject().Count());
        Assert.False(normalized.TryGetProperty("layout29", out _));
        Assert.Equal("Second", normalized.GetProperty(prefix).GetProperty("name").GetString());
        Assert.Equal(40, normalized.GetProperty(prefix).GetProperty("pieces").GetArrayLength());
    }

    private static string Comparable(string json) => PythonJson.Write(DataValue.Parse(json));

    private static IEnumerable<object[]> Cases(string name)
    {
        using var document = JsonDocument.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "Fixtures", "Hud", name)));
        return document.RootElement.EnumerateArray()
            .Select(item => new object[] { item.GetProperty("name").GetString()!, item.GetRawText() }).ToArray();
    }

    private static void MatchStat(string fixture, JsonElement expected, string name, double? actual)
    {
        var value = expected.GetProperty(name);
        if (value.ValueKind == JsonValueKind.Null)
        {
            Assert.Null(actual);
            return;
        }

        Assert.NotNull(actual);
        Assert.True(Math.Abs(value.GetDouble() - actual.Value) < 1e-10,
            $"{fixture}: expected {name} to be {value}, got {actual}");
    }
}
