using System.Globalization;
using System.Text.Json.Nodes;
using PanelDeControl.Core.Upscalers;
using PanelDeControl.Hardware.Reports;

namespace PanelDeControl.Hardware.Upscalers;

/// <summary>
/// The <c>upscalers</c> section of a report: what Panel remembers per game, what the game's manifest says, and the
/// last operations. Whatever is not read is null; game folders appear only as <c>&lt;game&gt;/relative</c>.
/// </summary>
public static class UpscalersReportSection
{
    public const int MaximumGames = 12;
    public const int MaximumJournal = 20;
    public const int MaximumNames = 20;

    public const int MaximumLogBytes = 64 * 1024;
    public const int MaximumFailures = 5;
    public const int MaximumHistory = 8;

    /// <param name="device">The Panel device profile key, when known.</param>
    /// <param name="appId">The game the report is about; without it, the game acted on most recently.</param>
    /// <param name="diagnose">The same per-game diagnosis the <c>diagnose</c> operation returns.</param>
    /// <param name="library">How many games each step of the search found.</param>
    public static JsonObject Build(
        UpscalerStateStore store,
        GpuFamilyResult? gpu,
        int? catalogVersion,
        string? device = null,
        string? appId = null,
        Func<string, JsonNode?>? diagnose = null,
        Func<SteamLibraryCensus>? library = null)
    {
        var games = new JsonArray();
        var installed = store.InstalledAppIds
            .Select(id => (AppId: id, Stored: store.Install(id)!))
            .OrderByDescending(item => item.Stored.InstalledAt)
            .Take(MaximumGames);
        foreach (var (gameId, stored) in installed)
        {
            games.Add(Game(store, gameId, stored));
        }

        var journal = new JsonArray();
        foreach (var action in store.RecentActions(MaximumJournal))
        {
            journal.Add(new JsonObject
            {
                ["at"] = action.At,
                ["appid"] = action.AppId,
                ["action"] = action.Action,
                ["state"] = action.State,
                ["build"] = action.Build,
                ["error"] = action.Error,
            });
        }

        return new JsonObject
        {
            ["gpu"] = gpu is null ? null : new JsonObject { ["family"] = gpu.Generation, ["source"] = gpu.Source },
            ["device"] = device,
            ["catalog_version"] = catalogVersion,
            ["library"] = Library(library),
            ["games"] = games,
            ["journal"] = journal,
            ["focus"] = Focus(store, appId, diagnose),
        };
    }

    private static JsonObject? Library(Func<SteamLibraryCensus>? read)
    {
        if (read is null)
        {
            return null;
        }

        try
        {
            var census = read();
            return new JsonObject
            {
                ["roots"] = census.Roots,
                ["libraries"] = census.Libraries,
                ["manifests"] = census.Manifests,
                ["installed"] = census.Installed,
                ["shortcuts"] = census.Shortcuts,
                ["xbox"] = census.Xbox,
                ["listed"] = census.Listed,
            };
        }
        catch (Exception error)
        {
            return new JsonObject { ["error"] = error.GetType().Name };
        }
    }

    /// <summary>The report's game: its full diagnosis and the newest part of the logs its upscaler wrote.</summary>
    private static JsonObject? Focus(UpscalerStateStore store, string? appId, Func<string, JsonNode?>? diagnose)
    {
        appId ??= store.RecentActions(1).LastOrDefault()?.AppId;
        if (appId is null)
        {
            return null;
        }

        JsonNode? diagnosis = null;
        if (diagnose is not null)
        {
            try
            {
                diagnosis = diagnose(appId);
            }
            catch (Exception exception) when (exception is not OperationCanceledException)
            {
                CompanionLog.Write("report.upscalers", exception.GetType().Name);
            }
        }

        var logs = new JsonArray();
        if (store.Install(appId) is { } stored)
        {
            foreach (var source in LogFiles(stored.Install))
            {
                logs.Add(ReportBundleBuilder.ReadLogs(new[] { source }, MaximumLogBytes).FirstOrDefault()?.DeepClone());
            }
        }

        return new JsonObject { ["appid"] = appId, ["diagnosis"] = diagnosis, ["logs"] = logs };
    }

    private static IEnumerable<ReportLogSource> LogFiles(InstalledUpscaler install)
    {
        var candidates = new List<(string Name, string Path)>();
        if (install.Engine == "optiscaler" && install.Target.Length > 0)
        {
            candidates.Add((OptiScalerLog.LogName, Path.Combine(install.Target, OptiScalerLog.LogName)));
        }
        else if (install.Engine == "helixsr")
        {
            if (install.Log.Length > 0)
            {
                candidates.Add(("helixsr-bridge.log", install.Log));
            }

            if (install.Target.Length > 0)
            {
                candidates.Add((HelixLog.FileName, Path.Combine(install.Target, HelixLog.Storage, HelixLog.FileName)));
            }
        }

        foreach (var (name, path) in candidates)
        {
            try
            {
                var info = new FileInfo(path);
                if (!info.Exists || (info.Attributes & FileAttributes.ReparsePoint) != 0)
                {
                    continue;
                }
            }
            catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
            {
                continue;
            }

            yield return new ReportLogSource(name, path);
        }
    }

