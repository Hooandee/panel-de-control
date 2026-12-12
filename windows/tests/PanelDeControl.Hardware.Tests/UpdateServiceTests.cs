using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using PanelDeControl.Core.Updates;
using PanelDeControl.Hardware.Updates;
using Xunit;

namespace PanelDeControl.Hardware.Tests;

public sealed class UpdateServiceTests : IDisposable
{
    private const string AssetUrl = "https://github.com/Hooandee/panel-de-control/releases/download/panel-de-control-v0.108.0/PanelDeControl-Windows-Setup-0.108.0.exe";
    private static readonly byte[] Setup = Encoding.ASCII.GetBytes("MZ setup bytes");

    private readonly string folder = Path.Combine(Path.GetTempPath(), "pdc-update-tests-" + Guid.NewGuid().ToString("N"));
    private readonly FakeGitHub github = new();
    private readonly FakeLauncher launcher = new();
    private DateTimeOffset now = new(2026, 12, 10, 12, 0, 0, TimeSpan.Zero);

    public void Dispose()
    {
        File.Delete(HandoffPath);
        if (Directory.Exists(folder))
        {
            Directory.Delete(folder, recursive: true);
        }
    }

    [Fact]
    public async Task FindsANewerReleaseAndRemembersTheCheck()
    {
        github.Release = ReleaseJson(Sha(Setup));
        var service = Create("0.107.0.0");

        var status = await service.CheckAsync(CancellationToken.None);

        Assert.Equal(UpdatePhase.Available, status.Phase);
        Assert.Equal("0.107.0", status.Current);
        Assert.Equal("0.108.0", status.Latest);
        Assert.True(status.Auto);
        Assert.Equal(now, DateTimeOffset.Parse(status.LastCheck!));
    }

    [Fact]
    public async Task TheSameVersionIsNotAnUpdate()
    {
        github.Release = ReleaseJson(Sha(Setup));
        var status = await Create("0.108.0.0").CheckAsync(CancellationToken.None);

        Assert.Equal(UpdatePhase.Idle, status.Phase);
        Assert.Null(status.Latest);
        Assert.Null(status.ErrorCode);
    }

    [Fact]
    public async Task AnOfflineCheckSaysSoAndKeepsTheScheduleDue()
    {
        github.Offline = true;
        var status = await Create("0.107.0.0").CheckAsync(CancellationToken.None);

        Assert.Equal("update_check_failed", status.ErrorCode);
        Assert.Null(status.LastCheck);
    }

    [Fact]
    public async Task InstallsOnlyTheVerifiedSetupAndRecordsThePendingUpdate()
    {
        github.Release = ReleaseJson(Sha(Setup));
        var service = Create("0.107.0.0");
        await service.CheckAsync(CancellationToken.None);

        service.StartInstall();
        var status = await WaitUntilSettledAsync(service);

        Assert.Equal(UpdatePhase.Installing, status.Phase);
        Assert.Equal(Setup, launcher.LaunchedBytes);
        var state = JsonDocument.Parse(File.ReadAllText(Path.Combine(folder, "state.json"))).RootElement;
        Assert.Equal("0.107.0", state.GetProperty("pending_from").GetString());
        Assert.Equal("0.108.0", state.GetProperty("pending_to").GetString());
        var carried = JsonDocument.Parse(Convert.FromBase64String(launcher.CarriedState!)).RootElement;
        Assert.Equal("0.108.0", carried.GetProperty("pending_to").GetString());
        Assert.True(carried.GetProperty("auto").GetBoolean());
    }

    [Fact]
    public async Task ASetupThatExitsWhileThisProcessLivesFailed()
    {
        github.Release = ReleaseJson(Sha(Setup));
        var service = Create("0.107.0.0");
        await service.CheckAsync(CancellationToken.None);
        service.StartInstall();
        await WaitUntilSettledAsync(service);

        launcher.SetupExit.SetResult();
        var deadline = DateTime.UtcNow.AddSeconds(10);
        while (service.Status().Phase == UpdatePhase.Installing && DateTime.UtcNow < deadline)
        {
            await Task.Delay(20);
        }

        var status = service.Status();
        Assert.Equal(UpdatePhase.Available, status.Phase);
        Assert.Equal("update_install_failed", status.ErrorCode);
    }

    [Fact]
    public void TheFirstStartAfterAReinstallTakesTheStateSetupKept()
    {
        var carried = new { auto = false, pending_from = "0.107.0", pending_to = "0.108.0", pending_at = now.AddMinutes(-2) };
        File.WriteAllText(HandoffPath, Convert.ToBase64String(JsonSerializer.SerializeToUtf8Bytes(carried)));

        var status = Create("0.108.0.0").Status();

        Assert.False(status.Auto);
        Assert.Equal("0.107.0", status.InstalledFrom);
        Assert.True(File.Exists(Path.Combine(folder, "state.json")));
    }

    [Fact]
    public async Task AnUnreadableInstalledVersionIsNeverOfferedAnInstall()
    {
        github.Release = ReleaseJson(Sha(Setup));
        var status = await Create(null).CheckAsync(CancellationToken.None);

        Assert.Equal(UpdatePhase.Idle, status.Phase);
        Assert.Null(status.Latest);
    }

