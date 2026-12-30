using PanelDeControl.Core.Upscalers;
using PanelDeControl.Hardware.Hud;
using PanelDeControl.Hardware.Upscalers;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class HudFrameGenTests
{
    [Fact]
    public void NamesTheGeneratorOnlyWhileTheGameLogShowsItGenerating()
    {
        var game = Directory.CreateTempSubdirectory();
        try
        {
            var now = new DateTimeOffset(2026, 1, 1, 12, 0, 0, TimeSpan.Zero);
            var store = new UpscalerStateStore(Path.Combine(game.FullName, "state.json"));
            store.SetInstall("100", new InstalledUpscaler
            {
                Build = "fsr-4.1.2-beta",
                Engine = "optiscaler",
                Target = game.FullName,
                Options = new UpscalerChoice { FrameGen = true, FrameGenRoute = "optiscaler" },
            }, 1);
            var frameGen = new HudFrameGen(store, () => new Dictionary<string, string> { ["100"] = game.FullName }, new InGameFactsReader(_ => true, "anr"), _ => 0, () => now);
            string? After(string log)
            {
                File.WriteAllText(Path.Combine(game.FullName, "OptiScaler.log"), log);
                now = now.AddSeconds(3);
                return frameGen.Read(Path.Combine(game.FullName, "game.exe"), 10);
            }

            const string upscaler = "[12:00:00.000] Creating new FSR 4.0.2 upscaler\n";
            Assert.Null(After(upscaler));
            Assert.Equal("OptiScaler", After(upscaler + "[12:00:01.000] D3D12_Configure Enabled: true, result: 0\n"));
            Assert.Null(After(upscaler + "[12:00:01.000] D3D12_Configure Enabled: true, result: 0\n[12:00:02.000] D3D12_Configure Enabled: false, result: 0\n"));
            Assert.Null(frameGen.Read(@"C:\Other\game.exe", 11));
        }
        finally
        {
            game.Delete(recursive: true);
        }
    }
}
