using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace PanelDeControl.Hardware.Themes;

public enum SteamThemeConnection
{
    SteamNotInstalled,
    DebuggingOff,
    SteamNotRunning,
    RestartRequired,
    WaitingForBigPicture,
    Connected,
}

public sealed record ThemePageStatus(string Title, int Expected, int Applied, int ClassesTotal = 0, int ClassesResolved = 0);

/// <summary>Which Steam build the shared context runs, read over DevTools, next to the build stamps the class map was made from.</summary>
public sealed record SteamBuildInfo(string Bundler, string? Clstamp, string? MapStableClstamp, string? MapBetaClstamp)
{
    public static SteamBuildInfo Unknown { get; } = new("unknown", null, null, null);
}

public sealed record ThemeHostStatus(bool Present, bool SteamDocument, IReadOnlyList<string> Mounted, IReadOnlyList<string> Errors, bool GameRunning = false);

public sealed record ThemeEngineStatus(
    long Cycle,
    SteamThemeConnection Connection,
    IReadOnlyList<ThemePageStatus> Pages,
    ThemeHostStatus Host,
    IReadOnlyDictionary<string, ThemeApplication> Themes,
    string? LastError)
{
    public long InputsGeneration { get; init; }

    public SteamBuildInfo Build { get; init; } = SteamBuildInfo.Unknown;

    internal string? LastErrorPage { get; init; }

    public static ThemeEngineStatus Initial { get; } = new(
        0,
        SteamThemeConnection.SteamNotRunning,
        Array.Empty<ThemePageStatus>(),
        new ThemeHostStatus(false, false, Array.Empty<string>(), Array.Empty<string>()),
        new Dictionary<string, ThemeApplication>(),
        null);
}

/// <summary>Readback of one enabled theme across every Steam page it targets.</summary>
public sealed record ThemeApplication(int PagesExpected, int PagesApplied, bool RuntimeExpected, bool RuntimeMounted, int ClassesTotal = 0, int ClassesResolved = 0);

public sealed record ThemeEngineInputs(
    IReadOnlyList<ThemeSelection> Enabled,
    IReadOnlyList<ThemeHostExtension> Extensions,
    string SnapshotJson);

public sealed record ThemeHostExtension(string CatalogId, string CssLoaderName, string Version, int AbiVersion, string Sha256, string Source);

/// <summary>
/// Keeps Steam's pages in the state the settings describe. It never trusts its own writes:
/// every cycle reads each page back, and a page Steam reloaded is detected and repainted.
/// </summary>
public sealed class SteamThemeEngine
{
    public const string SharedContextTitle = "SharedJSContext";
    private const string FingerprintGlobal = "__pdcThemeFingerprint";
    private const string HostGlobal = "__pdcWindowsThemeHost";

    /// <summary>Must match <c>WINDOWS_THEME_HOST_VERSION</c>: an older host left in Steam by a previous build is replaced.</summary>
    public const int HostVersion = 15;

    private static readonly TimeSpan CycleInterval = TimeSpan.FromSeconds(2);
    private static readonly TimeSpan IdleCycleInterval = TimeSpan.FromSeconds(30);
    private static readonly TimeSpan ProbeInterval = TimeSpan.FromSeconds(30);
    private static readonly TimeSpan UnresolvedProbeInterval = TimeSpan.FromSeconds(10);
    private const int MaximumProbedClasses = 300;
    private static readonly Regex InternalPageTitle = new(
        @"\A(?:QuickAccess|MainMenu|notificationtoasts|OverlayBrowser_Browser|SteamBrowser_Find|OverlayTab[0-9]+_Find)(?:_uid[0-9]{1,10})?\z",
        RegexOptions.CultureInvariant);

    private readonly ISteamDevTools devTools;
    private readonly ISteamInstallation steam;
    private readonly Func<ThemeEngineInputs> loadInputs;
    private readonly Func<string> hostBundle;
    private readonly IClassTableSource classTable;
    private readonly ThemeStorageStore? storage;
    private readonly Func<string?> picturesDirectory;
    private readonly Dictionary<string, PageSession> pages = new(StringComparer.Ordinal);
    private readonly Dictionary<string, ClassUnionResult> cssCache = new(StringComparer.Ordinal);
    private readonly HashSet<string> inspectedPages = new(StringComparer.Ordinal);
    private readonly SemaphoreSlim wake = new(0, int.MaxValue);
    private readonly object statusGate = new();
    private ThemeEngineInputs? inputs;
    private long requestedGeneration = 1;
    private long loadedGeneration;
    private ClassTranslator? translator;
    private readonly SteamClassMap? classMapOverride;
    private SteamBuildInfo build = SteamBuildInfo.Unknown;
    private IReadOnlySet<string>? liveClasses;
    private string? liveClassesSession;
    private object? translatorTable;
    private IReadOnlySet<string>? translatorClasses;
    private long hostRevision;
    private string? hostInputsFingerprint;
    private readonly Func<string?>? readProfileKey;
    private readonly IClock clock;
    private DateTimeOffset nextProfileRead;
    private string? profileKey;
    private string? lastLoggedState;
    private ThemeEngineStatus status = ThemeEngineStatus.Initial;
    private TaskCompletionSource<ThemeEngineStatus> nextCycle = NewCycleSignal();

