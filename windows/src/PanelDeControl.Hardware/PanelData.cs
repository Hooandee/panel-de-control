namespace PanelDeControl.Hardware;

internal static class PanelData
{
    // Unpackaged helpers such as tar.exe need the physical path, not redirected LocalAppData.
    public static string Folder(string name)
    {
        var local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        var family = PackagedPipeClient.CurrentFamilyName();
        if (!string.IsNullOrEmpty(family))
        {
            local = Path.Combine(local, "Packages", family, "LocalCache", "Local");
        }

        return Path.Combine(local, "PanelDeControl", name);
    }
}
