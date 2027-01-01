using System.Text.Json;
using System.Text.RegularExpressions;

namespace PanelDeControl.Hardware.Themes;

public sealed record ReleaseArtifact(long Size, string Sha256, Uri? Url);

public sealed record ReleaseBuild(
    string Version,
    bool IsPublic,
    string MinimumPanel,
    IReadOnlyDictionary<string, string> Notes,
    IReadOnlyDictionary<string, ReleaseArtifact> Artifacts);

public sealed record ReleaseProduct(
    string Id,
    string Kind,
    string? CssLoaderName,
    IReadOnlyDictionary<string, string> DisplayName,
    IReadOnlyDictionary<string, string> Description,
    string Author,
    string? ExclusiveGroup,
    IReadOnlyDictionary<string, string> Channels,
    IReadOnlyDictionary<string, ReleaseBuild> Builds);

/// <summary>
/// The published releases of every product. Unknown fields are ignored and a product this version cannot read is left
/// out, so the list can grow.
/// </summary>
public sealed record ReleaseList(int Revision, IReadOnlyDictionary<string, ReleaseProduct> Products)
{
    public const int MaximumBytes = 256 * 1024;

    // The list travels inside a JSON string, where every quote and line break takes two bytes.
    public const int MaximumSignedBytes = 2 * MaximumBytes + 4096;

    public const string ThemePlatform = "any";
    private const int MaximumVersionLength = 32;
    private const int MaximumNoteLength = 1_000;

    private static readonly IReadOnlyDictionary<string, string[]> Platforms = new Dictionary<string, string[]>
    {
        ["theme"] = new[] { ThemePlatform },
        ["app"] = new[] { "linux", "windows" },
    };

    private static readonly Regex AppUrl = new(
        @"^https://github\.com/Hooandee/panel-de-control/releases/download/[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*\z",
        RegexOptions.CultureInvariant);

    public static ReleaseList Parse(byte[] payload)
    {
        if (payload.Length > MaximumBytes)
        {
            throw new FormatException("Release list is too large");
        }

        try
        {
            using var document = JsonDocument.Parse(payload);
            var root = document.RootElement;
            var revision = root.GetProperty("revision").GetInt32();
            if (root.GetProperty("schemaVersion").GetInt32() != 2 || revision < 1)
            {
                throw new FormatException("Release list schema is unsupported");
            }

            var products = new Dictionary<string, ReleaseProduct>(StringComparer.Ordinal);
            foreach (var value in root.GetProperty("products").EnumerateArray())
            {
                if (TryProduct(value) is { } product && !products.TryAdd(product.Id, product))
                {
                    throw new FormatException("Release list repeats a product");
                }
            }

            return new ReleaseList(revision, products);
        }
        catch (Exception exception) when (IsMalformed(exception))
        {
            throw new FormatException("Release list is invalid", exception);
        }
    }

    public static bool IsVersion(string? version) =>
        version is { Length: <= MaximumVersionLength } && ThemeCatalog.StableVersion.IsMatch(version);

    /// <summary>Both already checked by <see cref="IsVersion"/>; without leading zeros the longer number is the larger one.</summary>
    public static int CompareVersions(string left, string right)
    {
        foreach (var (a, b) in left.Split('.').Zip(right.Split('.')))
        {
            var order = a.Length != b.Length ? a.Length.CompareTo(b.Length) : string.CompareOrdinal(a, b);
            if (order != 0)
            {
                return order;
            }
        }

        return 0;
    }

    private static bool IsMalformed(Exception exception) =>
        exception is JsonException or KeyNotFoundException or InvalidOperationException or ArgumentException;

    private static ReleaseProduct? TryProduct(JsonElement raw)
    {
        try
        {
            return Product(raw);
        }
        catch (Exception exception) when (exception is FormatException || IsMalformed(exception))
        {
            return null;
        }
    }

