using System.Collections.Concurrent;
using System.Net.Http.Json;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using PanelDeControl.Core.Devices;
using PanelDeControl.Core.Themes;

namespace PanelDeControl.Hardware;

internal sealed class ProductAnalytics(string directory, bool test, Func<List<object>, CancellationToken, Task> send,
    Func<DeviceProfile?>? cachedProfile = null, Func<(string? Receipt, string? Version)>? readInstall = null)
{
    private sealed record Item(DateTimeOffset Time, string Event, string Value, ThemeEntry[]? Themes,
        string? ThemeState, bool? GameRunning);

    private sealed class Generation
    {
        public readonly CancellationTokenSource Cancellation = new();
        public readonly ConcurrentQueue<Item> Pending = new();
        public ThemeEntry[] Previous = [];
        public int Draining;
        public (string? Session, string? Device, string? Installed, string? Active)? Published;
        public string? LastSection, LastThemeState, ObservedState, Session;
        public volatile string? LastDeliveredSession;
        public DateTimeOffset Started, Last;
    }

    private readonly object installation = new();
    private string? reportedInstall;
    private volatile string? supportRef;
    private string? identity;
    private string? version;
    private string? packageVersion;
    private static readonly Lazy<JsonElement> Contract = new(() =>
    {
        using var stream = typeof(ProductAnalytics).Assembly.GetManifestResourceStream("PanelDeControl.Hardware.Analytics.v1.json")!;
        return JsonSerializer.Deserialize<JsonElement>(stream);
    });
    private static readonly Lazy<HashSet<string?>> OfficialThemes = new(() =>
        Contract.Value.GetProperty("values").GetProperty("theme").EnumerateArray().Select(t => t.GetString()).ToHashSet());

    private volatile Generation? consent = ReadConsent(directory);

    private static Generation? ReadConsent(string directory)
    {
        // Exists also returns false for access errors. Only a missing marker permits collection.
        try { File.GetAttributes(Path.Combine(directory, "analytics-disabled")); }
        catch (FileNotFoundException) { return new(); }
        catch (DirectoryNotFoundException) { return new(); }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or System.Security.SecurityException)
        {
            return null;
        }
        return null;
    }

    public bool Enabled => consent is not null;
    public string? SupportRef => Enabled ? supportRef : null;
    public string? LastDeliveredSession => consent?.LastDeliveredSession;
    public string AnalyticsEnvironment => test ? "test" : "production";
    public bool? PendingPreference { get; private set; }

    public void SetEnabled(bool enabled)
    {
        var marker = Path.Combine(directory, "analytics-disabled");
        try
        {
            if (enabled)
            {
                if (Enabled) return;
                // A package installed while opted out must not become a new install on opt-in.
                lock (installation)
                {
                    if (ReadInstall() is { } receipt) MarkInstall(receipt.Id);
                }
                File.Delete(marker);
                consent = new();
                Schedule(consent);
            }
            else
            {
                var previousConsent = consent;
                consent = null;
                previousConsent?.Cancellation.Cancel();
                previousConsent?.Pending.Clear();
                Directory.CreateDirectory(directory);
                using var file = File.Open(marker, FileMode.OpenOrCreate, FileAccess.Write);
            }
            PendingPreference = null;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or System.Security.SecurityException)
        {
            PendingPreference = enabled;
        }
    }

    internal static (string Kind, string Month, string Id)? ParseInstall(string? receipt, string? running, string? reported)
    {
        if (receipt?.Split('|') is [var package, var month, var kind, var id] && package == running &&
            Guid.TryParseExact(id, "D", out _) && id != reported &&
            kind is "fresh" or "update" or "downgrade" or "repair" or "reinstall" &&
            DateTime.TryParseExact(month, "yyyy-MM", System.Globalization.CultureInfo.InvariantCulture,
                System.Globalization.DateTimeStyles.None, out _))
        {
            return (kind, month, id);
        }
        return null;
    }

    private string ReceiptMarker => Path.Combine(directory, test ? "ReportedTestInstall" : "ReportedInstall");
    private string? RunningVersion => packageVersion ??= Version.TryParse(PackageVersion.Read(), out var parsed) ? parsed.ToString() : null;

    private void MarkInstall(string id)
    {
        Directory.CreateDirectory(directory);
        File.WriteAllText(ReceiptMarker, id);
        reportedInstall = id;
    }

    private (string Kind, string Month, string Id)? ReadInstall()
    {
        string? receipt, running;
        if (readInstall is not null) (receipt, running) = readInstall();
        else if (OperatingSystem.IsWindows())
        {
            using var key = Microsoft.Win32.Registry.CurrentUser.OpenSubKey(@"Software\Hooandee\PanelDeControl");
            receipt = key?.GetValue("Install") as string;
            running = RunningVersion;
        }
        else return null;
        reportedInstall ??= File.Exists(ReceiptMarker) ? File.ReadAllText(ReceiptMarker) : "";
        return ParseInstall(receipt, running, reportedInstall);
    }

    public static ProductAnalytics? FromEnvironment(string directory, Func<DeviceProfile?>? cachedProfile = null)
    {
        if (Environment.GetEnvironmentVariable("PDC_ANALYTICS_OPT_IN") is { } choice && choice != "1")
        {
            return null;
        }

        var token = Environment.GetEnvironmentVariable("PDC_POSTHOG_PROJECT_TOKEN") ?? "__PDC_PROJECT_TOKEN__";
        if (token is not { Length: > 4 } || !token.StartsWith("phc_", StringComparison.Ordinal) ||
            !token.All(c => char.IsAsciiLetterOrDigit(c) || c is '_' or '-'))
        {
            return null;
        }

        var client = new ProductAnalytics(directory, Environment.GetEnvironmentVariable("PDC_ANALYTICS_TEST") == "1", async (batch, cancellation) =>
        {
            using var http = new HttpClient(new HttpClientHandler { AllowAutoRedirect = false, UseProxy = false })
            {
                Timeout = TimeSpan.FromSeconds(4),
            };
            using var response = await http.PostAsJsonAsync("https://eu.i.posthog.com/batch/", new { api_key = token, batch }, cancellation).ConfigureAwait(false);
            response.EnsureSuccessStatusCode();
        }, cachedProfile);
        // Prepare the report reference off the startup path even before the first widget opening.
        if (client.consent is { } current) client.Schedule(current);
        return client;
    }

    // The themes pipe is serial. Reuse its last readback for updates and removals, never rescan the library.
    public void Observe(ThemesRequest request, ThemesResponse response)
    {
        if (consent is not { } generation || request.UsageAnalytics.HasValue) return;
        var before = generation.Previous;
        var ok = response.Status == ThemesResponseStatus.Ok;
        if (!ok && request.Operation == ThemesOperation.Get) return;
        var themes = ok && !request.ReadUsageAnalytics ? response.Themes : null;
        if (themes is not null) generation.Previous = themes;
        var poll = request.Operation == ThemesOperation.Get && request.Section is null;
        if (poll && generation.ObservedState is null) return;
        if (generation.Pending.Count >= 32) return;
        var observed = themes is not null && (poll || request.Section == "themes" || request.CatalogId is not null || request.Name is not null)
            ? ThemeState(response) : null;
        if (poll && observed == generation.ObservedState) return;
        var value = request.CatalogId ?? request.Section;
        if (poll) value = observed;
        if (request.Name is not null)
        {
            value = (request.Operation == ThemesOperation.Uninstall || !ok ? before : response.Themes)
                .FirstOrDefault(theme => theme.Name == request.Name)?.OfficialId;
        }

        if (value is null)
        {
            return;
        }

        var name = request.Operation switch
        {
            ThemesOperation.Get when poll => "theme_state_changed",
            ThemesOperation.Get => "section_viewed",
            ThemesOperation.Install when before.Any(theme => theme.OfficialId == value && theme.Installed)
                => ok ? "theme_updated" : "theme_update_failed",
            ThemesOperation.Install => ok ? "theme_installed" : "theme_install_failed",
            ThemesOperation.InstallEarly => ok ? "theme_imported" : "theme_import_failed",
            ThemesOperation.SetEnabled when request.Enabled == true => ok ? "theme_activated" : "theme_activation_failed",
            ThemesOperation.SetEnabled => ok ? "theme_deactivated" : "theme_deactivation_failed",
            ThemesOperation.Uninstall => ok ? "theme_uninstalled" : "theme_uninstall_failed",
            ThemesOperation.SetOption => ok ? "theme_option_changed" : "theme_option_failed",
            _ => null,
        };
        if (name is not null)
        {
            if (observed is not null && (request.Operation == ThemesOperation.Get || OfficialThemes.Value.Contains(value)))
                generation.ObservedState = observed;
            generation.Pending.Enqueue(new(DateTimeOffset.UtcNow, name, value, themes, observed,
                themes is not null && response.HostPresent && !response.ReadbackTimedOut && response.Connection == ThemesConnection.Connected
                    ? response.GameRunning : null));
            Schedule(generation);
        }
    }

    private static string ThemeState(ThemesResponse item)
    {
        if (item.ReadbackTimedOut) return "readback_timeout";
        var any = false;
        var pagesPending = false;
        var runtimePending = false;
        foreach (var theme in item.Themes)
        {
            if (!theme.Enabled || !theme.Installed || !OfficialThemes.Value.Contains(theme.OfficialId)) continue;
            any = true;
            pagesPending |= theme.PagesExpected == 0 || theme.PagesApplied != theme.PagesExpected;
            runtimePending |= !theme.Applied;
        }
        if (!any) return "none";
        if (item.Connection != ThemesConnection.Connected)
        {
            return item.Connection switch
            {
                ThemesConnection.RestartRequired => "restart_required",
                ThemesConnection.WaitingForBigPicture => "waiting_big_picture",
                ThemesConnection.DebuggingOff => "debugging_off",
                _ => "steam_unavailable",
            };
        }
        if (item.RuntimeErrors is { Length: > 0 }) return "host_error";
        if (pagesPending) return "pages_pending";
        return runtimePending ? "runtime_pending" : "applied";
    }

    private void Schedule(Generation generation)
    {
        if (Interlocked.Exchange(ref generation.Draining, 1) == 0)
        {
            _ = Task.Run(() => DrainAsync(generation));
        }
    }

    private async Task DrainAsync(Generation generation)
    {
        var token = generation.Cancellation.Token;
        var pending = generation.Pending;
        string? installId = null;
        try
        {
            await Task.Delay(500, token).ConfigureAwait(false);
            var contract = Contract.Value;
            lock (installation)
            {
                token.ThrowIfCancellationRequested();
                if (identity is null)
                {
                    version = RunningVersion ?? typeof(ProductAnalytics).Assembly.GetName().Version?.ToString();
                    identity = ReadIdentity();
                    supportRef = "pdc_" + Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(identity)))[..32].ToLowerInvariant();
                }
            }

            var batch = new List<object>();
            var device = cachedProfile?.Invoke();
            var os = Environment.OSVersion.Version;
            Dictionary<string, object?>? snapshot = null;
            var state = generation.Published;
            var section = generation.LastSection;
            var themeState = generation.LastThemeState;
            for (var i = 0; i < 32 && pending.TryDequeue(out var item); i++)
            {
                if (!contract.GetProperty("events").TryGetProperty(item.Event, out var key) ||
                    !Allowed(key.GetString()!, item.Value))
                {
                    continue;
                }

                var poll = item.Event == "theme_state_changed";
                if (poll && (themeState is null || themeState == item.Value || Expired(generation, item.Time))) continue;
                var session = poll ? generation.Session : SessionAt(generation, item.Time);
                var properties = new Dictionary<string, object?>
                {
                    ["distinct_id"] = test ? identity : $"pdc:{identity}", ["support_ref"] = supportRef, ["app_version"] = version,
                    ["environment"] = AnalyticsEnvironment, ["product"] = "panel_de_control",
                    ["platform"] = "windows", ["schema_version"] = contract.GetProperty("schema_version"),
                    ["device_profile"] = device?.Key ?? "other",
                    ["$process_person_profile"] = true, ["$geoip_disable"] = true, ["$ip"] = null,
                    ["$session_id"] = session, [key.GetString()!] = item.Value,
                };
                if (item.GameRunning is bool playing) properties["game_running"] = playing;
                var name = item.Event;
                var observed = item.ThemeState;
                if (observed is not null) properties["theme_state"] = observed;
                var installed = item.Themes?.Where(t => t.Installed && OfficialThemes.Value.Contains(t.OfficialId)).ToArray();
                var ids = installed?.Select(t => t.OfficialId).Distinct().Order(StringComparer.Ordinal).ToArray();
                var enabled = installed?.Where(t => t.Enabled).Select(t => t.OfficialId).Distinct().Order(StringComparer.Ordinal).ToArray();
                var current = (session, device?.Key, Installed: ids is null ? state?.Installed : string.Join(",", ids),
                    Active: enabled is null ? state?.Active : string.Join(",", enabled));
                if (name == "section_viewed")
                {
                    if (state is { } prior && prior.Session == session && section == item.Value)
                    {
                        var changed = (prior.Installed is not null && (prior.Installed != current.Installed || prior.Active != current.Active)) ||
                            (observed is not null && observed != themeState);
                        if (!changed && (device is null || prior.Device == device.Key)) continue;
                        properties.Remove("section");
                        if (changed)
                        {
                            name = "theme_state_changed";
                            properties["theme_state"] = observed ?? "inventory_changed";
                        }
                        else
                        {
                            name = "profile_updated";
                            properties["profile_field"] = "device_profile";
                        }
                    }
                    section = item.Value;
                }
                if (observed is not null) themeState = observed;
                if (state != current)
                {
                    properties["os_name"] = os.Build >= 22000 ? "Windows 11" : "Windows 10";
                    properties["os_version"] = os.ToString();
                    properties["os_build"] = os.Build.ToString(System.Globalization.CultureInfo.InvariantCulture);
                    if (installed is not null)
                    {
                        properties["themes_observed_at"] = item.Time;
                        properties["installed_themes"] = ids;
                        properties["active_themes"] = enabled;
                    }
                    snapshot = properties;
                    state = current;
                }
                if (batch.Count == 0)
                {
                    lock (installation)
                    {
                        token.ThrowIfCancellationRequested();
                        try
                        {
                            if (ReadInstall() is { } receipt)
                            {
                                installId = receipt.Id;
                                properties["install_kind"] = receipt.Kind;
                                properties["install_month"] = receipt.Month;
                            }
                        }
                        catch (Exception) { /* Receipt availability does not gate ordinary events. */ }
                    }
                }
                batch.Add(new { @event = name, uuid = Guid.NewGuid(), timestamp = item.Time, properties });
            }

            if (snapshot is not null)
            {
                string[] fields = ["support_ref", "product", "platform", "environment",
                    "app_version", "os_name", "os_version", "os_build", "themes_observed_at", "installed_themes", "active_themes"];
                var profile = fields.Where(snapshot.ContainsKey).ToDictionary(key => key, key => snapshot[key]);
                var name = $"{device?.DisplayName ?? "Windows"} · {supportRef![4..12]}";
                if (device is null)
                {
                    snapshot["$set_once"] = new { name };
                }
                else
                {
                    profile["name"] = name;
                    profile["device_profile"] = device.Key;
                }
                snapshot["$set"] = profile;
            }
            if (batch.Count > 0)
            {
                token.ThrowIfCancellationRequested();
                await send(batch, token).ConfigureAwait(false);
                if (generation.Session is { } delivered)
                    generation.LastDeliveredSession = "session_" + Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(delivered)))[..32].ToLowerInvariant();
                generation.Published = state;
                generation.LastSection = section;
                generation.LastThemeState = themeState;
                if (installId is not null)
                {
                    lock (installation)
                    {
                        if (!token.IsCancellationRequested)
                        {
                            reportedInstall = installId;
                            MarkInstall(installId);
                        }
                    }
                }
            }
        }
        catch (Exception)
        {
            // Best effort: drop failed batches without retries or logging request data.
            if (identity is null)
            {
                pending.Clear();
            }
        }
        finally
        {
            Interlocked.Exchange(ref generation.Draining, 0);
            if (!pending.IsEmpty && !token.IsCancellationRequested)
            {
                Schedule(generation);
            }
        }
    }

    private static bool Allowed(string key, string? value) => value is not null &&
        Contract.Value.GetProperty("values").GetProperty(key).EnumerateArray().Any(entry => entry.ValueEquals(value));

    private string ReadIdentity()
    {
        Directory.CreateDirectory(directory);
        var path = Path.Combine(directory, "analytics-id");
        var saved = new FileInfo(path);
        if (saved.Exists && saved.Length is > 0 and <= 64)
        {
            var raw = File.ReadAllText(path).Trim().Trim('"');
            if (Guid.TryParseExact(raw, "D", out var guid) && raw[14] == '4' && "89abAB".Contains(raw[19]))
            {
                return guid.ToString();
            }
        }

        var id = Guid.NewGuid();
        var temporary = path + "." + id.ToString("N");
        try
        {
            File.WriteAllText(temporary, JsonSerializer.Serialize(id));
            File.Move(temporary, path, overwrite: saved.Exists);
            return id.ToString();
        }
        finally
        {
            File.Delete(temporary);
        }
    }

    private static bool Expired(Generation generation, DateTimeOffset time) =>
        generation.Session is null || time < generation.Last ||
        (time - generation.Last).TotalSeconds >= Contract.Value.GetProperty("session_idle_seconds").GetInt32() ||
        (time - generation.Started).TotalSeconds >= Contract.Value.GetProperty("session_max_seconds").GetInt32();

    private static string SessionAt(Generation generation, DateTimeOffset time)
    {
        if (Expired(generation, time))
        {
            // UUIDv7: 48 timestamp bits, version 7, random remainder with RFC variant.
            var random = Guid.NewGuid().ToString("N");
            generation.Session = Guid.ParseExact($"{time.ToUnixTimeMilliseconds():x12}7{random[13..]}", "N").ToString();
            generation.Started = time;
        }

        generation.Last = time;
        return generation.Session!;
    }
}
