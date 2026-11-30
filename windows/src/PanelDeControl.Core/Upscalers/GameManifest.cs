using PanelDeControl.Core.Data;

namespace PanelDeControl.Core.Upscalers;

/// <summary>What a reinstall or switch leaves in the game that Panel created, so the install that follows records it as Panel's.</summary>
public sealed class GameCarry
{
    public GameCarry(IReadOnlyList<string> files, IReadOnlyList<string> dirs, IReadOnlyList<string>? preexisting)
    {
        Files = files;
        Dirs = dirs;
        Preexisting = preexisting;
    }

    public IReadOnlyList<string> Files { get; }

    public IReadOnlyList<string> Dirs { get; }

    public IReadOnlyList<string>? Preexisting { get; }
}

/// <summary>
/// What an install put in a game folder, kept in <c>.pdc-upscaler/manifest.json</c> with the same fields and order
/// the Linux backend writes. A file's hash is null while it is being placed or when Panel rewrites it later (the INI).
/// </summary>
public sealed class GameManifest
{
    public const string Folder = ".pdc-upscaler";
    public const string FileName = "manifest.json";

    public List<KeyValuePair<string, string?>> Files { get; } = new();

    public List<string> Backups { get; } = new();

    public List<string> Dirs { get; } = new();

    /// <summary>Recipe configuration files restored key by key.</summary>
    public DataValue Configuration { get; set; } = new DataObject(Array.Empty<KeyValuePair<string, DataValue>>());

    /// <summary>Files that are Panel's whatever their hash now (a user's mod the game rewrites); removed regardless.</summary>
    public List<string> Owned { get; } = new();

    /// <summary>REFramework's runtime files the game folder already had at install; null when no snapshot was taken, so nothing generated is cleaned.</summary>
    public List<string>? Preexisting { get; set; }

    /// <summary>Panel-created files a reinstall or switch kept in the game (ReShade.ini): the install that follows must still count them as Panel's, not the game's.</summary>
    public List<string> Carried { get; } = new();

    public bool Incomplete { get; set; }

    public string? Engine { get; set; }

    /// <summary>Panel's libraries and the game's saved originals are read-only: the game's launcher deletes unknown DLLs.</summary>
    public bool ReadOnly { get; set; }

    public bool HasConfiguration => Configuration is DataObject { Count: > 0 };

    /// <summary>NTFS names a file whatever its case, so two spellings are one manifest entry there.</summary>
    public static StringComparer PathComparer { get; } = System.Runtime.InteropServices.RuntimeInformation.IsOSPlatform(System.Runtime.InteropServices.OSPlatform.Windows) ? StringComparer.OrdinalIgnoreCase : StringComparer.Ordinal;

    public string? Hash(string relative) => Files.FirstOrDefault(pair => PathComparer.Equals(pair.Key, relative)).Value;

    public bool Owns(string relative) => Files.Any(pair => PathComparer.Equals(pair.Key, relative));

    public void Set(string relative, string? hash)
    {
        var index = Files.FindIndex(pair => PathComparer.Equals(pair.Key, relative));
        if (index >= 0)
        {
            Files[index] = new KeyValuePair<string, string?>(relative, hash);
        }
        else
        {
            Files.Add(new KeyValuePair<string, string?>(relative, hash));
        }
    }

    public static GameManifest? Parse(string text)
    {
        DataObject document;
        try
        {
            document = DataValue.Parse(text) as DataObject ?? throw new DataFormatException("not_object");
        }
        catch (DataFormatException)
        {
            return null;
        }
        var manifest = new GameManifest();
        if (document.Get("files") is DataObject files)
        {
            foreach (var member in files.Members)
            {
                manifest.Files.Add(new KeyValuePair<string, string?>(member.Key, (member.Value as DataString)?.Value));
            }
        }
        manifest.Backups.AddRange(DataValue.StringItems(document.Get("backups")));
        manifest.Dirs.AddRange(DataValue.StringItems(document.Get("dirs")));
        if (document.Get("configuration") is { } configuration)
        {
            manifest.Configuration = configuration;
        }
        manifest.Owned.AddRange(DataValue.StringItems(document.Get("owned")));
        if (document.Get("preexisting") is DataArray)
        {
            manifest.Preexisting = DataValue.StringItems(document.Get("preexisting")).ToList();
        }
        manifest.Carried.AddRange(DataValue.StringItems(document.Get("carried")));
        manifest.Incomplete = document.Get("incomplete") is DataBool { Value: true };
        manifest.Engine = (document.Get("engine") as DataString)?.Value;
        manifest.ReadOnly = document.Get("read_only") is DataBool { Value: true };
        return manifest;
    }

    public string ToJson()
    {
        var members = new List<KeyValuePair<string, DataValue>>
        {
            Member("files", new DataObject(Files.Select(pair => Member(pair.Key, pair.Value is null ? DataNull.Instance : new DataString(pair.Value))).ToList())),
            Member("backups", new DataArray(Backups.Select(name => (DataValue)new DataString(name)).ToList())),
            Member("dirs", new DataArray(Dirs.Select(name => (DataValue)new DataString(name)).ToList())),
            Member("configuration", Configuration),
            Member("owned", new DataArray(Owned.OrderBy(name => name, StringComparer.Ordinal).Select(name => (DataValue)new DataString(name)).ToList())),
        };
        if (Incomplete)
        {
            members.Add(Member("incomplete", new DataBool(true)));
        }
        if (Engine is not null)
        {
            members.Add(Member("engine", new DataString(Engine)));
        }
        if (ReadOnly)
        {
            members.Add(Member("read_only", new DataBool(true)));
        }
        if (Preexisting is not null)
        {
            members.Add(Member("preexisting", new DataArray(Preexisting.Select(name => (DataValue)new DataString(name)).ToList())));
        }
        if (Carried.Count > 0)
        {
            members.Add(Member("carried", new DataArray(Carried.Select(name => (DataValue)new DataString(name)).ToList())));
        }
        return PythonJson.Write(new DataObject(members));
    }

    private static KeyValuePair<string, DataValue> Member(string key, DataValue value) => new(key, value);
}
