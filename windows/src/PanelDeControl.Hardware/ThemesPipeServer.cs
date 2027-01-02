using System.IO.Pipes;
using System.Text;
using PanelDeControl.Core.Themes;
using PanelDeControl.Hardware.Themes;

namespace PanelDeControl.Hardware;

public interface IThemesController
{
    Task<ThemesResponse> HandleAsync(ThemesRequest request, CancellationToken cancellationToken);
}

public sealed class ThemesController : IThemesController
{
    private static readonly TimeSpan ReadbackTimeout = TimeSpan.FromSeconds(8);
    private static readonly TimeSpan LongOperationTimeout = TimeSpan.FromSeconds(90);

    private readonly ThemeService service;
    private readonly SteamThemeEngine engine;
    private readonly GameBarFocusReturner focus;
    private readonly GameBarButtonPolicy gameBarButton = new();

    public ThemesController(ThemeService service, SteamThemeEngine engine, GameBarFocusReturner focus)
    {
        this.service = service;
        this.engine = engine;
        this.focus = focus;
    }

    public async Task<ThemesResponse> HandleAsync(ThemesRequest request, CancellationToken cancellationToken)
    {
        try
        {
            switch (request.Operation)
            {
                case ThemesOperation.Get:
                    _ = Task.Run(() => service.RefreshCatalogAsync(force: false, CancellationToken.None), CancellationToken.None);
                    return Response(engine.Status);
                case ThemesOperation.RefreshCatalog:
                    await service.RefreshCatalogAsync(force: true, cancellationToken).ConfigureAwait(false);
                    return Response(engine.Status);
                case ThemesOperation.Install:
                    using (var timeout = Timeout(cancellationToken, LongOperationTimeout))
                    {
                        await service.InstallAsync(request.CatalogId!, request.Version!, timeout.Token).ConfigureAwait(false);
                    }

                    return await ReadbackAsync(cancellationToken).ConfigureAwait(false);
                case ThemesOperation.InstallEarly:
                    using (var timeout = Timeout(cancellationToken, LongOperationTimeout))
                    {
                        await service.InstallEarlyFileAsync(request.CatalogId!, request.ArchivePath!, timeout.Token).ConfigureAwait(false);
                    }

                    return await ReadbackAsync(cancellationToken).ConfigureAwait(false);
                case ThemesOperation.SetChannel:
                    Channels.Choose(request.CatalogId!, request.Value!);
                    return Response(engine.Status);
                case ThemesOperation.CheckAccess:
                {
                    var access = await Channels.AccessAsync(request.CatalogId!, cancellationToken).ConfigureAwait(false);
                    CompanionLog.Write("connect.access", access);
                    service.TurnOffHeld();
                    return Response(engine.Status, response => response.Access = access);
                }
                case ThemesOperation.StartLink:
                {
                    var link = await Channels.StartLinkAsync(cancellationToken).ConfigureAwait(false);
                    CompanionLog.Write("connect.link", "code shown");
                    return Response(engine.Status, response => response.Link = new ThemesLink
                    {
                        UserCode = link.UserCode,
                        Qr = QrCode.Rows(link.Url),
                        ExpiresIn = link.ExpiresIn,
                        Interval = link.Interval,
                        Address = new Uri(link.Url).Authority,
                    });
                }
                case ThemesOperation.CheckLink:
                {
                    var approved = await Channels.FinishLinkAsync(cancellationToken).ConfigureAwait(false);
                    if (approved)
                    {
                        CompanionLog.Write("connect.link", "approved");
                    }

                    return Response(engine.Status, response => response.LinkApproved = approved);
                }
                case ThemesOperation.CancelLink:
                    if (Channels.CancelLink(request.Value!) is { } ended)
                    {
                        CompanionLog.Write("connect.link", ended);
                    }

                    return Response(engine.Status);
                case ThemesOperation.Unlink:
                    await service.UnlinkAsync(cancellationToken).ConfigureAwait(false);
                    CompanionLog.Write("connect.unlink", "done");
                    return Response(engine.Status);
                case ThemesOperation.SetEnabled:
                    service.SetEnabled(request.Name!, request.Enabled!.Value);
                    return await ReadbackAsync(cancellationToken).ConfigureAwait(false);
                case ThemesOperation.Uninstall:
                    service.Uninstall(request.Name!);
                    return await ReadbackAsync(cancellationToken).ConfigureAwait(false);
                case ThemesOperation.SetOption:
                    service.SetPatch(request.Name!, request.Option!, request.Value!);
                    return await ReadbackAsync(cancellationToken).ConfigureAwait(false);
                case ThemesOperation.EnableSteamDebugging:
                    service.EnableSteamDebugging();
                    return await ReadbackAsync(cancellationToken).ConfigureAwait(false);
                case ThemesOperation.SteamHome:
                    gameBarButton.Forget();
                    CompanionLog.Write("themes.steam_home", await GameHomeAsync(explicitHome: true, cancellationToken).ConfigureAwait(false));
                    return Response(engine.Status);
                case ThemesOperation.GameBarShown:
                {
                    focus.GameBarOpen = true;
                    var before = focus.ForegroundBeforeGameBar();
                    var answer = await engine.GameBarShownAsync(before == ForegroundKind.Steam, cancellationToken).ConfigureAwait(false);
                    gameBarButton.Shown(answer);
                    CompanionLog.Write("themes.game_bar_shown", $"{answer} over={before}");
                    return Response(engine.Status);
                }
                case ThemesOperation.GameBarHidden:
                {
                    focus.GameBarOpen = false;
                    var shownFor = request.ShownMilliseconds!.Value;
                    var action = gameBarButton.Hidden(TimeSpan.FromMilliseconds(shownFor), engine.Status.Host.GameRunning);
                    var answer = action switch
                    {
                        GameBarAction.Game => await GameHomeAsync(explicitHome: false, cancellationToken).ConfigureAwait(false),
                        GameBarAction.SteamMenu => await engine.SteamMenuAsync(cancellationToken).ConfigureAwait(false),
                        _ => null,
                    };
                    CompanionLog.Write("themes.game_bar_hidden", answer is null ? $"{shownFor}ms" : $"{shownFor}ms {answer}");
                    return Response(engine.Status);
                }
                case ThemesOperation.RestartSteam:
                    using (var timeout = Timeout(cancellationToken, LongOperationTimeout))
                    {
                        await service.RestartSteamAsync(timeout.Token).ConfigureAwait(false);
                    }

                    return await ReadbackAsync(cancellationToken).ConfigureAwait(false);
                default:
                    return Response(engine.Status, ThemesResponseStatus.Rejected, "unsupported_operation");
            }
        }
        catch (ThemeInstallException exception)
        {
            CompanionLog.Write($"themes.{request.Operation}", exception);
            return Response(engine.Status, ThemesResponseStatus.Rejected, exception.Code);
        }
        catch (ConnectException exception)
        {
            CompanionLog.Write($"connect.{request.Operation}", $"{exception.Code} reference={exception.Reference ?? "none"}");
            var response = Response(engine.Status, ThemesResponseStatus.Rejected, exception.Code);
            response.RetryAfter = exception.RetryAfter;
            return response;
        }
        catch (Exception exception) when (exception is not OperationCanceledException || !cancellationToken.IsCancellationRequested)
        {
            CompanionLog.Write($"themes.{request.Operation}", exception);
            return Response(engine.Status, ThemesResponseStatus.Fault, exception switch
            {
                OperationCanceledException or TimeoutException => "themes_timeout",
                UnauthorizedAccessException or IOException => "themes_storage_failed",
                System.Net.Http.HttpRequestException => "catalog_unavailable",
                _ => "themes_failed",
            });
        }
    }

