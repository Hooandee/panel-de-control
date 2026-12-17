using System.Collections.Concurrent;
using System.Net.Http.Json;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using PanelDeControl.Core.Devices;
using PanelDeControl.Core.Themes;

namespace PanelDeControl.Hardware;

internal sealed class ProductAnalytics(string directory, bool test, Func<List<object>, CancellationToken, Task> send,
    Func<DeviceProfile?>? cachedProfile = null)
{
    private sealed record Item(DateTimeOffset Time, string Event, string Value, ThemeEntry[] Themes,
        ThemesConnection Connection, bool RuntimeError, bool ReadbackTimedOut, bool? GameRunning);
    private readonly ConcurrentQueue<Item> pending = new();
    private ThemeEntry[] previous = [];
    private int draining;
    private volatile string? supportRef;
    private string? identity;
    private string? version;
    private (string Kind, string Month)? install;
    private (string? Session, string? Device, string Installed, string Active)? published;
    private string? lastSection;
    private string? lastThemeState;
    private JsonElement contract;
    private string? session;
    private DateTimeOffset started, last;

    private volatile CancellationTokenSource? consent = File.Exists(Path.Combine(directory, "analytics-disabled")) ? null : new();
    public bool Enabled => consent is not null;
    public string? SupportRef => Enabled ? supportRef : null;

    public void SetEnabled(bool enabled)
    {
        var marker = Path.Combine(directory, "analytics-disabled");
        if (enabled)
        {
            if (Enabled) return;
            File.Delete(marker);
            consent = new();
            Schedule();
            return;
        }
        var previousConsent = consent;
        consent = null;
        previousConsent?.Cancel();
        pending.Clear();
        Directory.CreateDirectory(directory);
        using var file = File.Open(marker, FileMode.OpenOrCreate, FileAccess.Write);
    }

    internal static (string Kind, string Month)? ParseInstall(string? receipt, string? running)
    {
        if (receipt?.Split('|') is [var package, var month, var kind] && package == running &&
            kind is "fresh" or "update" or "downgrade" or "repair" or "reinstall" &&
            DateTime.TryParseExact(month, "yyyy-MM", System.Globalization.CultureInfo.InvariantCulture,
                System.Globalization.DateTimeStyles.None, out _))
        {
            return (kind, month);
        }
        return null;
    }

    private string ReceiptMarker => test ? "ReportedTestInstall" : "ReportedInstall";

    private (string Kind, string Month)? ReadInstall(string? running)
    {
        if (!OperatingSystem.IsWindows()) return null;
        try
        {
            using var key = Microsoft.Win32.Registry.CurrentUser.OpenSubKey(@"Software\Hooandee\PanelDeControl");
            var receipt = key?.GetValue("Install") as string;
            return receipt == key?.GetValue(ReceiptMarker) as string ? null : ParseInstall(receipt, running);
        }
        catch (Exception)
        {
            return null;
        }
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
        if (client.Enabled) client.Schedule();
        return client;
    }

    // The themes pipe is serial. Reuse its last readback for updates and removals, never rescan the library.
    public void Observe(ThemesRequest request, ThemesResponse response)
    {
        if (!Enabled) return;
        var before = previous;
        previous = response.Themes;
        var ok = response.Status == ThemesResponseStatus.Ok;
        var value = request.CatalogId ?? request.Section;
        if (request.Name is not null)
        {
            value = (request.Operation == ThemesOperation.Uninstall && ok ? before : response.Themes)
                .FirstOrDefault(theme => theme.Name == request.Name)?.OfficialId;
        }

        if (value is null || pending.Count >= 32)
        {
            return;
        }

        var name = request.Operation switch
        {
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
            pending.Enqueue(new(DateTimeOffset.UtcNow, name, value, response.Themes,
                response.Connection, response.RuntimeErrors is { Length: > 0 }, response.ReadbackTimedOut,
                response.HostPresent && !response.ReadbackTimedOut && response.Connection == ThemesConnection.Connected
                    ? response.GameRunning : null));
            Schedule();
        }
    }

    private static string ThemeState(Item item, ThemeEntry[] active)
    {
        if (item.ReadbackTimedOut) return "readback_timeout";
        if (active.Length == 0) return "none";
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
        if (item.RuntimeError) return "host_error";
        if (active.Any(t => t.PagesExpected == 0 || t.PagesApplied != t.PagesExpected)) return "pages_pending";
        return active.All(t => t.Applied) ? "applied" : "runtime_pending";
    }

    private void Schedule()
    {
        if (Interlocked.Exchange(ref draining, 1) == 0)
        {
            _ = Task.Run(DrainAsync);
        }
    }

    private async Task DrainAsync()
    {
        try
        {
            var currentConsent = consent;
            if (currentConsent is null) return;
            await Task.Delay(500, currentConsent.Token).ConfigureAwait(false);
            if (identity is null)
            {
                using var stream = typeof(ProductAnalytics).Assembly.GetManifestResourceStream("PanelDeControl.Hardware.Analytics.v1.json")!;
                contract = JsonSerializer.Deserialize<JsonElement>(stream);
                version = Version.TryParse(PackageVersion.Read(), out var parsed) ? parsed.ToString() : typeof(ProductAnalytics).Assembly.GetName().Version?.ToString();
                install = ReadInstall(parsed?.ToString());
                identity = ReadIdentity();
                supportRef = "pdc_" + Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(identity)))[..32].ToLowerInvariant();
            }

            var batch = new List<object>();
            var device = cachedProfile?.Invoke();
            var os = Environment.OSVersion.Version;
            Dictionary<string, object?>? snapshot = null;
            var state = published;
            var section = lastSection;
            var themeState = lastThemeState;
            for (var i = 0; i < 32 && pending.TryDequeue(out var item); i++)
            {
                if (!contract.GetProperty("events").TryGetProperty(item.Event, out var key) ||
                    !Allowed(key.GetString()!, item.Value))
                {
                    continue;
                }

                var installed = item.Themes.Where(t => t.Installed && Allowed("theme", t.OfficialId)).ToArray();
                var active = installed.Where(t => t.Enabled).ToArray();
                var properties = new Dictionary<string, object?>
                {
                    ["distinct_id"] = test ? identity : $"pdc:{identity}", ["support_ref"] = supportRef, ["app_version"] = version,
                    ["environment"] = test ? "test" : "production", ["product"] = "panel_de_control",
                    ["platform"] = "windows", ["schema_version"] = contract.GetProperty("schema_version"),
                    ["device_profile"] = device?.Key ?? "other",
                    ["$process_person_profile"] = true, ["$geoip_disable"] = true, ["$ip"] = null,
                    ["$session_id"] = SessionAt(item.Time), [key.GetString()!] = item.Value,
                };
                if (item.GameRunning is bool playing) properties["game_running"] = playing;
                var name = item.Event;
                var observed = item.Value == "themes" || key.ValueEquals("theme") ? ThemeState(item, active) : null;
                if (observed is not null) properties["theme_state"] = observed;
                var ids = installed.Select(t => t.OfficialId).Distinct().Order(StringComparer.Ordinal).ToArray();
                var enabled = active.Select(t => t.OfficialId).Distinct().Order(StringComparer.Ordinal).ToArray();
                var current = (session, device?.Key, Installed: string.Join(",", ids), Active: string.Join(",", enabled));
                if (name == "section_viewed")
                {
                    if (state is { } prior && prior.Session == session && section == item.Value)
                    {
                        var changed = prior.Installed != current.Installed || prior.Active != current.Active ||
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
                    properties["themes_observed_at"] = item.Time;
                    properties["installed_themes"] = ids;
                    properties["active_themes"] = enabled;
                    snapshot = properties;
                    state = current;
                }
                if (batch.Count == 0 && install is { } receipt)
                {
                    properties["install_kind"] = receipt.Kind;
                    properties["install_month"] = receipt.Month;
                }
                batch.Add(new { @event = name, uuid = Guid.NewGuid(), timestamp = item.Time, properties });
            }

            if (snapshot is not null)
            {
                string[] fields = ["support_ref", "product", "platform", "environment",
                    "app_version", "os_name", "os_version", "os_build", "themes_observed_at", "installed_themes", "active_themes"];
                var profile = fields.ToDictionary(key => key, key => snapshot[key]);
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
                currentConsent.Token.ThrowIfCancellationRequested();
                await send(batch, currentConsent.Token).ConfigureAwait(false);
                published = state;
                lastSection = section;
                lastThemeState = themeState;
                if (install is { } sent && OperatingSystem.IsWindows())
                {
                    install = null;
                    using var registry = Microsoft.Win32.Registry.CurrentUser.OpenSubKey(@"Software\Hooandee\PanelDeControl", true);
                    registry?.SetValue(ReceiptMarker, $"{version}|{sent.Month}|{sent.Kind}");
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
            Interlocked.Exchange(ref draining, 0);
            if (!pending.IsEmpty)
            {
                Schedule();
            }
        }
    }

    private bool Allowed(string key, string? value) => value is not null &&
        contract.GetProperty("values").GetProperty(key).EnumerateArray().Any(entry => entry.ValueEquals(value));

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

    private string SessionAt(DateTimeOffset time)
    {
        if (session is null || time < last || (time - last).TotalSeconds >= contract.GetProperty("session_idle_seconds").GetInt32() ||
            (time - started).TotalSeconds >= contract.GetProperty("session_max_seconds").GetInt32())
        {
            // UUIDv7: 48 timestamp bits, version 7, random remainder with RFC variant.
            var random = Guid.NewGuid().ToString("N");
            session = Guid.ParseExact($"{time.ToUnixTimeMilliseconds():x12}7{random[13..]}", "N").ToString();
            started = time;
        }

        last = time;
        return session;
    }
}
