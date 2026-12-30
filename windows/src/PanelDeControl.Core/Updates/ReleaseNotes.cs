using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;

namespace PanelDeControl.Core.Updates;

public sealed class ReleaseNotesLine
{
    public ReleaseNotesLine(string text, bool bullet)
    {
        Text = text;
        Bullet = bullet;
    }

    public string Text { get; }

    public bool Bullet { get; }
}

public sealed class ReleaseNotesSection
{
    public ReleaseNotesSection(string? heading, IReadOnlyList<ReleaseNotesLine> lines)
    {
        Heading = heading;
        Lines = lines;
    }

    public string? Heading { get; }

    public IReadOnlyList<ReleaseNotesLine> Lines { get; }
}

public static class ReleaseNotes
{
    public const int MaximumLength = 32 * 1024;

    private static readonly Dictionary<string, string> Headings = new(StringComparer.Ordinal)
    {
        ["Novedades"] = "es",
        ["What's new"] = "en",
        ["Novità"] = "it",
        ["Neuigkeiten"] = "de",
        ["Novidades em português (Brasil)"] = "pt-BR",
        ["Nouveautés"] = "fr",
        ["新内容"] = "zh-CN",
    };

    private static readonly Regex LanguageHeading = new(@"^###\s+(.+?)\s*$", RegexOptions.CultureInvariant);
    private static readonly Regex Bullet = new(@"^\s*[-*]\s+(.*)$", RegexOptions.CultureInvariant);
    private static readonly Regex Heading = new(@"^\s*#{1,6}\s", RegexOptions.CultureInvariant);
    private static readonly Regex Link = new(@"\[([^\]]+)\]\([^)]+\)", RegexOptions.CultureInvariant);

    public static string? LanguageFor(string? tag)
    {
        var normalized = (tag ?? string.Empty).Replace('_', '-').ToLowerInvariant();
        var primary = normalized.Split('-')[0];
        if (primary == "zh")
        {
            return normalized.StartsWith("zh-tw") || normalized.StartsWith("zh-hk")
                || normalized.StartsWith("zh-mo") || normalized.StartsWith("zh-hant")
                ? null : "zh-CN";
        }
        return primary switch
        {
            "es" or "en" or "it" or "de" or "fr" => primary,
            "pt" => "pt-BR",
            _ => null,
        };
    }

    public static IReadOnlyList<ReleaseNotesSection> ForLanguage(string? body, string? language)
    {
        var lines = (body ?? string.Empty).Replace("\r", string.Empty).Split('\n');
        var sections = new List<(string Heading, string? Language, List<string> Lines)>();
        foreach (var line in lines)
        {
            var heading = LanguageHeading.Match(line);
            if (heading.Success)
            {
                var name = heading.Groups[1].Value;
                sections.Add((name, Headings.TryGetValue(name, out var code) ? code : null, new List<string>()));
            }
            else if (sections.Count > 0)
            {
                sections[sections.Count - 1].Lines.Add(line);
            }
        }

        var translated = sections.Where(section => section.Language is not null)
            .Select(section => (section.Heading, section.Language, Lines: Clean(section.Lines)))
            .Where(section => section.Lines.Count > 0).ToList();
        if (translated.Count == 0)
        {
            var all = Clean(lines);
            return all.Count == 0 ? Array.Empty<ReleaseNotesSection>() : new[] { new ReleaseNotesSection(null, all) };
        }

        var chosen = translated.FindIndex(section => language is not null && section.Language == language);
        if (chosen >= 0)
        {
            return new[] { new ReleaseNotesSection(null, translated[chosen].Lines) };
        }

        var fallback = translated.Where(section => section.Language is "es" or "en").ToList();
        if (fallback.Count == 0)
        {
            fallback = translated.Take(1).ToList();
        }

        return fallback.Count == 1
            ? new[] { new ReleaseNotesSection(null, fallback[0].Lines) }
            : fallback.Select(section => new ReleaseNotesSection(section.Heading, section.Lines)).ToArray();
    }

    private static IReadOnlyList<ReleaseNotesLine> Clean(IEnumerable<string> lines)
    {
        var result = new List<ReleaseNotesLine>();
        foreach (var raw in lines)
        {
            if (string.IsNullOrWhiteSpace(raw) || Heading.IsMatch(raw))
            {
                continue;
            }

            var bullet = Bullet.Match(raw);
            var text = Link.Replace(bullet.Success ? bullet.Groups[1].Value : raw.Trim(), "$1")
                .Replace("**", string.Empty)
                .Replace("`", string.Empty)
                .Trim();
            if (text.Length > 0)
            {
                result.Add(new ReleaseNotesLine(text, bullet.Success));
            }
        }

        return result;
    }
}
