using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.Json.Serialization;
using PanelDeControl.Core.Updates;

namespace PanelDeControl.Hardware.Updates;

public static class UpdatePaths
{
    public static string Root { get; } = Path.Combine(LocalData(), "PanelDeControl", "updates");

    private static string LocalData()
    {
        var local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        var family = PackagedPipeClient.CurrentFamilyName();
        return string.IsNullOrEmpty(family) ? local : Path.Combine(local, "Packages", family, "LocalCache", "Local");
    }
}

public interface IUpdateInstallerLauncher
{
    /// <summary>
    /// Returns once Setup has started; the task completes when it exits. Throws <see cref="OperationCanceledException"/>
    /// when the UAC prompt is declined.
    /// </summary>
    Task Launch(string installerPath);
}

public sealed class ElevatedSetupLauncher : IUpdateInstallerLauncher
{
    private const int ErrorCancelled = 1223;

    public Task Launch(string installerPath)
    {
        Process? setup;
        try
        {
            // Through the shell's elevation broker Setup is not a child of the package, so it survives install.ps1
            // closing the companion.
            setup = Process.Start(new ProcessStartInfo(installerPath, "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /RELAUNCH=1")
            {
                UseShellExecute = true,
                Verb = "runas",
                WorkingDirectory = Path.GetDirectoryName(installerPath)!,
            });
        }
        catch (Win32Exception exception) when (exception.NativeErrorCode == ErrorCancelled)
        {
            throw new OperationCanceledException("update_cancelled", exception);
        }

        return setup is null ? Task.CompletedTask : WaitAsync(setup);

        static async Task WaitAsync(Process process)
        {
            using (process)
            {
                await process.WaitForExitAsync().ConfigureAwait(false);
            }
        }
    }
}

public sealed class UpdateService
{
    public static readonly Uri LatestReleaseUri = new(GitHubReleaseParser.LatestReleaseUrl);

    private static readonly TimeSpan CheckTimeout = TimeSpan.FromSeconds(20);
    private static readonly TimeSpan DownloadTimeout = TimeSpan.FromMinutes(15);
    private static readonly TimeSpan FirstAutomaticCheckDelay = TimeSpan.FromMinutes(1);
    private static readonly TimeSpan ScheduleTick = TimeSpan.FromHours(1);

    // Setup finishes within a few minutes; a pending update still not installed after this failed.
    private static readonly TimeSpan PendingGiveUp = TimeSpan.FromMinutes(30);

    private static readonly JsonSerializerOptions JsonOptions = new() { WriteIndented = true };

    private readonly object gate = new();
    private readonly HttpClient http;
    private readonly string root;
    private readonly ReleaseVersion? current;
    private readonly IUpdateInstallerLauncher launcher;
    private readonly Func<DateTimeOffset> now;
    private readonly string statePath;

    private UpdateState state;
    private UpdatePhase phase = UpdatePhase.Idle;
    private UpdateRelease? latest;
    private int progress;
    private string? errorCode;
    private string? installedFrom;
    private Task? checkTask;

    public UpdateService(
        HttpClient http,
        string root,
        string? currentVersion,
        IUpdateInstallerLauncher launcher,
        Func<DateTimeOffset>? now = null)
    {
        this.http = http;
        this.root = root;
        current = ReleaseVersion.TryParse(currentVersion, out var parsed) ? parsed : null;
        this.launcher = launcher;
        this.now = now ?? (() => DateTimeOffset.UtcNow);
        statePath = Path.Combine(root, "state.json");
        state = LoadState();
        SettlePendingUpdate();
        RemoveLeftoverInstallers();
    }

    public UpdateResponse Status()
    {
        lock (gate)
        {
            var newer = IsNewer(latest);
            var shown = phase == UpdatePhase.Idle && newer ? UpdatePhase.Available : phase;
            return new UpdateResponse(
                shown,
                current?.ToString(),
                newer ? latest!.Version.ToString() : null,
                newer ? latest!.PageUrl : null,
                state.Auto,
                latest is null ? null : state.LastCheck?.ToString("O", CultureInfo.InvariantCulture),
                progress,
                errorCode,
                installedFrom,
                newer ? latest!.Notes : null);
        }
    }

    // An unreadable installed version never offers an install: it could be a downgrade.
    private bool IsNewer(UpdateRelease? release) =>
        release is not null && current is not null && release.Version.CompareTo(current.Value) > 0;

    public Task<UpdateResponse> CheckAsync(CancellationToken cancellationToken)
    {
        Task task;
        lock (gate)
        {
            if (phase is UpdatePhase.Downloading or UpdatePhase.Installing)
            {
                return Task.FromResult(Status());
            }

            if (checkTask is null)
            {
                // Set here, under the lock, so an install cannot start between this call and the check itself.
                phase = UpdatePhase.Checking;
                errorCode = null;
                installedFrom = null;
                checkTask = Task.Run(() => CheckCoreAsync(cancellationToken));
            }

            task = checkTask;
        }

        return WaitAsync(task);

        async Task<UpdateResponse> WaitAsync(Task running)
        {
            await running.ConfigureAwait(false);
            return Status();
        }
    }

