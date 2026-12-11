using System;
using System.Threading.Tasks;
using PanelDeControl.Core.Updates;

namespace PanelDeControl.GameBar;

public sealed class UpdatesClient
{
    private const string PipeName = @"LOCAL\PanelDeControl.Updates";

    // A check waits for GitHub (the companion gives up after 20 s); the rest answer at once.
    private static readonly TimeSpan ResponseTimeout = TimeSpan.FromSeconds(30);

    public async Task<UpdateResponse> SendAsync(UpdateRequest request)
    {
        var (response, failure) = await CompanionPipe.SendAsync(PipeName, UpdateWireCodec.SerializeRequest(request), ResponseTimeout, UpdateWireCodec.DeserializeResponse);
        return response ?? UpdateResponse.Rejected(failure switch
        {
            CompanionFailure.NoResponse => "update_response_unavailable",
            CompanionFailure.LaunchFailed => "update_broker_unreachable",
            _ => "update_broker_unreachable",
        });
    }
}
