using System.IO.Pipes;
using System.Text;
using PanelDeControl.Core.Updates;
using PanelDeControl.Hardware.Updates;

namespace PanelDeControl.Hardware;

/// <summary>
/// <c>LOCAL\PanelDeControl.Updates</c>: one request line in, one response line out. Downloads run in the background,
/// so every answer is quick except a check, which waits for GitHub.
/// </summary>
public sealed class UpdatesPipeServer
{
    public const string PackagedPipeName = @"LOCAL\PanelDeControl.Updates";

    private static readonly TimeSpan RequestReadTimeout = TimeSpan.FromSeconds(5);

    private readonly string pipeName;
    private readonly UpdateService service;
    private readonly Func<string, NamedPipeServerStream> pipeFactory;

    public UpdatesPipeServer(string pipeName, UpdateService service, Func<string, NamedPipeServerStream> pipeFactory)
    {
        this.pipeName = pipeName;
        this.service = service;
        this.pipeFactory = pipeFactory;
    }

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

        using var reader = new StreamReader(server, new UTF8Encoding(false), false, 1024, leaveOpen: true);
        var writer = new StreamWriter(server, new UTF8Encoding(false), 1024, leaveOpen: true) { AutoFlush = true };
        try
        {
            // One instance serves every client in turn: a client that connects and never writes must not hold it.
            string? line;
            using (var reading = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken))
            {
                reading.CancelAfter(RequestReadTimeout);
                try
                {
                    line = await ReadLineAsync(reader, reading.Token).ConfigureAwait(false);
                }
                catch (OperationCanceledException) when (!cancellationToken.IsCancellationRequested)
                {
                    return;
                }
            }

            if (line is null)
            {
                return;
            }

            var response = await HandleAsync(line, cancellationToken).ConfigureAwait(false);
            try
            {
                await writer.WriteLineAsync(UpdateWireCodec.SerializeResponse(response)).ConfigureAwait(false);
            }
            catch (Exception exception) when (exception is IOException or ObjectDisposedException)
            {
            }
        }
        finally
        {
            try
            {
                await writer.DisposeAsync().ConfigureAwait(false);
            }
            catch (Exception exception) when (exception is IOException or ObjectDisposedException)
            {
            }
        }
    }

    internal async Task<UpdateResponse> HandleAsync(string payload, CancellationToken cancellationToken)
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

    // Null when the client left or sent more than a request can hold.
    private static async Task<string?> ReadLineAsync(StreamReader reader, CancellationToken cancellationToken)
    {
        var line = new StringBuilder();
        var buffer = new char[1];
        while (await reader.ReadAsync(buffer.AsMemory(0, 1), cancellationToken).ConfigureAwait(false) != 0)
        {
            switch (buffer[0])
            {
                case '\n':
                    return line.ToString();
                case '\r':
                    continue;
            }

            if (line.Length == UpdateWireCodec.MaximumRequestLength)
            {
                return null;
            }

            line.Append(buffer[0]);
        }

        return null;
    }
}
