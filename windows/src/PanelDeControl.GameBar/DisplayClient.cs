using System;
using System.Threading.Tasks;
using PanelDeControl.Core.Display;

namespace PanelDeControl.GameBar;

public sealed class DisplayClient
{
    private const string PipeName = @"LOCAL\PanelDeControl.Screen";

    // Turning HDR on makes the screen go dark for a moment and the companion waits for it to come back.
    private static readonly TimeSpan ResponseTimeout = TimeSpan.FromSeconds(8);

    public async Task<DisplayResponse> SendAsync(DisplayRequest request)
    {
        var (response, _) = await CompanionPipe.SendAsync(PipeName, DisplayWireCodec.Serialize(request), ResponseTimeout, DisplayWireCodec.Deserialize<DisplayResponse>);
        return response ?? DisplayResponse.Failed(DisplayStatus.Unavailable, "display_response_unavailable");
    }
}
