using System;
using System.Threading.Tasks;
using PanelDeControl.Core.Controls;
using Xunit;

namespace PanelDeControl.Core.Tests;

public sealed class DebouncedWriteTests
{
    private static readonly TimeSpan Never = TimeSpan.FromMinutes(5);

    [Fact]
    public async Task ClosingThePanelWritesOnlyTheLastValue()
    {
        var debounce = new DebouncedWrite();
        var first = debounce.SettleAsync(Never);
        var last = debounce.SettleAsync(Never);

        debounce.Flush();

        Assert.False(await first);
        Assert.True(await last);
    }

    [Fact]
    public async Task ASettledValueIsWrittenOnceAndLeavesNothingToFlush()
    {
        var debounce = new DebouncedWrite();
        Assert.True(await debounce.SettleAsync(TimeSpan.Zero));

        debounce.Flush();
        var next = debounce.SettleAsync(Never);

        Assert.False(next.IsCompleted);
        debounce.Flush();
        Assert.True(await next);
    }
}
