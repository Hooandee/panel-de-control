using PanelDeControl.Core.Controls;
using Xunit;

namespace PanelDeControl.Core.Tests;

public sealed class LatestWriteTests
{
    [Fact]
    public async Task ASlowWriteNeverLandsAfterANewerOneAndTheOnesBetweenAreSkipped()
    {
        var write = new LatestWrite();
        var written = new List<string>();
        var slow = new TaskCompletionSource();
        async Task<string> Write(string value, Task? before = null)
        {
            await (before ?? Task.CompletedTask);
            written.Add(value);
            return value;
        }

        var first = write.SendAsync(() => Write("80", slow.Task));
        var second = write.SendAsync(() => Write("50"));
        var third = write.SendAsync(() => Write("20"));
        slow.SetResult();

        Assert.Equal("80", await first);
        Assert.Null(await second);
        Assert.Equal("20", await third);
        Assert.Equal(new[] { "80", "20" }, written);
    }
}
