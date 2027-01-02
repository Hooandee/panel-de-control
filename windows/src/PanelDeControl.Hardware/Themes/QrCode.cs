using QRCoder;

namespace PanelDeControl.Hardware.Themes;

public static class QrCode
{
    /// <summary>One string per row, quiet zone included: 1 is dark.</summary>
    public static string[] Rows(string text)
    {
        using var code = QRCodeGenerator.GenerateQrCode(text, QRCodeGenerator.ECCLevel.M);
        return code.ModuleMatrix.Select(row => string.Concat(row.Cast<bool>().Select(dark => dark ? '1' : '0'))).ToArray();
    }
}
