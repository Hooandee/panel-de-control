using System.Text.Json;
using System.Text.RegularExpressions;
using PanelDeControl.Hardware.Themes;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class SteamThemeEngineTests : IDisposable
{
    private const string BigPictureUrl = "about:blank?browserType=3&useragent=Valve%20Steam%20Gamepad";

    private readonly string root = Path.Combine(Path.GetTempPath(), $"pdc-engine-{Guid.NewGuid():N}");
    private readonly FakeDevTools devTools = new();
    private readonly FakeSteam steam = new();

    public void Dispose()
    {
        if (Directory.Exists(root))
        {
            Directory.Delete(root, recursive: true);
        }
    }

    [Fact]
    public async Task ReportsWhyThemesCannotReachSteam()
    {
        var engine = Engine(Theme());

        steam.Path = null;
        Assert.Equal(SteamThemeConnection.SteamNotInstalled, (await engine.CycleAsync(default)).Connection);

        steam.Path = root;
        devTools.Targets = null;
        steam.Debugging = false;
        Assert.Equal(SteamThemeConnection.DebuggingOff, (await engine.CycleAsync(default)).Connection);

        steam.Debugging = true;
        steam.Running = true;
        Assert.Equal(SteamThemeConnection.RestartRequired, (await engine.CycleAsync(default)).Connection);

        steam.Running = false;
        Assert.Equal(SteamThemeConnection.SteamNotRunning, (await engine.CycleAsync(default)).Connection);
    }

    [Fact]
    public async Task AppliesEachPageAndReadsItBack()
    {
        devTools.Targets = new[] { Page("bp", "Modo Big Picture de Steam", BigPictureUrl), Page("qam", "QuickAccess_uid2"), Page("menu", "MainMenu_uid2") };
        var engine = Engine(Theme());

        var status = await engine.CycleAsync(default);

        Assert.Equal(SteamThemeConnection.Connected, status.Connection);
        Assert.Equal(2, devTools.Pages["bp"].Sheets.Count);
        Assert.Single(devTools.Pages["qam"].Sheets);
        Assert.Equal(0, devTools.Pages["menu"].Applies);
        Assert.Equal(new ThemeApplication(2, 2, false, false), status.Themes["Hooandee Eclipse"]);
    }

    [Fact]
    public async Task AppliesBigPictureInTheSameCycleWhenAnUnrelatedPageProbeTimesOut()
    {
        devTools.Targets = new[] { Page("desktop", "Steam Library"), Page("bp", "SP", BigPictureUrl) };
        devTools.LeftoverProbeTimeoutPageId = "desktop";
        var engine = Engine(Theme());
        using var cycleCancellation = new CancellationTokenSource();

        var status = await engine.CycleAsync(cycleCancellation.Token);

        Assert.False(cycleCancellation.IsCancellationRequested);
        Assert.Equal(SteamThemeConnection.Connected, status.Connection);
        Assert.Contains("pdc-theme:Hooandee Eclipse:home.css", devTools.Pages["bp"].Sheets.Keys);
        Assert.Equal(new ThemeApplication(1, 1, false, false), status.Themes["Hooandee Eclipse"]);
    }

    [Fact]
    public async Task LogsActiveEngineTransitionsOnceAndAfterReactivation()
    {
        devTools.Targets = new[] { Shared(), Page("desktop", "Private friend chat", "https://example.test/private"), Page("bp", "SP", BigPictureUrl) };
        devTools.LeftoverProbeTimeoutPageId = "desktop";
        devTools.HostErrors = new[] { "extension_mount_failed", "extension_list_failed" };
        var records = new List<(string Step, string Detail)>();
        var engine = new SteamThemeEngine(devTools, steam, () => Inputs(new[] { new ThemeSelection(Theme(), new Dictionary<string, string>()) }, extension: true),
            () => "host", new FixedTable(null)) { LogEngineState = (step, detail) => records.Add((step, detail)) };
        var result = await engine.CycleAsync(default);
        var first = result with
        {
            Themes = new Dictionary<string, ThemeApplication>
            {
                ["Z"] = new(0, 0, false, false),
                ["Hooandee Eclipse"] = result.Themes["Hooandee Eclipse"],
            },
        };
        engine.Publish(ThemeEngineStatus.Initial);
        engine.Publish(first);
        var (step, detail) = Assert.Single(records);
        Assert.Equal("themes.engine", step);
        using var entry = JsonDocument.Parse(detail);
        var state = entry.RootElement;
        Assert.Equal("Connected", state.GetProperty("connection").GetString());
        var themes = state.GetProperty("themes").EnumerateObject().ToArray();
        Assert.Equal(new[] { "Hooandee Eclipse", "Z" }, themes.Select(theme => theme.Name));
        Assert.Equal(1, themes[0].Value.GetProperty("pages_expected").GetInt32());
        Assert.Equal(1, themes[0].Value.GetProperty("pages_applied").GetInt32());
        Assert.True(themes[0].Value.GetProperty("runtime_expected").GetBoolean());
        Assert.True(themes[0].Value.GetProperty("runtime_mounted").GetBoolean());
        Assert.Equal(devTools.HostErrors.Reverse(), state.GetProperty("host_errors").EnumerateArray().Select(error => error.GetString()));
        Assert.Equal("page_unavailable", result.LastError);
        Assert.Equal("page_unavailable", state.GetProperty("last_error").GetString());
        Assert.Equal("Web page", state.GetProperty("last_error_page").GetString());
        Assert.DoesNotContain("Private friend chat", detail);
        Assert.DoesNotContain("https://example.test", detail);

        engine.Publish(first with
        {
            Cycle = 2,
            InputsGeneration = 2,
            Host = first.Host with { Errors = first.Host.Errors.Reverse().Concat(first.Host.Errors).ToArray() },
            Themes = first.Themes.Reverse().ToDictionary(pair => pair.Key, pair => pair.Value),
        });
        Assert.Single(records);

        var waiting = first with { Connection = SteamThemeConnection.WaitingForBigPicture };
        engine.Publish(waiting);
        Assert.Equal(2, records.Count);
        engine.Publish(ThemeEngineStatus.Initial);
        Assert.Equal(2, records.Count);
        engine.Publish(waiting);
        Assert.Equal(3, records.Count);
        Assert.Equal(records[1], records[2]);
    }

    [Theory]
    [InlineData("Modo Big\u00A0Picture de Steam", "Modo Big\u00A0Picture de Steam")]
    [InlineData("Private name in Steam Big Picture", "Steam Big Picture Mode")]
    public async Task CountsBigPictureWithExpectedSheetsWhenAttachingFails(string title, string diagnosticTitle)
    {
        devTools.Targets = new[] { Page("bp", title, BigPictureUrl), Page("qam", "QuickAccess_uid2") };
        devTools.FailedConnectionPageId = "bp";
        var engine = Engine(Theme());

        var status = await engine.CycleAsync(default);

        Assert.Equal("page_unavailable", status.LastError);
        Assert.Equal(new ThemeApplication(2, 1, false, false), status.Themes["Hooandee Eclipse"]);
        Assert.Equal(diagnosticTitle, status.LastErrorPage);
        Assert.Contains(new ThemePageStatus(title, 2, 0), status.Pages);
    }

    [Theory]
    [InlineData("Steam Library", "about:blank?browserType=1", "Steam Library")]
    [InlineData("FriendsList", "about:blank?browserType=2", "FriendsList")]
    [InlineData("Friends chat with a private contact", "https://steamloopback.host/friends/chat", "FriendsList")]
    [InlineData("MainMenu_uid37", "about:blank?browserviewpopup=1", "MainMenu_uid37")]
    [InlineData("notificationtoasts_uid37", "about:blank?browserviewpopup=1", "notificationtoasts_uid37")]
    [InlineData("MainMenu_uid37 private contact", "https://example.test/private", "Web page")]
    public async Task IdentifiesFailedSteamPagesWithoutExposingPrivateTitles(string title, string url, string expected)
    {
        devTools.Targets = new[] { Page("failed", title, url), Page("bp", "SP", BigPictureUrl) };
        devTools.LeftoverProbeTimeoutPageId = "failed";
        var engine = Engine(Theme());

        var status = await engine.CycleAsync(default);

        Assert.Equal("page_unavailable", status.LastError);
        Assert.Equal(expected, status.LastErrorPage);
    }

    [Fact]
    public async Task ReportsTheLastFailedProbeAndDropsItsSessionWithoutRetrying()
    {
        devTools.Targets = new[] { Page("friends", "FriendsList"), Page("library", "Steam Library"), Page("bp", "SP", BigPictureUrl) };
        devTools.LeftoverProbeTimeoutPageId = "friends";
        devTools.FailedLeftoverProbePageId = "library";
        var engine = Engine(Theme());

        var failed = await engine.CycleAsync(default);
        Assert.Equal("page_unavailable", failed.LastError);
        Assert.Equal("Steam Library", failed.LastErrorPage);
        Assert.Equal(new[] { "friends", "library" }, devTools.DroppedPages);
        Assert.Equal(new ThemeApplication(1, 1, false, false), failed.Themes["Hooandee Eclipse"]);

        var next = await engine.CycleAsync(default);
        Assert.Null(next.LastError);
        Assert.Equal("SP", Assert.Single(next.Pages).Title);
        Assert.Equal(new[] { "friends", "library" }, devTools.DroppedPages);
    }

    [Fact]
    public async Task OnlyProbesWhenNothingChangedAndRepaintsAReloadedPage()
    {
        devTools.Targets = new[] { Page("bp", "SP", BigPictureUrl) };
        var engine = Engine(Theme());
        await engine.CycleAsync(default);
        var page = devTools.Pages["bp"];

        await engine.CycleAsync(default);
        Assert.Equal(1, page.Applies);

        page.Reload();
        var status = await engine.CycleAsync(default);

        Assert.Equal(2, page.Applies);
        Assert.Equal(2, page.Sheets.Count);
        Assert.Equal(1, status.Themes["Hooandee Eclipse"].PagesApplied);
    }

    [Fact]
    public async Task ReportsAPartialPageAsNotApplied()
    {
        devTools.Targets = new[] { Page("bp", "SP", BigPictureUrl) };
        devTools.DropOneSheet = true;
        var engine = Engine(Theme());

        var status = await engine.CycleAsync(default);

        Assert.Equal(new ThemePageStatus("SP", 2, 1), Assert.Single(status.Pages));
        Assert.Equal(0, status.Themes["Hooandee Eclipse"].PagesApplied);
    }

    [Fact]
    public async Task TranslatesClassesToTheLiveClient()
    {
        devTools.Targets = new[] { Shared(), Page("bp", "SP", BigPictureUrl) };
        devTools.LiveClasses = new[] { "_live" };
        var table = ClassTranslator.ParseTable("""{"x":["Home_Card","_live","_future"]}""");
        var engine = Engine(Theme(), new FixedTable(table));

        await engine.CycleAsync(default);

        Assert.Contains("._live{", devTools.Pages["bp"].Sheets["pdc-theme:Hooandee Eclipse:home.css"]);
    }

    [Fact]
    public async Task InjectsTheStableAndTheBetaNameWithoutDetectingTheChannel()
    {
        devTools.Targets = new[] { Page("bp", "SP", BigPictureUrl) };
        var engine = Engine(Theme(), map: new SteamClassMap(new Dictionary<string, string> { ["Home_Card"] = "0abc-" }, "1", "2"));

        await engine.CycleAsync(default);

        Assert.Equal(":is(.Home_Card,.\\30 abc-){color:red}", devTools.Pages["bp"].Sheets["pdc-theme:Hooandee Eclipse:home.css"]);
    }

    private static string[] Tokens(string prefix, int count) =>
        Enumerable.Range(0, count).Select(index => $"{prefix}{index:D3}-").ToArray();

    [Fact]
    public async Task ReportsHowManySampledSteamClassesTheMapKnows()
    {
        devTools.Targets = new[] { Page("bp", "SP", BigPictureUrl) };
        devTools.SampledClasses = Tokens("known", 40).Concat(Tokens("other", 10)).Select(token => token[..^1].PadRight(11, 'x') + "-").ToArray();
        var known = devTools.SampledClasses.Take(40).ToDictionary(token => "stable" + token, token => token);
        var engine = Engine(Theme(), map: new SteamClassMap(known, "1", "2"));

        var status = await engine.CycleAsync(default);

        Assert.Equal(new ClassCoverage(50, 40), status.Coverage);
        Assert.True(status.Coverage.CoversSteam);
    }

    [Fact]
    public async Task FlagsAMapThatDoesNotCoverTheRunningSteam()
    {
        devTools.Targets = new[] { Page("bp", "SP", BigPictureUrl) };
        devTools.SampledClasses = Tokens("zz", 60).Select(token => token[..^1].PadRight(11, 'x') + "-").ToArray();
        var engine = Engine(Theme(), map: HomeCardMap);

        var status = await engine.CycleAsync(default);

        Assert.Equal(new ClassCoverage(60, 0), status.Coverage);
        Assert.False(status.Coverage.CoversSteam);
    }

    [Fact]
    public void ASmallSampleNeverFlagsTheMap()
    {
        Assert.True(new ClassCoverage(29, 0).CoversSteam);
        Assert.False(new ClassCoverage(30, 14).CoversSteam);
        Assert.True(new ClassCoverage(30, 15).CoversSteam);
    }

    [Fact]
    public async Task DoesNotDependOnWhichThemesAreEnabled()
    {
        devTools.Targets = new[] { Page("bp", "SP", BigPictureUrl) };
        devTools.SampledClasses = Tokens("zz", 60).Select(token => token[..^1].PadRight(11, 'x') + "-").ToArray();
        var engine = Engine(Theme(), map: HomeCardMap);

        var status = await engine.CycleAsync(default);

        Assert.Equal(new ThemeApplication(1, 1, false, false), status.Themes["Hooandee Eclipse"]);
        Assert.Equal(new ThemePageStatus("SP", 2, 2), Assert.Single(status.Pages));
    }

    [Fact]
    public async Task OnlyProbesAgainWhenTheSheetsChangeOrTheTimerElapses()
    {
        devTools.Targets = new[] { Page("bp", "SP", BigPictureUrl) };
        var clock = new TestClock();
        var engine = Engine(Theme(), map: HomeCardMap, clock: clock);

        await engine.CycleAsync(default);
        await engine.CycleAsync(default);
        Assert.Equal(1, devTools.Probes);

        clock.Now += TimeSpan.FromSeconds(31);
        await engine.CycleAsync(default);
        Assert.Equal(1, devTools.Probes);

        clock.Now += TimeSpan.FromSeconds(30);
        await engine.CycleAsync(default);
        Assert.Equal(2, devTools.Probes);

        devTools.Pages["bp"].Reload();
        await engine.CycleAsync(default);
        Assert.Equal(3, devTools.Probes);
    }

    [Fact]
    public async Task ReportsWhichBundlerSteamRunsAndTheMapStamps()
    {
        devTools.Targets = new[] { Shared(), Page("bp", "SP", BigPictureUrl) };
        devTools.Build = """{"bundler":"vite","clstamp":"11299077"}""";
        var engine = Engine(Theme(), map: HomeCardMap);

        var status = await engine.CycleAsync(default);

        Assert.Equal(new SteamBuildInfo("vite", "11299077", "1", "2"), status.Build);
    }

    [Fact]
    public async Task AnUnrecognizedBuildIsReportedAsUnknown()
    {
        devTools.Targets = new[] { Shared() };
        devTools.Build = "null";
        var engine = Engine(Theme(), map: HomeCardMap);

        Assert.Equal("unknown", (await engine.CycleAsync(default)).Build.Bundler);
    }

    [Fact]
    public async Task LoadsTheRuntimeHostAndReportsMountedExtensions()
    {
        devTools.Targets = new[] { Shared(), Page("bp", "SP", BigPictureUrl) };
        var engine = Engine(Theme(), extension: true);

        var status = await engine.CycleAsync(default);

        Assert.Equal(1, devTools.HostLoads);
        Assert.True(status.Host.Present);
        Assert.Equal(new[] { "hooandee-eclipse@0.2.5" }, status.Host.Mounted);
        Assert.True(status.Themes["Hooandee Eclipse"].RuntimeMounted);

        await engine.CycleAsync(default);
        Assert.Equal(1, devTools.HostUpdates);

        devTools.ResetHost();
        await engine.CycleAsync(default);
        Assert.Equal(2, devTools.HostLoads);
        Assert.Equal(2, devTools.HostUpdates);
    }

    [Theory]
    [InlineData(6)] // Previous full host.
    [InlineData(7)] // Minimal 0.81.2 Pictures backport, without storage.
    public async Task ReplacesAnOlderHostLeftInSteamByAPreviousBuild(int previousVersion)
    {
        devTools.Targets = new[] { Shared(), Page("bp", "SP", BigPictureUrl) };
        var engine = Engine(Theme(), extension: true);
        await engine.CycleAsync(default);

        devTools.HostVersionInSteam = previousVersion;
        await engine.CycleAsync(default);

        Assert.Equal(2, devTools.HostLoads);
        Assert.Equal(2, devTools.HostUpdates);
    }

    [Fact]
    public async Task PublishesOnlyTheCatalogKeyWhenIdentityBecomesAvailable()
    {
        devTools.Targets = new[] { Shared(), Page("bp", "SP", BigPictureUrl) };
        var clock = new MutableClock();
        var reads = 0;
        var loads = 0;
        var engine = new SteamThemeEngine(devTools, steam, () =>
        {
            loads++;
            return Inputs(Array.Empty<ThemeSelection>(), extension: true);
        }, () => "host", new FixedTable(null),
            readProfileKey: () => ++reads == 1 ? null : "rog_xbox_ally_x", clock: clock);
        await engine.CycleAsync(default);
        Assert.Equal(JsonValueKind.Null, devTools.LastHostState.GetProperty("profileKey").ValueKind);

        clock.UtcNow = clock.UtcNow.AddSeconds(29);
        await engine.CycleAsync(default);
        Assert.Equal(1, reads);
        clock.UtcNow = clock.UtcNow.AddSeconds(1);
        await engine.CycleAsync(default);
        Assert.Equal("rog_xbox_ally_x", devTools.LastHostState.GetProperty("profileKey").GetString());

        clock.UtcNow = clock.UtcNow.AddHours(1);
        await engine.CycleAsync(default);
        Assert.Equal(2, reads);
        Assert.Equal(2, devTools.HostUpdates);
        Assert.Equal(1, loads);
    }

    private sealed class MutableClock : IClock
    {
        public DateTimeOffset UtcNow { get; set; } = DateTimeOffset.UnixEpoch;
    }

    [Fact]
    public async Task PublishesCompanionPicturesDirectoryAndRefreshesWhenItChanges()
    {
        devTools.Targets = new[] { Shared(), Page("bp", "SP", BigPictureUrl) };
        string? pictures = @"C:\Users\Player\OneDrive\Imágenes";
        var engine = new SteamThemeEngine(devTools, steam,
            () => Inputs(Array.Empty<ThemeSelection>(), extension: true), () => "host",
            new FixedTable(null), picturesDirectory: () => pictures);
        await engine.CycleAsync(default);
        Assert.Equal(pictures, devTools.LastHostState.GetProperty("picturesDirectory").GetString());
        pictures = @"D:\Photos";
        await engine.CycleAsync(default);
        Assert.Equal(pictures, devTools.LastHostState.GetProperty("picturesDirectory").GetString());
        pictures = null;
        await engine.CycleAsync(default);
        Assert.Equal(JsonValueKind.Null, devTools.LastHostState.GetProperty("picturesDirectory").ValueKind);
        Assert.Equal(3, devTools.HostUpdates);
    }

    [Fact]
    public async Task PersistsThemeStorageWritesAndSeedsTheHost()
    {
        devTools.Targets = new[] { Shared(), Page("bp", "SP", BigPictureUrl) };
        var store = new ThemeStorageStore(root);
        Assert.Null(store.Set("hooandee-eclipse", "layout", "list"));
        var engine = new SteamThemeEngine(
            devTools,
            steam,
            () => Inputs(new[] { new ThemeSelection(Theme(), new Dictionary<string, string>()) }, extension: true),
            () => "host-bundle",
            new FixedTable(null),
            store);

        devTools.StorageStatus = """{"seeded":false,"pending":1}""";
        devTools.StorageWrites = """[{"seq":7,"catalogId":"hooandee-eclipse","key":"layout","value":"grid"},{"seq":8,"catalogId":"../x","key":"layout","value":"bad"}]""";
        await engine.CycleAsync(default);

        Assert.Equal("grid", store.Snapshot().Themes["hooandee-eclipse"]["layout"]);
        using (var settlement = JsonDocument.Parse(devTools.Settlements.Single()))
        {
            Assert.Equal("grid", settlement.RootElement.GetProperty("seed").GetProperty("hooandee-eclipse").GetProperty("layout").GetString());
            var results = settlement.RootElement.GetProperty("results").EnumerateArray().ToArray();
            Assert.Equal(7, results[0].GetProperty("seq").GetInt64());
            Assert.True(results[0].GetProperty("ok").GetBoolean());
            Assert.False(results[1].GetProperty("ok").GetBoolean());
        }

        devTools.StorageStatus = """{"seeded":true,"pending":0}""";
        await engine.CycleAsync(default);
        Assert.Single(devTools.Settlements);
    }

    [Fact]
    public async Task DisablingEveryThemeCleansThePagesItPainted()
    {
        devTools.Targets = new[] { Page("bp", "SP", BigPictureUrl) };
        var enabled = true;
        var theme = Theme();
        var engine = new SteamThemeEngine(
            devTools,
            steam,
            () => Inputs(enabled ? new[] { new ThemeSelection(theme, new Dictionary<string, string>()) } : Array.Empty<ThemeSelection>()),
            () => "host",
            new FixedTable(null));
        await engine.CycleAsync(default);

        enabled = false;
        await engine.InvalidateAndCycleAsync();

        Assert.Empty(devTools.Pages["bp"].Sheets);
    }

    [Fact]
    public async Task RemovesSheetsLeftByAnEarlierRunEvenWithNothingEnabled()
    {
        devTools.Targets = new[] { Page("bp", "SP", BigPictureUrl), Page("qam", "QuickAccess_uid2") };
        devTools.Pages["bp"] = new FakePage { Fingerprint = "OLD" };
        devTools.Pages["bp"].Sheets["pdc-theme:Old:tokens.css"] = ":root{}";
        var engine = new SteamThemeEngine(devTools, steam, () => Inputs(Array.Empty<ThemeSelection>()), () => "host", new FixedTable(null));

        await engine.CycleAsync(default);
        await engine.CycleAsync(default);

        Assert.Empty(devTools.Pages["bp"].Sheets);
        Assert.Equal(1, devTools.Pages["bp"].Applies);
        Assert.Equal(0, devTools.Pages.TryGetValue("qam", out var qam) ? qam.Applies : 0);
    }

    private static SteamClassMap HomeCardMap { get; } = new(new Dictionary<string, string> { ["Home_Card"] = "beta-" }, "1", "2");

    private SteamThemeEngine Engine(InstalledTheme theme, IClassTableSource? table = null, bool extension = false, SteamClassMap? map = null, IClock? clock = null) => new(
        devTools,
        steam,
        () => Inputs(new[] { new ThemeSelection(theme, new Dictionary<string, string>()) }, extension),
        () => "host-bundle",
        table ?? new FixedTable(null),
        clock: clock,
        classMap: map ?? SteamClassMap.Empty);

    private sealed class TestClock : IClock
    {
        public DateTimeOffset Now { get; set; } = new(2026, 1, 1, 0, 0, 0, TimeSpan.Zero);

        public DateTimeOffset UtcNow => Now;
    }

    private static ThemeEngineInputs Inputs(IReadOnlyList<ThemeSelection> enabled, bool extension = false) => new(
        enabled,
        extension
            ? new[] { new ThemeHostExtension("hooandee-eclipse", "Hooandee Eclipse", "0.2.5", 2, new string('a', 64), "module.exports = {}") }
            : Array.Empty<ThemeHostExtension>(),
        """{"status":"ready","themes":[]}""");

    private InstalledTheme Theme()
    {
        var directory = Path.Combine(root, "Hooandee Eclipse");
        Directory.CreateDirectory(directory);
        File.WriteAllText(Path.Combine(directory, "tokens.css"), ":root{--x:1}");
        File.WriteAllText(Path.Combine(directory, "home.css"), ".Home_Card{color:red}");
        var manifest = ThemeManifest.Parse("""
            {"name":"Hooandee Eclipse","version":"0.2.5",
             "inject":{"tokens.css":["bigpicture","QuickAccess"],"home.css":["bigpicture"]}}
            """);
        return new InstalledTheme(manifest, null, directory);
    }

    private DevToolsTarget Page(string id, string title, string url = "about:blank?browserviewpopup=1") =>
        new(id, title, url, "page", $"ws://127.0.0.1:8080/devtools/page/{id}");

    private DevToolsTarget Shared() => Page("shared", SteamThemeEngine.SharedContextTitle, "https://steamloopback.host/routes/library/home");

    private sealed class FixedTable : IClassTableSource
    {
        private readonly IReadOnlyList<IReadOnlyList<string>>? table;

        public FixedTable(IReadOnlyList<IReadOnlyList<string>>? table) => this.table = table;

        public IReadOnlyList<IReadOnlyList<string>>? Current(bool betaClient) => table;
    }

    private sealed class FakeSteam : ISteamInstallation
    {
        public string? Path { get; set; } = "/steam";

        public bool Debugging { get; set; } = true;

        public bool Running { get; set; } = true;

        public string? SteamPath => Path;

        public bool DebuggingEnabled => Debugging;

        public bool BetaClient => false;

        public bool IsRunning => Running;

        public void EnableDebugging() => Debugging = true;

        public Task RestartInBigPictureAsync(CancellationToken cancellationToken) => Task.CompletedTask;
    }

    private sealed class FakePage
    {
        public Dictionary<string, string> Sheets { get; } = new();

        public string? Fingerprint { get; set; }

        public int Applies { get; set; }

        public void Reload()
        {
            Sheets.Clear();
            Fingerprint = null;
        }
    }

    private sealed class FakeDevTools : ISteamDevTools
    {
        private static readonly Regex FingerprintAssignment = new(@"__pdcThemeFingerprint = ""([0-9A-F]+)""");
        private static readonly Regex FingerprintProbe = new(@"__pdcThemeFingerprint === ""([0-9A-F]+)""");

        private bool hostPresent;
        private long hostRevision;

        public int HostVersionInSteam { get; set; } = SteamThemeEngine.HostVersion;

        public IReadOnlyList<DevToolsTarget>? Targets { get; set; } = Array.Empty<DevToolsTarget>();

        public Dictionary<string, FakePage> Pages { get; } = new();

        public bool DropOneSheet { get; set; }

        public string? LeftoverProbeTimeoutPageId { get; set; }

        public string? FailedLeftoverProbePageId { get; set; }

        public List<string> DroppedPages { get; } = new();

        public string? FailedConnectionPageId { get; set; }

        public string[] LiveClasses { get; set; } = Array.Empty<string>();

        public string Build { get; set; } = """{"bundler":"webpack","clstamp":null}""";

        public string[] SampledClasses { get; set; } = Array.Empty<string>();

        public int Probes { get; private set; }

        public string[] HostErrors { get; set; } = Array.Empty<string>();

        public int HostLoads { get; private set; }

        public int HostUpdates { get; private set; }

        public JsonElement LastHostState { get; private set; }

        public string? StorageStatus { get; set; }

        public string StorageWrites { get; set; } = "[]";

        public List<string> Settlements { get; } = new();

        public void ResetHost()
        {
            hostPresent = false;
            hostRevision = 0;
        }

        public Task<IReadOnlyList<DevToolsTarget>?> ListTargetsAsync(CancellationToken cancellationToken) => Task.FromResult(Targets);

        public Task<ICdpSession> ConnectAsync(DevToolsTarget target, CancellationToken cancellationToken) =>
            target.Id == FailedConnectionPageId
                ? Task.FromException<ICdpSession>(new CdpException("DevTools connection closed"))
                : Task.FromResult<ICdpSession>(new Session(this, target.Id));

        private JsonElement Evaluate(string id, string expression)
        {
            if (expression.Contains("window.CLSTAMP", StringComparison.Ordinal))
            {
                return Json(Build);
            }

            if (expression.Contains("document.querySelectorAll(\"[class]\")", StringComparison.Ordinal))
            {
                Probes++;
                return Json(JsonSerializer.Serialize(SampledClasses));
            }

            if (expression.Contains("webpackChunksteamui", StringComparison.Ordinal))
            {
                return Json(JsonSerializer.Serialize(LiveClasses));
            }

            if (expression == "host-bundle" || expression == "host")
            {
                HostLoads++;
                hostPresent = true;
                HostVersionInSteam = SteamThemeEngine.HostVersion;
                return default;
            }

            if (expression.Contains("?.hostVersion", StringComparison.Ordinal))
            {
                return hostPresent ? Json(HostVersionInSteam.ToString(System.Globalization.CultureInfo.InvariantCulture)) : Json("null");
            }

            if (expression.Contains("?.status()", StringComparison.Ordinal))
            {
                return hostPresent ? HostStatus() : Json("null");
            }

            if (expression.Contains("__pdcWindowsThemeHost.storageTake()", StringComparison.Ordinal))
            {
                return Json(StorageWrites);
            }

            const string settle = "__pdcWindowsThemeHost.storageSettle(";
            if (expression.Contains(settle, StringComparison.Ordinal))
            {
                var start = expression.IndexOf(settle, StringComparison.Ordinal) + settle.Length;
                Settlements.Add(expression[start..^1]);
                return Json("""{"seeded":true,"pending":0}""");
            }

            if (expression.Contains("__pdcWindowsThemeHost.update(", StringComparison.Ordinal))
            {
                HostUpdates++;
                var stateStart = expression.IndexOf(".update(", StringComparison.Ordinal) + ".update(".Length;
                LastHostState = Json(expression[stateStart..^1]);
                var revision = Regex.Match(expression, @"""revision"":(\d+)");
                hostRevision = long.Parse(revision.Groups[1].Value);
                return HostStatus();
            }

            var page = Pages.TryGetValue(id, out var existing) ? existing : Pages[id] = new FakePage();
            if (expression.StartsWith("document.head?.querySelectorAll", StringComparison.Ordinal))
            {
                return Json(page.Sheets.Count.ToString());
            }

            var probe = FingerprintProbe.Match(expression);
            if (probe.Success && !expression.Contains("const sheets", StringComparison.Ordinal))
            {
                return Json(probe.Groups[1].Value == page.Fingerprint ? page.Sheets.Count.ToString() : "-1");
            }

            var sheetsJson = Regex.Match(expression, @"const sheets = (\[.*?\]);", RegexOptions.Singleline).Groups[1].Value;
            using var sheets = JsonDocument.Parse(sheetsJson);
            page.Sheets.Clear();
            foreach (var sheet in sheets.RootElement.EnumerateArray().Skip(DropOneSheet ? 1 : 0))
            {
                page.Sheets[sheet.GetProperty("id").GetString()!] = sheet.GetProperty("css").GetString()!;
            }

            page.Fingerprint = FingerprintAssignment.Match(expression).Groups[1].Value;
            page.Applies++;
            return Json($$"""{"applied":{{page.Sheets.Count}},"classes":[]}""");
        }

        private JsonElement HostStatus() => Json($$"""
            {"hostVersion":{{HostVersionInSteam}},"revision":{{hostRevision}},"steamDocument":true,"qamDocument":true,
             "mounted":{{(hostRevision > 0 ? "[\"hooandee-eclipse@0.2.5\"]" : "[]")}},"errors":{{JsonSerializer.Serialize(HostErrors)}}{{(StorageStatus is null ? "" : $",\"storage\":{StorageStatus}")}}}
            """);

        private static JsonElement Json(string json)
        {
            using var document = JsonDocument.Parse(json);
            return document.RootElement.Clone();
        }

        private sealed class Session : ICdpSession
        {
            private readonly FakeDevTools owner;
            private readonly string id;

            public Session(FakeDevTools owner, string id)
            {
                this.owner = owner;
                this.id = id;
            }

            public bool IsOpen => true;

            public Task<JsonElement> EvaluateAsync(string expression, CancellationToken cancellationToken)
            {
                if (id == owner.LeftoverProbeTimeoutPageId
                    && expression.StartsWith("document.head?.querySelectorAll", StringComparison.Ordinal))
                {
                    return Task.FromCanceled<JsonElement>(new CancellationToken(canceled: true));
                }

                if (id == owner.FailedLeftoverProbePageId
                    && expression.StartsWith("document.head?.querySelectorAll", StringComparison.Ordinal))
                {
                    return Task.FromException<JsonElement>(new CdpException("DevTools connection closed"));
                }

                return Task.FromResult(owner.Evaluate(id, expression));
            }

            public ValueTask DisposeAsync()
            {
                owner.DroppedPages.Add(id);
                return ValueTask.CompletedTask;
            }
        }
    }
}

internal static class SteamThemeEngineTestExtensions
{
    public static async Task<ThemeEngineStatus> InvalidateAndCycleAsync(this SteamThemeEngine engine)
    {
        _ = engine.InvalidateAsync(CancellationToken.None);
        return await engine.CycleAsync(default);
    }
}