    // The window order and focus take up to a couple of seconds: they run apart so the pipe stays free for Game Bar's
    // next opening or closing.
    private async Task<string> GameHomeAsync(bool explicitHome, CancellationToken cancellationToken)
    {
        var answer = await engine.GameHomeAsync(explicitHome, cancellationToken).ConfigureAwait(false);
        if (answer == "game_home")
        {
            _ = Task.Run(() => focus.RaiseBigPictureAsync(CancellationToken.None), CancellationToken.None).ContinueWith(
                task => CompanionLog.Write("themes.big_picture_raise", task.Exception!),
                TaskContinuationOptions.OnlyOnFaulted);
        }

        return answer;
    }

    private async Task<ThemesResponse> ReadbackAsync(CancellationToken cancellationToken)
    {
        using var timeout = Timeout(cancellationToken, ReadbackTimeout);
        try
        {
            return Response(await engine.InvalidateAsync(timeout.Token).ConfigureAwait(false));
        }
        catch (OperationCanceledException) when (!cancellationToken.IsCancellationRequested)
        {
            var response = Response(engine.Status);
            response.ReadbackTimedOut = true;
            return response;
        }
    }

    private ThemesResponse Response(ThemeEngineStatus status, ThemesResponseStatus result = ThemesResponseStatus.Ok, string? errorCode = null) =>
        ThemesResponseBuilder.Build(service.Catalog, service.Library(), service.Settings(), status, result, errorCode, service.Channels);

    private ThemesResponse Response(ThemeEngineStatus status, Action<ThemesResponse> complete)
    {
        var response = Response(status);
        complete(response);
        return response;
    }