    [Fact]
    public async Task ATamperedDownloadIsDiscardedAndNeverRun()
    {
        github.Release = ReleaseJson(Sha(Encoding.ASCII.GetBytes("MZ other bytes")));
        var service = Create("0.107.0.0");
        await service.CheckAsync(CancellationToken.None);

        service.StartInstall();
        var status = await WaitUntilSettledAsync(service);

        Assert.Equal("update_hash_mismatch", status.ErrorCode);
        Assert.Null(launcher.LaunchedBytes);
        Assert.Empty(Directory.EnumerateFiles(folder, "PanelDeControl-Windows-Setup-*"));
    }

    [Fact]
    public async Task DecliningTheUacPromptCancelsQuietly()
    {
        github.Release = ReleaseJson(Sha(Setup));
        launcher.Decline = true;
        var service = Create("0.107.0.0");
        await service.CheckAsync(CancellationToken.None);

        service.StartInstall();
        var status = await WaitUntilSettledAsync(service);

        Assert.Equal("update_cancelled", status.ErrorCode);
        Assert.Equal(UpdatePhase.Available, status.Phase);
        var state = JsonDocument.Parse(File.ReadAllText(Path.Combine(folder, "state.json"))).RootElement;
        Assert.Equal(JsonValueKind.Null, state.GetProperty("pending_to").ValueKind);
    }

    [Fact]
    public void TheNextStartReportsTheFinishedUpdateAndKeepsTheChoice()
    {
        WriteState(new { auto = false, pending_from = "0.107.0", pending_to = "0.108.0", pending_at = now.AddMinutes(-2) });

        var status = Create("0.108.0.0").Status();

        Assert.Equal("0.107.0", status.InstalledFrom);
        Assert.False(status.Auto);
        Assert.Null(status.ErrorCode);
    }

    [Fact]
    public void AnUpdateThatNeverArrivedIsReportedOnceSetupHadTime()
    {
        WriteState(new { auto = true, pending_from = "0.107.0", pending_to = "0.108.0", pending_at = now.AddHours(-1) });

        var status = Create("0.107.0.0").Status();

        Assert.Equal("update_install_failed", status.ErrorCode);
        Assert.Null(status.InstalledFrom);
    }

    [Fact]
    public async Task AfterARestartItDoesNotClaimToBeUpToDateUntilItChecksAgain()
    {
        github.Release = ReleaseJson(Sha(Setup));
        await Create("0.107.0.0").CheckAsync(CancellationToken.None);

        var restarted = Create("0.107.0.0");

        Assert.Null(restarted.Status().LastCheck);
        Assert.Equal("0.108.0", (await restarted.CheckAsync(CancellationToken.None)).Latest);
    }

    [Fact]
    public void TurningOffTheDailyCheckPersists()
    {
        Create("0.107.0.0").SetAuto(false);

        Assert.False(Create("0.107.0.0").Status().Auto);
    }

    private UpdateService Create(string? version) =>
        new(new HttpClient(github), folder, version, launcher, () => now, new Uri("https://api.github.com/repos/Hooandee/panel-de-control/releases/latest"), HandoffPath);

    private string HandoffPath => folder + "-handoff.b64";

    private static async Task<UpdateResponse> WaitUntilSettledAsync(UpdateService service)
    {
        var deadline = DateTime.UtcNow.AddSeconds(10);
        UpdateResponse status;
        while ((status = service.Status()).Phase == UpdatePhase.Downloading && DateTime.UtcNow < deadline)
        {
            await Task.Delay(20);
        }

        return status;
    }

    private void WriteState(object state)
    {
        Directory.CreateDirectory(folder);
        File.WriteAllText(Path.Combine(folder, "state.json"), JsonSerializer.Serialize(state));
    }

    private static string Sha(byte[] bytes) => Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();

    private static string ReleaseJson(string sha) =>
        "{\"tag_name\":\"panel-de-control-v0.108.0\",\"draft\":false,\"prerelease\":false," +
        "\"html_url\":\"https://github.com/Hooandee/panel-de-control/releases/tag/panel-de-control-v0.108.0\"," +
        "\"assets\":[{\"name\":\"PanelDeControl-Windows-Setup-0.108.0.exe\",\"size\":" + Setup.Length + "," +
        "\"digest\":\"sha256:" + sha + "\",\"browser_download_url\":\"" + AssetUrl + "\"}]}";

    private sealed class FakeGitHub : HttpMessageHandler
    {
        public string? Release { get; set; }

        public bool Offline { get; set; }

        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
        {
            if (Offline)
            {
                throw new HttpRequestException("offline");
            }

            Assert.Contains("PanelDeControl-Windows", request.Headers.UserAgent.ToString());
            var response = request.RequestUri!.AbsoluteUri == AssetUrl
                ? new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(Setup) }
                : new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(Release ?? "{}") };
            return Task.FromResult(response);
        }
    }

    private sealed class FakeLauncher : IUpdateInstallerLauncher
    {
        public bool Decline { get; set; }

        public byte[]? LaunchedBytes { get; private set; }

        public string? CarriedState { get; private set; }

        public TaskCompletionSource SetupExit { get; } = new(TaskCreationOptions.RunContinuationsAsynchronously);

        public Task Launch(string installerPath, string carriedState)
        {
            CarriedState = carriedState;
            if (Decline)
            {
                throw new OperationCanceledException("update_cancelled");
            }

            // The service holds the file open for reading; Setup must still be able to read it.
            using var stream = new FileStream(installerPath, FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
            using var memory = new MemoryStream();
            stream.CopyTo(memory);
            LaunchedBytes = memory.ToArray();
            return SetupExit.Task;
        }
    }
}
