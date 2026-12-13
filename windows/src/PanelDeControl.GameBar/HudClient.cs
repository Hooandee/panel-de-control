using System;
using System.IO;
using System.IO.Pipes;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace PanelDeControl.GameBar;

internal static class HudClient
{
    private const string PipeName = @"LOCAL\PanelDeControl.Hud";
    private const int ConnectTimeoutMs = 1000;
    private static readonly TimeSpan ResponseTimeout = TimeSpan.FromSeconds(5);

    public static async Task<bool?> SendAsync(string command)
    {
        var attempt = await TrySendAsync(command);
        if (!attempt.Connected)
        {
            try
            {
                await HardwareBrokerLauncher.EnsureStartedAsync().ConfigureAwait(false);
            }
            catch
            {
                return null;
            }
            attempt = await TrySendAsync(command).ConfigureAwait(false);
        }
        return attempt.Enabled;
    }

    private static async Task<(bool Connected, bool? Enabled)> TrySendAsync(string command)
    {
        var connected = false;
        try
        {
            using var pipe = new NamedPipeClientStream(".", PipeName, PipeDirection.InOut, PipeOptions.Asynchronous);
            await pipe.ConnectAsync(ConnectTimeoutMs).ConfigureAwait(false);
            connected = true;

            using var timeout = new CancellationTokenSource(command.StartsWith("edit ", StringComparison.Ordinal)
                ? TimeSpan.FromSeconds(18) : ResponseTimeout);
            using var cancel = timeout.Token.Register(pipe.Dispose);
            var request = Encoding.ASCII.GetBytes(command + "\n");
            await pipe.WriteAsync(request, 0, request.Length, timeout.Token).ConfigureAwait(false);
            using var reader = new StreamReader(pipe, Encoding.ASCII, false, 128, leaveOpen: true);
            return (true, (await reader.ReadLineAsync().ConfigureAwait(false)) switch
            {
                "on" => true,
                "off" => false,
                _ => null,
            });
        }
        catch (Exception exception) when (exception is IOException or TimeoutException or OperationCanceledException
            or ObjectDisposedException or UnauthorizedAccessException)
        {
            return (connected, null);
        }
    }
}
