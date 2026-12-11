using System;
using System.IO;
using System.IO.Pipes;
using System.Text;
using System.Threading.Tasks;

namespace PanelDeControl.GameBar;

internal enum CompanionFailure
{
    None,
    Unreachable,
    LaunchFailed,
    NoResponse,
}

/// <summary>One request line to a companion pipe and one response line back.</summary>
internal static class CompanionPipe
{
    private static readonly TimeSpan ConnectTimeout = TimeSpan.FromSeconds(2);

    // Starts the companion when nothing answered, but never resends a request it may already be handling.
    public static async Task<(T? Response, CompanionFailure Failure)> SendAsync<T>(
        string pipeName,
        string request,
        TimeSpan responseTimeout,
        Func<string, T> parse)
        where T : class
    {
        var attempt = await TrySendAsync(pipeName, request, responseTimeout, parse);
        if (attempt.Response is not null || attempt.Failure == CompanionFailure.NoResponse)
        {
            return attempt;
        }

        try
        {
            await HardwareBrokerLauncher.EnsureStartedAsync();
        }
        catch
        {
            return (null, CompanionFailure.LaunchFailed);
        }

        return await TrySendAsync(pipeName, request, responseTimeout, parse);
    }

    private static async Task<(T? Response, CompanionFailure Failure)> TrySendAsync<T>(
        string pipeName,
        string request,
        TimeSpan responseTimeout,
        Func<string, T> parse)
        where T : class
    {
        var written = false;
        try
        {
            using var pipe = new NamedPipeClientStream(".", pipeName, PipeDirection.InOut, PipeOptions.Asynchronous);
            await pipe.ConnectAsync((int)ConnectTimeout.TotalMilliseconds);
            using var reader = new StreamReader(pipe, new UTF8Encoding(false), false, 1024, leaveOpen: true);
            using var writer = new StreamWriter(pipe, new UTF8Encoding(false), 1024, leaveOpen: true) { AutoFlush = true };

            written = true;
            await writer.WriteLineAsync(request);

            var readTask = reader.ReadLineAsync();
            if (await Task.WhenAny(readTask, Task.Delay(responseTimeout)) != readTask)
            {
                return (null, CompanionFailure.NoResponse);
            }

            var payload = await readTask;
            return string.IsNullOrWhiteSpace(payload) ? (null, CompanionFailure.NoResponse) : (parse(payload!), CompanionFailure.None);
        }
        catch
        {
            return (null, written ? CompanionFailure.NoResponse : CompanionFailure.Unreachable);
        }
    }
}
