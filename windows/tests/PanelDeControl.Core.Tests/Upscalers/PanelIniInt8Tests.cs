using PanelDeControl.Core.Upscalers;
using Xunit;

namespace PanelDeControl.Core.Tests.Upscalers;

public sealed class PanelIniInt8Tests
{
    private static IReadOnlyList<KeyValuePair<string, string>> Panel(string value) =>
        new[] { new KeyValuePair<string, string>("FSR.Fsr4Update", "true"), new KeyValuePair<string, string>("FSR.Fsr4ForceEnableInt8", value) };

    [Theory]
    [InlineData("v0.9.5-final", "1")]
    [InlineData("0.9.5", "1")]
    [InlineData("v0.10.0", "1")]
    [InlineData("v1.0.0", "1")]
    [InlineData("v0.9.4-final", "true")]
    [InlineData("v0.8.9", "true")]
    [InlineData("nightly", "true")]
    [InlineData(null, "true")]
    public void TheBooleanBecomesAModeFromOptiScaler095(string? tag, string expected)
    {
        var result = PanelIni.Int8ForRelease(Panel("true"), tag);

        Assert.Equal(expected, result.Single(pair => pair.Key == "FSR.Fsr4ForceEnableInt8").Value);
        Assert.Equal("true", result.Single(pair => pair.Key == "FSR.Fsr4Update").Value);
    }

    [Fact]
    public void OtherValuesAreLeftAlone()
    {
        Assert.Equal("false", PanelIni.Int8ForRelease(Panel("false"), "v0.9.5").Single(pair => pair.Key == "FSR.Fsr4ForceEnableInt8").Value);
    }
}
