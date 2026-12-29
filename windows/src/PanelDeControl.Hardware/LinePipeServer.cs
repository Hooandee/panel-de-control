using System.IO.Pipes;
using System.Text;

namespace PanelDeControl.Hardware;

public abstract class LinePipeServer<TResponse>(
    string pipeName,
    Func<string, NamedPipeServerStream> pipeFactory,
    int maximumLength,
    Func<TResponse, string> serialize)
{
    protected abstract Task<TResponse> HandleAsync(string payload, CancellationToken cancellationToken);
    protected abstract TResponse RequestTooLong();

    public async Task RunUntilCancelledAsync(CancellationToken cancellationToken)
    {
        try
        {
            while (!cancellationToken.IsCancellationRequested)
            {
                await RunOnceAsync(cancellationToken).ConfigureAwait(false);
            }
        }
        catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)
        {
        }
    }

    public async Task RunOnceAsync(CancellationToken cancellationToken)
    {
        await using var server = await PipeInstances.CreateAsync(pipeFactory, pipeName, cancellationToken).ConfigureAwait(false);
        using var clientRelease = PipeClientRelease.For(server);
        await server.WaitForConnectionAsync(cancellationToken).ConfigureAwait(false);

        // Bound idle clients without cutting short a report upload after accepting its request.
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        try
        {
            timeout.CancelAfter(TimeSpan.FromSeconds(5));
            using var reader = new StreamReader(server, Encoding.UTF8, false, 1024, leaveOpen: true);
            var line = await ReadLineAsync(reader, timeout.Token).ConfigureAwait(false);
            if (line is null)
            {
                return;
            }

            var response = line.Length > maximumLength
                ? RequestTooLong()
                : await HandleAsync(line, cancellationToken).ConfigureAwait(false);
            using var writing = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
            writing.CancelAfter(TimeSpan.FromSeconds(5));
            await server.WriteAsync(Encoding.UTF8.GetBytes(serialize(response) + "\n"), writing.Token).ConfigureAwait(false);
        }
        catch (OperationCanceledException) when (!cancellationToken.IsCancellationRequested)
        {
        }
        catch (IOException)
        {
            // The widget may close before reading the reply.
        }
    }

    private async Task<string?> ReadLineAsync(StreamReader reader, CancellationToken cancellationToken)
    {
        var line = new StringBuilder();
        var buffer = new char[1];
        while (await reader.ReadAsync(buffer, cancellationToken).ConfigureAwait(false) != 0)
        {
            var ch = buffer[0];
            if (ch == '\n')
            {
                return line.ToString();
            }

            if (ch != '\r' && line.Append(ch).Length > maximumLength)
            {
                return line.ToString();
            }
        }

        return null;
    }
}
