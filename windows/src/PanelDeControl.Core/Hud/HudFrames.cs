namespace PanelDeControl.Core.Hud;

public readonly struct HudFrameStats
{
    internal HudFrameStats(double fps, double low1, double frametimeMs)
    {
        Fps = fps;
        Low1 = low1;
        FrametimeMs = frametimeMs;
    }

    public double? Fps { get; }
    public double? Low1 { get; }
    public double? FrametimeMs { get; }
}

public static class HudFrames
{
    public static HudFrameStats Stats(IReadOnlyList<double> times)
    {
        var positive = times.Where(time => time > 0).ToArray();
        if (positive.Length == 0)
        {
            return default;
        }

        var lowCount = Math.Max(1, positive.Length / 100);
        var slowest = positive.OrderByDescending(time => time).Take(lowCount);
        return new HudFrameStats(
            positive.Length * 1000.0 / positive.Sum(),
            lowCount * 1000.0 / slowest.Sum(),
            positive[positive.Length - 1]);
    }

    public static double[] Downsample(IReadOnlyList<double> times, int limit)
    {
        if (limit <= 0)
        {
            return Array.Empty<double>();
        }
        if (times.Count <= limit)
        {
            return times.ToArray();
        }

        var size = (double)times.Count / limit;
        var result = new double[limit];
        for (var bucket = 0; bucket < limit; bucket++)
        {
            var start = (int)(bucket * size);
            var end = Math.Max((int)((bucket + 1) * size), start + 1);
            var peak = times[start];
            for (var index = start + 1; index < end; index++)
            {
                if (times[index] > peak)
                {
                    peak = times[index];
                }
            }
            result[bucket] = peak;
        }
        return result;
    }
}
