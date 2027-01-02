using System;
using System.IO;
using System.IO.Pipes;
using System.Text;
using System.Threading.Tasks;
using PanelDeControl.Core.Themes;

namespace PanelDeControl.GameBar;

public sealed class ThemesClient
{
    private const string PipeName = @"LOCAL\PanelDeControl.Themes";
    private static readonly TimeSpan ConnectTimeout = TimeSpan.FromSeconds(2);
    private static readonly TimeSpan QuickResponseTimeout = TimeSpan.FromSeconds(12);

    // The companion gives each question to the service up to 20 seconds, and linking or unlinking asks two.
    private static readonly TimeSpan ConnectResponseTimeout = TimeSpan.FromSeconds(45);
    private static readonly TimeSpan LongResponseTimeout = TimeSpan.FromSeconds(110);

    public Task<ThemesResponse> GetAsync(string? section = null) => SendAsync(ThemesRequest.Get(section));
    public Task<ThemesResponse> GetUsageAnalyticsAsync() => SendAsync(ThemesRequest.GetUsageAnalytics());
    public Task<ThemesResponse> SetUsageAnalyticsAsync(bool enabled) => SendAsync(ThemesRequest.SetUsageAnalytics(enabled));

    public Task<ThemesResponse> InstallAsync(string catalogId, string version) => SendAsync(ThemesRequest.Install(catalogId, version));

    public Task<ThemesResponse> InstallEarlyAsync(string catalogId, string archivePath) => SendAsync(ThemesRequest.InstallEarly(catalogId, archivePath));

    public Task<ThemesResponse> SetEnabledAsync(string name, bool enabled) => SendAsync(ThemesRequest.SetEnabled(name, enabled));

    public Task<ThemesResponse> SetOptionAsync(string name, string option, string value) => SendAsync(ThemesRequest.SetOption(name, option, value));

    public Task<ThemesResponse> RestartSteamAsync() => SendAsync(ThemesRequest.RestartSteam());

    public Task<ThemesResponse> SteamHomeAsync() => SendAsync(ThemesRequest.SteamHome());

    public Task<ThemesResponse> GameBarShownAsync() => SendAsync(ThemesRequest.GameBarShown());

    public Task<ThemesResponse> GameBarHiddenAsync(long shownMilliseconds) => SendAsync(ThemesRequest.GameBarHidden(shownMilliseconds));

    public Task<ThemesResponse> UninstallAsync(string name) => SendAsync(ThemesRequest.Uninstall(name));

    public Task<ThemesResponse> SetChannelAsync(string catalogId, string channel) => SendAsync(ThemesRequest.SetChannel(catalogId, channel));

    public Task<ThemesResponse> CheckAccessAsync(string catalogId) => SendAsync(ThemesRequest.CheckAccess(catalogId));

    public Task<ThemesResponse> StartLinkAsync() => SendAsync(ThemesRequest.StartLink());

    public Task<ThemesResponse> CheckLinkAsync() => SendAsync(ThemesRequest.CheckLink());

    public Task<ThemesResponse> CancelLinkAsync(string reason) => SendAsync(ThemesRequest.CancelLink(reason));

    public Task<ThemesResponse> UnlinkAsync() => SendAsync(ThemesRequest.Unlink());

    private static async Task<ThemesResponse> SendAsync(ThemesRequest request)
    {
        var attempt = await TrySendAsync(request);
        if (attempt.Response is not null)
        {
            return attempt.Response;
        }

        if (!attempt.RequestWriteStarted)
        {
            try
            {
                await HardwareBrokerLauncher.EnsureStartedAsync();
            }
            catch
            {
                return Failure("themes_broker_launch_failed");
            }

            attempt = await TrySendAsync(request);
            if (attempt.Response is not null)
            {
                return attempt.Response;
            }
        }

        return Failure(attempt.RequestWriteStarted ? "themes_response_unavailable" : "themes_broker_unreachable");
    }

    private static async Task<TransportAttempt> TrySendAsync(ThemesRequest request)
    {
        var requestWriteStarted = false;
        try
        {
            using var pipe = new NamedPipeClientStream(".", PipeName, PipeDirection.InOut, PipeOptions.Asynchronous);
            await pipe.ConnectAsync((int)ConnectTimeout.TotalMilliseconds);
            using var reader = new StreamReader(pipe, new UTF8Encoding(false), false, 4096, leaveOpen: true);
            using var writer = new StreamWriter(pipe, new UTF8Encoding(false), 1024, leaveOpen: true) { AutoFlush = true };

            requestWriteStarted = true;
            await writer.WriteLineAsync(ThemesWireCodec.SerializeRequest(request));

            var timeout = request.Operation switch
            {
                ThemesOperation.Install or ThemesOperation.InstallEarly or ThemesOperation.RestartSteam => LongResponseTimeout,
                ThemesOperation.StartLink or ThemesOperation.CheckLink or ThemesOperation.Unlink or ThemesOperation.CheckAccess => ConnectResponseTimeout,
                _ => QuickResponseTimeout,
            };
            var readTask = reader.ReadLineAsync();
            if (await Task.WhenAny(readTask, Task.Delay(timeout)) != readTask)
            {
                return new TransportAttempt(null, requestWriteStarted);
            }

            var payload = await readTask;
            return string.IsNullOrWhiteSpace(payload) || payload.Length > ThemesWireCodec.MaximumResponseLength
                ? new TransportAttempt(null, requestWriteStarted)
                : new TransportAttempt(ThemesWireCodec.DeserializeResponse(payload), requestWriteStarted);
        }
        catch
        {
            return new TransportAttempt(null, requestWriteStarted);
        }
    }

    private static ThemesResponse Failure(string errorCode) => new()
    {
        Status = ThemesResponseStatus.Fault,
        ErrorCode = errorCode,
        Connection = ThemesConnection.SteamNotRunning,
    };

    private sealed class TransportAttempt
    {
        public TransportAttempt(ThemesResponse? response, bool requestWriteStarted)
        {
            Response = response;
            RequestWriteStarted = requestWriteStarted;
        }

        public ThemesResponse? Response { get; }

        public bool RequestWriteStarted { get; }
    }
}
