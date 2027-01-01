using System.Text.Json;

namespace PanelDeControl.Hardware.Themes;

/// <summary><c>none</c>, <c>install</c>, <c>update</c>, <c>return</c> to an older stable build, or <c>needs_panel</c>.</summary>
public sealed record ReleaseOffer(string Channel, string Action, ReleaseBuild? Build = null)
{
    public const string None = "none";
    public const string Install = "install";
    public const string Update = "update";
    public const string Return = "return";
    public const string NeedsPanel = "needs_panel";

    public bool Installable => Build is not null && Action is Install or Update or Return;

    /// <summary><c>pages</c>, or <c>connect</c> when the build is early.</summary>
    public string? Source => !Installable ? null : Build!.IsPublic ? "pages" : "connect";
}

/// <summary>Which build each product offers on this device.</summary>
public static class ReleaseChannels
{
    public const string Stable = "stable";
    public const string Early = "early";

    public static IReadOnlyList<string> All { get; } = new[] { Stable, Early };

    public static string Current(ReleaseProduct product, string? saved, string? installed)
    {
        if (!product.Channels.ContainsKey(Stable))
        {
            return Early;
        }

        if (saved is not null && All.Contains(saved))
        {
            return saved;
        }

        if (installed is null || !product.Channels.ContainsKey(Early))
        {
            return Stable;
        }

        // A build the list no longer names, past stable: it came from early.
        var fromEarly = product.Builds.TryGetValue(installed, out var build)
            ? !build.IsPublic
            : ReleaseList.IsVersion(installed) && ReleaseList.CompareVersions(installed, product.Channels[Stable]) > 0;
        return fromEarly ? Early : Stable;
    }

    /// <summary>What a channel points at; a product without early builds serves its stable one there.</summary>
    public static ReleaseBuild Published(ReleaseProduct product, string channel) =>
        product.Builds[product.Channels.TryGetValue(channel, out var version) ? version : product.Channels[Stable]];

    public static ReleaseOffer Resolve(ReleaseProduct product, string? saved, string? installed, Func<string, bool> panelMeets)
    {
        var channel = Current(product, saved, installed);
        var build = Published(product, channel);
        var action = ReleaseOffer.Install;
        if (installed is not null)
        {
            if (!ReleaseList.IsVersion(installed))
            {
                return new ReleaseOffer(channel, ReleaseOffer.None);
            }

            var order = ReleaseList.CompareVersions(build.Version, installed);
            if (order == 0 || (order < 0 && channel == Early))
            {
                return new ReleaseOffer(channel, ReleaseOffer.None);
            }

            action = order > 0 ? ReleaseOffer.Update : ReleaseOffer.Return;
        }

        return new ReleaseOffer(channel, panelMeets(build.MinimumPanel) ? action : ReleaseOffer.NeedsPanel, build);
    }
}

/// <summary>
/// The newest list signed by us that this device has seen. It outlives restarts, so nobody can bring an older one back,
/// and Panel keeps offering what it knew while the published one cannot be read.
/// </summary>
public sealed class NewestReleaseList
{
    private readonly string path;
    private readonly IReadOnlyList<string> keys;
    private readonly object gate = new();
    private ReleaseList? known;
    private bool loaded;
    private bool damaged;
    private bool unsaved;

    public NewestReleaseList(string path, IReadOnlyList<string> keys)
    {
        this.path = path;
        this.keys = keys;
    }

    public ReleaseList? Known
    {
        get
        {
            lock (gate)
            {
                if (!loaded)
                {
                    loaded = TryRead(out known);
                }

                return known;
            }
        }
    }

    /// <summary>False while there is a stored list that cannot be read, so what it names is not known.</summary>
    public bool Readable
    {
        get
        {
            lock (gate)
            {
                _ = Known;
                return loaded && !damaged;
            }
        }
    }

    /// <summary>The newest of the two.</summary>
    /// <exception cref="FormatException">The offered list is not ours.</exception>
    public ReleaseList Offer(byte[] envelope)
    {
        var published = Open(envelope);
        lock (gate)
        {
            var stored = Known;
            if (!loaded)
            {
                throw new FormatException("The stored release list cannot be read");
            }

            if (stored is { } current && (published.Revision < current.Revision || (published.Revision == current.Revision && !unsaved)))
            {
                return current;
            }

            known = published;
            damaged = false;
            unsaved = true;
            try
            {
                AtomicFile.Write(path, envelope);
                unsaved = false;
            }
            catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
            {
                CompanionLog.Write("themes.releases_write", exception);
            }

            return published;
        }
    }

    private ReleaseList Open(byte[] envelope) =>
        ReleaseList.Parse(ReleaseSignature.Open(envelope, keys, ReleaseList.MaximumSignedBytes));

    /// <summary>False when the file cannot be read right now, which does not mean there is none.</summary>
    private bool TryRead(out ReleaseList? stored)
    {
        stored = null;
        try
        {
            if (File.Exists(path))
            {
                stored = new FileInfo(path).Length <= ReleaseList.MaximumSignedBytes
                    ? Open(File.ReadAllBytes(path))
                    : throw new FormatException("The stored release list is too large");
            }

            return true;
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or FormatException)
        {
            CompanionLog.Write("themes.releases_read", exception.GetType().Name);
            damaged = exception is FormatException;
            return damaged;
        }
    }
}

/// <summary>The channel chosen for each product. An unreadable file counts as nothing chosen.</summary>
public sealed class ChannelChoices
{
    private const long MaximumBytes = 64 * 1024;

    private readonly string path;
    private readonly object gate = new();

    public ChannelChoices(string path) => this.path = path;

    public string? Get(string productId)
    {
        lock (gate)
        {
            return Load().GetValueOrDefault(productId);
        }
    }

    public void Set(string productId, string channel)
    {
        if (!ReleaseChannels.All.Contains(channel) || !ThemeCatalog.SafeId.IsMatch(productId))
        {
            throw new ArgumentException("Invalid channel choice", nameof(channel));
        }

        lock (gate)
        {
            var choices = Load();
            if (choices.GetValueOrDefault(productId) != channel)
            {
                choices[productId] = channel;
                AtomicFile.Write(path, JsonSerializer.SerializeToUtf8Bytes(choices));
            }
        }
    }

    private Dictionary<string, string> Load()
    {
        try
        {
            if (File.Exists(path) && new FileInfo(path).Length <= MaximumBytes)
            {
                using var document = JsonDocument.Parse(File.ReadAllBytes(path));
                return document.RootElement.EnumerateObject()
                    .Where(entry => entry.Value.ValueKind == JsonValueKind.String && ThemeCatalog.SafeId.IsMatch(entry.Name) && ReleaseChannels.All.Contains(entry.Value.GetString()!))
                    .GroupBy(entry => entry.Name, StringComparer.Ordinal)
                    .ToDictionary(group => group.Key, group => group.Last().Value.GetString()!, StringComparer.Ordinal);
            }
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or JsonException or InvalidOperationException)
        {
            CompanionLog.Write("themes.channels_read", exception.GetType().Name);
        }

        return new Dictionary<string, string>(StringComparer.Ordinal);
    }
}
