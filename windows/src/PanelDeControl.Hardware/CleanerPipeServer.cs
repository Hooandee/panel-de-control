using System.IO.Pipes;
using PanelDeControl.Core.Cleaner;
using PanelDeControl.Core.Display;
using PanelDeControl.Hardware.Cleaner;

namespace PanelDeControl.Hardware;

public sealed class CleanerPipeServer(
    string pipeName,
    CacheCleanerService service,
    Func<string, NamedPipeServerStream> pipeFactory)
    : LinePipeServer<CleanerResponse>(pipeName, pipeFactory, MaximumRequestLength, DisplayWireCodec.Serialize)
{
    public const string PackagedPipeName = @"LOCAL\PanelDeControl.Cleaner";

    private const int MaximumRequestLength = 64 * 1024;

    protected override CleanerResponse RequestTooLong() => CleanerResponse.Failed(CleanerStatus.Rejected, "cleaner_request_invalid");

    protected override async Task<CleanerResponse> HandleAsync(string payload, CancellationToken cancellationToken)
    {
        CleanerRequest request;
        try
        {
            request = DisplayWireCodec.Deserialize<CleanerRequest>(payload);
        }
        catch (Exception exception) when (exception is not OperationCanceledException)
        {
            return RequestTooLong();
        }

        try
        {
            return await Task.Run(() => service.Handle(request, cancellationToken), cancellationToken).ConfigureAwait(false);
        }
        catch (Exception exception) when (exception is not OperationCanceledException || !cancellationToken.IsCancellationRequested)
        {
            CompanionLog.Write("cleaner.pipe", exception);
            return CleanerResponse.Failed(CleanerStatus.Unavailable, "cleaner_failed");
        }
    }
}