    private static JsonObject Game(UpscalerStateStore store, string appId, StoredUpscaler stored)
    {
        var install = stored.Install;
        var manifest = ManifestCheck.Verify(install.Target);
        var log = OptiScalerLogFacts.Read(install.Target);
        var report = install.Engine == "optiscaler" ? OptiScalerLog.Read(install.Target, UpscalerVerdict.Since(stored.InstalledAt)) : null;
        var helixFacts = install.Engine == "helixsr" ? HelixLog.ReadInstall(install, stored.InstalledAt) : null;
        var provider = report is null ? null : OptiScalerLog.ProviderObservationOf(report);
        var fallback = report is null ? null : OptiScalerLog.FallbackOf(install.Engine, install.Build, report);
        var lastError = store.Actions(appId).LastOrDefault(action => action.Error is not null)?.Error;
        return new JsonObject
        {
            ["appid"] = appId,
            ["build"] = install.Build,
            ["engine"] = install.Engine,
            ["optiscaler_release"] = install.Options.OptiScalerRelease,
            ["proxy"] = install.Proxy,
            ["installed_at"] = stored.InstalledAt,
            ["manifest"] = new JsonObject
            {
                ["present"] = manifest.Present,
                ["complete"] = manifest.Present ? manifest.Complete : null,
                ["files"] = manifest.Present ? manifest.Files : null,
                ["ok"] = manifest.Present ? manifest.Files - manifest.Missing.Count - manifest.Changed.Count : null,
                ["changed"] = manifest.Present ? manifest.Changed.Count : null,
                ["missing"] = manifest.Present ? manifest.Missing.Count : null,
                ["changed_files"] = manifest.Present ? Names(manifest.Changed) : null,
                ["missing_files"] = manifest.Present ? Names(manifest.Missing) : null,
            },
            ["ini"] = install.Engine == "optiscaler" ? Ini(install) : null,
            ["last_error"] = lastError,
            ["failures"] = new JsonArray(store.Actions(appId).Where(action => action.Error is not null).TakeLast(MaximumFailures)
                .Select(action => (JsonNode?)new JsonObject { ["at"] = action.At, ["action"] = action.Action, ["build"] = action.Build, ["error"] = action.Error }).ToArray()),
            ["history"] = new JsonArray(store.History(appId).TakeLast(MaximumHistory)
                .Select(item => (JsonNode?)new JsonObject { ["at"] = item.At, ["build"] = item.Build, ["proxy"] = item.Proxy, ["result"] = item.Result, ["observed"] = item.Observed }).ToArray()),
            ["log"] = new JsonObject
            {
                ["present"] = log.Present,
                ["modified"] = log.Modified is { } modified ? modified.ToString("O", CultureInfo.InvariantCulture) : null,
                ["upscaler_created"] = log.UpscalerCreated,
                ["verdict"] = report is not null ? OptiScalerLog.Verdict(report) : helixFacts is not null ? HelixLog.Verdict(helixFacts) : null,
                ["stale"] = report?.Stale ?? helixFacts?.Stale,
                ["version"] = report?.Version,
                ["upscaler"] = report?.Upscaler ?? helixFacts?.Upscaler,
                ["input"] = report?.Input,
                ["fg"] = report?.FrameGeneration,
                ["fg_state"] = report?.FrameGenerationState,
                ["fsr4_model"] = report?.Fsr4Model,
                ["provider_name"] = provider?.Name,
                ["provider_version"] = provider?.Version,
                ["provider_confidence"] = provider?.Confidence,
                ["fallback"] = fallback is null ? null : new JsonObject { ["requested"] = fallback.Requested, ["observed"] = fallback.Observed, ["reason"] = fallback.Reason },
                ["texture_failure"] = report?.TextureFailure,
                ["dx11_texture_failed"] = report?.Dx11TextureFailed,
                ["dx11_motion_vectors_missing"] = report?.Dx11MotionVectorsMissing,
                ["errors"] = report?.Errors,
            },
        };
    }

    /// <summary>OptiScaler.ini as it stands, against what Panel last wrote and the keys the user edited by hand.</summary>
    private static JsonObject Ini(InstalledUpscaler install)
    {
        var text = IniDiagnostics.ReadText(install.Target);
        var drift = IniDiagnostics.Drift(install, text, IniDiagnostics.ModifiedAt(install.Target));
        var values = new JsonObject();
        foreach (var pair in IniDiagnostics.Values(text))
        {
            values[pair.Key] = pair.Value;
        }

        var changed = new JsonObject();
        foreach (var change in drift.Keys)
        {
            changed[change.Key] = change.ValueOmitted
                ? new JsonObject { ["value_omitted"] = true }
                : new JsonObject { ["panel"] = change.Panel, ["now"] = change.Now };
        }

        var advanced = new JsonArray();
        foreach (var pair in install.Edited.Take(IniDiagnostics.MaximumAdvanced))
        {
            var request = IniDiagnostics.Request(text, pair.Key, pair.Value);
            advanced.Add(request.Value is null
                ? new JsonObject { ["key"] = request.Key, ["value_omitted"] = true }
                : new JsonObject { ["key"] = request.Key, ["value"] = request.Value });
        }

        return new JsonObject
        {
            ["missing"] = text is null ? true : null,
            ["values"] = values,
            ["drift"] = new JsonObject
            {
                ["status"] = drift.Status,
                ["written_at"] = drift.WrittenAt,
                ["modified_at"] = drift.ModifiedAt,
                ["keys"] = changed,
            },
            ["advanced"] = advanced,
        };
    }

    private static JsonArray Names(IEnumerable<string> relative) =>
        new(relative.Take(MaximumNames).Select(name => (JsonNode?)JsonValue.Create("<game>/" + name)).ToArray());
}