    private static ReleaseProduct Product(JsonElement raw)
    {
        var id = Id(raw.GetProperty("id"));
        var kind = raw.GetProperty("kind").GetString() ?? string.Empty;
        Require(Platforms.ContainsKey(kind), "Product kind is unknown");
        var builds = raw.GetProperty("releases").EnumerateArray()
            .Select(release => Build(release, id, kind))
            .ToDictionary(build => build.Version, StringComparer.Ordinal);
        var pointers = raw.GetProperty("channels");
        var channels = new Dictionary<string, string>(StringComparer.Ordinal);
        foreach (var channel in ReleaseChannels.All)
        {
            if (pointers.TryGetProperty(channel, out var pointer))
            {
                channels[channel] = Version(pointer);
            }
        }

        Require(channels.Count > 0 && channels.Values.All(builds.ContainsKey), "Product channels are invalid");
        Require(!channels.TryGetValue(ReleaseChannels.Stable, out var stable) || builds[stable].IsPublic, "Stable build is not public");
        string? name = null;
        if (kind == "theme")
        {
            name = raw.GetProperty("cssLoaderName").GetString() ?? string.Empty;
            Require(ThemeManifest.IsSafeName(name), "Theme name is invalid");
        }

        var author = raw.GetProperty("author").GetString() ?? string.Empty;
        Require(author.Trim().Length > 0 && author.Length <= 80, "Product author is invalid");
        return new ReleaseProduct(
            id,
            kind,
            name,
            ThemeCatalog.Localized(raw.GetProperty("displayName"), 80),
            ThemeCatalog.Localized(raw.GetProperty("description"), 400),
            author,
            raw.TryGetProperty("exclusiveGroup", out var group) ? Id(group) : null,
            channels,
            builds);
    }

    private static ReleaseBuild Build(JsonElement raw, string productId, string kind)
    {
        var version = Version(raw.GetProperty("version"));
        var access = raw.GetProperty("access").GetString();
        Require(access is "public" or "early", "Build access is invalid");
        var isPublic = access == "public";
        var published = raw.GetProperty("artifacts");
        var artifacts = new Dictionary<string, ReleaseArtifact>(StringComparer.Ordinal);
        foreach (var platform in Platforms[kind])
        {
            if (published.TryGetProperty(platform, out var artifact))
            {
                artifacts[platform] = Artifact(artifact, isPublic, url => kind == "theme"
                    ? url == ThemeCatalog.ArtifactUrl(productId, version).AbsoluteUri
                    : AppUrl.IsMatch(url));
            }
        }

        return new ReleaseBuild(
            version,
            isPublic,
            Version(raw.GetProperty("minimumVersions").GetProperty("panel")),
            raw.TryGetProperty("notes", out var notes) ? ThemeCatalog.Localized(notes, MaximumNoteLength) : new Dictionary<string, string>(),
            artifacts);
    }

    private static ReleaseArtifact Artifact(JsonElement raw, bool isPublic, Func<string, bool> expectedUrl)
    {
        var size = raw.GetProperty("size").GetInt64();
        var sha = raw.GetProperty("sha256").GetString() ?? string.Empty;
        Require(size > 0 && size <= ThemeCatalog.MaximumArtifactBytes, "Build artifact size is invalid");
        Require(ThemeCatalog.Sha256Hex.IsMatch(sha), "Build artifact digest is invalid");
        if (!isPublic)
        {
            return new ReleaseArtifact(size, sha, null);
        }

        var url = raw.GetProperty("url").GetString() ?? string.Empty;
        Require(expectedUrl(url), "Build artifact URL is invalid");
        return new ReleaseArtifact(size, sha, new Uri(url));
    }

    private static string Id(JsonElement raw)
    {
        var id = raw.GetString() ?? string.Empty;
        Require(ThemeCatalog.SafeId.IsMatch(id), "Identifier is invalid");
        return id;
    }

    private static string Version(JsonElement raw)
    {
        var version = raw.GetString() ?? string.Empty;
        Require(IsVersion(version), "Build version is invalid");
        return version;
    }

    private static void Require(bool condition, string message)
    {
        if (!condition)
        {
            throw new FormatException(message);
        }
    }
}
