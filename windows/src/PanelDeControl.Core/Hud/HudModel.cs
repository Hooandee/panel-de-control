using System.Text.RegularExpressions;
using PanelDeControl.Core.Data;

namespace PanelDeControl.Core.Hud;

public static class HudModel
{
    private const int Version = 1;
    private const string DefaultActive = "gallery:nitido";
    private const string GalleryPrefix = "gallery:";
    private const double DefaultGap = 0.8;
    private const int MaxLayouts = 30;
    private const int MaxPieces = 40;
    private const int MaxStops = 6;
    private const int MaxText = 60;

    private static readonly string[] Experiences =
    [
        "esencial", "fluidez", "estado", "marcador", "discreto", "termico", "analisis",
        "cuadro", "linea", "autonomia", "sesion",
    ];
    private static readonly string[] Gallery =
    [
        .. Experiences,
        "nitido", "punto", "cinta", "cristal", "arena", "salpicadero",
        "sector", "horizonte", "traza", "fosforo", "neon", "orbita",
        "nixie", "segmentos", "hifi", "estudio", "tactico", "mecha",
        "bolsillo", "suizo", "gala", "caramelo", "revista", "holo",
        "letrero", "synthwave", "visor", "radar", "vintage", "retro", "vapor", "lofi",
        "cupertino", "material",
    ];
    private static readonly Dictionary<string, string> LegacyGallery = new(StringComparer.Ordinal)
    {
        ["margen"] = "nitido", ["cabina"] = "horizonte", ["boxes"] = "sector",
        ["tacometro"] = "salpicadero", ["osciloscopio"] = "traza",
    };
    private static readonly string[] Metrics =
    [
        "fps", "low1", "frametime", "cpu_load", "gpu_load", "cpu_temp", "gpu_temp", "battery_temp", "tdp",
        "power", "battery", "battery_time", "battery_power", "battery_compact", "fps_per_watt", "margin_30",
        "margin_40", "margin_60", "ram", "vram", "fan", "clock", "date", "session", "playtime", "fg_mult", "fg_base",
    ];
    private static readonly string[] MetricShapes = ["text", "pill", "ring", "bar", "graph", "gauge", "tape", "blocks", "dial"];
    private static readonly string[] TextShapes = ["text", "pill"];
    private static readonly string[] Anchors = ["tl", "tr", "bl", "br", "tc", "bc"];
    private static readonly string[] Fonts =
    [
        "inter", "space", "orbitron", "pixel", "mono", "b612", "barlow", "michroma",
        "seg7", "dots", "silk", "chakra", "fredoka", "bodoni", "poster", "stencil", "nixie",
    ];
    private static readonly string[] Shadows = ["none", "soft", "glow"];
    private static readonly string[] Finishes = ["glass", "crt", "lcd", "vfd", "nixie", "brushed", "paper", "enamel", "holo", "hazard", "tube", "bevel"];
    private static readonly string[] Frames = ["brackets", "chamfer"];
    private static readonly Regex Hex = new("^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$", RegexOptions.CultureInvariant);

    public static bool CanRead(string json) => Read(json) is not null;

    private static DataObject? Read(string? json)
    {
        try
        {
            return json is not null && DataValue.Parse(json) is DataObject input
                && input.Get("version") is null or DataNumber { Real: Version } or DataBool { Value: true } ? input : null;
        }
        catch (Exception exception) when (exception is DataFormatException or OverflowException)
        {
            return null;
        }
    }

