using System.Runtime.InteropServices;

namespace PanelDeControl.Hardware.Hud;

internal sealed class HudInput
{
    private bool down;
    private string? last;
    private string[] keys = [];
    private bool pad;
    private readonly long[] absentUntil = new long[4];

    internal bool Pressed(string? shortcut)
    {
        var changed = last != shortcut;
        if (changed)
        {
            last = shortcut;
            pad = shortcut?.StartsWith("Pad:", StringComparison.Ordinal) == true;
            keys = shortcut?[(pad ? 4 : 0)..].Split('+') ?? [];
        }
        var pressed = keys.Length > 0 && (pad ? PadDown() : KeyboardDown());
        var edge = pressed && !down && !changed;
        down = pressed;
        return edge;
    }

    private bool KeyboardDown() => Key(VirtualKey(keys[^1])) &&
        Key(0x11) == keys.Contains("Ctrl") && Key(0x12) == keys.Contains("Alt") &&
        Key(0x10) == keys.Contains("Shift") && (Key(0x5B) || Key(0x5C)) == keys.Contains("Meta");

    private static bool Key(int key) => key != 0 && (GetAsyncKeyState(key) & 0x8000) != 0;

    private static int VirtualKey(string key) => key switch
    {
        { Length: 1 } => key[0],
        _ when key.StartsWith('F') && int.TryParse(key.AsSpan(1), out var f) => 0x6F + f,
        _ when key.StartsWith("Numpad", StringComparison.Ordinal) => 0x60 + key[^1] - '0',
        "Space" => 32, "Backspace" => 8, "Enter" => 13, "Tab" => 9, "Insert" => 45, "Delete" => 46,
        "Home" => 36, "End" => 35, "PageUp" => 33, "PageDown" => 34, "Pause" => 19,
        "ArrowUp" => 38, "ArrowDown" => 40, "ArrowLeft" => 37, "ArrowRight" => 39,
        "Minus" => 189, "Equal" => 187, "BracketLeft" => 219, "BracketRight" => 221, "Backslash" => 220,
        "Semicolon" => 186, "Quote" => 222, "Backquote" => 192, "Comma" => 188, "Period" => 190, "Slash" => 191,
        _ => 0,
    };

    // The companion turns the ROG Ally's M1 and M2 into F17 and F18 while a shortcut uses them.
    private static bool? MacroDown(string key) => key switch
    {
        "M1" => Key(0x80),
        "M2" => Key(0x81),
        _ => null,
    };

    private bool PadDown()
    {
        if (keys.All(key => MacroDown(key) is not null))
        {
            return keys.All(key => MacroDown(key) == true);
        }
        for (uint index = 0; index < 4; index++)
        {
            // Asking for a controller that isn't there is slow enough to notice in a game.
            if (Environment.TickCount64 < absentUntil[index])
            {
                continue;
            }
            if (XInputGetState(index, out var state) != 0)
            {
                absentUntil[index] = Environment.TickCount64 + 2000;
                continue;
            }
            if (keys.All(key => key switch
            {
                "L2" => state.LeftTrigger > 30,
                "R2" => state.RightTrigger > 30,
                _ => MacroDown(key) ?? (state.Buttons & Mask(key)) != 0,
            }))
            {
                return true;
            }
        }
        return false;
    }

    private static int Mask(string key) => key switch
    {
        "Up" => 1, "Down" => 2, "Left" => 4, "Right" => 8, "Menu" => 16, "View" => 32,
        "L3" => 64, "R3" => 128, "L1" => 256, "R1" => 512,
        "A" => 4096, "B" => 8192, "X" => 16384, "Y" => 32768, _ => 0,
    };

    [StructLayout(LayoutKind.Sequential, Size = 16)]
    private struct State
    {
        public uint Packet;
        public ushort Buttons;
        public byte LeftTrigger;
        public byte RightTrigger;
    }

    [DllImport("user32.dll")]
    private static extern short GetAsyncKeyState(int key);

    [DllImport("xinput1_4.dll")]
    private static extern uint XInputGetState(uint index, out State state);
}
