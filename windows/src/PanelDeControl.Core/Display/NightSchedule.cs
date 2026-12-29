using System;

namespace PanelDeControl.Core.Display;

/// <summary>When the night warmth applies. Times are minutes of the day on a 15-minute grid.</summary>
public static class NightSchedule
{
    private const int MinutesInDay = 24 * 60;
    private const int Step = 15;

    public static int ClampMinute(int minute) =>
        Math.Max(0, Math.Min(MinutesInDay - 1, minute)) / Step * Step;

    public static bool IsActive(int now, bool enabled, bool scheduled, int start, int end)
    {
        if (!enabled || !scheduled)
        {
            return enabled;
        }

        return start <= end ? start <= now && now < end : now >= start || now < end;
    }
}