    private ThemeChannelService Channels =>
        service.Channels ?? throw new ThemeInstallException("unsupported_operation", "Channels are not available");

    private static CancellationTokenSource Timeout(CancellationToken cancellationToken, TimeSpan timeout)
    {
        var source = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        source.CancelAfter(timeout);
        return source;
    }
}

/// <summary>
/// <c>LOCAL\PanelDeControl.Themes</c>: one request line in, one response line out.
/// </summary>
public sealed class ThemesPipeServer
{
    internal ProductAnalytics? Analytics { get; init; }

    public const string PackagedPipeName = @"LOCAL\PanelDeControl.Themes";

    private readonly string pipeName;
    private readonly IThemesController controller;
    private readonly Func<string, NamedPipeServerStream> pipeFactory;

    public ThemesPipeServer(string pipeName, IThemesController controller, Func<string, NamedPipeServerStream> pipeFactory)
    {
        this.pipeName = pipeName;
        this.controller = controller;
        this.pipeFactory = pipeFactory;
    }

    public async Task RunUntilCancelledAsync(CancellationToken cancellationToken)
    {
        try
        {
            while (!cancellationToken.IsCancellationRequested)
            {
                await RunOnceAsync(cancellationToken).ConfigureAwait(false);
            }
        }
        catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)
        {
        }
    }

    public async Task RunOnceAsync(CancellationToken cancellationToken)
    {
        await using var server = await PipeInstances.CreateAsync(pipeFactory, pipeName, cancellationToken).ConfigureAwait(false);
        using var clientRelease = PipeClientRelease.For(server);
        await server.WaitForConnectionAsync(cancellationToken).ConfigureAwait(false);
        using var reader = new StreamReader(server, new UTF8Encoding(false), false, 1024, leaveOpen: true);
        var writer = new StreamWriter(server, new UTF8Encoding(false), 4096, leaveOpen: true) { AutoFlush = true };
        try
        {
            using var requestTimeout = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
            requestTimeout.CancelAfter(TimeSpan.FromSeconds(1));
            string? payload;
            try
            {
                payload = await ReadLineAsync(reader, requestTimeout.Token).ConfigureAwait(false);
            }
            catch (OperationCanceledException) when (!cancellationToken.IsCancellationRequested)
            {
                return;
            }

            if (payload is null)
            {
                return;
            }

            ThemesRequest? request = null;
            ThemesResponse response;
            try
            {
                request = ThemesWireCodec.DeserializeRequest(payload);
                if (request.ReadUsageAnalytics || request.UsageAnalytics.HasValue)
                {
                    if (request.UsageAnalytics is bool enabled)
                    {
                        Analytics?.SetEnabled(enabled);
                    }
                    response = new ThemesResponse { PendingUsageAnalytics = Analytics?.PendingPreference };
                    if (response.PendingUsageAnalytics.HasValue)
                    {
                        response.Status = ThemesResponseStatus.Rejected;
                        response.ErrorCode = "analytics_preference_write_failed";
                    }
                }
                else
                {
                    response = await controller.HandleAsync(request, cancellationToken).ConfigureAwait(false);
                }
                response.UsageAnalytics = Analytics?.Enabled;
            }
            catch (Exception exception) when (exception is InvalidDataException or ArgumentException or System.Runtime.Serialization.SerializationException)
            {
                request = null;
                response = new ThemesResponse { Status = ThemesResponseStatus.Rejected, ErrorCode = "invalid_themes_request" };
            }

            try
            {
                await writer.WriteLineAsync(ThemesWireCodec.SerializeResponse(response)).ConfigureAwait(false);
                if (request is not null && request.UsageAnalytics is null)
                {
                    Analytics?.Observe(request, response);
                }
            }
            catch (IOException)
            {
            }
        }
        finally
        {
            try
            {
                await writer.DisposeAsync().ConfigureAwait(false);
            }
            catch (IOException)
            {
            }
            catch (ObjectDisposedException)
            {
            }
        }
    }

    private static async Task<string?> ReadLineAsync(StreamReader reader, CancellationToken cancellationToken)
    {
        var line = new StringBuilder();
        var character = new char[1];
        while (true)
        {
            if (await reader.ReadAsync(character.AsMemory(0, 1), cancellationToken).ConfigureAwait(false) == 0)
            {
                return null;
            }

            if (character[0] == '\n')
            {
                return line.ToString();
            }

            if (character[0] != '\r')
            {
                if (line.Length == ThemesWireCodec.MaximumRequestLength)
                {
                    return null;
                }

                line.Append(character[0]);
            }
        }
    }
}
