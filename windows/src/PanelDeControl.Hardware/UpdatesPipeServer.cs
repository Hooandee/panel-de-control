using System.IO.Pipes;
using PanelDeControl.Core.Updates;
using PanelDeControl.Hardware.Updates;

namespace PanelDeControl.Hardware;

public sealed class UpdatesPipeServer(
    string pipeName,
    UpdateService service,
    Func<string, NamedPipeServerStream> pipeFactory)
    : LinePipeServer<UpdateResponse>(pipeName, pipeFactory, UpdateWireCodec.MaximumRequestLength, UpdateWireCodec.SerializeResponse)
{
    public const string PackagedPipeName = @"LOCAL\PanelDeControl.Updates";

    protected override UpdateResponse RequestTooLong() => UpdateResponse.Rejected("update_request_invalid");

    protected override async Task<UpdateResponse> HandleAsync(string payload, CancellationToken cancellationToken)
    {
        UpdateRequest request;
        try
        {
            request = UpdateWireCodec.DeserializeRequest(payload);
        }
        catch (Exception exception) when (exception is not OperationCanceledException)
        {
            return UpdateResponse.Rejected("update_request_invalid");
        }

        try
        {
            return request.Command switch
            {
                UpdateCommand.Check => await service.CheckAsync(cancellationToken).ConfigureAwait(false),
                UpdateCommand.Install => service.StartInstall(),
                UpdateCommand.SetAuto => service.SetAuto(request.Auto!.Value),
                _ => service.Status(),
            };
        }
        catch (Exception exception) when (exception is not OperationCanceledException || !cancellationToken.IsCancellationRequested)
        {
            CompanionLog.Write("updates.pipe", exception);
            return UpdateResponse.Rejected("update_failed");
        }
    }
}
