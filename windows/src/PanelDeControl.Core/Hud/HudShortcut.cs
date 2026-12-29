using System.Globalization;

namespace PanelDeControl.Core.Hud;

internal static class HudShortcut
{
    private static readonly string[] Modifiers = ["Ctrl", "Alt", "Shift", "Meta"];

    private static readonly HashSet<string> Keys = new(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789".Select(key => key.ToString())
            .Concat(Enumerable.Range(1, 24).Select(number => "F" + number.ToString(CultureInfo.InvariantCulture)))
            .Concat(Enumerable.Range(0, 10).Select(number => "Numpad" + number.ToString(CultureInfo.InvariantCulture)))
            .Concat([
                "Space", "Backspace", "Enter", "Tab", "Insert", "Delete", "Home", "End", "PageUp", "PageDown", "Pause",
                "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Minus", "Equal", "BracketLeft", "BracketRight",
                "Backslash", "Semicolon", "Quote", "Backquote", "Comma", "Period", "Slash",
            ]),
        StringComparer.Ordinal);

    private static readonly HashSet<string> PadButtons = new(
        Enumerable.Range(1, 40).Select(number => "Extra" + number.ToString(CultureInfo.InvariantCulture))
            .Concat([
                "A", "B", "C", "X", "Y", "Z", "L1", "L2", "L3", "L4", "L5", "R1", "R2", "R3", "R4", "R5",
                "Up", "Right", "Left", "Down", "View", "Steam", "Menu", "LeftPad", "RightPad", "QAM", "Legion",
                "M1", "M2", "M3", "M1/M2", "Y1", "Y2", "Y3", "Guide",
            ]),
        StringComparer.Ordinal);

    public static bool IsValid(string value)
    {
        if (value.StartsWith("Pad:", StringComparison.Ordinal))
        {
            if (value.Length > 160)
            {
                return false;
            }
            var buttons = value.Substring(4).Split('+');
            return buttons.All(PadButtons.Contains) && buttons.Distinct(StringComparer.Ordinal).Count() == buttons.Length;
        }

        if (value.Length > 40)
        {
            return false;
        }
        var parts = value.Split('+');
        var modifiers = parts.Take(parts.Length - 1).ToArray();
        return Keys.Contains(parts[parts.Length - 1])
            && modifiers.SequenceEqual(Modifiers.Where(modifiers.Contains));
    }
}
