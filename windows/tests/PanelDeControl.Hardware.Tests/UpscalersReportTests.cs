using System.Diagnostics;
using System.Text.Json.Nodes;
using PanelDeControl.Core.FileSystem;
using PanelDeControl.Core.Reports;
using PanelDeControl.Core.Upscalers;
using PanelDeControl.Hardware.Reports;
using PanelDeControl.Hardware.Upscalers;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class UpscalersReportTests : IDisposable
{
    private readonly string root = Path.Combine(Path.GetTempPath(), "pdc-upscaler-report-" + Guid.NewGuid().ToString("N"));
    private readonly string game;
    private readonly UpscalerStateStore store;

    public UpscalersReportTests()
    {
        game = Path.Combine(root, "Hooandee", "Game", "Binaries");
        Directory.CreateDirectory(game);
        store = new UpscalerStateStore(Path.Combine(root, "state.json"));
    }

    public void Dispose() => Directory.Delete(root, true);

    [Fact]
    public void SectionNamesWhatIsInstalledAndWhatTheManifestSaysAboutIt()
    {
        File.WriteAllText(Path.Combine(game, "dxgi.dll"), "ours");
        File.WriteAllText(Path.Combine(game, "OptiScaler.log"), "[12:00:00.000] Creating new FSR 3.1 upscaler for D3D12\n");
        var hash = GameFiles.Sha256(Path.Combine(game, "dxgi.dll"));
        Directory.CreateDirectory(Path.Combine(game, GameManifest.Folder));
        File.WriteAllText(
            Path.Combine(game, GameManifest.Folder, GameManifest.FileName),
            "{\"files\": {\"dxgi.dll\": \"" + hash + "\", \"gone.dll\": \"" + hash + "\"}, \"backups\": [], \"dirs\": [], \"configuration\": {}, \"owned\": []}");
        store.SetInstall("100", new InstalledUpscaler { Build = "fsr-3.1", Engine = "optiscaler", Proxy = "dxgi.dll", Target = game }, 5);
        store.Record(new UpscalerAction(6, "100", "install", "error", "fsr-3.1", "running"));

        var section = UpscalersReportSection.Build(store, new GpuFamilyResult("rdna35", "name"), 18);

        Assert.Equal("rdna35", section["gpu"]!["family"]!.GetValue<string>());
        Assert.Equal("name", section["gpu"]!["source"]!.GetValue<string>());
        Assert.Equal(18, section["catalog_version"]!.GetValue<int>());
        var entry = section["games"]![0]!;
        Assert.Equal(("100", "fsr-3.1", "optiscaler", "dxgi.dll", "running"),
            (entry["appid"]!.GetValue<string>(), entry["build"]!.GetValue<string>(), entry["engine"]!.GetValue<string>(), entry["proxy"]!.GetValue<string>(), entry["last_error"]!.GetValue<string>()));
        var manifest = entry["manifest"]!;
        Assert.Equal((2, 1, 0, 1), (manifest["files"]!.GetValue<int>(), manifest["ok"]!.GetValue<int>(), manifest["changed"]!.GetValue<int>(), manifest["missing"]!.GetValue<int>()));
        Assert.Equal("<game>/gone.dll", manifest["missing_files"]![0]!.GetValue<string>());
        Assert.True(entry["log"]!["present"]!.GetValue<bool>());
        Assert.NotNull(entry["log"]!["modified"]);
        Assert.True(entry["log"]!["upscaler_created"]!.GetValue<bool>());
        Assert.Equal("running", section["journal"]![0]!["error"]!.GetValue<string>());
        Assert.DoesNotContain("pdc-upscaler-report", section.ToJsonString());
        Assert.DoesNotContain("Hooandee", section.ToJsonString());
    }

    [Fact]
    public void SectionCarriesTheIniPanelWroteAgainstTheOneThereNowAndTheHandEdits()
    {
        File.WriteAllText(Path.Combine(game, "OptiScaler.ini"), "[Tweaks]\r\nScale=1.5\r\n\r\n[Log]\r\nLogLevel=2\r\n");
        store.SetInstall("100", new InstalledUpscaler
        {
            Build = "fsr-3.1",
            Engine = "optiscaler",
            Target = game,
            Edited = new[] { new KeyValuePair<string, string>("Tweaks.Scale", "1.5") },
            IniWritten = new IniWritten(7, new[] { new KeyValuePair<string, string>("Log.LogLevel", "3"), new KeyValuePair<string, string>("Tweaks.Scale", "1.5") }),
        }, 5);

        var ini = UpscalersReportSection.Build(store, null, null)["games"]![0]!["ini"]!;

        Assert.Equal("2", ini["values"]!["Log.LogLevel"]!.GetValue<string>());
        Assert.Equal(("changed", 7d), (ini["drift"]!["status"]!.GetValue<string>(), ini["drift"]!["written_at"]!.GetValue<double>()));
        Assert.Equal(("3", "2"), (ini["drift"]!["keys"]!["Log.LogLevel"]!["panel"]!.GetValue<string>(), ini["drift"]!["keys"]!["Log.LogLevel"]!["now"]!.GetValue<string>()));
        Assert.Equal(("Tweaks.Scale", "1.5"), (ini["advanced"]![0]!["key"]!.GetValue<string>(), ini["advanced"]![0]!["value"]!.GetValue<string>()));
        Assert.DoesNotContain("Hooandee", ini.ToJsonString());
    }

    [Fact]
    public void WhatIsNotReadIsNullNeverInvented()
    {
        store.SetInstall("100", new InstalledUpscaler { Build = "fsr-3.1", Target = game }, 5);

        var entry = UpscalersReportSection.Build(store, null, null)["games"]![0]!;

        Assert.False(entry["manifest"]!["present"]!.GetValue<bool>());
        Assert.Null(entry["manifest"]!["files"]);
        Assert.Null(entry["manifest"]!["ok"]);
        Assert.False(entry["log"]!["present"]!.GetValue<bool>());
        Assert.Null(entry["log"]!["upscaler_created"]);
        Assert.Null(entry["last_error"]);
        Assert.Null(UpscalersReportSection.Build(store, null, null)["gpu"]);
    }

    [Fact]
    public void ALogWithoutTheUpscalerLineSaysSo()
    {
        File.WriteAllText(Path.Combine(game, "OptiScaler.log"), "[12:00:00.000] OptiScaler v0.9.4\n");
        store.SetInstall("100", new InstalledUpscaler { Build = "fsr-3.1", Target = game }, 5);

        var log = UpscalersReportSection.Build(store, null, null)["games"]![0]!["log"]!;

        Assert.False(log["upscaler_created"]!.GetValue<bool>());
    }

    [Fact]
    public void TheJournalIsTheLastTwentyOperationsAcrossGames()
    {
        for (var index = 0; index < 15; index++)
        {
            store.Record(new UpscalerAction(index * 2, "1", "install", "done", "a"));
            store.Record(new UpscalerAction(index * 2 + 1, "2", "install", "done", "a"));
        }

        var journal = UpscalersReportSection.Build(store, null, null)["journal"]!.AsArray();

        Assert.Equal(20, journal.Count);
        Assert.Equal(10, journal[0]!["at"]!.GetValue<double>());
        Assert.Equal(29, journal[^1]!["at"]!.GetValue<double>());
    }

    [Fact]
    public void AnEmptyGameListSaysWhichStepFoundNothing()
    {
        var steam = Path.Combine(root, "Hooandee", "Steam");
        Directory.CreateDirectory(Path.Combine(steam, "steamapps", "common"));
        File.WriteAllText(Path.Combine(steam, "steamapps", "appmanifest_292030.acf"),
            "\"AppState\" { \"appid\" \"292030\" \"installdir\" \"Gone\" }");
        JsonNode Read(Func<SteamLibraryCensus> census) =>
            UpscalersReportSection.Build(store, null, null, library: census)["library"]!;

        var noSteam = Read(new SteamGames(PhysicalFileSystem.Instance, Array.Empty<string>).Census);
        var folderGone = Read(new SteamGames(PhysicalFileSystem.Instance, () => new[] { steam }).Census);
        var refused = Read(() => throw new UnauthorizedAccessException(steam));

        Assert.Equal((0, 0), (noSteam["roots"]!.GetValue<int>(), noSteam["listed"]!.GetValue<int>()));
        Assert.Equal((1, 1, 1, 0), (folderGone["roots"]!.GetValue<int>(), folderGone["libraries"]!.GetValue<int>(),
            folderGone["manifests"]!.GetValue<int>(), folderGone["installed"]!.GetValue<int>()));
        Assert.Equal("{\"error\":\"UnauthorizedAccessException\"}", refused.ToJsonString());
    }

    [Fact]
    public void TheBundleCarriesTheSectionWithoutAnyUserPath()
    {
        store.SetInstall("100", new InstalledUpscaler { Build = "fsr-3.1", Target = game }, 5);
        var section = UpscalersReportSection.Build(store, new GpuFamilyResult("rdna35", "pci"), 18);
        section["note"] = game;

        var bundle = ReportBundleBuilder.Build(
            new ReportRequest(ReportKind.Bug, new[] { "upscalers" }, "no se aplica"),
            new ReportEnvironment("0.1.0.0", "rog_ally_x", "ROG Ally X", "ASUS", "RC72", "Windows 11", "10.0.26100"),
            null,
            new JsonObject(),
            new JsonObject(),
            Array.Empty<ReportLogSource>(),
            new ReportRedactor(Path.Combine(root, "Hooandee"), "DESKTOP-TEST"),
            section);

        var text = bundle["state"]!["upscalers"]!.ToJsonString();
        Assert.Contains("\"family\":\"rdna35\"", text);
        Assert.DoesNotContain("Hooandee", text);
    }

    private JsonObject Bundle(string[] categories, JsonNode? themes, JsonNode? upscalers) => ReportBundleBuilder.Build(
        new ReportRequest(ReportKind.Bug, categories, "no se aplica", "100"),
        new ReportEnvironment("0.1.0.0", "rog_ally_x", "ROG Ally X", "ASUS", "RC72", "Windows 11", "10.0.26100"),
        themes,
        new JsonObject(),
        new JsonObject(),
        Array.Empty<ReportLogSource>(),
        new ReportRedactor(Path.Combine(root, "Hooandee"), "DESKTOP-TEST"),
        upscalers);

    [Fact]
    public void TheBundleCarriesTheUpscalersBlockOnlyWhenThatAreaWasChosen()
    {
        var section = UpscalersReportSection.Build(store, new GpuFamilyResult("rdna35", "pci"), 18);

        var themesOnly = Bundle(new[] { "themes" }, new JsonObject { ["active"] = "x" }, section);
        var upscalersOnly = Bundle(new[] { "upscalers" }, new JsonObject { ["active"] = "x" }, section);

        Assert.Null(themesOnly["state"]!["upscalers"]);
        Assert.NotNull(themesOnly["state"]!["themes"]);
        Assert.NotNull(upscalersOnly["state"]!["upscalers"]);
        Assert.Null(upscalersOnly["state"]!["themes"]);
    }

    [Fact]
    public void TheReportedGameCarriesItsDiagnosisAndTheTailOfItsLogWithoutAnyUserPath()
    {
        File.WriteAllText(Path.Combine(game, "dxgi.dll"), "ours");
        File.WriteAllText(
            Path.Combine(game, "OptiScaler.log"),
            new string('x', UpscalersReportSection.MaximumLogBytes) + "\n[12:00:00.000] Loaded from " + game + " on DESKTOP-TEST\n");
        store.SetInstall("100", new InstalledUpscaler { Build = "fsr-3.1", Engine = "optiscaler", Proxy = "dxgi.dll", Target = game }, 5);
        store.SetInstall("200", new InstalledUpscaler { Build = "fsr-3.1", Engine = "optiscaler", Target = game }, 9);
        store.Record(new UpscalerAction(10, "200", "install", "error", "fsr-3.1", "running"));
        string? asked = null;

        var section = UpscalersReportSection.Build(store, null, null, "rog_ally_x", "100", id =>
        {
            asked = id;
            return new JsonObject { ["appid"] = id, ["note"] = game };
        });
        var bundle = Bundle(new[] { "upscalers" }, null, section);

        Assert.Equal("100", asked);
        var focus = bundle["state"]!["upscalers"]!["focus"]!;
        Assert.Equal("100", focus["appid"]!.GetValue<string>());
        Assert.Equal("100", focus["diagnosis"]!["appid"]!.GetValue<string>());
        var log = focus["logs"]![0]!;
        Assert.Equal("OptiScaler.log", log["name"]!.GetValue<string>());
        Assert.True(log["text"]!.GetValue<string>().Length <= UpscalersReportSection.MaximumLogBytes);
        Assert.Contains("Loaded from", log["text"]!.GetValue<string>());
        Assert.Equal("rog_ally_x", bundle["state"]!["upscalers"]!["device"]!.GetValue<string>());
        Assert.DoesNotContain("Hooandee", bundle.ToJsonString());
    }

    [Fact]
    public void WithoutAGameTheOneActedOnLastIsTheFocus()
    {
        store.SetInstall("100", new InstalledUpscaler { Build = "fsr-3.1", Target = game }, 5);
        store.Record(new UpscalerAction(1, "100", "install", "error", "fsr-3.1", "running"));
        store.Record(new UpscalerAction(2, "300", "uninstall", "done", "fsr-3.1"));

        var section = UpscalersReportSection.Build(store, null, null);
        var game100 = section["games"]![0]!;

        Assert.Equal("300", section["focus"]!["appid"]!.GetValue<string>());
        Assert.Equal("running", game100["failures"]![0]!["error"]!.GetValue<string>());
    }

    [Fact]
    public void AnOperationIsOneShortKeyValueLine()
    {
        var line = UpscalerOperationLog.Line(
            "1245620", "Elden \"Ring\"", "install", "error", "fsr-3.1", "optiscaler", "dxgi.dll", "fsr4_int8", 12, "install_unverified", 4210);

        Assert.Equal(
            "appid=1245620 game=\"Elden Ring\" op=install result=error build=fsr-3.1 engine=optiscaler proxy=dxgi.dll model=fsr4_int8 recipe=12 error=install_unverified ms=4210",
            line);
        Assert.DoesNotContain("\n", line);
    }

    [Fact]
    public void AnOperationLineLeavesOutWhatIsMissingAndAnyPath()
    {
        var line = UpscalerOperationLog.Line("1", null, "verify", "done", error: @"C:\Users\Hooandee\x", extra: "verdict=active");

        Assert.Equal("appid=1 game=\"-\" op=verify result=done build=- engine=- proxy=- model=- recipe=- error=C:UsersHooandeex ms=- verdict=active", line);
    }

    [Fact]
    public void RunningImagesSeesThisProcessUnderItsOwnFolder()
    {
        if (!OperatingSystem.IsWindows())
        {
            return;
        }

        using var self = Process.GetCurrentProcess();

        var images = RunningImages.Read();

        Assert.Contains(images, path => path.Equals(self.MainModule!.FileName, StringComparison.OrdinalIgnoreCase));
        Assert.True(GameGuards.IsRunningUnder(Path.GetDirectoryName(self.MainModule!.FileName)!, images));
    }
}
