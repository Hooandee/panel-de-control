using System.IO.Pipes;
using PanelDeControl.Core.Reports;
using PanelDeControl.Hardware.Reports;

namespace PanelDeControl.Hardware;

public sealed class ReportPipeServer(
    string pipeName,
    IReportController controller,
    Func<string, NamedPipeServerStream> pipeFactory)
    : LinePipeServer<ReportResponse>(pipeName, pipeFactory, ReportWireCodec.MaximumRequestLength, ReportWireCodec.SerializeResponse)
{
    public const string PackagedPipeName = @"LOCAL\PanelDeControl.Reports";

    protected override ReportResponse RequestTooLong() => ReportResponse.Rejected("report_request_too_long");

    protected override async Task<ReportResponse> HandleAsync(string payload, CancellationToken cancellationToken)
    {
        ReportRequest request;
        try
        {
            request = ReportWireCodec.DeserializeRequest(payload);
        }
        catch (Exception exception) when (exception is not OperationCanceledException)
        {
            return ReportResponse.Rejected(exception is InvalidDataException { Message: var code } && code.StartsWith("report_", StringComparison.Ordinal)
                ? code
                : "invalid_report_request");
        }

        try
        {
            return await controller.SendAsync(request, cancellationToken).ConfigureAwait(false);
        }
        catch (Exception exception) when (exception is not OperationCanceledException || !cancellationToken.IsCancellationRequested)
        {
            CompanionLog.Write("report.send", exception);
            return ReportResponse.Rejected("report_failed");
        }
    }
}
