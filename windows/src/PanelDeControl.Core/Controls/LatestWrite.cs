using System;
using System.Threading;
using System.Threading.Tasks;

namespace PanelDeControl.Core.Controls;

/// <summary>
/// Sends the values of one control one at a time and skips those already replaced, so a slow write never lands after a
/// newer one. Call it from a single thread.
/// </summary>
public sealed class LatestWrite
{
    private readonly SemaphoreSlim turn = new(1, 1);
    private int latest;

    /// <summary>The answer of the write, or null when a newer value took its place.</summary>
    public async Task<T?> SendAsync<T>(Func<Task<T>> write)
        where T : class
    {
        var own = ++latest;
        await turn.WaitAsync();
        try
        {
            return own == latest ? await write() : null;
        }
        finally
        {
            turn.Release();
        }
    }
}
