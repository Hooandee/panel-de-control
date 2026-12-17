using PanelDeControl.Core.Upscalers;

namespace PanelDeControl.Hardware.Upscalers;

/// <summary>Reads what an installed game's logs say right now; the OptiScaler log is parsed again only after it changed.</summary>
public class InGameFactsReader
{
    private readonly Func<InstalledUpscaler, bool> isInstalled;
    private readonly string anrProvider;
    private (string Key, OptiScalerLogReport Report)? cached;
    private (string Key, HelixLogFacts Facts)? helixCached;

    public InGameFactsReader(Func<InstalledUpscaler, bool> isInstalled, string anrProvider)
    {
        this.isInstalled = isInstalled;
        this.anrProvider = anrProvider;
    }

    /// <summary>Null when the install is gone: nothing to say.</summary>
    /// <param name="startedAt">When the running game started (Unix seconds): a log from an earlier session says nothing about this one.</param>
    public virtual InGameFacts? Read(StoredUpscaler stored, UpscalerBuild? build, DateTimeOffset now, double startedAt = 0)
    {
        var install = stored.Install;
        var since = Math.Max(stored.InstalledAt, startedAt);
        if (!isInstalled(install))
        {
            return null;
        }

        var label = UpscalerLabel.Badge(build, install.Options.Model) ?? install.Build;
        var frameGen = install.Options.FrameGen;
        var route = install.Options.FrameGenRoute;
        if (install.Engine == "dll")
        {
            return new InGameFacts { Label = label, Engine = "dll", FrameGen = frameGen, FrameGenRoute = route };
        }

        if (install.Engine == "helixsr")
        {
            var facts = HelixFacts(install, since);
            return new InGameFacts
            {
                Label = label,
                Engine = "helixsr",
                Active = HelixLog.Verdict(facts) == OptiScalerLog.Active,
                FrameGen = frameGen,
                FrameGenRoute = route,
            };
        }

        if (string.IsNullOrEmpty(install.Target))
        {
            return null;
        }

        var report = Report(install.Target, since, install.Build.StartsWith("dittosr-", StringComparison.Ordinal));
        var active = OptiScalerLog.Verdict(report) == OptiScalerLog.Active;
        bool? generating = null;
        if (report.FrameGenerationBlind is null)
        {
            if (report.FrameGenerationState is not null)
            {
                generating = report.FrameGenerationState == "true" && report.FrameGeneration is not null;
            }
            else if (report.FrameGeneration is not null)
            {
                generating = true;
            }
        }

        if (frameGen && route == UpscalerPlanner.HelixFgRoute)
        {
            generating = null;
        }
        else if (install.InstalledFgProvider == "anr" && frameGen && route == "anr")
        {
            generating = AnrGenerating(install.Target, now.UtcDateTime);
        }

        return new InGameFacts
        {
            Label = label,
            Engine = install.Engine,
            Active = active,
            Observation = OptiScalerLog.ProviderObservationOf(report),
            Fallback = OptiScalerLog.FallbackOf(install.Engine, install.Build, report),
            RenderHeight = report.InitialResolution?.RenderHeight,
            OutputHeight = report.InitialResolution?.OutputHeight,
            FrameGen = frameGen,
            FrameGenRoute = route,
            Generating = generating,
        };
    }

    private HelixLogFacts HelixFacts(InstalledUpscaler install, double since)
    {
        var storage = Path.Combine(install.Target, HelixLog.Storage);
        var key = string.Join(
            "|",
            Stamp(install.Log),
            Stamp(string.IsNullOrEmpty(install.Log) ? string.Empty : Path.Combine(Path.GetDirectoryName(install.Log) ?? string.Empty, HelixLog.FileName)),
            Stamp(install.HelixFile),
            Stamp(Path.Combine(storage, HelixLog.StorageProvider)),
            Stamp(Path.Combine(storage, HelixLog.FileName)),
            since);
        if (helixCached is { } hit && hit.Key == key)
        {
            return hit.Facts;
        }

        var facts = HelixLog.ReadInstall(install, since);
        helixCached = (key, facts);
        return facts;
    }

    private static string Stamp(string path)
    {
        try
        {
            if (string.IsNullOrEmpty(path))
            {
                return string.Empty;
            }

            var info = new FileInfo(path);
            return info.Exists ? $"{info.FullName}:{info.Length}:{info.LastWriteTimeUtc.Ticks}" : "-";
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or ArgumentException or NotSupportedException)
        {
            return "?";
        }
    }

    private bool? AnrGenerating(string target, DateTime nowUtc)
    {
        foreach (var folder in new[]
        {
            Path.Combine(target, "custom", anrProvider, "dlssg"),
            Path.Combine(target, "OptiScaler", "custom", anrProvider, "dlssg"),
        })
        {
            if (Directory.Exists(folder))
            {
                return OptiScalerLog.AnrGenerating(folder, nowUtc);
            }
        }

        return null;
    }

    private OptiScalerLogReport Report(string target, double installedAt, bool ditto)
    {
        string key;
        try
        {
            var info = new FileInfo(Path.Combine(target, OptiScalerLog.LogName));
            key = info.Exists ? $"{info.FullName}|{info.Length}|{info.LastWriteTimeUtc.Ticks}|{installedAt}" : string.Empty;
            if (ditto && key.Length > 0)
            {
                var root = Path.Combine(target, "OptiScaler", "custom", "DittoSR");
                foreach (var folder in new[] { "ffx", "ffx_vk", "dlss" })
                {
                    key += "|" + Stamp(Path.Combine(root, folder, "dittosr.log"));
                }
            }
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
            key = string.Empty;
        }

        if (key.Length > 0 && cached is { } hit && hit.Key == key)
        {
            return hit.Report;
        }

        var report = OptiScalerLog.Read(target, UpscalerVerdict.Since(installedAt));
        cached = key.Length > 0 ? (key, report) : null;
        return report;
    }
}
