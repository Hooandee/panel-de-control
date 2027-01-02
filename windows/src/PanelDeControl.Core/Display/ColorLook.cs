using System;
using System.Collections.Generic;

namespace PanelDeControl.Core.Display;

/// <summary>
/// The colour settings Windows can apply exactly as Linux does. Windows takes one linear matrix for the whole
/// screen, so gamma and vibrance, which are not linear, have no equivalent here.
/// </summary>
public sealed class ColorLook
{
    private const double LumaRed = 0.2126;
    private const double LumaGreen = 0.7152;
    private const double LumaBlue = 0.0722;
    private const double TemperatureGain = 0.3;
    private const double HueMaximumDegrees = 30;
    private const double BlackMaximum = 0.15;

    /// <summary>Fields with their range and neutral value, in the order Linux applies them.</summary>
    public static readonly IReadOnlyDictionary<string, ColorField> Fields = new Dictionary<string, ColorField>
    {
        ["gain_r"] = new(50, 150, 100),
        ["gain_g"] = new(50, 150, 100),
        ["gain_b"] = new(50, 150, 100),
        ["temperature"] = new(-100, 100, 0),
        ["saturation"] = new(0, 200, 100),
        ["hue"] = new(-100, 100, 0),
        ["contrast"] = new(-60, 60, 0),
        ["black"] = new(-100, 100, 0),
    };

    private readonly Dictionary<string, int> values = new();

    public ColorLook(IEnumerable<KeyValuePair<string, int>>? fields = null)
    {
        foreach (var field in Fields)
        {
            values[field.Key] = field.Value.Neutral;
        }

        if (fields is null)
        {
            return;
        }

        foreach (var field in fields)
        {
            if (Fields.TryGetValue(field.Key, out var range))
            {
                values[field.Key] = range.Clamp(field.Value);
            }
        }
    }

    public int this[string field] => values[field];

    public IReadOnlyDictionary<string, int> Values => values;

    /// <summary>The night warmth sits on top of the look and never pushes past the coldest or warmest step.</summary>
    public ColorLook Warmer(int warmth) =>
        new(new Dictionary<string, int>(values) { ["temperature"] = values["temperature"] + warmth });

    /// <summary>
    /// Rows are the input red, green, blue, alpha and constant; columns are the output, as
    /// <c>MagSetFullscreenColorEffect</c> expects.
    /// </summary>
    public float[] ToMatrix()
    {
        var matrix = Diagonal(
            values["gain_r"] / 100.0 * (1 + (TemperatureGain * values["temperature"] / 100.0)),
            values["gain_g"] / 100.0,
            values["gain_b"] / 100.0 * (1 - (TemperatureGain * values["temperature"] / 100.0)));
        matrix = Then(matrix, Saturation(values["saturation"] / 100.0));
        matrix = Then(matrix, Hue(values["hue"] * HueMaximumDegrees / 100.0));

        var contrast = 1 + (values["contrast"] / 100.0);
        matrix = Then(matrix, ScaleAndShift(contrast, 0.5 - (0.5 * contrast)));

        var black = values["black"] / 100.0 * BlackMaximum;
        matrix = Then(matrix, black >= 0 ? ScaleAndShift(1 - black, black) : ScaleAndShift(1 / (1 + black), black / (1 + black)));

        var result = new float[25];
        for (var row = 0; row < 4; row++)
        {
            var target = row == 3 ? 4 : row;
            for (var column = 0; column < 3; column++)
            {
                result[(target * 5) + column] = (float)matrix[row, column];
            }
        }

        result[18] = 1;
        result[24] = 1;
        return result;
    }

    private static double[,] Diagonal(double red, double green, double blue) =>
        new[,] { { red, 0, 0 }, { 0, green, 0 }, { 0, 0, blue }, { 0, 0, 0 } };

    private static double[,] ScaleAndShift(double scale, double shift) =>
        new[,] { { scale, 0, 0 }, { 0, scale, 0 }, { 0, 0, scale }, { shift, shift, shift } };

    private static double[,] Saturation(double factor)
    {
        var rest = 1 - factor;
        return new[,]
        {
            { (LumaRed * rest) + factor, LumaRed * rest, LumaRed * rest },
            { LumaGreen * rest, (LumaGreen * rest) + factor, LumaGreen * rest },
            { LumaBlue * rest, LumaBlue * rest, (LumaBlue * rest) + factor },
            { 0, 0, 0 },
        };
    }

    private static double[,] Hue(double degrees)
    {
        var cosine = Math.Cos(degrees * Math.PI / 180);
        var sine = Math.Sin(degrees * Math.PI / 180);
        return new[,]
        {
            { 0.213 + (cosine * 0.787) - (sine * 0.213), 0.213 - (cosine * 0.213) + (sine * 0.143), 0.213 - (cosine * 0.213) - (sine * 0.787) },
            { 0.715 - (cosine * 0.715) - (sine * 0.715), 0.715 + (cosine * 0.285) + (sine * 0.140), 0.715 - (cosine * 0.715) + (sine * 0.715) },
            { 0.072 - (cosine * 0.072) + (sine * 0.928), 0.072 - (cosine * 0.072) - (sine * 0.283), 0.072 + (cosine * 0.928) + (sine * 0.072) },
            { 0, 0, 0 },
        };
    }

    private static double[,] Then(double[,] first, double[,] second)
    {
        var result = new double[4, 3];
        for (var row = 0; row < 4; row++)
        {
            for (var column = 0; column < 3; column++)
            {
                result[row, column] = (first[row, 0] * second[0, column]) + (first[row, 1] * second[1, column]) + (first[row, 2] * second[2, column]);
            }
        }

        for (var column = 0; column < 3; column++)
        {
            result[3, column] += second[3, column];
        }

        return result;
    }
}

public readonly struct ColorField
{
    public ColorField(int minimum, int maximum, int neutral)
    {
        Minimum = minimum;
        Maximum = maximum;
        Neutral = neutral;
    }

    public int Minimum { get; }

    public int Maximum { get; }

    public int Neutral { get; }

    public int Clamp(int value) => Math.Max(Minimum, Math.Min(Maximum, value));
}
