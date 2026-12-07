using System.Text.Json;
using PanelDeControl.Core.Upscalers;
using Xunit;
using static PanelDeControl.TestSupport.TestTree;


namespace PanelDeControl.Hardware.Tests;

public sealed partial class UpscalerServiceTests
{
    [Theory]
    [InlineData("fsr-4.1.1", false, true)]
    [InlineData("fsr-4.1.2-beta", false, false)]
    [InlineData("fsr-4.1.1", true, false)]
    public async Task GameAndOverviewShowCorrectionOnlyForAnEligibleClosedGame(string build, bool antiCheat, bool expected)
    {
        var game = AddGame("100", "Fallback");
        var target = Target(game);
        WriteManifest(target);
        if (antiCheat)
        {
            Write(game, "EasyAntiCheat/EasyAntiCheat_Setup.exe", "anti-cheat");
        }
        Write(target, "OptiScaler.log", "[I] init successful for FSR 2.2.1, upscaler changed\n");
        var install = Install(build, target);
        install.Archive = Data.Catalog.Build(build)!.Archive;
        var service = Service(store => store.SetInstall("100", install, 10));

        running.Add(Path.Combine(target, "Game.exe"));
        Assert.Null(await Correction(UpscalersRequest.Overview()));
        Assert.Null(await Correction(UpscalersRequest.Game("100")));

        running.Clear();
        var overview = await Correction(UpscalersRequest.Overview());
        var detail = await Correction(UpscalersRequest.Game("100"));
        Assert.Equal(overview, detail);
        if (expected)
        {
            Assert.Equal(("nightly", "backend_changed", "pending"), overview);
        }
        else
        {
            Assert.Null(overview);
        }

        File.SetLastWriteTimeUtc(Path.Combine(target, "OptiScaler.log"), DateTime.UnixEpoch);
        Assert.Null(await Correction(UpscalersRequest.Overview()));
        Assert.Null(await Correction(UpscalersRequest.Game("100")));
        Assert.Empty(deferred);

        async Task<(string? Release, string? Reason, string? State)?> Correction(UpscalersRequest request)
        {
            var response = await Send(service, request);
            using var document = JsonDocument.Parse(UpscalersWireCodec.SerializeResponse(response));
            var root = document.RootElement;
            var game = root.TryGetProperty("overview", out var overview)
                ? overview.GetProperty("games")[0]
                : root.GetProperty("game");
            return game.TryGetProperty("auto_correction", out var correction)
                ? (correction.GetProperty("to").GetProperty("optiscaler_release").GetString(),
                   correction.GetProperty("reason").GetString(), correction.GetProperty("state").GetString())
                : null;
        }
    }
}
