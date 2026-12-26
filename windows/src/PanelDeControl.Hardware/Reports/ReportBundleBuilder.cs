using System.Text;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using PanelDeControl.Core.Reports;

namespace PanelDeControl.Hardware.Reports;

public sealed record ReportLogSource(string Name, string Path);

public sealed record ReportEnvironment(
    string? PackageVersion,
    string? DeviceKey,
    string? ProductName,
    string? Manufacturer,
    string? BoardName,
    string? OperatingSystem,
    string? OperatingSystemBuild);

/// <summary>
/// Builds the bundle the report service stores: the same schema as the Linux plugin, so the service
/// and the download tool read both, plus a <c>windows</c> section with the machine inventory.
/// </summary>
public static class ReportBundleBuilder
{
    public const string App = "panel-de-control";
    public const int Schema = 7;
    public const int MaximumLogBytes = 200_000;

    // Model-wide identifiers that look like serials to the free-text rule but decide which bug applies.
    private static readonly HashSet<string> ModelWideKeys = new(StringComparer.Ordinal)
    {
        "bios_version", "bios_date", "driver_version", "driver_date", "hardware_id", "inf_name", "sku", "build", "version",
    };

    public static JsonObject Build(
        ReportRequest request,
        ReportEnvironment environment,
        JsonNode? themes,
        JsonNode? capabilityInventory,
        JsonNode? machine,
        IEnumerable<ReportLogSource> logs,
        ReportRedactor redactor,
        JsonNode? upscalers = null)
    {
        var bundle = new JsonObject
        {
            ["schema"] = Schema,
            ["app"] = App,
            ["kind"] = request.Kind == ReportKind.Feature ? "feature" : "bug",
            ["categories"] = new JsonArray(request.Categories.Select(category => (JsonNode?)JsonValue.Create(category)).ToArray()),
            ["text"] = request.Text.Length > ReportRequest.MaximumTextLength
                ? request.Text.Substring(0, ReportRequest.MaximumTextLength)
                : request.Text,
            ["report_ui"] = new JsonObject { ["surface"] = "windows_game_bar" },
            ["environment"] = new JsonObject
            {
                ["platform"] = new JsonObject { ["os"] = "windows" },
                ["plugin_version"] = environment.PackageVersion,
                ["device_key"] = environment.DeviceKey,
                ["product_name"] = environment.ProductName,
                ["product_family"] = environment.Manufacturer,
                ["board_name"] = environment.BoardName,
                ["os"] = environment.OperatingSystem,
                ["kernel"] = environment.OperatingSystemBuild,
            },
            ["capabilities"] = new JsonObject(),
            ["state"] = new JsonObject
            {
                ["themes"] = request.Categories.Contains("themes") ? themes : null,
                ["upscalers"] = request.Categories.Contains("upscalers") ? upscalers : null,
            },
            ["stores"] = new JsonObject(),
            ["logs"] = ReadLogs(logs),
            ["journal"] = new JsonObject(),
            ["kernel"] = new JsonObject(),
            ["sysfs"] = new JsonObject(),
            ["windows"] = new JsonObject
            {
                ["capability_inventory"] = capabilityInventory,
                ["machine"] = machine,
            },
        };
        return (JsonObject)Redact(bundle, redactor, keepSerialRuns: false)!;
    }

    /// <summary>The newest bytes of each log, sharing one budget, starting on a whole line.</summary>
    public static JsonArray ReadLogs(IEnumerable<ReportLogSource> sources, int maximumBytes = MaximumLogBytes)
    {
        var logs = new JsonArray();
        var budget = maximumBytes;
        foreach (var source in sources)
        {
            if (budget <= 0)
            {
                break;
            }

            string text;
            try
            {
                text = Tail(source.Path, budget);
            }
            catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
            {
                logs.Add(new JsonObject { ["name"] = source.Name, ["error"] = exception.GetType().Name });
                continue;
            }

            logs.Add(new JsonObject { ["name"] = source.Name, ["text"] = text });
            budget -= Encoding.UTF8.GetByteCount(text);
        }

        return logs;
    }

    public static JsonNode? Redact(JsonNode? node, ReportRedactor redactor, bool keepSerialRuns)
    {
        switch (node)
        {
            case JsonObject values:
                var redacted = new JsonObject();
                foreach (var (key, value) in values)
                {
                    redacted[key] = ReportRedactor.IsIdentifierKey(key) && value is JsonValue
                        ? "[redacted]"
                        : Redact(value, redactor, keepSerialRuns || ModelWideKeys.Contains(key));
                }

                return redacted;
            case JsonArray items:
                return new JsonArray(items.Select(item => Redact(item, redactor, keepSerialRuns)).ToArray());
            case JsonValue value when value.TryGetValue<string>(out var text):
                return JsonValue.Create(redactor.Redact(text, keepSerialRuns));
            default:
                return node?.DeepClone();
        }
    }

