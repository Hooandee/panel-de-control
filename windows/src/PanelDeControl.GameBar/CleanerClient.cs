using System;
using System.Threading.Tasks;
using PanelDeControl.Core.Cleaner;
using PanelDeControl.Core.Display;

namespace PanelDeControl.GameBar;

public sealed class CleanerClient
{
    private const string PipeName = @"LOCAL\PanelDeControl.Cleaner";

    // Thousands of files can be on a slow disk.
    private static readonly TimeSpan ResponseTimeout = TimeSpan.FromMinutes(2);

    public async Task<CleanerResponse> SendAsync(CleanerRequest request)
    {
        var (response, _) = await CompanionPipe.SendAsync(PipeName, DisplayWireCodec.Serialize(request), ResponseTimeout, DisplayWireCodec.Deserialize<CleanerResponse>);
        return response ?? CleanerResponse.Failed(CleanerStatus.Unavailable, "cleaner_response_unavailable");
    }
}
