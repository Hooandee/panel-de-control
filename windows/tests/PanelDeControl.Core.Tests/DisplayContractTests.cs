using System.Text.Json;
using PanelDeControl.Core.Display;
using Xunit;

namespace PanelDeControl.Core.Tests;

public sealed class DisplayContractTests
{
    [Fact]
    public void ColorMatrixGivesTheSameColorsAsLinux()
    {
        foreach (var item in Cases("color_look.json"))
        {
            var input = item.GetProperty("input");
            var look = new ColorLook(input.GetProperty("look").EnumerateObject().ToDictionary(field => field.Name, field => field.Value.GetInt32()));
            var matrix = look.ToMatrix();
            var expected = item.GetProperty("expected").EnumerateArray().ToArray();
            var index = 0;
            foreach (var pixel in input.GetProperty("pixels").EnumerateArray())
            {
                var source = pixel.EnumerateArray().Select(channel => channel.GetDouble()).Append(1).Append(1).ToArray();
                for (var channel = 0; channel < 3; channel++)
                {
                    var value = Enumerable.Range(0, 5).Sum(row => source[row] * matrix[(row * 5) + channel]);
                    Assert.Equal(expected[index][channel].GetDouble(), Math.Clamp(value, 0, 1), 4);
                }

                index++;
            }
        }
    }

    [Fact]
    public void NightScheduleMatchesLinux()
    {
        foreach (var item in Cases("night_schedule.json"))
        {
            var input = item.GetProperty("input");
            Assert.Equal(
                item.GetProperty("expected").GetBoolean(),
                NightSchedule.IsActive(
                    input.GetProperty("now").GetInt32(),
                    input.GetProperty("enabled").GetBoolean(),
                    input.GetProperty("schedule_enabled").GetBoolean(),
                    input.GetProperty("start").GetInt32(),
                    input.GetProperty("end").GetInt32()));
        }
    }

    [Fact]
    public void LooksStayInsideTheLinuxRangesAndANeutralOneChangesNothing()
    {
        Assert.Equal(-60, new ColorLook(new Dictionary<string, int> { ["contrast"] = -100 })["contrast"]);
        Assert.Equal(100, new ColorLook(new Dictionary<string, int> { ["temperature"] = 80 }).Warmer(40)["temperature"]);

        var identity = new ColorLook().ToMatrix();
        for (var index = 0; index < 25; index++)
        {
            Assert.Equal(index % 6 == 0 ? 1f : 0f, identity[index], 5);
        }
    }

    private static JsonElement[] Cases(string file)
    {
        using var document = JsonDocument.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "Fixtures", file)));
        return document.RootElement.GetProperty("cases").Clone().EnumerateArray().ToArray();
    }

    [Fact]
    public void NightTimesGoRoundAtMidnight()
    {
        Assert.Equal("23:45", NightSchedule.Clock(NightSchedule.Step(0, -15)));
        Assert.Equal("00:00", NightSchedule.Clock(NightSchedule.Step(23 * 60 + 45, 15)));
    }
}
