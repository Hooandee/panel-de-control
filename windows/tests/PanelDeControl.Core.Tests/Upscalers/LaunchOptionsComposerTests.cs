using System.Text.Json;
using PanelDeControl.Core.Upscalers;
using Xunit;

namespace PanelDeControl.Core.Tests.Upscalers;

public sealed class LaunchOptionsComposerTests
{
    public static IEnumerable<object[]> Cases()
    {
        var path = Path.Combine(AppContext.BaseDirectory, "Fixtures", "Upscalers", "launch_options.json");
        using var document = JsonDocument.Parse(File.ReadAllText(path));
        foreach (var item in document.RootElement.GetProperty("cases").EnumerateArray())
        {
            yield return [item.GetProperty("id").GetString()!, item.GetRawText()];
        }
    }

    private const string Swap = "\"C:\\Games\\Elden Ring\\Game\\eldenring.exe\"";

    [Fact]
    public void AWrapperGoesBeforeCommandAndIsListedAsAdded()
    {
        var plan = LaunchOptionsComposer.Apply("-novid", ["-dx12"], [Swap])!;

        Assert.Equal(Swap + " %command% -novid -dx12", plan.Value);
        Assert.Equal(["-dx12", Swap], plan.Added);
    }

    [Fact]
    public void AWrapperAlreadyThereIsNotAddedAgainAndArgsOnlyKeepsTheirOutput()
    {
        var existing = Swap + " %command% -novid";

        Assert.Empty(LaunchOptionsComposer.Apply(existing, [], [Swap])!.Added);
        Assert.Equal(existing, LaunchOptionsComposer.Apply(existing, [], [Swap])!.Value);
        Assert.Equal("-novid -dx12", LaunchOptionsComposer.Apply("-novid", ["-dx12"])!.Value);
    }

    [Fact]
    public void RevertTakesOutOnlyTheWrapperPanelAdded()
    {
        var other = "\"D:\\tools\\wrap.exe\"";
        var plan = LaunchOptionsComposer.Apply(other + " %command% -novid", [], [Swap])!;

        Assert.Equal(Swap + " " + other + " %command% -novid", plan.Value);
        Assert.Equal(other + " %command% -novid", LaunchOptionsComposer.Revert(plan.Value, plan.Added));
        Assert.Equal(string.Empty, LaunchOptionsComposer.Revert(Swap + " %command%", [Swap]));
    }

    [Fact]
    public void ReplaceMovesTheWrapperToTheNewPath()
    {
        const string moved = "\"E:\\Lib\\Elden Ring\\eldenring.exe\"";
        var plan = LaunchOptionsComposer.Replace(Swap + " %command% -dx12", [Swap, "-dx12"], ["-dx12"], [moved])!;

        Assert.Equal(moved + " %command% -dx12", plan.Value);
        Assert.Equal(["-dx12", moved], plan.Added);
    }

    [Theory]
    [InlineData("C:\\Games\\Elden Ring\\eldenring.exe", "\"C:\\Games\\Elden Ring\\eldenring.exe\"")]
    [InlineData("C:\\Games\\A&B\\eldenring.exe", null)]
    [InlineData("C:\\Games\\50%\\eldenring.exe", null)]
    [InlineData("C:\\Games\\q\"uote\\eldenring.exe", null)]
    [InlineData("", null)]
    public void SwapWrapperQuotesThePathOrRefusesUnsafeOnes(string path, string? expected)
    {
        Assert.Equal(expected, LaunchOptionsComposer.SwapWrapper(path));
    }

    [Theory]
    [MemberData(nameof(Cases))]
    public void MatchesTheTypeScriptComposer(string id, string json)
    {
        using var document = JsonDocument.Parse(json);
        var root = document.RootElement;
        var input = root.GetProperty("input");
        var expected = root.GetProperty("expected");
        var launch = input.GetProperty("launch").GetString()!;

        LaunchOptionsPlan? actual = root.GetProperty("op").GetString() switch
        {
            "apply" => LaunchOptionsComposer.Apply(launch, Strings(input, "args")),
            "revert" => LaunchOptionsComposer.Revert(launch, Strings(input, "added")) is { } value ? new LaunchOptionsPlan(value, []) : null,
            "replace" => LaunchOptionsComposer.Replace(launch, Strings(input, "removed"), Strings(input, "args")),
            var op => throw new InvalidOperationException($"unknown op {op} in {id}"),
        };

        if (expected.ValueKind == JsonValueKind.Null)
        {
            Assert.Null(actual);
            return;
        }

        Assert.NotNull(actual);
        Assert.Equal(expected.GetProperty("value").GetString(), actual.Value);
        if (expected.TryGetProperty("added", out var added))
        {
            Assert.Equal(added.EnumerateArray().Select(entry => entry.GetString()), actual.Added);
        }
    }

    private static string[] Strings(JsonElement parent, string name) =>
        parent.GetProperty(name).EnumerateArray().Select(entry => entry.GetString()!).ToArray();
}
