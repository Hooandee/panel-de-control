namespace PanelDeControl.Core.Telemetry;

public sealed class RyzenPowerLimits
{
    private RyzenPowerLimits(float stapm, float fast, float slow)
    {
        Stapm = stapm;
        Fast = fast;
        Slow = slow;
    }

    public float Stapm { get; }
    public float Fast { get; }
    public float Slow { get; }

    public static bool Supports(uint version) => version is 0x005D0008 or 0x005D0009 or 0x005D000B;

    // Strix Point PM tables start with alternating limit and measured power in watts.
    public static RyzenPowerLimits? Decode(uint version, IReadOnlyList<float> fields)
    {
        if (!Supports(version) || fields.Count < 6 ||
            !Valid(fields[0]) || !Valid(fields[2]) || !Valid(fields[4]))
        {
            return null;
        }

        return new RyzenPowerLimits(fields[0], fields[2], fields[4]);
    }

    private static bool Valid(float watts) => watts is >= 1 and <= 100;
}
