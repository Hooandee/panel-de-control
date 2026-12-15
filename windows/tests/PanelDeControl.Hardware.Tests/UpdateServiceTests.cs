using System.IO.Pipes;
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
        if (Directory.Exists(folder))
        {
            Directory.Delete(folder, recursive: true);
        }
    }

    [Fact]
    public async Task OversizedRequestDoesNotBlockTheNextSettingsChange()
    {
        var name = $"pdc-{Guid.NewGuid():N}";
        var server = new UpdatesPipeServer(name, Create("0.107.0.0"), pipe =>
            new NamedPipeServerStream(pipe, PipeDirection.InOut, 1, PipeTransmissionMode.Byte, PipeOptions.Asynchronous));
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(10));

        async Task<UpdateResponse> SendAsync(string payload)
        {
            var serving = server.RunOnceAsync(timeout.Token);
            using var client = new NamedPipeClientStream(".", name, PipeDirection.InOut, PipeOptions.Asynchronous);
            await client.ConnectAsync(timeout.Token);
            await client.WriteAsync(Encoding.UTF8.GetBytes(payload + "\r\n"), timeout.Token);
            using var reader = new StreamReader(client);
            var line = await reader.ReadLineAsync(timeout.Token);
            await serving;
            return UpdateWireCodec.DeserializeResponse(Assert.IsType<string>(line));
        }

        var rejected = await SendAsync(new string('x', UpdateWireCodec.MaximumRequestLength + 1));
        Assert.Equal("update_request_invalid", rejected.ErrorCode);
        var saved = await SendAsync(UpdateWireCodec.SerializeRequest(new UpdateRequest(UpdateCommand.SetAuto, false)));
        Assert.Null(saved.ErrorCode);
        Assert.False(Create("0.107.0.0").Status().Auto);
    }

    [Fact]
    public async Task FindsANewerReleaseAndRemembersTheCheck()
    {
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
        var status = await InstallAsync(Create("0.107.0.0"));

        Assert.Equal(UpdatePhase.Installing, status.Phase);
        Assert.Equal(Setup, launcher.LaunchedBytes);
        var state = JsonDocument.Parse(File.ReadAllText(Path.Combine(folder, "state.json"))).RootElement;
        Assert.Equal("0.107.0", state.GetProperty("pending_from").GetString());
        Assert.Equal("0.108.0", state.GetProperty("pending_to").GetString());
    }

    [Fact]
    public async Task ASetupThatExitsWhileThisProcessLivesFailed()
    {
        var service = Create("0.107.0.0");
        await InstallAsync(service);

        launcher.SetupExit.SetResult();
        var status = await WaitForPhaseAsync(service, UpdatePhase.Available);
        Assert.Equal(UpdatePhase.Available, status.Phase);
        Assert.Equal("update_install_failed", status.ErrorCode);
    }

    [Fact]
    public async Task AnUnreadableInstalledVersionIsNeverOfferedAnInstall()
    {
        var status = await Create(null).CheckAsync(CancellationToken.None);

        Assert.Equal(UpdatePhase.Idle, status.Phase);
        Assert.Null(status.Latest);
    }

    [Fact]
    public async Task ATamperedDownloadIsDiscardedAndNeverRun()
    {
        github.Release = ReleaseJson(Sha(Encoding.ASCII.GetBytes("MZ other bytes")));
        var status = await InstallAsync(Create("0.107.0.0"), UpdatePhase.Available);

        Assert.Equal("update_hash_mismatch", status.ErrorCode);
        Assert.Null(launcher.LaunchedBytes);
        Assert.Empty(Directory.EnumerateFiles(folder, "PanelDeControl-Windows-Setup-*"));
    }

    [Fact]
    public async Task DecliningTheUacPromptCancelsQuietly()
    {
        launcher.Decline = true;
        var status = await InstallAsync(Create("0.107.0.0"), UpdatePhase.Available);

        Assert.Equal("update_cancelled", status.ErrorCode);
        Assert.Equal(UpdatePhase.Available, status.Phase);
        var state = JsonDocument.Parse(File.ReadAllText(Path.Combine(folder, "state.json"))).RootElement;
        Assert.Equal(JsonValueKind.Null, state.GetProperty("pending_to").ValueKind);
    }

    [Fact]
    public async Task TheNextStartReportsTheFinishedUpdateAndKeepsTheChoice()
    {
        var service = Create("0.107.0.0");
        service.SetAuto(false);
        Assert.Equal(UpdatePhase.Installing, (await InstallAsync(service)).Phase);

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
        await Create("0.107.0.0").CheckAsync(CancellationToken.None);

        var restarted = Create("0.107.0.0");

        Assert.Null(restarted.Status().LastCheck);
        Assert.Equal("0.108.0", (await restarted.CheckAsync(CancellationToken.None)).Latest);
    }

    [Fact]
    public async Task AFailedStateWriteKeepsThePreviousChoiceAndStopsSetup()
    {
        var service = Create("0.107.0.0");
        service.SetAuto(false);
        await service.CheckAsync(CancellationToken.None);
        Directory.CreateDirectory(Path.Combine(folder, "state.json.tmp"));

        var status = service.SetAuto(true);
        Assert.False(status.Auto);
        Assert.Equal("update_state_failed", status.ErrorCode);
        service.StartInstall();
        Assert.Equal("update_install_failed", (await WaitForPhaseAsync(service, UpdatePhase.Available)).ErrorCode);
        Assert.Null(launcher.LaunchedBytes);
        Assert.False(Create("0.107.0.0").Status().Auto);
    }

    [Fact]
    public void TurningOffTheDailyCheckPersists()
    {
        Create("0.107.0.0").SetAuto(false);

        Assert.False(Create("0.107.0.0").Status().Auto);
    }

    private UpdateService Create(string? version) =>
        new(new HttpClient(github), folder, version, launcher, () => now);

    private async Task<UpdateResponse> InstallAsync(UpdateService service, UpdatePhase expected = UpdatePhase.Installing)
    {
        await service.CheckAsync(CancellationToken.None);
        service.StartInstall();
        return await WaitForPhaseAsync(service, expected);
    }

    private async Task<UpdateResponse> WaitForPhaseAsync(UpdateService service, UpdatePhase expected)
    {
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(10));
        while (true)
        {
            var status = service.Status();
            if (status.Phase == expected && (expected != UpdatePhase.Installing || launcher.LaunchedBytes is not null))
            {
                return status;
            }

            await Task.Delay(20, timeout.Token);
        }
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
        public string Release { get; set; } = ReleaseJson(Sha(Setup));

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
                : new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(Release) };
            return Task.FromResult(response);
        }
    }

    private sealed class FakeLauncher : IUpdateInstallerLauncher
    {
        public bool Decline { get; set; }

        public byte[]? LaunchedBytes { get; private set; }

        public TaskCompletionSource SetupExit { get; } = new(TaskCreationOptions.RunContinuationsAsynchronously);

        public Task Launch(string installerPath)
        {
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
