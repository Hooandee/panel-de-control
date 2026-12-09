using System.Collections.Concurrent;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace PanelDeControl.Hardware.Themes;

/// <summary>
/// Stable Steam class name to Steam client beta class name, from <c>data/steam-classes/map.json</c>.
/// Themes keep writing the stable names; the union step also accepts the beta name.
/// </summary>
public sealed class SteamClassMap
{
    private const string ResourceName = "PanelDeControl.Hardware.Themes.steam-class-map.json";
    private static readonly Lazy<SteamClassMap> Shared = new(LoadEmbedded);

    private readonly IReadOnlyDictionary<string, string> pairs;
    private readonly Lazy<HashSet<string>> betaNames;
    private readonly Lazy<KeyValuePair<string, string>[]> stableEntries;
    private readonly ConcurrentDictionary<string, string?> fragments = new(StringComparer.Ordinal);

    public SteamClassMap(
        IReadOnlyDictionary<string, string> pairs,
        string? stableClstamp = null,
        string? betaClstamp = null,
        IReadOnlySet<string>? stableKeys = null)
    {
        this.pairs = pairs;
        stableEntries = new Lazy<KeyValuePair<string, string>[]>(() =>
            pairs.Where(pair => stableKeys is null || stableKeys.Contains(pair.Key)).ToArray());
        betaNames = new Lazy<HashSet<string>>(() => new HashSet<string>(pairs.Values, StringComparer.Ordinal));
        StableClstamp = stableClstamp;
        BetaClstamp = betaClstamp;
        var canonical = new StringBuilder();
        canonical.Append(stableClstamp).Append('\n').Append(betaClstamp).Append('\n');
        foreach (var pair in pairs.OrderBy(pair => pair.Key, StringComparer.Ordinal))
        {
            canonical.Append(pair.Key).Append('=').Append(pair.Value).Append('\n');
        }

        Fingerprint = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(canonical.ToString())))[..16];
    }

    public static SteamClassMap Embedded => Shared.Value;

    public static SteamClassMap Empty { get; } = new(new Dictionary<string, string>());

    public string Fingerprint { get; }

    public string? StableClstamp { get; }

    public string? BetaClstamp { get; }

    public int Count => pairs.Count;

    /// <summary>The token is a stable key, a legible alias or a beta name of the map.</summary>
    public bool Knows(string token) => pairs.ContainsKey(token) || betaNames.Value.Contains(token);

    public bool TryGetBeta(string stable, out string beta)
    {
        if (pairs.TryGetValue(stable, out var found))
        {
            beta = found;
            return true;
        }

        beta = string.Empty;
        return false;
    }

    /// <summary>The fragment is a substring of exactly one stable key; returns that key's beta name.</summary>
    public bool TryGetBetaByFragment(string fragment, out string beta)
    {
        var found = fragments.GetOrAdd(fragment, value =>
        {
            string? only = null;
            foreach (var (key, candidate) in stableEntries.Value)
            {
                if (key.Contains(value, StringComparison.Ordinal))
                {
                    if (only is not null)
                    {
                        return null;
                    }

                    only = candidate;
                }
            }

            return only;
        });
        beta = found ?? string.Empty;
        return found is not null;
    }

    public static SteamClassMap Parse(string json)
    {
        using var document = JsonDocument.Parse(json);
        var root = document.RootElement;
        if (root.ValueKind != JsonValueKind.Object || !root.TryGetProperty("map", out var map) || map.ValueKind != JsonValueKind.Object)
        {
            throw new FormatException("Steam class map must have a map object");
        }

        var pairs = new Dictionary<string, string>(StringComparer.Ordinal);
        Collect(map, pairs);
        var stableKeys = new HashSet<string>(pairs.Keys, StringComparer.Ordinal);
        if (root.TryGetProperty("aliases", out var aliases) && aliases.ValueKind == JsonValueKind.Object)
        {
            Collect(aliases, pairs);
        }

        return new SteamClassMap(pairs, Clstamp(root, "stable"), Clstamp(root, "beta"), stableKeys);
    }

    private static void Collect(JsonElement source, Dictionary<string, string> pairs)
    {
        foreach (var entry in source.EnumerateObject())
        {
            if (entry.Value.ValueKind == JsonValueKind.String && entry.Name.Length > 0 && entry.Value.GetString() is { Length: > 0 } beta)
            {
                pairs.TryAdd(entry.Name, beta);
            }
        }
    }

    private static string? Clstamp(JsonElement root, string channel) =>
        root.TryGetProperty(channel, out var node) && node.ValueKind == JsonValueKind.Object
            && node.TryGetProperty("clstamp", out var stamp) && stamp.ValueKind == JsonValueKind.String
                ? stamp.GetString()
                : null;

    private static SteamClassMap LoadEmbedded()
    {
        using var stream = typeof(SteamClassMap).Assembly.GetManifestResourceStream(ResourceName)
            ?? throw new InvalidOperationException("The Steam class map is missing from the build");
        using var reader = new StreamReader(stream, Encoding.UTF8);
        return Parse(reader.ReadToEnd());
    }
}