    public UpdateResponse StartInstall()
    {
        UpdateRelease release;
        lock (gate)
        {
            if (phase is UpdatePhase.Checking or UpdatePhase.Downloading or UpdatePhase.Installing)
            {
                return Status();
            }

            if (!IsNewer(latest))
            {
                errorCode = "update_none";
                return Status();
            }

            release = latest!;
            phase = UpdatePhase.Downloading;
            progress = 0;
            errorCode = null;
            installedFrom = null;
        }

        _ = Task.Run(() => DownloadAndLaunchAsync(release));
        return Status();
    }

    public UpdateResponse SetAuto(bool auto)
    {
        lock (gate)
        {
            if (!TrySaveState(state with { Auto = auto }))
            {
                errorCode = "update_state_failed";
                return Status();
            }

            if (errorCode == "update_state_failed")
            {
                errorCode = null;
            }
            CompanionLog.Write("updates.auto", auto ? "on" : "off");
        }

        return Status();
    }

    public async Task RunAsync(CancellationToken cancellationToken)
    {
        await Task.Delay(FirstAutomaticCheckDelay, cancellationToken).ConfigureAwait(false);
        while (!cancellationToken.IsCancellationRequested)
        {
            bool due;
            lock (gate)
            {
                // After a restart the release found earlier is gone, so the first tick checks again whatever the date.
                due = state.Auto && (latest is null || UpdateSchedule.IsDue(state.LastCheck, now()));
            }

            if (due)
            {
                await CheckAsync(cancellationToken).ConfigureAwait(false);
            }

            await Task.Delay(ScheduleTick, cancellationToken).ConfigureAwait(false);
        }
    }

    private async Task CheckCoreAsync(CancellationToken cancellationToken)
    {
        UpdateRelease? found = null;
        string? failure = null;
        try
        {
            using var timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
            timeout.CancelAfter(CheckTimeout);
            using var request = new HttpRequestMessage(HttpMethod.Get, LatestReleaseUri);
            request.Headers.Accept.Add(new MediaTypeWithQualityHeaderValue("application/vnd.github+json"));
            AddUserAgent(request);
            using var response = await http.SendAsync(request, timeout.Token).ConfigureAwait(false);
            if (!response.IsSuccessStatusCode)
            {
                failure = "update_check_failed";
                CompanionLog.Write("updates.check", $"http {(int)response.StatusCode}");
            }
            else
            {
                var json = await response.Content.ReadAsStringAsync(timeout.Token).ConfigureAwait(false);
                found = GitHubReleaseParser.Parse(json, out failure);
                CompanionLog.Write("updates.check", found is null ? failure! : $"latest {found.Version} current {current?.ToString() ?? "unknown"}");
            }
        }
        catch (Exception exception) when (exception is HttpRequestException or IOException or OperationCanceledException && !cancellationToken.IsCancellationRequested)
        {
            failure = "update_check_failed";
            CompanionLog.Write("updates.check", exception.GetType().Name);
        }
        finally
        {
            lock (gate)
            {
                if (failure != "update_check_failed")
                {
                    // A release that lost its installer or digest stops being offered.
                    latest = found;
                    // The check reached GitHub: the daily schedule restarts from here.
                    state = state with { LastCheck = now() };
                    TrySaveState(state);
                }

                // A release whose installer is still being attached is not a failure of the person's check.
                errorCode = failure is "update_check_failed" or "update_no_digest" ? failure : null;
                phase = UpdatePhase.Idle;
                checkTask = null;
            }
        }
    }

    private async Task DownloadAndLaunchAsync(UpdateRelease release)
    {
        var target = Path.Combine(root, release.AssetName);
        var partial = target + ".part";
        Task exited;
        try
        {
            Directory.CreateDirectory(root);
            using (var timeout = new CancellationTokenSource(DownloadTimeout))
            {
                await DownloadAsync(release, partial, timeout.Token).ConfigureAwait(false);
            }

            File.Move(partial, target, overwrite: true);

            // The verified bytes stay locked against writes from the hash check until Setup has started.
            using (var locked = new FileStream(target, FileMode.Open, FileAccess.Read, FileShare.Read))
            {
                var hash = Convert.ToHexString(await SHA256.HashDataAsync(locked).ConfigureAwait(false)).ToLowerInvariant();
                if (!string.Equals(hash, release.Sha256, StringComparison.Ordinal))
                {
                    throw new InvalidDataException("update_hash_mismatch");
                }

                lock (gate)
                {
                    if (!TrySaveState(state with { PendingFrom = current?.ToString(), PendingTo = release.Version.ToString(), PendingAt = now() }))
                    {
                        throw new InvalidOperationException("update_install_failed");
                    }

                    phase = UpdatePhase.Installing;
                    progress = 100;
                }

                exited = launcher.Launch(target);
            }

            CompanionLog.Write("updates.install", $"setup {release.Version} started");
        }
        catch (Exception exception)
        {
            var code = exception switch
            {
                OperationCanceledException { Message: "update_cancelled" } => "update_cancelled",
                InvalidDataException => "update_hash_mismatch",
                HttpRequestException or OperationCanceledException or IOException => "update_download_failed",
                _ => "update_install_failed",
            };
            CompanionLog.Write("updates.install", $"{code} {exception.GetType().Name}");
            TryDelete(partial);
            TryDelete(target);
            lock (gate)
            {
                phase = UpdatePhase.Idle;
                progress = 0;
                errorCode = code;
                state = state with { PendingFrom = null, PendingTo = null, PendingAt = null };
                TrySaveState(state);
            }

            return;
        }

        // A successful Setup closes this process before it exits; still being here means it failed.
        await exited.ConfigureAwait(false);
        CompanionLog.Write("updates.install", "setup exited without replacing the package");
        lock (gate)
        {
            phase = UpdatePhase.Idle;
            progress = 0;
            errorCode = "update_install_failed";
            state = state with { PendingFrom = null, PendingTo = null, PendingAt = null };
            TrySaveState(state);
        }
    }

