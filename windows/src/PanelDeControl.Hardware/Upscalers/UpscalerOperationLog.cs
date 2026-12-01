using System.Collections.Concurrent;
using System.Diagnostics;
using System.Globalization;
using PanelDeControl.Core.Upscalers;

namespace PanelDeControl.Hardware.Upscalers;

/// <summary>One short key=value line per upscaler operation, so a report can be read without the game open.</summary>
public static class UpscalerOperationLog
{
    public const int MaximumGameName = 48;

    public static string Line(
        string appId,
        string? game,
        string operation,
        string result,
        string? build = null,
        string? engine = null,
        string? proxy = null,
        string? model = null,
        long? recipeRevision = null,
        string? error = null,
        long? milliseconds = null,
        string? extra = null)
    {
        var line = string.Create(CultureInfo.InvariantCulture,
            $"appid={Value(appId)} game=\"{Name(game)}\" op={Value(operation)} result={Value(result)} build={Value(build)} engine={Value(engine)} proxy={Value(proxy)} model={Value(model)} recipe={(recipeRevision is null ? "-" : recipeRevision.Value.ToString(CultureInfo.InvariantCulture))} error={Value(error)} ms={(milliseconds is null ? "-" : milliseconds.Value.ToString(CultureInfo.InvariantCulture))}");
        return string.IsNullOrEmpty(extra) ? line : line + " " + extra;
    }

    public static string Value(string? value)
    {
        if (string.IsNullOrWhiteSpace(value))
        {
            return "-";
        }

        var clean = new string(value.Where(character => !char.IsControl(character) && !char.IsWhiteSpace(character) && character != '"' && character != '\\' && character != '/').ToArray());
        return clean.Length == 0 ? "-" : clean.Length > 64 ? clean.Substring(0, 64) : clean;
    }

    private static string Name(string? game)
    {
        if (string.IsNullOrWhiteSpace(game))
        {
            return "-";
        }

        var clean = new string(game.Where(character => !char.IsControl(character) && character != '"' && character != '\\').ToArray()).Trim();
        return clean.Length > MaximumGameName ? clean.Substring(0, MaximumGameName) : clean;
    }
}

public sealed partial class UpscalerService
{
    private static readonly HashSet<UpscalersOperation> Mutating = new()
    {
        UpscalersOperation.Install, UpscalersOperation.Uninstall, UpscalersOperation.Configure, UpscalersOperation.SetIni,
        UpscalersOperation.SetImage, UpscalersOperation.RestoreImage, UpscalersOperation.SetExe, UpscalersOperation.Cancel,
        UpscalersOperation.AdoptForeign, UpscalersOperation.RestoreForeign, UpscalersOperation.PickFile, UpscalersOperation.AddMod,
        UpscalersOperation.RemoveMod, UpscalersOperation.AddUserFile, UpscalersOperation.RemoveUserFile, UpscalersOperation.Verify,
    };

    // Operations that leave no journal entry of their own, so an accepted one still needs its line.
    private static readonly HashSet<UpscalersOperation> Unjournaled = new()
    {
        UpscalersOperation.Verify, UpscalersOperation.SetExe, UpscalersOperation.PickFile, UpscalersOperation.AddMod,
        UpscalersOperation.RemoveMod, UpscalersOperation.AddUserFile, UpscalersOperation.RemoveUserFile,
    };

    private readonly ConcurrentDictionary<string, long> operationStarts = new(StringComparer.Ordinal);

    /// <summary>The journal entry of an install, uninstall, configure and the like, as a log line with its duration.</summary>
    private void LogOperation(string appId, string action, string state, string? build, string? error)
    {
        try
        {
            var key = appId + "/" + action;
            long? milliseconds = null;
            if (state == "started")
            {
                operationStarts[key] = Stopwatch.GetTimestamp();
            }
            else if (operationStarts.TryRemove(key, out var begin))
            {
                milliseconds = (long)Stopwatch.GetElapsedTime(begin).TotalMilliseconds;
            }

            WriteLine(appId, action, state == "error" ? "error" : state, build, error, milliseconds, null);
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or InvalidOperationException)
        {
            log("upscalers.op", exception.GetType().Name);
        }
    }

    private void LogRequest(UpscalersRequest request, UpscalersResponse response, long milliseconds)
    {
        if (request.AppId is not { } appId || !Mutating.Contains(request.Operation))
        {
            return;
        }

        string result;
        if (response.Status == UpscalersResponseStatus.Ok)
        {
            if (!Unjournaled.Contains(request.Operation))
            {
                return;
            }

            result = "done";
        }
        else
        {
            result = response.Status == UpscalersResponseStatus.Rejected ? "refused" : "error";
        }

        var extra = new List<string>();
        if (request.Dependency is not null)
        {
            extra.Add("dependency=" + UpscalerOperationLog.Value(request.Dependency));
        }

        if (response.Verify is { } verification)
        {
            extra.Add("verdict=" + UpscalerOperationLog.Value(verification.Result));
        }

        try
        {
            WriteLine(appId, request.Operation.ToString().ToLowerInvariant(), result, request.Build, response.ErrorCode, milliseconds, string.Join(" ", extra));
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or InvalidOperationException)
        {
            log("upscalers.op", exception.GetType().Name);
        }
    }

    private void WriteLine(string appId, string action, string result, string? build, string? error, long? milliseconds, string? extra)
    {
        var stored = store.Install(appId)?.Install;
        var app = steam.Find(appId);
        var revision = app is null ? null : (long?)Recipe(app)?.Revision;
        log(
            "upscalers.op",
            UpscalerOperationLog.Line(
                appId,
                app?.Name,
                action,
                result,
                build ?? stored?.Build,
                stored?.Engine,
                stored?.Proxy,
                stored?.Options.Model,
                revision,
                error,
                milliseconds,
                extra));
    }
}
