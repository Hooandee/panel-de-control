using System.IO.Pipes;
using PanelDeControl.Core.Display;
using PanelDeControl.Hardware.Display;

namespace PanelDeControl.Hardware;

public sealed class DisplayPipeServer(
    string pipeName,
    DisplayService service,
    Func<string, NamedPipeServerStream> pipeFactory)
    : LinePipeServer<DisplayResponse>(pipeName, pipeFactory, DisplayWireCodec.MaximumLength, DisplayWireCodec.Serialize)
{
    public const string PackagedPipeName = @"LOCAL\PanelDeControl.Screen";

    protected override DisplayResponse RequestTooLong() => DisplayResponse.Failed(DisplayStatus.Rejected, "display_request_invalid");

    protected override async Task<DisplayResponse> HandleAsync(string payload, CancellationToken cancellationToken)
    {
        DisplayRequest request;
        try
        {
            request = DisplayWireCodec.Deserialize<DisplayRequest>(payload);
        }
        catch (Exception exception) when (exception is not OperationCanceledException)
        {
            return RequestTooLong();
        }

        try
        {
            return await service.HandleAsync(request, cancellationToken).ConfigureAwait(false);
        }
        catch (Exception exception) when (exception is not OperationCanceledException || !cancellationToken.IsCancellationRequested)
        {
            CompanionLog.Write("display.pipe", exception);
            return DisplayResponse.Failed(DisplayStatus.Unavailable, "display_failed");
        }
    }
}
