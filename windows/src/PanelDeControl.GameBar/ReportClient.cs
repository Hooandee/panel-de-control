using System;
using System.Threading.Tasks;
using PanelDeControl.Core.Reports;

namespace PanelDeControl.GameBar;

public sealed class ReportClient
{
    private const string PipeName = @"LOCAL\PanelDeControl.Reports";

    // Collecting the drivers and the upload together stay well under this; the companion never cuts a
    // report short, so waiting longer only avoids showing a failure for a report that did arrive.
    private static readonly TimeSpan ResponseTimeout = TimeSpan.FromSeconds(120);

    public async Task<ReportResponse> SendAsync(ReportRequest request)
    {
        var (response, failure) = await CompanionPipe.SendAsync(PipeName, ReportWireCodec.SerializeRequest(request), ResponseTimeout, ReportWireCodec.DeserializeResponse);
        return response ?? ReportResponse.Rejected(failure switch
        {
            CompanionFailure.NoResponse => "report_response_unavailable",
            CompanionFailure.LaunchFailed => "report_broker_launch_failed",
            _ => "report_broker_unreachable",
        });
    }
}
