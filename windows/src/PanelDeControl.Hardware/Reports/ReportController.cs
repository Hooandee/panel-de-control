using System.Text.Json.Nodes;
using PanelDeControl.Core.Capabilities;
using PanelDeControl.Core.Reports;
using PanelDeControl.Core.Themes;

namespace PanelDeControl.Hardware.Reports;

public interface IReportController
{
    Task<ReportResponse> SendAsync(ReportRequest request, CancellationToken cancellationToken);
}

public sealed class ReportController : IReportController
{
    internal ProductAnalytics? Analytics { get; init; }
    internal Func<string?>? SteamPath { get; init; }

    private readonly Func<ThemesResponse> themes;
    private readonly Func<CapabilityInventory> capabilityInventory;
    private readonly IDeviceIdentityReader identityReader;
    private readonly ReportSender sender;
    private readonly Func<IReadOnlyList<ReportLogSource>> logs;
    private readonly Func<string?, JsonNode?>? upscalers;

    public ReportController(
        Func<ThemesResponse> themes,
        Func<CapabilityInventory> capabilityInventory,
        IDeviceIdentityReader identityReader,
        ReportSender sender,
        Func<IReadOnlyList<ReportLogSource>> logs,
        Func<string?, JsonNode?>? upscalers = null)
    {
        this.upscalers = upscalers;
        this.themes = themes;
        this.capabilityInventory = capabilityInventory;
        this.identityReader = identityReader;
        this.sender = sender;
        this.logs = logs;
    }

    public async Task<ReportResponse> SendAsync(ReportRequest request, CancellationToken cancellationToken)
    {
        JsonObject bundle;
        try
        {
            bundle = await Task.Run(() => Build(request), cancellationToken).ConfigureAwait(false);
        }
        catch (Exception exception) when (exception is not OperationCanceledException)
        {
            CompanionLog.Write("report.build", exception);
            return ReportResponse.Rejected("report_build_failed");
        }

        var response = await sender.SendAsync(bundle, cancellationToken).ConfigureAwait(false);
        CompanionLog.Write(
            "report." + response.Status.ToString().ToLowerInvariant(),
            response.Status == ReportStatus.Sent
                ? $"{response.Code} {string.Join(",", request.Categories)} {request.Kind}"
                : $"{response.ErrorCode} {(response.SavedPath is null ? "not saved" : "saved offline")}");
        return response;
    }

    private JsonObject Build(ReportRequest request)
    {
        var machine = new JsonObject();
        if (OperatingSystem.IsWindows())
        {
            machine = MachineInventory.Collect();
        }

        var identity = Safe(identityReader.Read);
        var os = machine["os"] as JsonObject;
        var environment = new ReportEnvironment(
            PackageVersion.Read() ?? typeof(ReportController).Assembly.GetName().Version?.ToString(),
            identity?.Profile?.Key,
            identity?.ProductName,
            identity?.Manufacturer,
            identity?.BoardName,
            Text(os?["caption"]) ?? System.Runtime.InteropServices.RuntimeInformation.OSDescription,
            Text(os?["version"]) ?? Environment.OSVersion.Version.ToString());
        var bundle = ReportBundleBuilder.Build(
            request,
            environment,
            request.Categories.Contains("themes") ? Safe(() => JsonNode.Parse(ThemesWireCodec.SerializeResponse(themes()))) : null,
            Safe(() => JsonNode.Parse(CapabilityWireCodec.Serialize(capabilityInventory()))),
            machine,
            logs(),
            new ReportRedactor(
                Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
                Environment.MachineName),
            upscalers is null || !request.Categories.Contains("upscalers") ? null : Safe(() => upscalers(request.AppId)));
        if (request.Kind == ReportKind.Bug && Safe(() => SteamPath?.Invoke()) is { } steamPath)
            bundle["state"]!["theme_lines"] = Safe(() => ReportBundleBuilder.ReadThemeLaunches(steamPath));
        if (Analytics?.SupportRef is { } reference)
        {
            bundle["environment"]!["support_ref"] = reference;
            if (Analytics.LastDeliveredSession is { } session)
            {
                bundle["environment"]!["analytics_last_session"] = session;
                bundle["environment"]!["analytics_environment"] = Analytics.AnalyticsEnvironment;
            }
        }

        return bundle;
    }

    /// <summary>Logs a report carries: the companion's and the widget's crash log.</summary>
    public static IReadOnlyList<ReportLogSource> DefaultLogs()
    {
        var sources = new List<ReportLogSource> { new("companion.log", CompanionLog.FilePath) };
        var packageTemp = Themes.PackageTempFolder.ResolveOrUnavailable();
        var packageRoot = Path.GetDirectoryName(packageTemp);
        if (packageRoot is not null)
        {
            sources.Add(new ReportLogSource("widget-crash.log", Path.Combine(packageRoot, "LocalState", "crash.log")));
        }

        return sources;
    }

    private static T? Safe<T>(Func<T> read)
        where T : class?
    {
        try
        {
            return read();
        }
        catch (Exception exception)
        {
            CompanionLog.Write("report.collect", exception);
            return null;
        }
    }

    private static string? Text(JsonNode? node) =>
        node is JsonValue value && value.TryGetValue<string>(out var text) ? text : null;
}
