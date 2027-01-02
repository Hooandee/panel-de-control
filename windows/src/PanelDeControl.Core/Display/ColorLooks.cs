namespace PanelDeControl.Core.Display;

/// <summary>The ready-made looks of Linux, without the gamma and vibrance a colour matrix cannot express.</summary>
public static class ColorLooks
{
    public static ColorSettings Oled => new() { Saturation = 140, Contrast = 20 };

    public static ColorSettings Cine(bool oledPanel) => oledPanel
        ? new() { Saturation = 108, Temperature = 10, Contrast = 10 }
        : new() { Saturation = 115, Temperature = 12, Contrast = 18, Black = -12 };

    public static ColorSettings Vivid(bool oledPanel) => oledPanel
        ? new() { Saturation = 130, Contrast = 12 }
        : new() { Saturation = 145, Contrast = 20, Black = -8 };

    public static ColorSettings Comfort(bool oledPanel) => oledPanel
        ? new() { Saturation = 98, Temperature = 30, Contrast = -3 }
        : new() { Saturation = 95, Temperature = 35, Contrast = -5, Black = 5 };

    public static bool Same(ColorSettings left, ColorSettings right) =>
        left.Saturation == right.Saturation &&
        left.Temperature == right.Temperature &&
        left.Contrast == right.Contrast &&
        left.Hue == right.Hue &&
        left.Black == right.Black &&
        left.GainRed == right.GainRed &&
        left.GainGreen == right.GainGreen &&
        left.GainBlue == right.GainBlue;
}