    internal Action<string, string> LogEngineState { get; init; } = CompanionLog.Write;

    public SteamThemeEngine(
        ISteamDevTools devTools,
        ISteamInstallation steam,
        Func<ThemeEngineInputs> loadInputs,
        Func<string> hostBundle,
        IClassTableSource classTable,
        ThemeStorageStore? storage = null,
        Func<string?>? picturesDirectory = null,
        Func<string?>? readProfileKey = null,
        IClock? clock = null,
        SteamClassMap? classMap = null)
    {
        classMapOverride = classMap;
        this.readProfileKey = readProfileKey;
        this.clock = clock ?? new SystemClock();
        this.storage = storage;
        this.picturesDirectory = picturesDirectory ?? ResolvePicturesDirectory;
        this.devTools = devTools;
        this.steam = steam;
        this.loadInputs = loadInputs;
        this.hostBundle = hostBundle;
        this.classTable = classTable;
    }

    private SteamClassMap ClassMap => classMapOverride ?? SteamClassMap.Embedded;

    public ThemeEngineStatus Status
    {
        get
        {
            lock (statusGate)
            {
                return status;
            }
        }
    }

    /// <summary>
    /// Reloads settings and library now and completes with the first cycle that used them.
    /// </summary>
    public async Task<ThemeEngineStatus> InvalidateAsync(CancellationToken cancellationToken)
    {
        var generation = Interlocked.Increment(ref requestedGeneration);
        wake.Release();
        while (true)
        {
            Task<ThemeEngineStatus> next;
            lock (statusGate)
            {
                if (status.InputsGeneration >= generation)
                {
                    return status;
                }

                next = nextCycle.Task;
            }

            await next.WaitAsync(cancellationToken).ConfigureAwait(false);
        }
    }

    /// <summary>Asks Steam to raise its Big Picture window, over a connection of its own.</summary>
    /// <summary>A DevTools session of its own on Steam's shared context, or null while Steam shows none.</summary>
    public async Task<ICdpSession?> ConnectSharedContextAsync(CancellationToken cancellationToken)
    {
        var targets = await devTools.ListTargetsAsync(cancellationToken).ConfigureAwait(false);
        var shared = targets?.FirstOrDefault(target => target.Title == SharedContextTitle);
        return shared is null ? null : await devTools.ConnectAsync(shared, cancellationToken).ConfigureAwait(false);
    }

    /// <summary>
    /// Game Bar came to the foreground, where Windows keeps the Xbox button for it: the theme host answers "game" when
    /// it opened over a running game (steamButton.ts) and does nothing else. Returns the answer, for the log.
    /// </summary>
    public Task<string> GameBarShownAsync(bool foregroundWasSteam, CancellationToken cancellationToken) =>
        CallHostAsync(foregroundWasSteam ? "gameBarShown?.(true)" : "gameBarShown?.(false)", cancellationToken);

    public Task<string> GameHomeAsync(CancellationToken cancellationToken) => CallHostAsync("gameHome?.()", cancellationToken);

    private async Task<string> CallHostAsync(string call, CancellationToken cancellationToken)
    {
        try
        {
            await using var session = await ConnectSharedContextAsync(cancellationToken).ConfigureAwait(false);
            if (session is null)
            {
                return "no_steam";
            }

            var result = await session.EvaluateAsync(
                $"(() => {{ try {{ return String(window.{HostGlobal}?.{call} ?? 'no_host'); }} catch {{ return 'error'; }} }})()",
                cancellationToken).ConfigureAwait(false);
            return result.ValueKind == JsonValueKind.String ? result.GetString() ?? "unknown" : "unknown";
        }
        catch (Exception exception) when (exception is CdpException or System.Net.WebSockets.WebSocketException or HttpRequestException
            or InvalidOperationException or OperationCanceledException)
        {
            cancellationToken.ThrowIfCancellationRequested();
            return "unreachable";
        }
    }

    public async Task<bool> BringBigPictureToFrontAsync(CancellationToken cancellationToken)
    {
        var targets = await devTools.ListTargetsAsync(cancellationToken).ConfigureAwait(false);
        var bigPicture = targets?.FirstOrDefault(target =>
            target.Type == "page" && ThemeTargetMatcher.IsBigPicture(new SteamTarget(target.Id, target.Title, target.Url, new HashSet<string>())));
        if (bigPicture is null)
        {
            return false;
        }

        try
        {
            await using var session = await devTools.ConnectAsync(bigPicture, cancellationToken).ConfigureAwait(false);
            var result = await session.EvaluateAsync(
                """(() => { try { SteamClient.Window.BringToFront(); return true; } catch { return false; } })()""",
                cancellationToken).ConfigureAwait(false);
            return result.ValueKind == JsonValueKind.True;
        }
        catch (Exception exception) when (exception is CdpException or System.Net.WebSockets.WebSocketException or OperationCanceledException)
        {
            cancellationToken.ThrowIfCancellationRequested();
            return false;
        }
    }

