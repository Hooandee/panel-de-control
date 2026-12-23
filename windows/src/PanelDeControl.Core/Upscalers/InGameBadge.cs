using System.Globalization;

namespace PanelDeControl.Core.Upscalers;

/// <summary>When the in-game badge shows; it defaults to <c>start</c>.</summary>
public static class InGameModes
{
    public const string Off = "off";
    public const string Start = "start";
    public const string Always = "always";
    public const string Default = Start;

    public static readonly TimeSpan StartWindow = TimeSpan.FromSeconds(6);

    /// <summary>How long mode <c>start</c> keeps looking for the upscaler to show up in the logs.</summary>
    public static readonly TimeSpan GiveUpAfter = TimeSpan.FromSeconds(60);

    public static bool IsValid(string? mode) => mode is Off or Start or Always;

    public static string Normalize(string? mode) => IsValid(mode) ? mode! : Default;
}

public enum BadgeTone
{
    Normal,
    Muted,
    Warn,
}

public sealed class BadgeSpan
{
    public BadgeSpan(string text, BadgeTone tone)
    {
        Text = text;
        Tone = tone;
    }

    public string Text { get; }

    public BadgeTone Tone { get; }
}

/// <summary>One opaque box of the badge: its spans sit side by side.</summary>
public sealed class BadgeLine
{
    public BadgeLine(IReadOnlyList<BadgeSpan> spans)
    {
        Spans = spans;
    }

    public IReadOnlyList<BadgeSpan> Spans { get; }

    public string Text => string.Join(" ", Spans.Select(span => span.Text));
}

/// <summary>What the badge says about one game right now.</summary>
public sealed class InGameFacts
{
    public string Label { get; set; } = "";

    public string Engine { get; set; } = "optiscaler";

    /// <summary>The log shows the upscaler running. DLL mode has no log, so it never is.</summary>
    public bool Active { get; set; }

    public ProviderObservation? Observation { get; set; }

    public Fsr4Fallback? Fallback { get; set; }

    public int? RenderHeight { get; set; }

    public int? OutputHeight { get; set; }

    public bool FrameGen { get; set; }

    public string? FrameGenRoute { get; set; }

    /// <summary>Null while the log has not said either way.</summary>
    public bool? Generating { get; set; }

    public bool InstalledDll => Engine == "dll";
}

/// <summary>The badge's words in the seven languages the product ships.</summary>
public sealed class InGameText
{
    private static readonly Dictionary<string, string[]> Table = new(StringComparer.Ordinal)
    {
        ["zh"] = new[] { "{0} 在此游戏中不可用 · 正在使用 {1}", "{0} 在此游戏中不可用", "正在生成帧", "已暂停", "已配置", "{1} 已启用 · {0} 配置" },
        ["es"] = new[] { "{0} no disponible en este juego · usando {1}", "{0} no disponible en este juego", "Generando frames", "Pausado", "Configurado", "{1} activo · perfil {0}" },
        ["en"] = new[] { "{0} not available in this game · using {1}", "{0} not available in this game", "Generating frames", "Paused", "Configured", "{1} active · {0} profile" },
        ["de"] = new[] { "{0} in diesem Spiel nicht verfügbar · nutzt {1}", "{0} in diesem Spiel nicht verfügbar", "Frames werden generiert", "Pausiert", "Konfiguriert", "{1} aktiv · Profil {0}" },
        ["fr"] = new[] { "{0} indisponible dans ce jeu · utilise {1}", "{0} indisponible dans ce jeu", "Génération de frames active", "En pause", "Configuré", "{1} actif · profil {0}" },
        ["it"] = new[] { "{0} non disponibile in questo gioco · uso {1}", "{0} non disponibile in questo gioco", "Generazione di frame attiva", "In pausa", "Configurato", "{1} attivo · profilo {0}" },
        ["pt"] = new[] { "{0} indisponível neste jogo · usando {1}", "{0} indisponível neste jogo", "Gerando frames", "Pausado", "Configurado", "{1} ativo · perfil {0}" },
    };

    private readonly string[] words;