    public static string Normalize(string? json)
    {
        var input = Read(json);
        var layouts = new List<KeyValuePair<string, DataValue>>();
        if (input?.Get("layouts") is DataObject source)
        {
            foreach (var member in source.Members)
            {
                if (layouts.Count == MaxLayouts)
                {
                    break;
                }
                if (member.Key.Length == 0 || member.Value is not DataObject rawLayout)
                {
                    continue;
                }

                var id = Truncate(member.Key, 40);
                var layout = Member(id, Layout(id, rawLayout));
                var existing = layouts.FindIndex(item => item.Key == id);
                if (existing < 0)
                {
                    layouts.Add(layout);
                }
                else
                {
                    layouts[existing] = layout;
                }
            }
        }

        var active = String(input?.Get("active")) ?? DefaultActive;
        string? galleryDesign = null;
        if (active.StartsWith(GalleryPrefix, StringComparison.Ordinal))
        {
            galleryDesign = active.Substring(GalleryPrefix.Length);
            if (LegacyGallery.TryGetValue(galleryDesign, out var replacement))
            {
                galleryDesign = replacement;
                active = GalleryPrefix + replacement;
            }
        }

        var rate = (int)Number(input?.Get("rateHz"), 1, 4, 2);
        var result = new List<KeyValuePair<string, DataValue>>
        {
            Member("version", new DataNumber(Version, Version)),
            Member("enabled", new DataBool(input?.Get("enabled") is DataBool { Value: true })),
            Member("mode", new DataString(Choice(input?.Get("mode"), ["v2", "classic"]) ?? "classic")),
            Member("active", new DataString(Gallery.Contains(galleryDesign) || layouts.Any(item => item.Key == active) ? active : DefaultActive)),
            Member("rateHz", new DataNumber(rate, rate)),
            Member("layouts", new DataObject(layouts)),
        };

        if (String(input?.Get("shortcut")) is { } shortcut && HudShortcut.IsValid(shortcut))
        {
            result.Add(Member("shortcut", new DataString(shortcut)));
        }
        if (Experiences.Contains(galleryDesign) && Choice(input?.Get("skin"), Gallery) is { } skin && skin != galleryDesign)
        {
            result.Add(Member("skin", new DataString(skin)));
        }
        return PythonJson.Write(new DataObject(result));
    }

    private static DataObject Layout(string id, DataObject raw)
    {
        var pieces = (raw.Get("pieces") as DataArray)?.Items.OfType<DataObject>()
            .Select(Piece).OfType<DataObject>().Take(MaxPieces).ToArray() ?? Array.Empty<DataObject>();
        var name = Text(raw.Get("name"), 40);

        var result = new List<KeyValuePair<string, DataValue>>
        {
            Member("id", new DataString(id)),
            Member("name", new DataString(string.IsNullOrEmpty(name) ? "HUD" : name!)),
            Member("mode", new DataString(Choice(raw.Get("mode"), ["stack", "free"]) ?? "free")),
            Member("pieces", new DataArray(pieces)),
        };
        AddString(result, "flow", Choice(raw.Get("flow"), ["column"]));
        var gap = Number(raw.Get("gap"), 0, 10, DefaultGap);
        if (gap != DefaultGap)
        {
            result.Add(Member("gap", new DataNumber(null, gap)));
        }
        return new DataObject(result);
    }

    private static DataObject? Piece(DataObject raw)
    {
        var id = Text(raw.Get("id"), 40);
        var kind = String(raw.Get("kind"));
        if (string.IsNullOrEmpty(id) || kind is not ("metric" or "text"))
        {
            return null;
        }

        var isMetric = kind == "metric";
        var shape = Choice(raw.Get("shape"), isMetric ? MetricShapes : TextShapes);
        var text = Text(raw.Get("text"), MaxText);
        var metric = Choice(raw.Get("metric"), Metrics);
        if (shape is null || (isMetric ? metric is null : text is null))
        {
            return null;
        }

        var result = new List<KeyValuePair<string, DataValue>>
        {
            Member("id", new DataString(id!)),
            Member("kind", new DataString(kind)),
        };
        if (isMetric)
        {
            AddString(result, "metric", metric);
        }
        if (!isMetric || !string.IsNullOrEmpty(text))
        {
            AddString(result, "text", text);
        }
        result.Add(Member("shape", new DataString(shape)));
        result.Add(Member("x", new DataNumber(null, Number(raw.Get("x"), 0, 1, 0))));
        result.Add(Member("y", new DataNumber(null, Number(raw.Get("y"), 0, 1, 0))));
        result.Add(Member("anchor", new DataString(Choice(raw.Get("anchor"), Anchors) ?? "tl")));
        AddNonEmpty(result, "group", Text(raw.Get("group"), 20));
        AddFlag(result, raw, "hidden");
        if (isMetric)
        {
            AddString(result, "fallback", Choice(raw.Get("fallback"), Metrics));
        }
        AddNonEmpty(result, "pairWith", Text(raw.Get("pairWith"), 40));
        result.Add(Member("style", Style(raw.Get("style") as DataObject)));
        return new DataObject(result);
    }