    private static readonly Regex ThemeLine = new(
        @"\[(?<theme>Cromo|Duo|Blades|Vida|Loop|Plaza|Eclipse|Atlas)\] (?<event>launch) " +
        @"(?<detail>type=(?:shortcut|steam) from=(?:home|game|library|menu|launcher) " +
        @"result=(?:requested|sent|running|window|focus-requested|focus-failed|untracked|unconfirmed|window-unconfirmed|interrupted|changed-action|" +
        @"rejected|no-actions|no-window|not-playable|no-handler|resolve-error) ms=[0-9]{1,10})\b|" +
        @"\[(?<theme>Blades)\] (?:(?<event>runtime) (?<detail>result=(?:mounted|stopped|unavailable))|" +
        @"(?<event>home) (?<detail>result=(?:flat|context-lost|webgl))|" +
        @"(?<event>translation) (?<detail>ignored=(?:confirm|secondary))|" +
        @"(?<event>input) (?<detail>source=(?:keyboard|pad) action=(?:confirm|back|secondary))|" +
        @"(?<event>route) (?<detail>section=(?:home|app|library|downloads|media|settings|chat|store|running|other))|" +
        @"(?<event>destination) (?<detail>screen=(?:store|spotlight|demos|extras|dlc|account|profile|news|settings|storage|drive|screenshots|clips|recordings|friends|music|album|conversation|notifications|gameGuide|messages|compare)))(?=\s|""|$)|" +
        @"\[(?<theme>Cromo)\] (?:(?<event>home) (?<detail>result=(?:zero-size|flat|context-lost|buffer-unavailable|allocation-failed|render-failed|recovered))|" +
        @"(?<event>lock-screen) (?<detail>state=(?:active|inactive) scene=(?:hidden|visible))|" +
        @"(?<event>main-menu) (?<detail>result=(?:foreground|gamescope|unknown))|" +
        @"(?<event>qam) (?<detail>viewport=[0-9]{1,5}x[0-9]{1,5} sheet=[0-9]{1,5}x[0-9]{1,5} panel=[0-9]{1,5} overflow=[0-9]{1,5} dpr=[0-9]{1,4})|" +
        @"(?<event>startup-movie) (?<detail>state=(?:active|inactive))|" +
        @"(?<event>panel-glyph) (?<detail>result=failed section=[a-z0-9_-]{1,40}))(?=\s|""|$)",
        RegexOptions.CultureInvariant);

    internal static JsonObject ReadThemeLines(string steamPath)
    {
        var lines = new Queue<JsonNode>();
        foreach (var name in new[] { "webhelper_js.previous.txt", "webhelper_js.txt" })
        {
            string text;
            try
            {
                var path = Path.Combine(steamPath, "logs", name);
                if (File.GetAttributes(path).HasFlag(FileAttributes.ReparsePoint)) continue;
                text = Tail(path, 512 * 1024);
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException) { continue; }
            using var reader = new StringReader(text);
            while (reader.ReadLine() is { } raw)
            {
                var match = ThemeLine.Match(raw);
                if (!match.Success) continue;
                var line = new JsonObject
                {
                    ["source"] = name, ["theme"] = match.Groups["theme"].Value,
                    ["event"] = match.Groups["event"].Value, ["detail"] = match.Groups["detail"].Value,
                };
                var stamp = Regex.Match(raw, @"^\[([0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2})\]");
                if (stamp.Success) line["steam_time"] = stamp.Groups[1].Value;
                lines.Enqueue(line);
                if (lines.Count > 50) lines.Dequeue();
            }
        }
        return new JsonObject { ["schema"] = 1, ["lines"] = new JsonArray(lines.ToArray()) };
    }

    private static string Tail(string path, int maximumBytes)
    {
        using var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
        var start = Math.Max(0, stream.Length - maximumBytes);
        stream.Seek(start, SeekOrigin.Begin);
        using var reader = new StreamReader(stream, new UTF8Encoding(false));
        var text = reader.ReadToEnd();
        if (start > 0)
        {
            var newline = text.IndexOf('\n');
            text = newline >= 0 ? text.Substring(newline + 1) : text;
        }

        return text;
    }
}
