using System;
using System.IO;
using System.IO.Pipes;
using System.Text;
using System.Threading.Tasks;
using PanelDeControl.Core.Updates;

namespace PanelDeControl.GameBar;

public sealed class UpdatesClient
{
    private const string PipeName = @"LOCAL\PanelDeControl.Updates";
    private static readonly TimeSpan ConnectTimeout = TimeSpan.FromSeconds(2);

    // A check waits for GitHub (the companion gives up after 20 s); the rest answer at once.
    private static readonly TimeSpan ResponseTimeout = TimeSpan.FromSeconds(30);

    public async Task<UpdateResponse> SendAsync(UpdateRequest request)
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
                return UpdateResponse.Rejected("update_broker_unreachable");
            }

            attempt = await TrySendAsync(request);
            if (attempt.Response is not null)
            {
                return attempt.Response;
            }
        }

        return UpdateResponse.Rejected(attempt.RequestWriteStarted ? "update_response_unavailable" : "update_broker_unreachable");
    }

    private static async Task<TransportAttempt> TrySendAsync(UpdateRequest request)
    {
        var requestWriteStarted = false;
        try
        {
            using var pipe = new NamedPipeClientStream(".", PipeName, PipeDirection.InOut, PipeOptions.Asynchronous);
            await pipe.ConnectAsync((int)ConnectTimeout.TotalMilliseconds);
            using var reader = new StreamReader(pipe, new UTF8Encoding(false), false, 1024, leaveOpen: true);
            using var writer = new StreamWriter(pipe, new UTF8Encoding(false), 1024, leaveOpen: true) { AutoFlush = true };

            requestWriteStarted = true;
            await writer.WriteLineAsync(UpdateWireCodec.SerializeRequest(request));

            var readTask = reader.ReadLineAsync();
            if (await Task.WhenAny(readTask, Task.Delay(ResponseTimeout)) != readTask)
            {
                return new TransportAttempt(null, requestWriteStarted);
            }

            var payload = await readTask;
            return string.IsNullOrWhiteSpace(payload)
                ? new TransportAttempt(null, requestWriteStarted)
                : new TransportAttempt(UpdateWireCodec.DeserializeResponse(payload!), requestWriteStarted);
        }
        catch
        {
            return new TransportAttempt(null, requestWriteStarted);
        }
    }

    private sealed class TransportAttempt
    {
        public TransportAttempt(UpdateResponse? response, bool requestWriteStarted)
        {
            Response = response;
            RequestWriteStarted = requestWriteStarted;
        }

        public UpdateResponse? Response { get; }

        public bool RequestWriteStarted { get; }
    }
}
