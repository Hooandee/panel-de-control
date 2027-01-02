using PanelDeControl.Core.Display;
using PanelDeControl.Hardware.Display;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class DisplayServiceTests : IDisposable
{
    private readonly string folder = Path.Combine(Path.GetTempPath(), "pdc-display-" + Guid.NewGuid().ToString("N"));
    private readonly FakeEffect effect = new();
    private readonly FakeHdr hdr = new();
    private DateTime now = new(2030, 1, 1, 12, 0, 0);

    private string StorePath => Path.Combine(folder, "settings.json");

    [Fact]
    public async Task AnUnsavedColorGoesBackByItselfAndCannotBeSavedLate()
    {
        var service = Create();
        var shown = await Send(service, new() { Command = DisplayCommand.PreviewColor, Color = new() { Saturation = 0 } });
        Assert.Equal(DisplayStatus.Applied, shown.Status);
        Assert.Equal(15, shown.PreviewSeconds);

        now += DisplayService.PreviewTime;
        var late = await Send(service, new() { Command = DisplayCommand.SaveColor });

        Assert.Equal("color_preview_expired", late.ErrorCode);
        Assert.Equal(100, late.Color.Saturation);
        await RunOnce(service);
        Assert.Equal(1f, effect.Matrix[0], 3);
    }

    [Fact]
    public async Task ASavedColorAndTheNightSurviveARestart()
    {
        var service = Create();
        await Send(service, new() { Command = DisplayCommand.PreviewColor, Color = new() { Saturation = 140 } });
        Assert.Null((await Send(service, new() { Command = DisplayCommand.SaveColor })).PreviewSeconds);
        await Send(service, new() { Command = DisplayCommand.SetNight, Night = new() { Enabled = true, ScheduleEnabled = true, Warmth = 60 } });

        effect.Matrix = new ColorLook().ToMatrix();
        now = new DateTime(2030, 1, 1, 23, 0, 0);
        var restarted = Create();
        await RunOnce(restarted);

        var state = await Send(restarted, new() { Command = DisplayCommand.Get });
        Assert.Equal(140, state.Color.Saturation);
        Assert.True(state.NightActive);
        Assert.Equal(new ColorSettings { Saturation = 140, Temperature = 60 }.ToLook().ToMatrix(), effect.Matrix);
    }

    [Fact]
    public async Task AColorFilterSetOutsideIsLeftAlone()
    {
        effect.Matrix = new ColorSettings { Saturation = 0 }.ToLook().ToMatrix();
        var service = Create();
        await RunOnce(service);
        Assert.Equal(0, effect.Writes);
    }

    [Fact]
    public async Task AFilterFromOutsideComesBackAndIsNeverFought()
    {
        var gray = new ColorSettings { Saturation = 0 }.ToLook().ToMatrix();
        effect.Matrix = gray;
        var service = Create();
        await Send(service, new() { Command = DisplayCommand.PreviewColor, Color = new() { Saturation = 140 } });
        Assert.NotEqual(gray, effect.Matrix);
        await Send(service, new() { Command = DisplayCommand.DiscardColor });
        Assert.Equal(gray, effect.Matrix);

        await Send(service, new() { Command = DisplayCommand.PreviewColor, Color = new() { Saturation = 140 } });
        await Send(service, new() { Command = DisplayCommand.SaveColor });
        effect.Matrix = gray;
        await RunOnce(service);
        Assert.Equal(gray, effect.Matrix);
    }

    [Fact]
    public async Task APreviewThatCouldNotBeRemovedIsRemovedLater()
    {
        var service = Create();
        await Send(service, new() { Command = DisplayCommand.PreviewColor, Color = new() { Saturation = 0 } });
        now += DisplayService.PreviewTime;
        effect.Refuses = true;
        await RunOnce(service);
        effect.Refuses = false;
        await RunOnce(service);
        Assert.Equal(new ColorLook().ToMatrix(), effect.Matrix);
    }

    [Fact]
    public async Task DiscardingGivesBackTheFilterThePreviewCoveredEvenWithASavedColor()
    {
        var gray = new ColorSettings { Saturation = 0 }.ToLook().ToMatrix();
        var service = Create();
        await Send(service, new() { Command = DisplayCommand.SaveColor, Color = new() { Saturation = 140 } });
        effect.Matrix = gray;
        await RunOnce(service);
        await Send(service, new() { Command = DisplayCommand.PreviewColor, Color = new() { Saturation = 120 } });
        await Send(service, new() { Command = DisplayCommand.DiscardColor });
        Assert.Equal(gray, effect.Matrix);
        await RunOnce(service);
        Assert.Equal(gray, effect.Matrix);
    }

    [Fact]
    public async Task APreviewWindowsDidNotConfirmIsStillKnownAsOurs()
    {
        var service = Create();
        effect.FailAfterWrite = true;
        await Send(service, new() { Command = DisplayCommand.PreviewColor, Color = new() { Saturation = 0 } });
        effect.FailAfterWrite = false;
        now += DisplayService.PreviewTime;
        await RunOnce(service);
        Assert.Equal(new ColorLook().ToMatrix(), effect.Matrix);
    }

    [Fact]
    public async Task SavingKeepsTheColorShownEvenWhenThePreviewJustEnded()
    {
        var service = Create();
        await Send(service, new() { Command = DisplayCommand.PreviewColor, Color = new() { Saturation = 120 } });
        now += DisplayService.PreviewTime;
        var saved = await Send(service, new() { Command = DisplayCommand.SaveColor, Color = new() { Saturation = 130 } });
        Assert.Equal((DisplayStatus.Applied, 130, null), (saved.Status, saved.Color.Saturation, saved.PreviewSeconds));
        Assert.Equal(new ColorSettings { Saturation = 130 }.ToLook().ToMatrix(), effect.Matrix);
    }

    [Fact]
    public async Task ANightWithoutWarmthIsNotCalledActive()
    {
        var night = await Send(Create(), new() { Command = DisplayCommand.SetNight, Night = new() { Enabled = true, Warmth = 0 } });
        Assert.False(night.NightActive);
    }

    [Fact]
    public async Task TheNightSaysWhenAnotherFilterIsOnTheScreen()
    {
        var service = Create();
        await Send(service, new() { Command = DisplayCommand.SetNight, Night = new() { Enabled = true, ScheduleEnabled = true } });
        effect.Matrix = new ColorSettings { Saturation = 0 }.ToLook().ToMatrix();
        now = new DateTime(2030, 1, 1, 23, 0, 0);
        await RunOnce(service);
        Assert.True((await Send(service, new() { Command = DisplayCommand.Get })).ColorHeld);
    }

    [Fact]
    public async Task HdrHeldBackByWindowsIsNotCalledApplied()
    {
        hdr.HeldBack = true;
        var response = await Send(Create(), new() { Command = DisplayCommand.SetHdr, Screen = "a", Enabled = true });
        Assert.Equal(DisplayStatus.Unverifiable, response.Status);
        Assert.True(response.Screens.Single().Enabled);
        Assert.False(response.Screens.Single().Active);
    }

    [Fact]
    public async Task ABusySettingsFileIsNotTakenAsNoSettings()
    {
        await Send(Create(), new() { Command = DisplayCommand.SetNight, Night = new() { Enabled = true, Warmth = 70 } });
        var service = Create();
        using (File.Open(StorePath, FileMode.Open, FileAccess.ReadWrite, FileShare.None))
        {
            await Send(service, new() { Command = DisplayCommand.Get });
        }

        Assert.Equal(70, (await Send(service, new() { Command = DisplayCommand.Get })).Night.Warmth);
        var blocked = Create();
        using (File.Open(StorePath, FileMode.Open, FileAccess.Read, FileShare.Write | FileShare.Delete))
        {
            Assert.Equal("display_not_saved", (await Send(blocked, new() { Command = DisplayCommand.SetNight, Night = new() })).ErrorCode);
        }

        Assert.Equal(70, (await Send(blocked, new() { Command = DisplayCommand.Get })).Night.Warmth);
    }

    [Theory]
    [InlineData(true, DisplayStatus.Applied, null)]
    [InlineData(false, DisplayStatus.Unverifiable, "hdr_not_confirmed")]
    public async Task HdrIsOnlyAppliedWhenTheScreenReportsIt(bool obeys, DisplayStatus status, string? error)
    {
        hdr.Obeys = obeys;
        var response = await Send(Create(), new() { Command = DisplayCommand.SetHdr, Screen = "a", Enabled = true });
        Assert.Equal(status, response.Status);
        Assert.Equal(error, response.ErrorCode);
        Assert.Equal(obeys, response.Screens.Single().Enabled);
    }

    public void Dispose()
    {
        if (Directory.Exists(folder))
        {
            Directory.Delete(folder, recursive: true);
        }
    }

    private DisplayService Create() => new(hdr, effect, StorePath, () => now, (_, _) => Task.CompletedTask);

    private static Task<DisplayResponse> Send(DisplayService service, DisplayRequest request) => service.HandleAsync(request, CancellationToken.None);

    private static async Task RunOnce(DisplayService service)
    {
        using var stop = new CancellationTokenSource();
        var run = service.RunAsync(stop.Token);
        stop.Cancel();
        await Assert.ThrowsAnyAsync<OperationCanceledException>(() => run);
    }

    private sealed class FakeEffect : IScreenColorEffect
    {
        public float[] Matrix { get; set; } = new ColorLook().ToMatrix();

        public bool Refuses { get; set; }

        public int Writes { get; private set; }

        public bool FailAfterWrite { get; set; }

        private bool unreadable;

        public float[]? Read()
        {
            var answer = unreadable ? null : Matrix;
            unreadable = false;
            return answer;
        }

        public bool Write(float[] matrix)
        {
            Writes++;
            unreadable = FailAfterWrite;
            Matrix = Refuses ? Matrix : matrix;
            return !Refuses;
        }
    }

    private sealed class FakeHdr : IHdrScreens
    {
        private bool enabled;

        public bool HeldBack { get; set; }

        public bool Obeys { get; set; } = true;

        public IReadOnlyList<HdrScreen> Read() => [new HdrScreen { Id = "a", Name = "Panel", Enabled = enabled, Active = enabled && !HeldBack }];

        public bool Set(string id, bool value)
        {
            enabled = Obeys ? value : enabled;
            return id == "a";
        }
    }
}
