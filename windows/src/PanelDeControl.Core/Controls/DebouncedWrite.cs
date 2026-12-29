using System;
using System.Threading.Tasks;

namespace PanelDeControl.Core.Controls;

/// <summary>
/// Waits for a slider to settle before writing. A newer value replaces the waiting one, and
/// <see cref="Flush"/> releases it at once so a value chosen just before the panel closes is still written.
/// Call it from a single thread.
/// </summary>
public sealed class DebouncedWrite
{
    private TaskCompletionSource<bool>? waiting;

    public bool IsWaiting => waiting is not null;

    /// <summary>True when the caller's value is the one to write; false when a newer one replaced it.</summary>
    public async Task<bool> SettleAsync(TimeSpan delay)
    {
        var own = new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
        var replaced = waiting;
        waiting = own;
        replaced?.TrySetResult(false);

        await Task.WhenAny(own.Task, Task.Delay(delay));
        if (own.Task.IsCompleted)
        {
            return own.Task.Result;
        }

        waiting = null;
        return true;
    }

    /// <summary>Drops the waiting value because another choice took its place.</summary>
    public void Cancel()
    {
        var own = waiting;
        waiting = null;
        own?.TrySetResult(false);
    }

    public void Flush()
    {
        var own = waiting;
        waiting = null;
        own?.TrySetResult(true);
    }
}