    public InGameText(string? language)
    {
        var key = (language ?? string.Empty).Split('-', '_')[0].ToLowerInvariant();
        words = Table.TryGetValue(key, out var found) ? found : Table["en"];
    }

    public static InGameText ForCulture(CultureInfo culture) => new(culture.Name);

    public string Fallback(Fsr4Fallback fallback) => string.Format(
        CultureInfo.InvariantCulture,
        fallback.Observed is null ? words[1] : fallback.Reason == "fsr3_active" ? words[5] : words[0],
        fallback.Requested,
        fallback.Observed);

    public string Generating => words[2];

    public string Paused => words[3];

    public string Configured => words[4];
}

/// <summary>The lines of the badge.</summary>
public static class InGameContent
{
    public static bool HasContent(InGameFacts? facts) => facts is not null && (facts.InstalledDll || facts.Active);

    public static IReadOnlyList<BadgeLine> Lines(InGameFacts facts, InGameText text)
    {
        var lines = new List<BadgeLine>();
        if (!HasContent(facts))
        {
            return lines;
        }

        var first = new List<BadgeSpan>
        {
            facts.Fallback is { } fallback
                ? new BadgeSpan(text.Fallback(fallback), BadgeTone.Warn)
                : new BadgeSpan(ObservedProvider(facts) ?? (facts.Engine == "optiscaler" ? "OptiScaler" : facts.Label), BadgeTone.Normal),
        };
        lines.Add(new BadgeLine(first));
        if (facts.FrameGen)
        {
            var state = facts.Generating switch
            {
                true => text.Generating,
                false => text.Paused,
                _ => text.Configured,
            };
            lines.Add(new BadgeLine(new[]
            {
                new BadgeSpan(FrameGenName(facts.FrameGenRoute), BadgeTone.Normal),
                new BadgeSpan(state, BadgeTone.Muted),
            }));
        }

        return lines;
    }

    public static string FrameGenName(string? route) => route switch
    {
        "anr" => "Apex ANR",
        UpscalerPlanner.HelixFgRoute => UpscalerPlanner.HelixFgProvider,
        _ => "OptiScaler",
    };

    public static string? ObservedProvider(InGameFacts facts)
    {
        if (facts.InstalledDll || facts.Observation is not { } observation || observation.Source is not ("optiscaler_log" or "dittosr_log")
            || string.IsNullOrEmpty(observation.Name))
        {
            return null;
        }

        var version = observation.Confidence == "log_provider" ? observation.Version : null;
        var model = version is not null ? observation.Model : null;
        return string.Join(" ", new[] { observation.Name, version, model }.Where(part => !string.IsNullOrEmpty(part)));
    }
}

/// <summary>Whether the badge shows, decided from the mode, the game in front and a clock handed in.</summary>
public sealed class InGameBadgePolicy
{
    private const int RememberedRuns = 32;

    private readonly HashSet<string> started = new(StringComparer.Ordinal);
    private DateTimeOffset windowEnds;
    private string? windowRun;
    private string? seenRun;
    private DateTimeOffset seenAt;

    /// <summary>False once nothing the logs say could still make the badge show for this run, so they need not be read.</summary>
    public bool CanShow(DateTimeOffset now, string mode, string run)
    {
        if (seenRun != run)
        {
            seenRun = run;
            seenAt = now;
        }

        return mode switch
        {
            InGameModes.Always => true,
            InGameModes.Start => started.Contains(run) ? windowRun == run && now < windowEnds : now - seenAt <= InGameModes.GiveUpAfter,
            _ => false,
        };
    }

    /// <param name="run">The game in front (its app id and the process it runs as), or null when none is.</param>
    public bool Visible(DateTimeOffset now, string mode, string? run, bool hasContent)
    {
        if (run is null || !hasContent)
        {
            return false;
        }

        if (started.Add(run))
        {
            if (started.Count > RememberedRuns)
            {
                started.Clear();
                started.Add(run);
            }

            windowRun = run;
            windowEnds = now + InGameModes.StartWindow;
        }

        return mode switch
        {
            InGameModes.Always => true,
            InGameModes.Start => windowRun == run && now < windowEnds,
            _ => false,
        };
    }
}