    private async Task DownloadAsync(UpdateRelease release, string partial, CancellationToken cancellationToken)
    {
        using var request = new HttpRequestMessage(HttpMethod.Get, release.AssetUrl);
        AddUserAgent(request);
        using var response = await http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, cancellationToken).ConfigureAwait(false);
        response.EnsureSuccessStatusCode();
        await using var source = await response.Content.ReadAsStreamAsync(cancellationToken).ConfigureAwait(false);
        await using var destination = new FileStream(partial, FileMode.Create, FileAccess.Write, FileShare.None);
        var buffer = new byte[81920];
        long written = 0;
        int read;
        while ((read = await source.ReadAsync(buffer, cancellationToken).ConfigureAwait(false)) > 0)
        {
            written += read;
            if (written > release.AssetSize)
            {
                throw new InvalidDataException("update_hash_mismatch");
            }

            await destination.WriteAsync(buffer.AsMemory(0, read), cancellationToken).ConfigureAwait(false);
            lock (gate)
            {
                progress = (int)Math.Min(99, written * 100 / release.AssetSize);
            }
        }

        if (written != release.AssetSize)
        {
            throw new InvalidDataException("update_hash_mismatch");
        }
    }

    private void AddUserAgent(HttpRequestMessage request) =>
        request.Headers.UserAgent.Add(new ProductInfoHeaderValue("PanelDeControl-Windows", current?.ToString() ?? "0.0.0"));

    private void SettlePendingUpdate()
    {
        if (state.PendingTo is null)
        {
            return;
        }

        if (current is not null && ReleaseVersion.TryParse(state.PendingTo, out var target) && current.Value.CompareTo(target) >= 0)
        {
            installedFrom = state.PendingFrom;
            CompanionLog.Write("updates.installed", $"{state.PendingFrom ?? "unknown"} -> {current}");
        }
        else if (state.PendingAt is { } at && now() - at < PendingGiveUp && at <= now())
        {
            // Setup may still be running; it restarts the companion when it finishes.
            return;
        }
        else
        {
            errorCode = "update_install_failed";
            CompanionLog.Write("updates.installed", $"not installed: still {current?.ToString() ?? "unknown"}, expected {state.PendingTo}");
        }

        state = state with { PendingFrom = null, PendingTo = null, PendingAt = null };
        TrySaveState(state);
    }

    private void RemoveLeftoverInstallers()
    {
        if (state.PendingTo is not null || !Directory.Exists(root))
        {
            return;
        }

        foreach (var file in Directory.EnumerateFiles(root, "PanelDeControl-Windows-Setup-*"))
        {
            TryDelete(file);
        }
    }

    private UpdateState LoadState()
    {
        try
        {
            if (File.Exists(statePath))
            {
                return JsonSerializer.Deserialize<UpdateState>(File.ReadAllText(statePath), JsonOptions) ?? new UpdateState();
            }
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or JsonException)
        {
            CompanionLog.Write("updates.state", exception.GetType().Name);
        }

        return new UpdateState();
    }

    private bool TrySaveState(UpdateState next)
    {
        try
        {
            Directory.CreateDirectory(root);
            var temporary = statePath + ".tmp";
            File.WriteAllText(temporary, JsonSerializer.Serialize(next, JsonOptions));
            File.Move(temporary, statePath, overwrite: true);
            state = next;
            return true;
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
            CompanionLog.Write("updates.state", exception.GetType().Name);
            return false;
        }
    }

    private static void TryDelete(string path)
    {
        try
        {
            File.Delete(path);
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
        }
    }

    internal sealed record UpdateState
    {
        [JsonPropertyName("auto")]
        public bool Auto { get; init; } = true;

        [JsonPropertyName("last_check")]
        public DateTimeOffset? LastCheck { get; init; }

        [JsonPropertyName("pending_from")]
        public string? PendingFrom { get; init; }

        [JsonPropertyName("pending_to")]
        public string? PendingTo { get; init; }

        [JsonPropertyName("pending_at")]
        public DateTimeOffset? PendingAt { get; init; }
    }
}
