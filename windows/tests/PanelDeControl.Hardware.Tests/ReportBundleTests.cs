using System.IO.Compression;
using System.Net;
using System.Text;
using System.Text.Json.Nodes;
using PanelDeControl.Core.Reports;
using PanelDeControl.Hardware.Reports;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class ReportBundleTests : IDisposable
{
    private readonly string folder = Path.Combine(Path.GetTempPath(), "pdc-report-tests-" + Guid.NewGuid().ToString("N"));
    private readonly ReportRedactor redactor = new(@"C:\Users\Hooandee", "DESKTOP-E112KMI");

    public ReportBundleTests()
    {
        Directory.CreateDirectory(folder);
    }

    public void Dispose()
    {
        Directory.Delete(folder, recursive: true);
    }

    [Fact]
    public void ThemeLogsKeepOnlyStructuredFieldsAcrossRotation()
    {
        var logs = Directory.CreateDirectory(Path.Combine(folder, "logs")).FullName;
        File.WriteAllText(Path.Combine(logs, "webhelper_js.previous.txt"),
            "[Duo] launch type=shortcut from=launcher result=sent ms=1 private\n");
        File.WriteAllText(Path.Combine(logs, "webhelper_js.txt"),
            "[Vida] launch type=steam from=game result=private ms=5\n" +
            "[2026-12-17 15:09:11] SteamUI: INFO: [Blades] launch type=steam from=library result=window ms=2459\n" +
            "[Cromo] launch type=steam from=game result=focus-failed ms=3010\n" +
            "[Cromo] home result=buffer-unavailable private\n" +
            "[Cromo] lock-screen state=active scene=hidden private\n" +
            "[Cromo] startup-movie state=inactive private\n" +
            "[Cromo] panel-glyph result=failed section=power private\n" +
            "[Cromo] panel-glyph result=failed section=private/path\n" +
            "[Cromo] home result=recovered-private\n" +
            "[Cromo] main-menu result=gamescope private\n" +
            "[Cromo] home result=zero-size private\n" +
            "[Cromo] qam viewport=640x800 sheet=300x780 panel=640 overflow=0 dpr=150 private\n" +
            "[2026-12-17 12:00:00] SteamUI: INFO: [Blades] runtime result=mounted private\n" +
            "[Blades] home result=flat private\n" +
            "[Blades] input source=keyboard action=confirm private\n" +
            "[Blades] input source=keyboard action=confirm-private\n" +
            "[Blades] route section=app appid=42\n" +
            "[Blades] route section=/private\n" +
            "[Blades] destination screen=clips private\n" +
            "[Blades] translation ignored=secondary private\n" +
            "[Blades] destination screen=profile player=private\n" +
            "[Blades] destination screen=storage path=/private\n" +
            "[Blades] destination screen=drive volume=private\n" +
            "[Blades] destination screen=settings metadata=private\n" +
            "[Blades] destination screen=news metadata=private\n" +
            "[Blades] destination screen=demos metadata=private\n" +
            "[Blades] destination screen=extras metadata=private\n" +
            "[Blades] destination screen=dlc metadata=private\n" +
            "[Blades] destination screen=gameGuide name=private\n" +
            "[Blades] destination screen=messages name=private\n" +
            "[Blades] destination screen=compare name=private\n" +
            "[Blades] destination screen=messages-private name=private\n" +
            "[Blades] destination screen=gameGuide/private name=private\n" +
            "[Blades] home result=private\n" +
            "[Cromo] qam viewport=private sheet=300x780 panel=640 overflow=0 dpr=150\n");
        var lines = ReportBundleBuilder.ReadThemeLines(folder)["lines"]!.AsArray();
        Assert.Equal(27, lines.Count);
        Assert.Equal("screen=gameGuide", lines[24]!["detail"]!.GetValue<string>());
        Assert.Equal("screen=messages", lines[25]!["detail"]!.GetValue<string>());
        Assert.Equal("screen=compare", lines[26]!["detail"]!.GetValue<string>());
        Assert.Equal("screen=settings", lines[19]!["detail"]!.GetValue<string>());
        Assert.Equal("screen=news", lines[20]!["detail"]!.GetValue<string>());
        Assert.Equal("screen=demos", lines[21]!["detail"]!.GetValue<string>());
        Assert.Equal("screen=extras", lines[22]!["detail"]!.GetValue<string>());
        Assert.Equal("screen=dlc", lines[23]!["detail"]!.GetValue<string>());
        Assert.Equal("screen=storage", lines[17]!["detail"]!.GetValue<string>());
        Assert.Equal("screen=drive", lines[18]!["detail"]!.GetValue<string>());
        Assert.Equal("screen=profile", lines[16]!["detail"]!.GetValue<string>());
        Assert.Equal("ignored=secondary", lines[15]!["detail"]!.GetValue<string>());
        Assert.Equal("source=keyboard action=confirm", lines[12]!["detail"]!.GetValue<string>());
        Assert.Equal("section=app", lines[13]!["detail"]!.GetValue<string>());
        Assert.Equal("screen=clips", lines[14]!["detail"]!.GetValue<string>());
        Assert.Equal("launch", lines[2]!["event"]!.GetValue<string>());
        Assert.Equal("result=buffer-unavailable", lines[3]!["detail"]!.GetValue<string>());
        Assert.Equal("lock-screen", lines[4]!["event"]!.GetValue<string>());
        Assert.Equal("state=inactive", lines[5]!["detail"]!.GetValue<string>());
        Assert.Equal("result=failed section=power", lines[6]!["detail"]!.GetValue<string>());
        Assert.Equal("main-menu", lines[7]!["event"]!.GetValue<string>());
        Assert.Equal("result=zero-size", lines[8]!["detail"]!.GetValue<string>());
        Assert.Equal("viewport=640x800 sheet=300x780 panel=640 overflow=0 dpr=150", lines[9]!["detail"]!.GetValue<string>());
        Assert.Contains("focus-failed", lines[2]!["detail"]!.GetValue<string>());
        Assert.Equal("Duo", lines[0]!["theme"]!.GetValue<string>());
        Assert.Equal("2026-12-17 15:09:11", lines[1]!["steam_time"]!.GetValue<string>());
        Assert.DoesNotContain("private", lines.ToJsonString());
    }

    [Fact]
    public void BundleFollowsTheLinuxSchemaAndNamesWindows()
    {
        var bundle = Build(new JsonObject());

        Assert.Equal(7, bundle["schema"]!.GetValue<int>());
        Assert.Equal("panel-de-control", bundle["app"]!.GetValue<string>());
        Assert.Equal("bug", bundle["kind"]!.GetValue<string>());
        Assert.Equal("themes", bundle["categories"]![0]!.GetValue<string>());
        Assert.Equal("windows_game_bar", bundle["report_ui"]!["surface"]!.GetValue<string>());
        Assert.Equal("windows", bundle["environment"]!["platform"]!["os"]!.GetValue<string>());
        Assert.Equal("ROG Xbox Ally X", bundle["environment"]!["product_name"]!.GetValue<string>());
        Assert.Equal("Hooandee Duo", bundle["state"]!["themes"]!["active"]!.GetValue<string>());
    }

    [Fact]
    public void BundleDropsIdentifiersButKeepsModelWideVersions()
    {
        var machine = new JsonObject
        {
            ["bios"] = new JsonObject { ["bios_version"] = "RC73XA.311", ["serial_number"] = "M3N0LCV12345" },
            ["drivers"] = new JsonArray(new JsonObject
            {
                ["device"] = "ASUS System Control Interface",
                ["driver_version"] = "3.1.38.0",
                ["hardware_id"] = "ACPI\\ASUS2018",
            }),
            ["path"] = @"C:\Users\Hooandee\AppData\Local\PanelDeControl",
        };

        var windows = Build(machine)["windows"]!["machine"]!;

        Assert.Equal("RC73XA.311", windows["bios"]!["bios_version"]!.GetValue<string>());
        Assert.Equal("[redacted]", windows["bios"]!["serial_number"]!.GetValue<string>());
        Assert.Equal("ACPI\\ASUS2018", windows["drivers"]![0]!["hardware_id"]!.GetValue<string>());
        Assert.Equal(@"~\AppData\Local\PanelDeControl", windows["path"]!.GetValue<string>());
    }

    [Fact]
    public void LogsShareOneBudgetAndStartOnAWholeLine()
    {
        var log = Path.Combine(folder, "companion.log");
        File.WriteAllText(log, new string('x', ReportBundleBuilder.MaximumLogBytes) + "\nlast line\n");

        var logs = ReportBundleBuilder.ReadLogs(new[]
        {
            new ReportLogSource("companion.log", log),
            new ReportLogSource("widget-crash.log", Path.Combine(folder, "missing.log")),
        });

        Assert.Equal(2, logs.Count);
        Assert.Equal("last line\n", logs[0]!["text"]!.GetValue<string>());
    }

    [Fact]
    public void MissingLogIsRecordedWithoutText()
    {
        var logs = ReportBundleBuilder.ReadLogs(new[] { new ReportLogSource("widget-crash.log", Path.Combine(folder, "missing.log")) });

        Assert.Equal("FileNotFoundException", logs[0]!["error"]!.GetValue<string>());
    }

    [Fact]
    public void EnvelopeIsTheGzipBundleTheServiceExpects()
    {
        var bundle = Build(new JsonObject());

        var envelope = ReportSender.Envelope(bundle);

        Assert.Equal("gzip", envelope["enc"]!.GetValue<string>());
        Assert.Equal("panel-de-control", envelope["app"]!.GetValue<string>());
        using var gzip = new GZipStream(new MemoryStream(Convert.FromBase64String(envelope["payload"]!.GetValue<string>())), CompressionMode.Decompress);
        using var reader = new StreamReader(gzip, Encoding.UTF8);
        Assert.Equal(bundle.ToJsonString(), reader.ReadToEnd());
    }

    [Theory]
    [InlineData(200, "{\"ok\":true,\"code\":\"PDC-7QK2\",\"issueUrl\":\"https://github.com/x/y/issues/9\"}", ReportStatus.Sent)]
    [InlineData(200, "{\"ok\":true}", ReportStatus.Rejected)]
    [InlineData(500, "not json", ReportStatus.Rejected)]
    public void SuccessNeedsA2xxAndACode(int status, string body, ReportStatus expected)
    {
        var response = ReportSender.Parse(status, body);

        Assert.Equal(expected, response.Status);
        if (expected == ReportStatus.Sent)
        {
            Assert.Equal(("PDC-7QK2", "https://github.com/x/y/issues/9"), (response.Code, response.IssueUrl));
        }
    }

    [Fact]
    public async Task SendsTheEnvelopeAndReturnsTheCode()
    {
        var handler = new StubHandler(_ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent("{\"ok\":true,\"code\":\"PDC-ABCD\"}") });

        var response = await Sender(handler).SendAsync(Build(new JsonObject()), CancellationToken.None);

        Assert.Equal(("PDC-ABCD", ReportStatus.Sent), (response.Code, response.Status));
        Assert.Equal("gzip", JsonNode.Parse(handler.LastBody!)!["enc"]!.GetValue<string>());
        Assert.Empty(Directory.GetFiles(Path.Combine(folder, "offline")));
    }

    [Fact]
    public async Task UnreachableServiceKeepsTheBundleOnDisk()
    {
        var response = await Sender(new StubHandler(_ => throw new HttpRequestException("offline"))).SendAsync(Build(new JsonObject()), CancellationToken.None);

        Assert.Equal((ReportStatus.Saved, "report_service_unreachable"), (response.Status, response.ErrorCode));
        Assert.True(File.Exists(response.SavedPath));
        Assert.Equal("panel-de-control", JsonNode.Parse(File.ReadAllText(response.SavedPath!))!["app"]!.GetValue<string>());
    }

    private JsonObject Build(JsonObject machine)
    {
        return ReportBundleBuilder.Build(
            new ReportRequest(ReportKind.Bug, new[] { "themes" }, "Duo no se aplica"),
            new ReportEnvironment("0.1.0.0", "rog_xbox_ally_x", "ROG Xbox Ally X", "ASUSTeK COMPUTER INC.", "RC73XA", "Microsoft Windows 11 Home", "10.0.26100"),
            new JsonObject { ["active"] = "Hooandee Duo" },
            new JsonObject(),
            machine,
            Array.Empty<ReportLogSource>(),
            redactor);
    }

    private ReportSender Sender(StubHandler handler)
    {
        Directory.CreateDirectory(Path.Combine(folder, "offline"));
        return new ReportSender(new HttpClient(handler), new Uri("https://reports.invalid/api/report"), Path.Combine(folder, "offline"));
    }

    private sealed class StubHandler : HttpMessageHandler
    {
        private readonly Func<HttpRequestMessage, HttpResponseMessage> respond;

        public StubHandler(Func<HttpRequestMessage, HttpResponseMessage> respond)
        {
            this.respond = respond;
        }

        public string? LastBody { get; private set; }

        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
        {
            LastBody = request.Content is null ? null : await request.Content.ReadAsStringAsync(cancellationToken);
            return respond(request);
        }
    }
}