    private static DataObject Style(DataObject? raw)
    {
        var result = new List<KeyValuePair<string, DataValue>>
        {
            Member("font", new DataString(Choice(raw?.Get("font"), Fonts) ?? "inter")),
            Member("size", new DataNumber(null, Number(raw?.Get("size"), 1, 20, 3))),
            Member("color", new DataString(Color(raw?.Get("color")) ?? "#ffffff")),
            Member("opacity", new DataNumber(null, Number(raw?.Get("opacity"), 0, 1, 1))),
            Member("radius", new DataNumber(null, Number(raw?.Get("radius"), 0, 100, 0))),
            Member("shadow", new DataString(Choice(raw?.Get("shadow"), Shadows) ?? "none")),
            Member("label", raw?.Get("label") as DataBool ?? new DataBool(true)),
            Member("unit", raw?.Get("unit") as DataBool ?? new DataBool(true)),
        };
        foreach (var key in new[] { "bg", "border", "accent", "tag" })
        {
            AddString(result, key, Color(raw?.Get(key)));
        }
        var skew = Number(raw?.Get("skew"), -45, 45, 0);
        if (skew != 0)
        {
            result.Add(Member("skew", new DataNumber(null, skew)));
        }
        AddString(result, "grid", Choice(raw?.Get("grid"), ["graticule"]));
        AddFlag(result, raw, "scrim");
        AddFlag(result, raw, "lower");
        AddString(result, "finish", Choice(raw?.Get("finish"), Finishes));
        AddString(result, "frame", Choice(raw?.Get("frame"), Frames));
        AddFlag(result, raw, "labelAbove");

        if (raw?.Get("colorRule") is DataObject rule && rule.Get("stops") is DataArray stops)
        {
            var clean = new List<(DataNumber At, DataObject Stop)>();
            foreach (var stop in stops.Items.OfType<DataObject>())
            {
                if (Finite(stop.Get("at")) is not { } at || Color(stop.Get("color")) is not { } color)
                {
                    continue;
                }
                clean.Add((at, new DataObject([Member("at", at), Member("color", new DataString(color))])));
                if (clean.Count == MaxStops)
                {
                    break;
                }
            }
            if (clean.Count != 0)
            {
                var ordered = clean.OrderBy(item => item.At.Real).Select(item => item.Stop).ToArray();
                result.Add(Member("colorRule", new DataObject([Member("stops", new DataArray(ordered))])));
            }
        }
        return new DataObject(result);
    }

    private static string? String(DataValue? value) => (value as DataString)?.Value;

    private static string? Choice(DataValue? value, string[] options) =>
        String(value) is { } text && options.Contains(text) ? text : null;

    private static DataNumber? Finite(DataValue? value) =>
        value is DataNumber number && !double.IsNaN(number.Real) && !double.IsInfinity(number.Real) ? number : null;

    private static double Number(DataValue? value, double low, double high, double fallback) =>
        Finite(value) is { } number ? Math.Min(high, Math.Max(low, number.Real)) : fallback;

    private static string? Color(DataValue? value) =>
        String(value) is { } text && Hex.IsMatch(text) ? text.ToLowerInvariant() : null;

    private static string? Text(DataValue? value, int limit) =>
        String(value) is { } text ? Truncate(text, limit) : null;

    private static string Truncate(string text, int limit)
    {
        // Python slices by Unicode code point. A surrogate pair occupies two UTF-16 code units.
        var end = 0;
        for (var count = 0; count < limit && end < text.Length; count++)
        {
            end += char.IsSurrogatePair(text, end) ? 2 : 1;
        }
        return text.Substring(0, end);
    }

    private static KeyValuePair<string, DataValue> Member(string key, DataValue value) => new(key, value);

    private static void AddString(List<KeyValuePair<string, DataValue>> target, string key, string? value)
    {
        if (value is not null)
        {
            target.Add(Member(key, new DataString(value)));
        }
    }

    private static void AddNonEmpty(List<KeyValuePair<string, DataValue>> target, string key, string? value)
    {
        if (!string.IsNullOrEmpty(value))
        {
            AddString(target, key, value);
        }
    }

    private static void AddFlag(List<KeyValuePair<string, DataValue>> target, DataObject? source, string key)
    {
        if (source?.Get(key) is DataBool { Value: true } flag)
        {
            target.Add(Member(key, flag));
        }
    }
}
