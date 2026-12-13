using System.Buffers.Binary;
using System.Text.Json;
using PanelDeControl.Core.Hud;

namespace PanelDeControl.Hardware.Hud;

public static class HudStream
{
    public const string PipeName = "PanelDeControl.Service.Hud.v1";
    private const int MaxBytes = 32 * 1024;

    internal static async Task ReceiveAsync(int pid, int rateHz, Action<HudSample> publish, CancellationToken token)
    {
        if (ServicePipeConnector.Connect(PipeName, TimeSpan.FromSeconds(1), out var pipe)
            != ServicePipeState.Connected || pipe is null)
        {
            throw new IOException("HUD service unavailable");
        }
        using (pipe)
        {
            var header = new byte[5];
            BinaryPrimitives.WriteInt32LittleEndian(header, pid);
            header[4] = checked((byte)rateHz);
            await pipe.WriteAsync(header, token);
            while (!token.IsCancellationRequested)
            {
                using var timeout = CancellationTokenSource.CreateLinkedTokenSource(token);
                timeout.CancelAfter(TimeSpan.FromSeconds(5));
                await pipe.ReadExactlyAsync(header.AsMemory(0, 4), timeout.Token);
                var length = BinaryPrimitives.ReadInt32LittleEndian(header);
                if (length is <= 0 or > MaxBytes)
                {
                    throw new InvalidDataException();
                }
                var buffer = new byte[length];
                await pipe.ReadExactlyAsync(buffer, timeout.Token);
                publish(JsonSerializer.Deserialize<HudSample>(buffer) ?? throw new InvalidDataException());
            }
        }
    }

    public static async Task<(int Pid, int RateHz)> SubscribeAsync(Stream stream, CancellationToken token)
    {
        var header = new byte[5];
        await stream.ReadExactlyAsync(header, token);
        var pid = BinaryPrimitives.ReadInt32LittleEndian(header);
        if (pid < 0 || header[4] is < 1 or > 4)
        {
            throw new InvalidDataException();
        }
        return (pid, header[4]);
    }

    public static async Task SendAsync(Stream stream, HudSample sample, CancellationToken token)
    {
        byte[] bytes = JsonSerializer.SerializeToUtf8Bytes(sample);
        if (bytes.Length > MaxBytes)
        {
            throw new InvalidDataException();
        }
        var header = new byte[4];
        BinaryPrimitives.WriteInt32LittleEndian(header, bytes.Length);
        await stream.WriteAsync(header, token);
        await stream.WriteAsync(bytes, token);
    }
}
