using System.Xml.Linq;

namespace PanelDeControl.Hardware;

public static class PackageVersion
{
    // The companion runs from a folder inside the package; its manifest names the version people install.
    public static string? Read()
    {
        try
        {
            var folder = new DirectoryInfo(AppContext.BaseDirectory);
            for (var depth = 0; folder is not null && depth < 3; depth++, folder = folder.Parent)
            {
                var manifest = Path.Combine(folder.FullName, "AppxManifest.xml");
                if (File.Exists(manifest))
                {
                    return XDocument.Load(manifest).Root?
                        .Elements().FirstOrDefault(element => element.Name.LocalName == "Identity")?
                        .Attribute("Version")?.Value;
                }
            }
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or System.Xml.XmlException)
        {
        }

        return typeof(PackageVersion).Assembly.GetName().Version?.ToString();
    }
}
