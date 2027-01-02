using System;

namespace PanelDeControl.Core.Display;

/// <summary>When the night warmth applies. Times are minutes of the day on a 15-minute grid.</summary>
public static class NightSchedule
{
    private const int MinutesInDay = 24 * 60;
    private const int Grid = 15;

    public static int ClampMinute(int minute) =>
        Math.Max(0, Math.Min(MinutesInDay - 1, minute)) / Grid * Grid;

    /// <summary>Moves a time of day, going round at midnight.</summary>
    public static int Step(int minute, int change) => (((minute + change) % MinutesInDay) + MinutesInDay) % MinutesInDay;

    public static string Clock(int minute) => $"{minute / 60:00}:{minute % 60:00}";

    public static bool IsActive(int now, bool enabled, bool scheduled, int start, int end)
    {
        if (!enabled || !scheduled)
        {
            return enabled;
        }

        return start <= end ? start <= now && now < end : now >= start || now < end;
    }
}