    public async Task RunAsync(CancellationToken cancellationToken)
    {
        try
        {
            while (!cancellationToken.IsCancellationRequested)
            {
                ThemeEngineStatus result;
                try
                {
                    result = await CycleAsync(cancellationToken).ConfigureAwait(false);
                }
                catch (Exception exception) when (exception is not OperationCanceledException)
                {
                    CompanionLog.Write("themes.cycle", exception);
                    result = Status with { LastError = exception.GetType().Name, LastErrorPage = null };
                }

                Publish(result with { InputsGeneration = loadedGeneration });
                var interval = inputs is { Enabled.Count: 0 } && pages.Count == 0 ? IdleCycleInterval : CycleInterval;
                await wake.WaitAsync(interval, cancellationToken).ConfigureAwait(false);
            }
        }
        catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)
        {
        }
        finally
        {
            foreach (var page in pages.Values)
            {
                await page.Session.DisposeAsync().ConfigureAwait(false);
            }

            pages.Clear();
        }
    }

    internal async Task<ThemeEngineStatus> CycleAsync(CancellationToken cancellationToken)
    {
        var cycle = Status.Cycle + 1;
        var generation = Interlocked.Read(ref requestedGeneration);
        if (inputs is null || generation != loadedGeneration)
        {
            loadedGeneration = generation;
            inputs = null;
            cssCache.Clear();
            inputs = loadInputs();
        }

        var current = inputs;
        if (steam.SteamPath is null)
        {
            return Disconnected(cycle, SteamThemeConnection.SteamNotInstalled, current);
        }

        var targets = await devTools.ListTargetsAsync(cancellationToken).ConfigureAwait(false);
        if (targets is null)
        {
            await DropAllAsync().ConfigureAwait(false);
            var connection = !steam.DebuggingEnabled
                ? SteamThemeConnection.DebuggingOff
                : steam.IsRunning ? SteamThemeConnection.RestartRequired : SteamThemeConnection.SteamNotRunning;
            return Disconnected(cycle, connection, current);
        }

        var live = targets.Where(target => target.Type == "page" && target.WebSocketUrl.Length > 0).ToArray();
        foreach (var gone in pages.Keys.Except(live.Select(target => target.Id)).ToArray())
        {
            await DropAsync(gone).ConfigureAwait(false);
        }

        string? lastError = null;
        string? lastErrorPage = null;
        var shared = live.FirstOrDefault(target => target.Title == SharedContextTitle);
        var host = new ThemeHostStatus(false, false, Array.Empty<string>(), Array.Empty<string>());
        if (shared is not null)
        {
            try
            {
                var session = await SessionAsync(shared, cancellationToken).ConfigureAwait(false);
                await RefreshTranslatorAsync(shared.Id, session, cancellationToken).ConfigureAwait(false);
                host = await SyncHostAsync(session, current, cancellationToken).ConfigureAwait(false);
            }
            catch (Exception exception) when (exception is CdpException or OperationCanceledException or System.Net.WebSockets.WebSocketException)
            {
                cancellationToken.ThrowIfCancellationRequested();
                lastError = "host_unavailable";
                lastErrorPage = SharedContextTitle;
                await DropAsync(shared.Id).ConfigureAwait(false);
            }
        }

        var pageStatuses = new List<ThemePageStatus>();
        var applied = current.Enabled.ToDictionary(selection => selection.Theme.Name, _ => (expected: 0, applied: 0), StringComparer.Ordinal);
        var themeClasses = current.Enabled.ToDictionary(
            selection => selection.Theme.Name,
            _ => (total: new HashSet<string>(StringComparer.Ordinal), resolved: new HashSet<string>(StringComparer.Ordinal)),
            StringComparer.Ordinal);
        var bigPictureSeen = false;
        foreach (var target in live.Where(target => target.Title != SharedContextTitle))
        {
            var steamTarget = new SteamTarget(target.Id, target.Title, target.Url, pages.TryGetValue(target.Id, out var known) ? known.Classes : new HashSet<string>());
            bigPictureSeen |= ThemeTargetMatcher.IsBigPicture(steamTarget);
            var sheets = ThemeComposer.SheetsFor(steamTarget, current.Enabled);
            var fullReadback = false;
            try
            {
                if (sheets.Count == 0 && !pages.ContainsKey(target.Id)
                    && !await HasLeftoverSheetsAsync(target, cancellationToken).ConfigureAwait(false))
                {
                    continue;
                }

                var session = await SessionAsync(target, cancellationToken).ConfigureAwait(false);
                var sync = await SyncPageAsync(target, session, sheets, cancellationToken).ConfigureAwait(false);
                var probed = await ProbePageAsync(target.Id, session, sheets, sync, cancellationToken).ConfigureAwait(false);
                var pageTotal = new HashSet<string>(StringComparer.Ordinal);
                var pageResolved = new HashSet<string>(StringComparer.Ordinal);
                foreach (var (theme, classes) in probed)
                {
                    pageTotal.UnionWith(classes.Total);
                    pageResolved.UnionWith(classes.Resolved);
                    if (themeClasses.TryGetValue(theme, out var entry))
                    {
                        entry.total.UnionWith(classes.Total);
                        entry.resolved.UnionWith(classes.Resolved);
                    }
                }

                pageStatuses.Add(new ThemePageStatus(target.Title, sheets.Count, sync.Applied, pageTotal.Count, pageResolved.Count));
                fullReadback = sync.Applied == sheets.Count;
            }
            catch (Exception exception) when (exception is CdpException or OperationCanceledException or System.Net.WebSockets.WebSocketException or IOException)
            {
                cancellationToken.ThrowIfCancellationRequested();
                lastError = "page_unavailable";
                lastErrorPage = DiagnosticPageTitle(steamTarget);
                pageStatuses.Add(new ThemePageStatus(target.Title, sheets.Count, 0));
                await DropAsync(target.Id).ConfigureAwait(false);
            }

            foreach (var theme in sheets.Select(sheet => sheet.ThemeName).Distinct())
            {
                var entry = applied[theme];
                applied[theme] = (entry.expected + 1, entry.applied + (fullReadback ? 1 : 0));
            }
        }

        var themes = current.Enabled.ToDictionary(
            selection => selection.Theme.Name,
            selection =>
            {
                var extension = current.Extensions.FirstOrDefault(candidate => candidate.CssLoaderName == selection.Theme.Name);
                var mounted = extension is not null && host.Mounted.Contains($"{extension.CatalogId}@{extension.Version}");
                var classes = themeClasses[selection.Theme.Name];
                return new ThemeApplication(
                    applied[selection.Theme.Name].expected,
                    applied[selection.Theme.Name].applied,
                    extension is not null,
                    mounted,
                    classes.total.Count,
                    classes.resolved.Count);
            },
            StringComparer.Ordinal);
        return new ThemeEngineStatus(
            cycle,
            bigPictureSeen ? SteamThemeConnection.Connected : SteamThemeConnection.WaitingForBigPicture,
            pageStatuses,
            host,
            themes,
            lastError)
        {
            LastErrorPage = lastErrorPage,
            Build = build,
        };
    }

    private static string DiagnosticPageTitle(SteamTarget target)
    {
        if (Uri.TryCreate(target.Url, UriKind.Absolute, out var url) && url.Scheme is "http" or "https")
        {
            if (url.Host == "steamloopback.host"
                && (url.AbsolutePath == "/friends" || url.AbsolutePath.StartsWith("/friends/", StringComparison.Ordinal)))
            {
                return "FriendsList";
            }

            return "Web page";
        }

        if (target.Title is "Steam Library" or "SteamLibraryWindow" or "Steam" or "FriendsList"
            || InternalPageTitle.IsMatch(target.Title))
        {
            return target.Title;
        }

        if (ThemeTargetMatcher.IsBigPicture(target))
        {
            var normalized = target.Title.Replace('\u00A0', ' ');
            return normalized is "SP" or "Steam Big Picture Mode" or "Steam Big Picture" or "Modo Big Picture de Steam"
                ? target.Title
                : "Steam Big Picture Mode";
        }

        return "Other Steam page";
    }

    private ThemeEngineStatus Disconnected(long cycle, SteamThemeConnection connection, ThemeEngineInputs current) => new(
        cycle,
        connection,
        Array.Empty<ThemePageStatus>(),
        new ThemeHostStatus(false, false, Array.Empty<string>(), Array.Empty<string>()),
        current.Enabled.ToDictionary(
            selection => selection.Theme.Name,
            selection => new ThemeApplication(0, 0, selection.Theme.Marker?.Extension is not null, false),
            StringComparer.Ordinal),
        null)
    {
        Build = build,
    };

    internal void Publish(ThemeEngineStatus result)
    {
        TaskCompletionSource<ThemeEngineStatus> completed;
        lock (statusGate)
        {
            status = result;
            completed = nextCycle;
            nextCycle = NewCycleSignal();
        }

        completed.TrySetResult(result);
        LogStatusChange(result);
    }

    private void LogStatusChange(ThemeEngineStatus result)
    {
        if (result.Themes.Count == 0)
        {
            lastLoggedState = null;
            return;
        }

        var entry = JsonSerializer.Serialize(new
        {
            connection = result.Connection.ToString(),
            themes = result.Themes.OrderBy(theme => theme.Key, StringComparer.Ordinal).ToDictionary(
                theme => theme.Key,
                theme => new
                {
                    pages_expected = theme.Value.PagesExpected,
                    pages_applied = theme.Value.PagesApplied,
                    runtime_expected = theme.Value.RuntimeExpected,
                    runtime_mounted = theme.Value.RuntimeMounted,
                    classes_total = theme.Value.ClassesTotal,
                    classes_resolved = theme.Value.ClassesResolved,
                },
                StringComparer.Ordinal),
            steam_bundler = result.Build.Bundler,
            steam_clstamp = result.Build.Clstamp,
            host_errors = result.Host.Errors.Distinct(StringComparer.Ordinal).OrderBy(error => error, StringComparer.Ordinal),
            last_error = result.LastError,
            last_error_page = result.LastErrorPage,
        });
        if (entry == lastLoggedState)
        {
            return;
        }

        lastLoggedState = entry;
        LogEngineState("themes.engine", entry);
    }

    // Sheets outlive the companion that wrote them (a crash, an uninstall, an older build), so each
    // page is looked at once even when no theme targets it.
    private async Task<bool> HasLeftoverSheetsAsync(DevToolsTarget target, CancellationToken cancellationToken)
    {
        if (!inspectedPages.Add(target.Id))
        {
            return false;
        }

        var session = await SessionAsync(target, cancellationToken).ConfigureAwait(false);
        var count = await session.EvaluateAsync(
            """document.head?.querySelectorAll("style[data-pdc-theme]").length ?? 0""",
            cancellationToken).ConfigureAwait(false);
        if (count.ValueKind == JsonValueKind.Number && count.GetInt32() > 0)
        {
            return true;
        }

        await DropAsync(target.Id).ConfigureAwait(false);
        return false;
    }

    private async Task<ICdpSession> SessionAsync(DevToolsTarget target, CancellationToken cancellationToken)
    {
        if (pages.TryGetValue(target.Id, out var existing))
        {
            if (existing.Session.IsOpen)
            {
                return existing.Session;
            }

            await DropAsync(target.Id).ConfigureAwait(false);
        }

        var session = await devTools.ConnectAsync(target, cancellationToken).ConfigureAwait(false);
        pages[target.Id] = new PageSession(session);
        return session;
    }

    private sealed record PageSync(int Applied, string Fingerprint, bool Reapplied);

    private async Task<PageSync> SyncPageAsync(DevToolsTarget target, ICdpSession session, IReadOnlyList<ThemeSheet> sheets, CancellationToken cancellationToken)
    {
        var page = pages[target.Id];
        var css = sheets.Select(sheet => new { id = sheet.Id, css = Translated(sheet).Css }).ToArray();
        var fingerprint = Fingerprint(string.Join('\n', css.Select(sheet => sheet.id + "\0" + sheet.css)));
        var probe = await session.EvaluateAsync(
            $$"""(() => window.{{FingerprintGlobal}} === {{JsonSerializer.Serialize(fingerprint)}} ? document.head?.querySelectorAll("style[data-pdc-theme]").length ?? -1 : -1)()""",
            cancellationToken).ConfigureAwait(false);
        if (probe.ValueKind == JsonValueKind.Number && probe.GetInt32() == sheets.Count)
        {
            return new PageSync(sheets.Count, fingerprint, false);
        }

        var result = await session.EvaluateAsync(ApplyScript(JsonSerializer.Serialize(css), fingerprint), cancellationToken).ConfigureAwait(false);
        if (result.ValueKind != JsonValueKind.Object)
        {
            return new PageSync(0, fingerprint, true);
        }

        page.Classes = result.TryGetProperty("classes", out var classes) && classes.ValueKind == JsonValueKind.Array
            ? classes.EnumerateArray().Select(value => value.GetString() ?? string.Empty).Where(value => value.Length > 0).ToHashSet(StringComparer.Ordinal)
            : page.Classes;
        return new PageSync(result.TryGetProperty("applied", out var count) && count.ValueKind == JsonValueKind.Number ? count.GetInt32() : 0, fingerprint, true);
    }

    private sealed record ClassProbe(IReadOnlySet<string> Total, IReadOnlySet<string> Resolved);

    /// <summary>
    /// Counts, per theme, the Steam classes its sheets select that match an element on the page. A style tag
    /// that is present says nothing about whether the sheet reaches anything. Runs when the sheets changed
    /// or on a slow timer, never on every cycle.
    /// </summary>
    private async Task<IReadOnlyDictionary<string, ClassProbe>> ProbePageAsync(
        string pageId,
        ICdpSession session,
        IReadOnlyList<ThemeSheet> sheets,
        PageSync sync,
        CancellationToken cancellationToken)
    {
        var page = pages[pageId];
        var wanted = new Dictionary<string, List<string>>(StringComparer.Ordinal);
        foreach (var group in sheets.GroupBy(sheet => sheet.ThemeName, StringComparer.Ordinal))
        {
            wanted[group.Key] = group.SelectMany(sheet => Translated(sheet).Keys).Distinct(StringComparer.Ordinal).Take(MaximumProbedClasses).ToList();
        }

        var now = clock.UtcNow;
        if (page.Probe is not null && page.ProbeFingerprint == sync.Fingerprint && !sync.Reapplied && now < page.NextProbe)
        {
            return page.Probe;
        }

        var map = ClassMap;
        var selectors = wanted.Values.SelectMany(keys => keys).Distinct(StringComparer.Ordinal)
            .Select(key => (key, selector: map.TryGetBeta(key, out var beta)
                ? $".{CssIdentifiers.Escape(key)},.{CssIdentifiers.Escape(beta)}"
                : $".{CssIdentifiers.Escape(key)}"))
            .ToArray();
        var matches = new HashSet<string>(StringComparer.Ordinal);
        var measured = selectors.Length == 0;
        if (selectors.Length > 0)
        {
            var result = await session.EvaluateAsync(ProbeScript(JsonSerializer.Serialize(selectors.Select(item => item.selector))), cancellationToken).ConfigureAwait(false);
            if (result.ValueKind == JsonValueKind.String && result.GetString() is { } bits && bits.Length == selectors.Length)
            {
                measured = true;
                for (var index = 0; index < bits.Length; index++)
                {
                    if (bits[index] == '1')
                    {
                        matches.Add(selectors[index].key);
                    }
                }
            }
        }

        var probed = new Dictionary<string, ClassProbe>(StringComparer.Ordinal);
        if (measured)
        {
            foreach (var (theme, keys) in wanted)
            {
                probed[theme] = new ClassProbe(keys.ToHashSet(StringComparer.Ordinal), keys.Where(matches.Contains).ToHashSet(StringComparer.Ordinal));
            }
        }

        page.Probe = probed;
        page.ProbeFingerprint = sync.Fingerprint;
        page.NextProbe = now + (probed.Values.Any(probe => probe.Total.Count > 0 && probe.Resolved.Count == 0) ? UnresolvedProbeInterval : ProbeInterval);
        return probed;
    }

    private static string ProbeScript(string selectorsJson) => $$"""
        ((selectors) => {
          let bits = "";
          for (const selector of selectors) {
            let hit = false;
            try { hit = document.querySelector(selector) !== null; } catch {}
            bits += hit ? "1" : "0";
          }
          return bits;
        })({{selectorsJson}})
        """;

    // Same DOM shape as CSS Loader (style.css-loader-style, file text verbatim) because theme
    // runtimes find and budget their own sheets by it. Text is only rewritten when it changed so a
    // runtime that disabled a sheet or swapped rules keeps its work.
    private static string ApplyScript(string sheetsJson, string fingerprint) => $$"""
        (() => {
          const sheets = {{sheetsJson}};
          const head = document.head;
          if (!head) return null;
          const wanted = new Set(sheets.map((sheet) => sheet.id));
          for (const style of [...head.querySelectorAll("style[data-pdc-theme]")]) {
            if (!wanted.has(style.id)) style.remove();
          }
          const ordered = [];
          for (const sheet of sheets) {
            let style = document.getElementById(sheet.id);
            if (!(style instanceof HTMLStyleElement)) {
              style = document.createElement("style");
              style.id = sheet.id;
              style.className = "css-loader-style";
              style.dataset.pdcTheme = "";
              head.append(style);
            }
            if (style.textContent !== sheet.css) style.textContent = sheet.css;
            ordered.push(style);
          }
          const current = [...head.querySelectorAll("style[data-pdc-theme]")];
          if (current.some((style, index) => style !== ordered[index])) {
            for (const style of ordered) head.append(style);
          }
          window.{{FingerprintGlobal}} = {{JsonSerializer.Serialize(fingerprint)}};
          const classes = [...document.documentElement.classList, ...(document.body?.classList ?? [])];
          return { applied: head.querySelectorAll("style[data-pdc-theme]").length, classes };
        })()
        """;

    private static string? ResolvePicturesDirectory()
    {
        try
        {
            // This engine runs in the signed-in user's companion, never in the SYSTEM service.
            // GetFolderPath does not create the directory and respects Windows folder redirection.
            var directory = Environment.GetFolderPath(Environment.SpecialFolder.MyPictures);
            return string.IsNullOrWhiteSpace(directory) ? null : directory;
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or System.Security.SecurityException)
        {
            return null;
        }
    }

    private async Task<ThemeHostStatus> SyncHostAsync(ICdpSession session, ThemeEngineInputs current, CancellationToken cancellationToken)
    {
        var version = await session.EvaluateAsync($"window.{HostGlobal}?.hostVersion ?? null", cancellationToken).ConfigureAwait(false);
        if (version.ValueKind != JsonValueKind.Number || version.GetInt32() != HostVersion)
        {
            await session.EvaluateAsync(hostBundle(), cancellationToken).ConfigureAwait(false);
            hostInputsFingerprint = null;
        }

        if (profileKey is null && readProfileKey is not null && clock.UtcNow >= nextProfileRead)
        {
            nextProfileRead = clock.UtcNow.AddSeconds(30);
            profileKey = readProfileKey();
        }

        var pictures = picturesDirectory();
        var inputsFingerprint = Fingerprint(current.SnapshotJson + "\0" + pictures + "\0" + profileKey + "\0" + string.Join('\n', current.Extensions.Select(extension => extension.Sha256)));
        JsonElement result;
        var reported = await session.EvaluateAsync($"window.{HostGlobal}?.status() ?? null", cancellationToken).ConfigureAwait(false);
        if (hostInputsFingerprint != inputsFingerprint || HostRevision(reported) < hostRevision)
        {
            hostRevision = Math.Max(hostRevision, HostRevision(reported)) + 1;
            var state = $$"""{"revision":{{hostRevision}},"profileKey":{{JsonSerializer.Serialize(profileKey)}},"picturesDirectory":{{JsonSerializer.Serialize(pictures)}},"snapshot":{{current.SnapshotJson}},"extensions":{{JsonSerializer.Serialize(current.Extensions.Select(extension => new
            {
                catalogId = extension.CatalogId,
                cssLoaderName = extension.CssLoaderName,
                version = extension.Version,
                abiVersion = extension.AbiVersion,
                sha256 = extension.Sha256,
                source = extension.Source,
            }))}}}""";
            result = await session.EvaluateAsync($"window.{HostGlobal}.update({state})", cancellationToken).ConfigureAwait(false);
            hostInputsFingerprint = inputsFingerprint;
        }
        else
        {
            result = reported;
        }

        if (storage is not null)
        {
            await SyncStorageAsync(session, storage, result, cancellationToken).ConfigureAwait(false);
        }

        return ReadHostStatus(result);
    }

    /// <summary>
    /// Persists what theme runtimes saved since the last cycle and, once per host, hands over what is on disk.
    /// The host reports <c>storage.seeded</c> and <c>storage.pending</c>, so an idle cycle costs no extra call.
    /// </summary>
    private async Task SyncStorageAsync(ICdpSession session, ThemeStorageStore store, JsonElement hostStatus, CancellationToken cancellationToken)
    {
        if (hostStatus.ValueKind != JsonValueKind.Object
            || !hostStatus.TryGetProperty("storage", out var state)
            || state.ValueKind != JsonValueKind.Object)
        {
            return;
        }

        var seeded = state.TryGetProperty("seeded", out var seededValue) && seededValue.ValueKind == JsonValueKind.True;
        var pending = state.TryGetProperty("pending", out var pendingValue) && pendingValue.TryGetInt32(out var count) ? count : 0;
        if (seeded && pending == 0)
        {
            return;
        }

        var results = new List<object>();
        if (pending > 0)
        {
            var writes = await session.EvaluateAsync($"window.{HostGlobal}.storageTake()", cancellationToken).ConfigureAwait(false);
            if (writes.ValueKind == JsonValueKind.Array)
            {
                foreach (var write in writes.EnumerateArray())
                {
                    if (write.ValueKind != JsonValueKind.Object || !write.TryGetProperty("seq", out var seq) || !seq.TryGetInt64(out var number))
                    {
                        continue;
                    }

                    static string? Text(JsonElement element, string name) =>
                        element.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.String ? value.GetString() : null;

                    var failure = store.Set(Text(write, "catalogId"), Text(write, "key"), Text(write, "value"));
                    if (failure is not null)
                    {
                        CompanionLog.Write("themes.storage_set", failure);
                    }

                    results.Add(new { seq = number, ok = failure is null });
                }
            }
        }

        object settlement;
        if (!seeded)
        {
            var snapshot = store.Snapshot();
            settlement = new { seed = snapshot.Themes, unreadable = snapshot.Unreadable, results };
        }
        else
        {
            settlement = new { results };
        }

        await session.EvaluateAsync($"window.{HostGlobal}.storageSettle({JsonSerializer.Serialize(settlement)})", cancellationToken).ConfigureAwait(false);
    }

    private static long HostRevision(JsonElement status) =>
        status.ValueKind == JsonValueKind.Object && status.TryGetProperty("revision", out var revision) && revision.TryGetInt64(out var value)
            ? value
            : -1;

    private static ThemeHostStatus ReadHostStatus(JsonElement status)
    {
        if (status.ValueKind != JsonValueKind.Object)
        {
            return new ThemeHostStatus(false, false, Array.Empty<string>(), Array.Empty<string>());
        }

        static IReadOnlyList<string> Strings(JsonElement element, string name) =>
            element.TryGetProperty(name, out var values) && values.ValueKind == JsonValueKind.Array
                ? values.EnumerateArray().Select(value => value.GetString() ?? string.Empty).ToArray()
                : Array.Empty<string>();

        return new ThemeHostStatus(
            true,
            status.TryGetProperty("steamDocument", out var document) && document.ValueKind == JsonValueKind.True,
            Strings(status, "mounted"),
            Strings(status, "errors"),
            status.TryGetProperty("gameRunning", out var gameRunning) && gameRunning.ValueKind == JsonValueKind.True);
    }

    private async Task RefreshTranslatorAsync(string sessionId, ICdpSession session, CancellationToken cancellationToken)
    {
        if (liveClassesSession != sessionId)
        {
            var classes = await session.EvaluateAsync(LiveClassesScript, cancellationToken).ConfigureAwait(false);
            liveClasses = classes.ValueKind == JsonValueKind.Array
                ? classes.EnumerateArray().Select(value => value.GetString() ?? string.Empty).Where(value => value.Length > 0).ToHashSet(StringComparer.Ordinal)
                : null;
            liveClassesSession = sessionId;
            build = await ReadBuildAsync(session, cancellationToken).ConfigureAwait(false);
        }

        var table = classTable.Current(steam.BetaClient);
        if (ReferenceEquals(table, translatorTable) && ReferenceEquals(liveClasses, translatorClasses))
        {
            return;
        }

        translatorTable = table;
        translatorClasses = liveClasses;
        var next = ClassTranslator.Create(table ?? Array.Empty<IReadOnlyList<string>>(), liveClasses, ClassMap);
        if (next.Fingerprint != translator?.Fingerprint)
        {
            translator = next;
            cssCache.Clear();
        }
    }

    private async Task<SteamBuildInfo> ReadBuildAsync(ICdpSession session, CancellationToken cancellationToken)
    {
        var map = ClassMap;
        var result = await session.EvaluateAsync(BuildScript, cancellationToken).ConfigureAwait(false);
        string? Text(string name) =>
            result.ValueKind == JsonValueKind.Object && result.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.String ? value.GetString() : null;

        return new SteamBuildInfo(Text("bundler") is "webpack" or "vite" ? Text("bundler")! : "unknown", Text("clstamp"), map.StableClstamp, map.BetaClstamp);
    }

    private const string BuildScript = """
        (() => {
          try {
            const clstamp = window.CLSTAMP == null ? null : String(window.CLSTAMP);
            const bundler = Array.isArray(window.webpackChunksteamui)
              ? "webpack"
              : document.querySelector('script[type="module"]') || clstamp !== null ? "vite" : "unknown";
            return { bundler, clstamp };
          } catch {
            return { bundler: "unknown", clstamp: null };
          }
        })()
        """;

    // Webpack class maps are plain objects whose values are generated class names.
    private const string LiveClassesScript = """
        (() => {
          let require;
          try {
            window.webpackChunksteamui.push([[Symbol("pdc-themes")], {}, (webpackRequire) => { require = webpackRequire; }]);
          } catch {
            return null;
          }
          if (!require?.c) return null;
          const names = new Set();
          const valid = /^[_a-zA-Z0-9-]+$/;
          for (const module of Object.values(require.c)) {
            const exports = module?.exports;
            if (!exports || typeof exports !== "object") continue;
            let values;
            try {
              values = Object.values(exports);
            } catch {
              continue;
            }
            if (values.length === 0 || values.length > 2000 || !values.every((value) => typeof value === "string")) continue;
            for (const value of values) {
              for (const name of value.split(" ")) if (valid.test(name)) names.add(name);
            }
          }
          return [...names];
        })()
        """;

    private ClassUnionResult Translated(ThemeSheet sheet)
    {
        var key = sheet.Id;
        if (cssCache.TryGetValue(key, out var cached))
        {
            return cached;
        }

        var theme = inputs!.Enabled.First(selection => selection.Theme.Name == sheet.ThemeName).Theme;
        var path = Path.Combine(theme.Directory, sheet.File.Replace('/', Path.DirectorySeparatorChar));
        translator ??= ClassTranslator.Create(Array.Empty<IReadOnlyList<string>>(), null, ClassMap);
        var result = translator.TranslateWithKeys(File.ReadAllText(path));
        cssCache[key] = result;
        return result;
    }

    private static string Fingerprint(string value) =>
        Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(value)))[..24];

    private async Task DropAsync(string id)
    {
        if (pages.Remove(id, out var page))
        {
            await page.Session.DisposeAsync().ConfigureAwait(false);
        }

        if (id == liveClassesSession)
        {
            liveClassesSession = null;
        }
    }

    private async Task DropAllAsync()
    {
        foreach (var id in pages.Keys.ToArray())
        {
            await DropAsync(id).ConfigureAwait(false);
        }

        hostInputsFingerprint = null;
    }

    private static TaskCompletionSource<ThemeEngineStatus> NewCycleSignal() =>
        new(TaskCreationOptions.RunContinuationsAsynchronously);

    private sealed class PageSession
    {
        public PageSession(ICdpSession session)
        {
            Session = session;
        }

        public ICdpSession Session { get; }

        public IReadOnlySet<string> Classes { get; set; } = new HashSet<string>();

        public IReadOnlyDictionary<string, ClassProbe>? Probe { get; set; }

        public string? ProbeFingerprint { get; set; }

        public DateTimeOffset NextProbe { get; set; }
    }
}
