using System.IO.Compression;
using System.IO.Pipes;
using System.Net;
using System.Text;
using PanelDeControl.Core.FileSystem;
using PanelDeControl.Core.Steam;
using PanelDeControl.Core.Upscalers;
using PanelDeControl.Hardware.Upscalers;
using Xunit;
using PanelDeControl.TestSupport;
using static PanelDeControl.TestSupport.TestTree;

namespace PanelDeControl.Hardware.Tests;

public sealed partial class UpscalerServiceTests : IDisposable
{
    private static readonly UpscalerData Data = UpscalerData.LoadEmbedded();
    private readonly string root = Path.Combine(Path.GetTempPath(), "pdc-upscaler-service-" + Guid.NewGuid().ToString("N"));
    private string library;
    private readonly List<string> running = new();
    private readonly List<Func<Task>> deferred = new();

    public UpscalerServiceTests()
    {
        library = Path.Combine(root, "steam");
        Directory.CreateDirectory(Path.Combine(library, "steamapps"));
    }

    public void Dispose() => Directory.Delete(root, true);

    private string StatePath => Path.Combine(root, "state", "state.json");

    [Fact]
    public async Task OverviewSeparatesNoneInstalledAndMissingFromTheManifest()
    {
        AddGame("100", "Plain");
        var installed = AddGame("200", "Patched");
        var gone = AddGame("300", "Lost");
        WriteManifest(Target(installed));
        var service = Service(store =>
        {
            store.SetInstall("200", Install("fsr-3.1", Target(installed)), 10);
            store.SetInstall("300", Install("fsr-3.1", Target(gone)), 10);
        });

        var response = await service.HandleAsync(UpscalersRequest.Overview(), CancellationToken.None);

        Assert.Equal(UpscalersResponseStatus.Ok, response.Status);
        var games = response.Overview!.Games.ToDictionary(game => game.AppId);
        Assert.Equal(UpscalerGameStates.None, games["100"].State);
        Assert.Equal(UpscalerGameStates.Installed, games["200"].State);
        Assert.Equal("fsr-3.1", games["200"].Build);
        Assert.NotNull(games["200"].Version);
        Assert.Equal(UpscalerGameStates.Missing, games["300"].State);
        Assert.Equal(("rdna35", "name", true), (response.Overview.Gpu, response.Overview.GpuSource, response.Overview.SteamFound));
        Assert.All(games.Values, game => Assert.False(game.Running));
    }

    [Fact]
    public async Task RegisteredXboxGameAppearsAndProtectedPackageCannotBeChanged()
    {
        var game = new SteamApp("5000000000000000000", "Juego Xbox", @"C:\Program Files\WindowsApps\Publisher.Game", 4, null, isXbox: true, isProtected: true);
        var service = Service(xbox: () => new[] { game });

        var overview = await service.HandleAsync(UpscalersRequest.Overview(), CancellationToken.None);
        var detail = await service.HandleAsync(UpscalersRequest.Game(game.AppId), CancellationToken.None);
        var install = await service.HandleAsync(UpscalersRequest.Install(game.AppId, "fsr-3.1", null, null, true), CancellationToken.None);

        Assert.Equal(UpscalerGameStates.Protected, overview.Overview!.Games.Single().State);
        Assert.Empty(detail.Game!.Builds);
        Assert.Equal((UpscalersResponseStatus.Rejected, "protected_folder"), (install.Status, install.ErrorCode));
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task ProtectedXboxInventoryDoesNotHideTheOriginalInstallOrRelocateItIntoWindowsApps(bool openedAfterRequest)
    {
        var target = Path.Combine(root, "XboxGames", "Game", "Content");
        Directory.CreateDirectory(target);
        WriteManifest(target);
        var game = new SteamApp("5000000000000000000", "Xbox", @"C:\Program Files\WindowsApps\Publisher.Game", 4, null, isXbox: true, isProtected: true);
        var service = Service(store => store.SetInstall(game.AppId, Install("fsr-3.1", target), 1), xbox: () => new[] { game });
        var detail = await service.HandleAsync(UpscalersRequest.Game(game.AppId), CancellationToken.None);
        Assert.NotNull(detail.Game!.Install);
        var removed = await service.HandleAsync(UpscalersRequest.Uninstall(game.AppId, true), CancellationToken.None);
        Assert.Null(removed.ErrorCode);
        if (openedAfterRequest) running.Add(Path.Combine(game.Root, "Game.exe"));
        await RunDeferredAsync();
        Assert.Equal(openedAfterRequest, File.Exists(Path.Combine(target, GameManifest.Folder, GameManifest.FileName)));
    }

    [Fact]
    public async Task ReadableXboxGameOpensAndAcceptsASelectedExecutable()
    {
        var folder = Path.Combine(root, "xbox", "Content");
        Directory.CreateDirectory(folder);
        File.WriteAllBytes(Path.Combine(folder, "game.exe"), new byte[] { 1, 2, 3 });
        var game = new SteamApp("5000000000000000001", "Juego Xbox", folder, 4, null, isXbox: true);
        var service = Service(xbox: () => new[] { game });

        var overview = await service.HandleAsync(UpscalersRequest.Overview(), CancellationToken.None);
        var detail = await service.HandleAsync(UpscalersRequest.Game(game.AppId), CancellationToken.None);
        var selected = await service.HandleAsync(UpscalersRequest.SetExe(game.AppId, "game.exe", true), CancellationToken.None);

        Assert.Equal("xbox", Assert.Single(overview.Overview!.Games).Source);
        Assert.Equal(UpscalersResponseStatus.Ok, detail.Status);
        Assert.Equal(UpscalersResponseStatus.Ok, selected.Status);
    }

    [Fact]
    public async Task OverviewNamesTheAdapterAndLabelsTheInstalledBuildLikeLinux()
    {
        var installed = AddGame("200", "Patched");
        WriteManifest(Target(installed));
        var service = Service(store => store.SetInstall("200", Install("fsr-3.1", Target(installed)), 10), gpu: new GpuFamilyResult("nvidia", "pci", "NVIDIA GeForce RTX 5090 Laptop GPU"));

        var overview = (await service.HandleAsync(UpscalersRequest.Overview(), CancellationToken.None)).Overview!;

        Assert.Equal(("nvidia", "NVIDIA GeForce RTX 5090 Laptop GPU"), (overview.Gpu, overview.GpuName));
        Assert.Equal("FSR 3.1.5", overview.Games.Single().Label);
        var detail = (await service.HandleAsync(UpscalersRequest.Game("200"), CancellationToken.None)).Game!;
        Assert.Equal("FSR 3.1.5", detail.Install!.Label);
    }

    [Fact]
    public async Task OnlyGamesAreListedNeverSteamworksRedistributablesOrTools()
    {
        AddGame("100", "Real Game");
        AddGame("228980", "Steamworks Common Redistributables");
        AddGame("1493710", "Proton Experimental");
        AddGame("999", "Not cached");
        WriteAppInfo(("100", "Game"), ("1493710", "Tool"));

        var overview = (await Service().HandleAsync(UpscalersRequest.Overview(), CancellationToken.None)).Overview!;

        Assert.Equal(new[] { "100", "999" }, overview.Games.Select(game => game.AppId).OrderBy(id => id, StringComparer.Ordinal).ToArray());
    }

    [Fact]
    public async Task RedistributablesStayOutEvenWhenSteamsCacheIsUnreadable()
    {
        AddGame("100", "Real Game");
        AddGame("228980", "Steamworks Common Redistributables");
        Directory.CreateDirectory(Path.Combine(library, "appcache"));
        File.WriteAllBytes(Path.Combine(library, "appcache", "appinfo.vdf"), new byte[] { 9, 9, 9 });

        var overview = (await Service().HandleAsync(UpscalersRequest.Overview(), CancellationToken.None)).Overview!;

        Assert.Equal("100", overview.Games.Single().AppId);
    }

    [Fact]
    public async Task ACoverIsFoundShrunkAndKeptInMemory()
    {
        AddGame("100", "Plain");
        Write(Path.Combine(library, "appcache", "librarycache", "100", "abc123"), "library_600x900.jpg", "portrait");
        Write(Path.Combine(library, "appcache", "librarycache", "100"), "header.jpg", "header");
        var scaled = new List<string>();
        var service = Service(scaleCover: (source, width) =>
        {
            scaled.Add(Encoding.UTF8.GetString(source) + width);
            return new ScaledCover(new byte[] { 1, 2, 3 }, UpscalerCover.Jpeg);
        });

        var first = await service.HandleAsync(UpscalersRequest.Cover("100"), CancellationToken.None);
        var again = await service.HandleAsync(UpscalersRequest.Cover("100"), CancellationToken.None);

        Assert.Equal(UpscalersResponseStatus.Ok, first.Status);
        Assert.Equal((UpscalerCover.Jpeg, Convert.ToBase64String(new byte[] { 1, 2, 3 })), (first.Cover!.Mime, first.Cover.Data));
        Assert.Equal(first.Cover.Data, again.Cover!.Data);
        Assert.Equal(new[] { "portrait" + UpscalersWireCodec.MaximumCoverWidth }, scaled);
    }

    [Fact]
    public async Task ACoverFallsBackToTheHeaderAndAGameWithoutOneIsRejected()
    {
        AddGame("100", "Plain");
        AddGame("200", "Bare");
        Write(Path.Combine(library, "appcache", "librarycache"), "100_header.jpg", "legacy header");
        var service = Service(scaleCover: (source, _) => new ScaledCover(source, UpscalerCover.Jpeg));

        var found = await service.HandleAsync(UpscalersRequest.Cover("100"), CancellationToken.None);
        var none = await service.HandleAsync(UpscalersRequest.Cover("200"), CancellationToken.None);

        Assert.Equal("legacy header", Encoding.UTF8.GetString(Convert.FromBase64String(found.Cover!.Data)));
        Assert.Equal((UpscalersResponseStatus.Rejected, "no_cover"), (none.Status, none.ErrorCode));
    }

    [Fact]
    public async Task AnImageTheScalerCannotReadIsRejected()
    {
        AddGame("100", "Plain");
        Write(Path.Combine(library, "appcache", "librarycache", "100"), "library_600x900.jpg", "not an image");
        var service = Service(scaleCover: (_, _) => null);

        var response = await service.HandleAsync(UpscalersRequest.Cover("100"), CancellationToken.None);

        Assert.Equal((UpscalersResponseStatus.Rejected, "no_cover"), (response.Status, response.ErrorCode));
    }

    [Fact]
    public void ARealPictureIsShrunkToTheCoverWidthAndKeepsItsFormat()
    {
        if (!OperatingSystem.IsWindows())
        {
            return;
        }

        var scaled = CoverImages.Scale(Png(600, 900), UpscalersWireCodec.MaximumCoverWidth);

        Assert.NotNull(scaled);
        Assert.Equal(UpscalerCover.Png, scaled!.Mime);
        Assert.InRange(scaled.Data.Length, 1, UpscalersWireCodec.MaximumCoverBytes);
        Assert.Equal((200, 300), (ReadInt(scaled.Data, 16), ReadInt(scaled.Data, 20)));
        Assert.Null(CoverImages.Scale(Encoding.UTF8.GetBytes("nope"), 200));
    }

    private static int ReadInt(byte[] data, int offset) => (data[offset] << 24) | (data[offset + 1] << 16) | (data[offset + 2] << 8) | data[offset + 3];

    private static byte[] Png(int width, int height)
    {
        var raw = new byte[(width * 3 + 1) * height];
        for (var row = 0; row < height; row++)
        {
            for (var column = 0; column < width; column++)
            {
                raw[row * (width * 3 + 1) + 1 + column * 3] = (byte)(column * 255 / width);
            }
        }

        using var compressed = new MemoryStream();
        using (var zlib = new System.IO.Compression.ZLibStream(compressed, System.IO.Compression.CompressionLevel.Fastest, leaveOpen: true))
        {
            zlib.Write(raw);
        }

        using var output = new MemoryStream();
        output.Write(new byte[] { 0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A });
        var header = new byte[13];
        BitConverter.GetBytes(IPAddress.HostToNetworkOrder(width)).CopyTo(header, 0);
        BitConverter.GetBytes(IPAddress.HostToNetworkOrder(height)).CopyTo(header, 4);
        header[8] = 8;
        header[9] = 2;
        Chunk(output, "IHDR", header);
        Chunk(output, "IDAT", compressed.ToArray());
        Chunk(output, "IEND", Array.Empty<byte>());
        return output.ToArray();
    }

    private static void Chunk(Stream output, string type, byte[] data)
    {
        output.Write(BitConverter.GetBytes(IPAddress.HostToNetworkOrder(data.Length)));
        var body = Encoding.ASCII.GetBytes(type).Concat(data).ToArray();
        output.Write(body);
        uint crc = 0xFFFFFFFF;
        foreach (var value in body)
        {
            crc ^= value;
            for (var bit = 0; bit < 8; bit++)
            {
                crc = (crc & 1) != 0 ? (crc >> 1) ^ 0xEDB88320 : crc >> 1;
            }
        }

        output.Write(BitConverter.GetBytes(IPAddress.HostToNetworkOrder((int)~crc)));
    }

    private void WriteAppInfo(params (string AppId, string Type)[] apps)
    {
        var entries = new MemoryStream();
        using (var writer = new BinaryWriter(entries, Encoding.UTF8, leaveOpen: true))
        {
            foreach (var (appId, type) in apps)
            {
                var body = new MemoryStream();
                using (var data = new BinaryWriter(body, Encoding.UTF8, leaveOpen: true))
                {
                    data.Write(new byte[60]);
                    data.Write((byte)0);
                    data.Write(Encoding.UTF8.GetBytes("appinfo\0"));
                    data.Write((byte)0);
                    data.Write(Encoding.UTF8.GetBytes("common\0"));
                    data.Write((byte)1);
                    data.Write(Encoding.UTF8.GetBytes("type\0" + type + "\0"));
                    data.Write(new byte[] { 8, 8, 8 });
                }

                writer.Write(uint.Parse(appId));
                writer.Write((uint)body.Length);
                writer.Write(body.ToArray());
            }

            writer.Write(0u);
        }

        var file = new MemoryStream();
        using (var writer = new BinaryWriter(file, Encoding.UTF8, leaveOpen: true))
        {
            writer.Write(0x07564428u);
            writer.Write(1u);
            writer.Write(entries.ToArray());
        }

        Directory.CreateDirectory(Path.Combine(library, "appcache"));
        File.WriteAllBytes(Path.Combine(library, "appcache", "appinfo.vdf"), file.ToArray());
    }

    [Fact]
    public async Task OverviewReportsARunningAndAnUpdatingGame()
    {
        var busy = AddGame("100", "Open");
        AddGame("200", "Updating", flags: 1026);
        running.Add(Path.Combine(busy, "Binaries", "Win64", "Game.exe"));

        var games = (await Service().HandleAsync(UpscalersRequest.Overview(), CancellationToken.None)).Overview!.Games.ToDictionary(game => game.AppId);

        Assert.True(games["100"].Running);
        Assert.False(games["100"].Updating);
        Assert.True(games["200"].Updating);
    }

    [Fact]
    public async Task AGameWithAnotherToolsUpscalerIsForeign()
    {
        var game = AddGame("100", "Modded");
        File.WriteAllText(Path.Combine(Target(game), "OptiScaler.ini"), "[Upscalers]");

        var overview = (await Service().HandleAsync(UpscalersRequest.Overview(), CancellationToken.None)).Overview!;

        Assert.Equal(UpscalerGameStates.Foreign, overview.Games.Single().State);
    }

    [Fact]
    public async Task GameDetailTellsWhatTheFolderHoldsAndWhatCanBeInstalled()
    {
        AddGame("100", "Plain");

        var response = await Service().HandleAsync(UpscalersRequest.Game("100"), CancellationToken.None);

        var detail = response.Game!;
        Assert.Equal("Binaries/Win64/Game.exe", detail.Exe);
        Assert.Contains(detail.Inputs, input => input.Kind == "fsr31");
        Assert.False(detail.AntiCheat);
        Assert.Null(detail.Install);
        Assert.Contains(detail.Builds, build => build.Id == "fsr-3.1");
        Assert.Contains(detail.Builds, build => build.Id.EndsWith("-dll", StringComparison.Ordinal));
        Assert.Contains(detail.Builds, build => build.Id == "hlx-fsr4" && build.Engine == "helixsr");
        Assert.Equal(detail.Preferred, Data.Catalog.Preferred["rdna35"]);
    }

    [Fact]
    public async Task AnUnknownGameIsRejected()
    {
        var response = await Service().HandleAsync(UpscalersRequest.Game("999"), CancellationToken.None);

        Assert.Equal((UpscalersResponseStatus.Rejected, "not_installed"), (response.Status, response.ErrorCode));
    }

    [Fact]
    public async Task InstallAndUninstallNeedTheExperimentalFlag()
    {
        AddGame("100", "Plain");
        var service = Service();

        var install = await service.HandleAsync(UpscalersRequest.Install("100", "fsr-3.1", null, null, false), CancellationToken.None);
        var uninstall = await service.HandleAsync(UpscalersRequest.Uninstall("100", false), CancellationToken.None);
        var overview = await service.HandleAsync(UpscalersRequest.Overview(), CancellationToken.None);
        var job = await service.HandleAsync(UpscalersRequest.Job(), CancellationToken.None);

        Assert.Equal("experimental_required", install.ErrorCode);
        Assert.Equal("experimental_required", uninstall.ErrorCode);
        Assert.Equal(UpscalersResponseStatus.Ok, overview.Status);
        Assert.Equal(UpscalersResponseStatus.Ok, job.Status);
        Assert.Null(job.Job);
    }

    [Fact]
    public async Task RunningStoredTargetBlocksUninstallBeforeInventoryIsAvailable()
    {
        var target = Target(AddGame("100", "Open"));
        WriteManifest(target);
        var service = Service(store => store.SetInstall("999", Install("fsr-3.1", target), 1));
        running.Add(Path.Combine(target, "Game.exe"));
        var result = await service.HandleAsync(UpscalersRequest.Uninstall("999", true), CancellationToken.None);
        Assert.Equal("running", result.ErrorCode);
        Assert.Null(service.Job);
    }

    [Fact]
    public async Task ARunningGameRefusesInstallAndUninstallWithoutStartingAJob()
    {
        var game = AddGame("100", "Open");
        WriteManifest(Target(game));
        var service = Service(store => store.SetInstall("100", Install("fsr-3.1", Target(game)), 1));
        running.Add(Path.Combine(game, "Binaries", "Win64", "Game.exe"));

        var install = await service.HandleAsync(UpscalersRequest.Install("100", "fsr-3.1", null, null, true), CancellationToken.None);
        var uninstall = await service.HandleAsync(UpscalersRequest.Uninstall("100", true), CancellationToken.None);

        Assert.Equal((UpscalersResponseStatus.Rejected, "running"), (install.Status, install.ErrorCode));
        Assert.Equal("running", uninstall.ErrorCode);
        Assert.Null(service.Job);
        Assert.True(File.Exists(Path.Combine(Target(game), GameManifest.Folder, GameManifest.FileName)));
    }

    [Theory]
    [InlineData(1026L, "updating")]
    [InlineData(6L, "update_pending")]
    public async Task AnUpdatingGameRefusesInstall(long flags, string code)
    {
        AddGame("100", "Updating", flags);

        var response = await Service().HandleAsync(UpscalersRequest.Install("100", "fsr-3.1", null, null, true), CancellationToken.None);

        Assert.Equal(code, response.ErrorCode);
        Assert.Null(Service().Job);
    }

    [Theory]
    [InlineData("nope", null, null, "unknown_build")]
    [InlineData("fsr-3.1", "ultra-fast", null, "invalid_quality")]
    [InlineData("fsr-3.1", null, "no-such-model", "invalid_model")]
    public async Task BadChoicesAreRefusedBeforeAnyJob(string build, string? quality, string? model, string code)
    {
        AddGame("100", "Plain");
        var service = Service();

        var response = await service.HandleAsync(UpscalersRequest.Install("100", build, quality, model, true), CancellationToken.None);

        Assert.Equal((UpscalersResponseStatus.Rejected, code), (response.Status, response.ErrorCode));
        Assert.Null(service.Job);
    }

    [Fact]
    public async Task OnlyOneOperationRunsAtATime()
    {
        AddGame("100", "One");
        AddGame("200", "Two");
        var service = Service();

        var first = await service.HandleAsync(UpscalersRequest.Install("100", "fsr-3.1", null, null, true), CancellationToken.None);
        var second = await service.HandleAsync(UpscalersRequest.Install("200", "fsr-3.1", null, null, true), CancellationToken.None);

        Assert.Equal("install", first.Job!.Kind);
        Assert.Equal(UpscalerJobStates.Running, first.Job.State);
        Assert.Equal("busy", second.ErrorCode);
        Assert.Equal("100", second.Job!.AppId);
    }

    [Fact]
    public async Task InstallThenUninstallReportsWhatTheManifestSaysAndRestoresTheGame()
    {
        var game = AddGame("100", "Plain");
        var before = Snapshot(game);
        var service = Service(prepare: PrepareCache);

        var started = await service.HandleAsync(UpscalersRequest.Install("100", "fsr-3.1", "performance", null, true), CancellationToken.None);
        Assert.Equal(UpscalersResponseStatus.Ok, started.Status);
        await RunDeferredAsync();

        var job = (await service.HandleAsync(UpscalersRequest.Job(), CancellationToken.None)).Job!;
        Assert.Equal((UpscalerJobStates.Done, "done", null), (job.State, job.Stage, job.Error));
        var detail = (await service.HandleAsync(UpscalersRequest.Game("100"), CancellationToken.None)).Game!;
        Assert.Equal(UpscalerGameStates.Installed, detail.Game.State);
        Assert.Equal(("fsr-3.1", "dxgi.dll", "performance", UpscalerGameStates.Installed),
            (detail.Install!.Build, detail.Install.Proxy, detail.Install.Quality, detail.Install.Status));
        Assert.True(File.Exists(Path.Combine(Target(game), "dxgi.dll")));
        Assert.Contains("\"install\"", File.ReadAllText(StatePath));

        var removed = await service.HandleAsync(UpscalersRequest.Uninstall("100", true), CancellationToken.None);
        Assert.Equal(UpscalersResponseStatus.Ok, removed.Status);
        await RunDeferredAsync();

        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);
        Assert.Equal(UpscalerGameStates.None, (await service.HandleAsync(UpscalersRequest.Overview(), CancellationToken.None)).Overview!.Games.Single().State);
        Assert.Equal(before, Snapshot(game));
        Assert.Null(new UpscalerStateStore(StatePath).Install("100"));
    }

    [Fact]
    public async Task UninstallFinishesAfterAGameUpdateReplacedOneOfPanelsFiles()
    {
        var game = AddGame("100", "Plain");
        var service = Service(prepare: PrepareCache);
        await service.HandleAsync(UpscalersRequest.Install("100", "fsr-3.1", "performance", null, true), CancellationToken.None);
        await RunDeferredAsync();
        var replaced = Path.Combine(Target(game), "dxgi.dll");
        File.SetAttributes(replaced, FileAttributes.Normal);
        File.WriteAllText(replaced, "from the game update");

        await service.HandleAsync(UpscalersRequest.Uninstall("100", true), CancellationToken.None);
        await RunDeferredAsync();

        Assert.Equal((UpscalerJobStates.Done, null), (service.Job!.State, service.Job.Error));
        Assert.Equal("from the game update", File.ReadAllText(replaced));
        Assert.Null(new UpscalerStateStore(StatePath).Install("100"));
        Assert.Equal(UpscalerGameStates.None, (await service.HandleAsync(UpscalersRequest.Overview(), CancellationToken.None)).Overview!.Games.Single().State);
    }

    [Fact]
    public async Task UninstallTakesOutOnlyTheLaunchArgumentsPanelAdded()
    {
        var game = AddGame("100", "Plain");
        await InstallThroughService("100");
        var store = new UpscalerStateStore(StatePath);
        var stored = store.Install("100")!;
        stored.Install.AddedArgs = new[] { "-dx12" };
        store.SetInstall("100", stored.Install, stored.InstalledAt);
        var steam = new FakeLaunchOptions("-dx12 -novid");
        var service = Service(launchOptions: steam);

        await service.HandleAsync(UpscalersRequest.Uninstall("100", true), CancellationToken.None);
        await RunDeferredAsync();

        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);
        Assert.Equal("-novid", steam.Value);
    }

    [Fact]
    public async Task WithoutSteamTheLaunchArgumentsStayAndTheUninstallStillFinishes()
    {
        AddGame("100", "Plain");
        await InstallThroughService("100");
        var store = new UpscalerStateStore(StatePath);
        var stored = store.Install("100")!;
        stored.Install.AddedArgs = new[] { "-dx12" };
        store.SetInstall("100", stored.Install, stored.InstalledAt);
        var steam = new FakeLaunchOptions("-dx12") { Available = false };
        var service = Service(launchOptions: steam);

        await service.HandleAsync(UpscalersRequest.Uninstall("100", true), CancellationToken.None);
        await RunDeferredAsync();

        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);
        Assert.Equal("-dx12", steam.Value);
        Assert.Contains(new UpscalerStateStore(StatePath).Actions("100"), action => action.Error == "launch_args_kept");
        Assert.Equal(new[] { "-dx12" }, new UpscalerStateStore(StatePath).StrandedArgs("100"));

        // Steam comes back: the next look at a game takes them out.
        steam.Available = true;
        var later = Service(launchOptions: steam);
        await later.HandleAsync(UpscalersRequest.Game("100"), CancellationToken.None);
        var deadline = DateTime.UtcNow.AddSeconds(5);
        while (new UpscalerStateStore(StatePath).StrandedArgs("100").Count > 0 && DateTime.UtcNow < deadline)
        {
            await Task.Delay(50);
        }

        Assert.Equal("", steam.Value);
        Assert.Empty(new UpscalerStateStore(StatePath).StrandedArgs("100"));
    }

    [Fact]
    public async Task AReinstallThatFailsOnceTheOldOneIsOutForgetsItAndKeepsItsLaunchArguments()
    {
        var game = AddGame("100", "Plain");
        await InstallThroughService("100");
        var store = new UpscalerStateStore(StatePath);
        var stored = store.Install("100")!;
        stored.Install.AddedArgs = new[] { "-dx12" };
        store.SetInstall("100", stored.Install, stored.InstalledAt);
        File.WriteAllText(Path.Combine(Target(game), "FRAMEGEN_PATCH"), "another tool");
        var service = Service(prepare: PrepareCache);

        await service.HandleAsync(UpscalersRequest.Install("100", "fsr-3.1", "quality", null, true), CancellationToken.None);
        await RunDeferredAsync();

        Assert.Equal(("foreign", UpscalerJobStates.Error), (service.Job!.Error, service.Job.State));
        var after = new UpscalerStateStore(StatePath);
        Assert.Null(after.Install("100"));
        Assert.Equal(new[] { "-dx12" }, after.StrandedArgs("100"));
    }

    [Fact]
    public async Task ReinstallAndConfigureKeepTheGamesOptiScalerRelease()
    {
        var game = AddGame("100", "Plain");
        var nightly = Data.Catalog.Archives["optiscaler_beta"];
        var service = Service(prepare: () =>
        {
            PrepareCache();
            PrepareCache(nightly);
        });
        var request = UpscalersRequest.Install("100", "fsr-3.1", null, null, true, optiScalerRelease: "nightly");
        Assert.Equal(UpscalersResponseStatus.Ok, (await Send(service, request)).Status);
        await RunDeferredAsync();
        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);

        var configure = await Send(service, UpscalersRequest.Configure("100", "balanced", null, false, null, null, true));
        Assert.Equal("nightly", configure.Options!.OptiScalerRelease);
        await Send(service, UpscalersRequest.Install("100", "fsr-3.1", null, null, true));
        await RunDeferredAsync();
        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);
        var receipt = PanelInstallRecord.Read(Target(game))!.Install;
        Assert.Equal((nightly, "nightly"), (receipt.Archive, receipt.Options.OptiScalerRelease));
        Assert.Equal("nightly", (await Send(service, UpscalersRequest.Game("100"))).Game!.Install!.OptiScalerRelease);

        await Send(service, UpscalersRequest.Install("100", "fsr-3.1", null, null, true, optiScalerRelease: "recommended"));
        await RunDeferredAsync();
        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);
        receipt = PanelInstallRecord.Read(Target(game))!.Install;
        Assert.Equal((Data.Catalog.Archives["optiscaler"], "recommended"), (receipt.Archive, receipt.Options.OptiScalerRelease));
    }

    [Fact]
    public async Task SwitchingFromStableUsesTheNewBuildsRecommendedArchive()
    {
        var game = AddGame("100", "Plain");
        var nightly = Data.Catalog.Archives["optiscaler_beta"];
        var service = Service(prepare: () =>
        {
            PrepareCache();
            PrepareCache(nightly);
        });
        var stable = UpscalersRequest.Install("100", "fsr-3.1", null, null, true, optiScalerRelease: "stable");
        Assert.Equal(UpscalersResponseStatus.Ok, (await Send(service, stable)).Status);
        await RunDeferredAsync();
        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);

        var upgraded = UpscalersRequest.Install("100", "fsr-4.1.2-beta", null, null, true);
        Assert.Equal(UpscalersResponseStatus.Ok, (await Send(service, upgraded)).Status);
        await RunDeferredAsync();

        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);
        var install = PanelInstallRecord.Read(Target(game))!.Install;
        Assert.Equal(("fsr-4.1.2-beta", nightly, "recommended"), (install.Build, install.Archive, install.Options.OptiScalerRelease));
    }

    [Fact]
    public async Task OldNightlyChoiceDoesNotAllowAnAddonOnAnIncompatibleBuild()
    {
        AddGame("100", "Plain");
        var nightly = Data.Catalog.Archives["optiscaler_beta"];
        var service = Service(prepare: () => PrepareCache(nightly));
        var request = UpscalersRequest.Install("100", "fsr-3.1", null, null, true, optiScalerRelease: "nightly");
        Assert.Equal(UpscalersResponseStatus.Ok, (await Send(service, request)).Status);
        await RunDeferredAsync();
        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);

        var addon = UpscalersRequest.Install("100", "fsr-3.1", null, null, true, frameGen: true, frameGenRoute: "anr");
        var reply = await Send(service, addon);

        Assert.Equal((UpscalersResponseStatus.Rejected, "anr_build"), (reply.Status, reply.ErrorCode));
        Assert.Empty(deferred);
    }

    [Fact]
    public async Task ARefusedRequestNeverLeavesAJobRunning()
    {
        AddGame("100", "Plain");
        var service = Service(prepare: PrepareCache, gpu: new GpuFamilyResult("nvidia", "name"));

        var refused = await service.HandleAsync(UpscalersRequest.Install("100", "fsr-4.1.2-beta", null, null, true, frameGen: true, frameGenRoute: "anr"), CancellationToken.None);
        var next = await service.HandleAsync(UpscalersRequest.Install("100", "fsr-3.1", null, null, true), CancellationToken.None);
        await RunDeferredAsync();

        Assert.Equal("anr_build", refused.ErrorCode);
        Assert.Equal(UpscalersResponseStatus.Ok, next.Status);
        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);
    }

    [Fact]
    public async Task ADllInstallWhoseStateWasLostIsStillPanelsAndComesOut()
    {
        var game = AddGame("100", "Plain");
        var before = Snapshot(game);
        var service = Service(prepare: PrepareDllCache);
        await service.HandleAsync(UpscalersRequest.Install("100", "fsr-4.1.2-dll", null, null, true), CancellationToken.None);
        await RunDeferredAsync();
        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);
        File.Delete(StatePath);

        var fresh = Service();
        var detail = (await fresh.HandleAsync(UpscalersRequest.Game("100"), CancellationToken.None)).Game!;
        Assert.Equal("fsr-4.1.2-dll", detail.Install!.Build);
        await fresh.HandleAsync(UpscalersRequest.Uninstall("100", true), CancellationToken.None);
        await RunDeferredAsync();

        Assert.Equal(UpscalerJobStates.Done, fresh.Job!.State);
        Assert.Equal(before, Snapshot(game));
    }

    [Fact]
    public async Task AnAntiCheatGameNeedsTheConfirmationAndTheInstallRecordsIt()
    {
        var game = AddGame("100", "Protected");
        Write(game, "EasyAntiCheat/EasyAntiCheat_EOS.exe", "eac");
        Assert.True((await Service().HandleAsync(UpscalersRequest.Game("100"), CancellationToken.None)).Game!.AntiCheat);
        var service = Service(prepare: PrepareCache);

        await service.HandleAsync(UpscalersRequest.Install("100", "fsr-3.1", null, null, true), CancellationToken.None);
        await RunDeferredAsync();
        Assert.Equal(("anti_cheat", UpscalerJobStates.Error), (service.Job!.Error, service.Job.State));
        Assert.Null(new UpscalerStateStore(StatePath).Install("100"));
        Assert.False(File.Exists(Path.Combine(Target(game), "dxgi.dll")));

        await service.HandleAsync(UpscalersRequest.Install("100", "fsr-3.1", null, null, true, confirmAntiCheat: true), CancellationToken.None);
        await RunDeferredAsync();
        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);
        Assert.True(File.Exists(Path.Combine(Target(game), "dxgi.dll")));
        Assert.True(new UpscalerStateStore(StatePath).Install("100")!.Install.AntiCheatAccepted);
        Assert.True((await service.HandleAsync(UpscalersRequest.Game("100"), CancellationToken.None)).Game!.Install!.AntiCheatAccepted);
    }

    [Fact]
    public async Task ARecipeThatFlagsAntiCheatNeedsTheConfirmationWithoutAnyProtectionFolder()
    {
        var game = AddGame("2344520", "Diablo IV");
        Write(Target(game), "Diablo IV.exe", "exe");
        Assert.True((await Service().HandleAsync(UpscalersRequest.Game("2344520"), CancellationToken.None)).Game!.AntiCheat);
        var service = Service(prepare: () => PrepareCache(Data.Catalog.Archives["optiscaler_signed"]));

        await service.HandleAsync(UpscalersRequest.Install("2344520", "fsr-3.1", null, null, true), CancellationToken.None);
        await RunDeferredAsync();
        Assert.Equal(("anti_cheat", UpscalerJobStates.Error), (service.Job!.Error, service.Job.State));
        Assert.Null(new UpscalerStateStore(StatePath).Install("2344520"));

        await service.HandleAsync(UpscalersRequest.Install("2344520", "fsr-3.1", null, null, true, confirmAntiCheat: true), CancellationToken.None);
        await RunDeferredAsync();
        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);
        var installed = new UpscalerStateStore(StatePath).Install("2344520")!.Install;
        Assert.True(installed.AntiCheatAccepted);
        Assert.Equal("optiscaler-0.9.4", installed.Archive);
    }

    private string AddEldenRing()
    {
        var game = AddGame("1245620", "ELDEN RING");
        Write(Target(game), "eldenring.exe", "exe");
        Write(Target(game), "start_protected_game.exe", "launcher");
        return game;
    }

    [Fact]
    public async Task AModWithTheRecipesLaunchExeSwapsTheGameExeInSteamAndUninstallTakesItOut()
    {
        var game = AddEldenRing();
        var steam = new FakeLaunchOptions("-novid");
        var service = Service(prepare: PrepareCache, launchOptions: steam);
        await Send(service, UpscalersRequest.AddMod("1245620", ModZip(Downloads), null, true));

        Assert.True((await Send(service, UpscalersRequest.Game("1245620"))).Game!.AntiCheat);
        await Send(service, UpscalersRequest.Install("1245620", "fsr-3.1", null, null, true, confirmAntiCheat: true));
        await RunDeferredAsync();

        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);
        var wrapper = "\"" + Path.Combine(Target(game), "eldenring.exe") + "\"";
        Assert.Equal(wrapper + " %command% -novid", steam.Value);
        var stored = new UpscalerStateStore(StatePath).Install("1245620")!.Install;
        Assert.Equal(new[] { wrapper }, stored.Wrappers);
        Assert.Equal(new[] { wrapper }, stored.AddedArgs);
        Assert.Null((await Send(service, UpscalersRequest.Game("1245620"))).Game!.Install!.MissingArgs);

        await Send(service, UpscalersRequest.Uninstall("1245620", true));
        await RunDeferredAsync();

        Assert.Equal("%command% -novid", steam.Value);
    }

    private async Task<(string Old, string Moved)> MoveEldenRingToAnotherLibrary(FakeLaunchOptions steam)
    {
        var game = AddEldenRing();
        var service = Service(prepare: PrepareCache, launchOptions: steam);
        await Send(service, UpscalersRequest.AddMod("1245620", ModZip(Downloads), null, true));
        await Send(service, UpscalersRequest.Install("1245620", "fsr-3.1", null, null, true, confirmAntiCheat: true));
        await RunDeferredAsync();
        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);

        var second = Path.Combine(root, "steam2");
        Directory.CreateDirectory(second);
        Directory.Move(Path.Combine(library, "steamapps"), Path.Combine(second, "steamapps"));
        library = second;
        Directory.Delete(Path.Combine(root, "cache"), true);
        return ("\"" + Path.Combine(Target(game), "eldenring.exe") + "\"",
            "\"" + Path.Combine(second, "steamapps", "common", "ELDEN RING", "Binaries", "Win64", "eldenring.exe") + "\"");
    }

    [Fact]
    public async Task TheLaunchWrapperFollowsTheGameToAnotherLibrary()
    {
        var steam = new FakeLaunchOptions("-novid");
        var (old, moved) = await MoveEldenRingToAnotherLibrary(steam);
        Assert.Equal(old + " %command% -novid", steam.Value);

        var service = Service(launchOptions: steam);
        await Send(service, UpscalersRequest.Install("1245620", "fsr-3.1", null, null, true, confirmAntiCheat: true));
        await RunDeferredAsync();

        Assert.Equal(moved + " %command% -novid", steam.Value);
        var stored = new UpscalerStateStore(StatePath).Install("1245620")!.Install;
        Assert.Equal(new[] { moved }, stored.Wrappers);
        Assert.Equal(new[] { moved }, stored.AddedArgs);
        Assert.Null((await Send(service, UpscalersRequest.Game("1245620"))).Game!.Install!.MissingArgs);
    }

    [Fact]
    public async Task AWrapperTheUserTookOutOfSteamIsNotWrittenBackWhenTheGameMovesAndShowsAsMissing()
    {
        var steam = new FakeLaunchOptions("-novid");
        var (_, moved) = await MoveEldenRingToAnotherLibrary(steam);
        await steam.WriteAsync(1245620, "-novid", false, CancellationToken.None);

        var service = Service(launchOptions: steam);
        await Send(service, UpscalersRequest.Install("1245620", "fsr-3.1", null, null, true, confirmAntiCheat: true));
        await RunDeferredAsync();

        Assert.Equal("-novid", steam.Value);
        var stored = new UpscalerStateStore(StatePath).Install("1245620")!.Install;
        Assert.Equal(new[] { moved }, stored.Wrappers);
        Assert.Empty(stored.AddedArgs);
        Assert.Equal(new[] { moved }, (await Send(service, UpscalersRequest.Game("1245620"))).Game!.Install!.MissingArgs);
    }

    [Fact]
    public async Task WithoutTheModNothingIsAddedToTheLaunchOptions()
    {
        AddEldenRing();
        var steam = new FakeLaunchOptions("-novid");
        var service = Service(prepare: PrepareCache, launchOptions: steam);

        await Send(service, UpscalersRequest.Install("1245620", "fsr-3.1", null, null, true, confirmAntiCheat: true));
        await RunDeferredAsync();

        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);
        Assert.Equal("-novid", steam.Value);
        Assert.Empty(new UpscalerStateStore(StatePath).Install("1245620")!.Install.Wrappers);
    }

    [Fact]
    public async Task TheSwapIsReportedMissingWhenSteamCannotBeReachedAndWithoutTheLauncherNothingIsAdded()
    {
        var game = AddEldenRing();
        var steam = new FakeLaunchOptions("") { Available = false };
        var service = Service(prepare: PrepareCache, launchOptions: steam);
        await Send(service, UpscalersRequest.AddMod("1245620", ModZip(Downloads), null, true));

        await Send(service, UpscalersRequest.Install("1245620", "fsr-3.1", null, null, true, confirmAntiCheat: true));
        await RunDeferredAsync();

        var wrapper = "\"" + Path.Combine(Target(game), "eldenring.exe") + "\"";
        Assert.Equal(new[] { wrapper }, (await Send(service, UpscalersRequest.Game("1245620"))).Game!.Install!.MissingArgs);
        Assert.Equal("", steam.Value);

        await Send(service, UpscalersRequest.Uninstall("1245620", true));
        await RunDeferredAsync();
        File.Delete(Path.Combine(Target(game), "start_protected_game.exe"));
        steam.Available = true;
        await Send(service, UpscalersRequest.Install("1245620", "fsr-3.1", null, null, true));
        await RunDeferredAsync();

        Assert.Equal("", steam.Value);
        Assert.Empty(new UpscalerStateStore(StatePath).Install("1245620")!.Install.Wrappers);
    }

    [Fact]
    public async Task TheConfirmationIsNotRecordedForAGameWithoutAntiCheat()
    {
        AddGame("100", "Plain");
        var service = Service(prepare: PrepareCache);

        await service.HandleAsync(UpscalersRequest.Install("100", "fsr-3.1", null, null, true, confirmAntiCheat: true), CancellationToken.None);
        await RunDeferredAsync();

        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);
        Assert.False(new UpscalerStateStore(StatePath).Install("100")!.Install.AntiCheatAccepted);
        Assert.Null((await service.HandleAsync(UpscalersRequest.Game("100"), CancellationToken.None)).Game!.Install!.AntiCheatAccepted);
    }

    private void PrepareDllCache()
    {
        var cache = new AssetCache(Path.Combine(root, "cache"), "tar", new NoNetwork(), _ => long.MaxValue, new[] { TimeSpan.Zero });
        foreach (var asset in UpscalerPlanner.BuildAssets(Data.Catalog, Data.Catalog.Build("fsr-4.1.2-dll")!))
        {
            var path = asset.Member is null ? cache.FilePath(asset) : cache.MemberPath(asset);
            Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            File.WriteAllText(path, asset.Id);
        }
    }

    [Fact]
    public async Task TheGamePageKeepsAHistoryThatTheLogSettles()
    {
        var game = AddGame("100", "Plain");
        await InstallThroughService("100");
        var service = Service();
        var first = (await service.HandleAsync(UpscalersRequest.Game("100"), CancellationToken.None)).Game!;
        File.WriteAllText(Path.Combine(Target(game), "OptiScaler.log"),
            "[13:19:00.245658] [W] OptiScaler v0.9.4-final (7534ad0) loaded\n" +
            "[13:21:05.132848] [I] NVSDK_NGX_D3D12_CreateFeature Creating new fsr31 upscaler\n");

        var second = (await service.HandleAsync(UpscalersRequest.Game("100"), CancellationToken.None)).Game!;

        Assert.Equal(("fsr-3.1", "pending"), (first.History!.Single().Build, first.History!.Single().Result));
        Assert.Equal("active", second.Install!.Verdict);
        Assert.Equal("active", second.History!.Single().Result);
        Assert.Equal("active", new UpscalerStateStore(StatePath).History("100").Single().Result);
    }

    private const string ImageIni = "[Upscalers]\r\nDx12Upscaler=auto\r\n\r\n[Log]\r\nLogLevel=0\r\n\r\n[CAS]\r\nEnabled=auto\r\nMotionSharpnessEnabled=auto\r\n\r\n" +
        "[Sharpness]\r\nOverrideSharpness=false\r\nSharpness=0.30\r\n";
    private const string TweaksIni = "\r\n[Tweaks]\r\n; Overlay position\r\n; a, b, c - Default (auto) is a\r\nPosition=a\r\nScale=1.0\r\n";

    private static string IniPath(string game) => Path.Combine(Target(game), "OptiScaler.ini");

    private static string IniValue(string game, string key) => IniText.Read(File.ReadAllText(IniPath(game)), key) ?? "";

    private void Edit(string appId, Action<InstalledUpscaler> change)
    {
        var edited = new UpscalerStateStore(StatePath);
        var stored = edited.Install(appId)!;
        change(stored.Install);
        edited.SetInstall(appId, stored.Install, stored.InstalledAt);
    }

    private static Task<UpscalersResponse> Send(UpscalerService service, UpscalersRequest request) => service.HandleAsync(request, CancellationToken.None);

    [Fact]
    public async Task ConfigureRewritesTheQualityKeysAndSavesTheOptions()
    {
        var game = AddGame("100", "Plain");
        await InstallThroughService("100");
        var service = Service();

        var refused = await Send(service, UpscalersRequest.Configure("100", "quality", "soft", false, null, null, false));
        var response = await Send(service, UpscalersRequest.Configure("100", "quality", "soft", false, null, null, true));

        Assert.Equal((UpscalersResponseStatus.Rejected, "experimental_required"), (refused.Status, refused.ErrorCode));
        Assert.Equal(UpscalersResponseStatus.Ok, response.Status);
        Assert.Equal(("quality", "soft", "off"), (response.Options!.Quality, response.Options.Sharpness, response.Options.FrameGen));
        Assert.Equal(("true", "1.50", "1.50"), (IniValue(game, "QualityOverrides.QualityRatioOverrideEnabled"), IniValue(game, "QualityOverrides.QualityRatioQuality"), IniValue(game, "QualityOverrides.QualityRatioDLAA")));
        Assert.Equal(("true", "0.30"), (IniValue(game, "Sharpness.OverrideSharpness"), IniValue(game, "Sharpness.Sharpness")));
        var saved = new UpscalerStateStore(StatePath).Install("100")!.Install.Options;
        Assert.Equal(("quality", "soft"), (saved.Quality, saved.Sharpness));
    }

    [Fact]
    public async Task OperationsRecoverTheInstallAfterPanelDataIsWiped()
    {
        var game = AddGame("100", "Plain");
        await InstallThroughService("100");
        File.Delete(StatePath);

        var verify = await Send(Service(), UpscalersRequest.Verify("100"));
        File.Delete(StatePath);
        var configure = await Send(Service(), UpscalersRequest.Configure("100", "performance", null, false, null, null, true));

        Assert.Equal(UpscalersResponseStatus.Ok, verify.Status);
        Assert.Equal(UpscalersResponseStatus.Ok, configure.Status);
        Assert.Equal("2.00", IniValue(game, "QualityOverrides.QualityRatioQuality"));
    }

    [Fact]
    public async Task AChosenExeOutsideTheGameInItsRecordIsIgnored()
    {
        var game = AddGame("100", "Plain");
        await InstallThroughService("100");
        var stored = new UpscalerStateStore(StatePath).Install("100")!;
        PanelInstallRecord.Write(stored.Install.Target, stored, exeOverride: "../../Other/evil.exe");
        File.Delete(StatePath);

        await Send(Service(), UpscalersRequest.Verify("100"));

        Assert.Null(new UpscalerStateStore(StatePath).Exe("100"));
    }

    [Fact]
    public async Task TheChosenExeSurvivesPanelDataBeingWiped()
    {
        AddGame("100", "Plain");
        await InstallThroughService("100");
        var exe = new UpscalerStateStore(StatePath).Install("100")!.Install.Exe!;
        Assert.Equal(UpscalersResponseStatus.Ok, (await Send(Service(), UpscalersRequest.SetExe("100", exe, true))).Status);
        File.Delete(StatePath);

        await Send(Service(), UpscalersRequest.Verify("100"));

        Assert.Equal(exe, new UpscalerStateStore(StatePath).Exe("100"));
    }

    [Fact]
    public async Task AReadOnlyIniIsRewrittenAndStaysReadOnly()
    {
        var game = AddGame("100", "Plain");
        await InstallThroughService("100");
        File.SetAttributes(IniPath(game), File.GetAttributes(IniPath(game)) | FileAttributes.ReadOnly);
        try
        {
            var response = await Send(Service(), UpscalersRequest.Configure("100", "performance", null, false, null, null, true));

            Assert.Equal(UpscalersResponseStatus.Ok, response.Status);
            Assert.Equal("2.00", IniValue(game, "QualityOverrides.QualityRatioQuality"));
            Assert.True((File.GetAttributes(IniPath(game)) & FileAttributes.ReadOnly) != 0);
        }
        finally
        {
            File.SetAttributes(IniPath(game), File.GetAttributes(IniPath(game)) & ~FileAttributes.ReadOnly);
        }
    }

    [Fact]
    public async Task ConfigureWithOnlyFrameGenOffTouchesNothingElse()
    {
        var game = AddGame("100", "Plain");
        await InstallThroughService("100");
        Edit("100", install => install.Options = new UpscalerChoice { Quality = install.Options.Quality, FrameGen = true });
        File.WriteAllText(IniPath(game), IniText.Apply(File.ReadAllText(IniPath(game)),
            new[] { new KeyValuePair<string, string>("FrameGen.Enabled", "true"), new KeyValuePair<string, string>("FrameGen.FGInput", "fsrfg") }));
        var quality = IniValue(game, "QualityOverrides.QualityRatioQuality");

        var response = await Send(Service(), UpscalersRequest.Configure("100", "performance", null, false, null, null, true));

        Assert.Equal(UpscalersResponseStatus.Ok, response.Status);
        Assert.Equal("off", response.Options!.FrameGen);
        Assert.Equal(("false", "nofg", "nofg"), (IniValue(game, "FrameGen.Enabled"), IniValue(game, "FrameGen.FGInput"), IniValue(game, "FrameGen.FGOutput")));
        Assert.Equal(quality, IniValue(game, "QualityOverrides.QualityRatioQuality"));
        Assert.False(new UpscalerStateStore(StatePath).Install("100")!.Install.Options.FrameGen);
    }

    [Fact]
    public async Task WhileTheGameRunsAQualityChangeIsSavedForTheNextStartAndAFrameGenChangeIsRefused()
    {
        var game = AddGame("100", "Plain");
        await InstallThroughService("100");
        running.Add(Path.Combine(game, "Binaries", "Win64", "Game.exe"));
        var service = Service();

        var quality = await Send(service, UpscalersRequest.Configure("100", "balanced", null, false, null, null, true));
        var frameGen = await Send(service, UpscalersRequest.Configure("100", "balanced", null, true, "game", null, true));

        Assert.Equal(UpscalersResponseStatus.Ok, quality.Status);
        Assert.Equal(("balanced", false), (quality.Options!.Quality, quality.Options.Live));
        Assert.Equal("1.70", IniValue(game, "QualityOverrides.QualityRatioQuality"));
        Assert.Equal((UpscalersResponseStatus.Rejected, "running"), (frameGen.Status, frameGen.ErrorCode));
        Assert.Equal("balanced", new UpscalerStateStore(StatePath).Install("100")!.Install.Options.Quality);
        Assert.False(new UpscalerStateStore(StatePath).Install("100")!.Install.Options.FrameGen);
    }

    [Fact]
    public async Task ConfigureRefusesADllInstallAndAGameWithoutOne()
    {
        AddGame("100", "Plain");
        await InstallThroughService("100");
        Edit("100", install => install.Engine = "dll");
        var service = Service();
        var dll = await Send(service, UpscalersRequest.Configure("100", "balanced", null, false, null, null, true));
        Assert.Equal((UpscalersResponseStatus.Rejected, "dll_no_options"), (dll.Status, dll.ErrorCode));
        var none = await Send(service, UpscalersRequest.Configure("999", "balanced", null, false, null, null, true));
        Assert.Equal("not_patched", none.ErrorCode);
    }

    [Fact]
    public async Task AHandEditIsWrittenRecordedAndKeptButPanelsOwnKeysAndBadValuesAreRefused()
    {
        var game = AddGame("100", "Plain");
        await InstallThroughService("100");
        File.AppendAllText(IniPath(game), TweaksIni);
        var service = Service();

        var logLevel = IniValue(game, "Log.LogLevel");
        var edit = await Send(service, UpscalersRequest.SetIni("100", "Tweaks.Scale", "1.5", true));
        var bare = await Send(service, UpscalersRequest.SetIni("100", "Position", "b", true));
        var managed = await Send(service, UpscalersRequest.SetIni("100", "Log.LogLevel", "3", true));
        var unknown = await Send(service, UpscalersRequest.SetIni("100", "Tweaks.Nope", "1", true));
        var outside = await Send(service, UpscalersRequest.SetIni("100", "Tweaks.Position", "z", true));
        var noFlag = await Send(service, UpscalersRequest.SetIni("100", "Tweaks.Scale", "2.0", false));

        Assert.Equal(("Tweaks.Scale", "1.5"), (edit.IniEdit!.Key, edit.IniEdit.Value));
        Assert.Equal(("Tweaks.Position", "b"), (bare.IniEdit!.Key, bare.IniEdit.Value));
        Assert.Equal(("1.5", "b"), (IniValue(game, "Tweaks.Scale"), IniValue(game, "Tweaks.Position")));
        Assert.Equal(new[] { "ini_managed", "ini_key", "ini_value", "experimental_required" }, new[] { managed.ErrorCode, unknown.ErrorCode, outside.ErrorCode, noFlag.ErrorCode });
        Assert.Equal(logLevel, IniValue(game, "Log.LogLevel"));
        var edited = new UpscalerStateStore(StatePath).Install("100")!.Install.Edited;
        Assert.Equal(new[] { "Tweaks.Scale=1.5", "Tweaks.Position=b" }, edited.Select(pair => pair.Key + "=" + pair.Value));
        var schema = (await Send(service, UpscalersRequest.Ini("100"))).Ini!;
        Assert.Contains(schema.SelectMany(section => section.Keys), key => key.Key == "Dx12Upscaler" && key.Managed);
        Assert.Contains(schema.SelectMany(section => section.Keys), key => key.Key == "Scale" && !key.Managed);
    }

    [Fact]
    public async Task AReinstallKeepsTheHandEdit()
    {
        var game = AddGame("100", "Plain");
        await InstallThroughService("100");
        File.AppendAllText(IniPath(game), TweaksIni);
        Assert.Equal(UpscalersResponseStatus.Ok, (await Send(Service(), UpscalersRequest.SetIni("100", "Tweaks.Scale", "1.5", true))).Status);

        await InstallThroughService("100");

        Assert.Equal("1.5", IniValue(game, "Tweaks.Scale"));
        Assert.Equal("Tweaks.Scale", Assert.Single(new UpscalerStateStore(StatePath).Install("100")!.Install.Edited).Key);
    }

    [Fact]
    public async Task ImageSettingsCanBePutBackAndTheQualityPickerKeepsThem()
    {
        var game = AddGame("100", "Plain");
        await InstallThroughService("100");
        File.WriteAllText(IniPath(game), ImageIni);
        var service = Service();

        var initial = (await Send(service, UpscalersRequest.Image("100"))).Image!;
        var set = await Send(service, UpscalersRequest.SetImage("100", true, 0.5, null, true));

        Assert.Equal((true, false), (initial.Supported, initial.Managed));
        Assert.Equal(UpscalersResponseStatus.Ok, set.Status);
        Assert.Equal((true, true, 0.5, true), (set.Image!.Supported, set.Image.Sharpness!.Enabled, set.Image.Sharpness.Value, set.Image.Managed));
        Assert.Equal(("true", "true", "0.50"), (IniValue(game, "CAS.Enabled"), IniValue(game, "Sharpness.OverrideSharpness"), IniValue(game, "Sharpness.Sharpness")));
        Assert.Contains("Sharpness.Sharpness", new UpscalerStateStore(StatePath).Install("100")!.Install.ImageOverrides.Select(pair => pair.Key));

        var configured = await Send(service, UpscalersRequest.Configure("100", "balanced", "high", false, null, null, true));

        Assert.Equal(UpscalersResponseStatus.Ok, configured.Status);
        Assert.Equal("1.70", IniValue(game, "QualityOverrides.QualityRatioQuality"));
        Assert.Equal(("true", "true", "0.50"), (IniValue(game, "CAS.Enabled"), IniValue(game, "Sharpness.OverrideSharpness"), IniValue(game, "Sharpness.Sharpness")));

        var restored = await Send(service, UpscalersRequest.RestoreImage("100", true));

        Assert.Equal(UpscalersResponseStatus.Ok, restored.Status);
        Assert.False(restored.Image!.Managed);
        Assert.Equal(("auto", "false", "0.30"), (IniValue(game, "CAS.Enabled"), IniValue(game, "Sharpness.OverrideSharpness"), IniValue(game, "Sharpness.Sharpness")));
        Assert.Null(new UpscalerStateStore(StatePath).ImageReceipt("100"));
        Assert.Empty(new UpscalerStateStore(StatePath).Install("100")!.Install.ImageOverrides);
        var again = await Send(service, UpscalersRequest.RestoreImage("100", true));
        Assert.Equal("image_settings_changed", again.ErrorCode);
    }

    private sealed class FakeLaunchOptions : ISteamLaunchOptions
    {
        public FakeLaunchOptions(string value) => Value = value;

        public string Value { get; private set; }

        public bool Unconfirmed { get; set; }

        public bool Available { get; set; } = true;

        public Task<SteamLaunchOptionsResult> ReadAsync(long appId, CancellationToken cancellationToken) =>
            Task.FromResult(Available
                ? new SteamLaunchOptionsResult(SteamLaunchOptionsOutcome.Read, Value)
                : new SteamLaunchOptionsResult(SteamLaunchOptionsOutcome.SteamUnavailable));

        public Task<SteamLaunchOptionsResult> WriteAsync(long appId, string value, bool isNonSteamShortcut, CancellationToken cancellationToken)
        {
            Value = value;
            if (Unconfirmed) return Task.FromResult(new SteamLaunchOptionsResult(SteamLaunchOptionsOutcome.Failed, Reason: "unconfirmed"));
            return Task.FromResult(new SteamLaunchOptionsResult(SteamLaunchOptionsOutcome.Written, value));
        }
    }

    private async Task InstallThroughService(string appId)
    {
        var service = Service(prepare: PrepareCache);
        await service.HandleAsync(UpscalersRequest.Install(appId, "fsr-3.1", "performance", null, true), CancellationToken.None);
        await RunDeferredAsync();
        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);
    }

    [Fact]
    public async Task APanelReinstallStillKnowsWhatItInstalledFromTheRecordBesideTheManifest()
    {
        var game = AddGame("100", "Plain");
        await InstallThroughService("100");
        var record = Path.Combine(Target(game), ".pdc-upscaler", "panel-install.json");
        Assert.True(File.Exists(record));
        Assert.DoesNotContain("panel-install", File.ReadAllText(Path.Combine(Target(game), ".pdc-upscaler", "manifest.json")));
        File.Delete(StatePath);
        var service = Service();

        var overview = (await service.HandleAsync(UpscalersRequest.Overview(), CancellationToken.None)).Overview!;

        var row = overview.Games.Single();
        Assert.Equal((UpscalerGameStates.Installed, "fsr-3.1"), (row.State, row.Build));
        Assert.Equal("fsr-3.1", new UpscalerStateStore(StatePath).Install("100")!.Install.Build);
        var detail = (await service.HandleAsync(UpscalersRequest.Game("100"), CancellationToken.None)).Game!;
        Assert.Equal(("fsr-3.1", "performance"), (detail.Install!.Build, detail.Install.Quality));

        await service.HandleAsync(UpscalersRequest.Uninstall("100", true), CancellationToken.None);
        await RunDeferredAsync();
        Assert.False(File.Exists(record));
        Assert.False(Directory.Exists(Path.Combine(Target(game), ".pdc-upscaler")));
    }

    [Fact]
    public async Task ARecordForAnotherFolderIsIgnoredAndTheInstallIsReportedAsPanelsWithAnUnknownBuild()
    {
        var game = AddGame("100", "Plain");
        await InstallThroughService("100");
        var record = Path.Combine(Target(game), ".pdc-upscaler", "panel-install.json");
        File.WriteAllText(record, File.ReadAllText(record).Replace("Plain", "Elsewhere"));
        File.Delete(StatePath);
        var service = Service();

        var row = (await service.HandleAsync(UpscalersRequest.Overview(), CancellationToken.None)).Overview!.Games.Single();

        Assert.Equal(UpscalerGameStates.PanelUnknown, row.State);
        Assert.Null(new UpscalerStateStore(StatePath).Install("100"));
    }

    [Fact]
    public async Task AnOldManifestWithoutARecordIsPanelsAndUninstallRestoresTheFolderFromTheManifestAlone()
    {
        var game = AddGame("100", "Plain");
        var before = Snapshot(game);
        await InstallThroughService("100");
        File.Delete(Path.Combine(Target(game), ".pdc-upscaler", "panel-install.json"));
        File.Delete(StatePath);
        var service = Service();

        var row = (await service.HandleAsync(UpscalersRequest.Overview(), CancellationToken.None)).Overview!.Games.Single();
        var detail = (await service.HandleAsync(UpscalersRequest.Game("100"), CancellationToken.None)).Game!;

        Assert.Equal(UpscalerGameStates.PanelUnknown, row.State);
        Assert.Equal(("", UpscalerGameStates.Installed), (detail.Install!.Build, detail.Install.Status));
        var removed = await service.HandleAsync(UpscalersRequest.Uninstall("100", true), CancellationToken.None);
        Assert.Equal(UpscalersResponseStatus.Ok, removed.Status);
        await RunDeferredAsync();
        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);
        Assert.Equal(before, Snapshot(game));
    }

    [Fact]
    public async Task AnIncompleteManifestIsNeverAdopted()
    {
        var game = AddGame("100", "Plain");
        Write(Target(game), ".pdc-upscaler/manifest.json", "{\"files\": {}, \"backups\": [], \"dirs\": [], \"configuration\": {}, \"owned\": [], \"incomplete\": true}");

        var row = (await Service().HandleAsync(UpscalersRequest.Overview(), CancellationToken.None)).Overview!.Games.Single();

        Assert.Equal(UpscalerGameStates.None, row.State);
    }

    [Theory]
    [InlineData("library_600x900_spanish.jpg", "header_spanish.jpg", "library_hero.jpg", "library_600x900_spanish.jpg")]
    [InlineData("header.jpg", "library_600x900_spanish.jpg", "library_600x900.jpg", "library_600x900.jpg")]
    [InlineData("header_spanish.jpg", "library_capsule_french.png", "library_hero.jpg", "library_capsule_french.png")]
    [InlineData("header_spanish.jpg", "logo_spanish.png", "library_hero.jpg", "header_spanish.jpg")]
    public async Task ALocalizedCoverIsFoundByPatternAndThePortraitWins(string first, string second, string third, string expected)
    {
        AddGame("100", "Plain");
        var folder = Path.Combine(library, "appcache", "librarycache", "100");
        foreach (var name in new[] { first, second, third })
        {
            Write(folder, name, name);
        }

        var cover = await Service(scaleCover: (source, _) => new ScaledCover(source, UpscalerCover.Jpeg))
            .HandleAsync(UpscalersRequest.Cover("100"), CancellationToken.None);

        Assert.Equal(expected, Encoding.UTF8.GetString(Convert.FromBase64String(cover.Cover!.Data)));
    }

    [Fact]
    public async Task ALocalizedCoverInsideAHashedSubfolderIsFoundButNeverThroughALink()
    {
        AddGame("100", "Plain");
        var folder = Path.Combine(library, "appcache", "librarycache", "100");
        Write(Path.Combine(folder, "0123abcd"), "library_600x900_latam.jpg", "hashed");
        Write(folder, "library_hero.jpg", "hero");
        var service = Service(scaleCover: (source, _) => new ScaledCover(source, UpscalerCover.Jpeg));

        var found = await service.HandleAsync(UpscalersRequest.Cover("100"), CancellationToken.None);

        Assert.Equal("hashed", Encoding.UTF8.GetString(Convert.FromBase64String(found.Cover!.Data)));
        Assert.Null(CoverFiles.Find(new LinkedFolder(PhysicalFileSystem.Instance, folder), new[] { library }, "100"));
    }

    private sealed class LinkedFolder : IReadOnlyFileSystem
    {
        private readonly IReadOnlyFileSystem inner;
        private readonly string link;

        public LinkedFolder(IReadOnlyFileSystem inner, string link)
        {
            this.inner = inner;
            this.link = link.Replace((char)92, '/');
        }

        public IReadOnlyList<FileSystemEntry> List(string directory) => inner.List(directory);

        public bool IsFile(string path) => inner.IsFile(path);

        public bool IsDirectory(string path) => inner.IsDirectory(path);

        public bool Exists(string path) => inner.Exists(path);

        public bool IsSymbolicLink(string path) => path.Replace((char)92, '/').StartsWith(link, StringComparison.OrdinalIgnoreCase) || inner.IsSymbolicLink(path);

        public long? Length(string path) => inner.Length(path);

        public Stream? OpenRead(string path) => inner.OpenRead(path);
    }

    private sealed class HangingNetwork : HttpMessageHandler
    {
        private readonly TaskCompletionSource started;

        public HangingNetwork(TaskCompletionSource started) => this.started = started;

        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
        {
            started.TrySetResult();
            await Task.Delay(Timeout.Infinite, cancellationToken);
            throw new InvalidOperationException();
        }
    }

    [Fact]
    public async Task CancellingADownloadLeavesTheGameUntouchedAndTheJobCancelled()
    {
        var game = AddGame("100", "Plain");
        var before = Snapshot(game);
        var started = new TaskCompletionSource();
        var service = Service(network: new HangingNetwork(started));
        await service.HandleAsync(UpscalersRequest.Install("100", "fsr-3.1", "performance", null, true), CancellationToken.None);
        var finished = RunDeferredAsync();
        await started.Task.WaitAsync(TimeSpan.FromSeconds(10));

        var refused = await service.HandleAsync(UpscalersRequest.Cancel(false), CancellationToken.None);
        var cancelled = await service.HandleAsync(UpscalersRequest.Cancel(true), CancellationToken.None);
        await finished.WaitAsync(TimeSpan.FromSeconds(10));

        Assert.Equal("experimental_required", refused.ErrorCode);
        Assert.Equal((UpscalersResponseStatus.Ok, "100"), (cancelled.Status, cancelled.Job!.AppId));
        Assert.Equal((UpscalerJobStates.Error, "cancelled"), (service.Job!.State, service.Job.Error));
        Assert.Equal(before, Snapshot(game));
        Assert.Null(new UpscalerStateStore(StatePath).Install("100"));
        var actions = new UpscalerStateStore(StatePath).Actions("100");
        Assert.Equal(new[] { "started", "requested", "error" }, actions.Select(action => action.State));
        Assert.Equal("cancelled", actions.Last().Error);
        var again = await service.HandleAsync(UpscalersRequest.Cancel(true), CancellationToken.None);
        Assert.Equal(UpscalerJobStates.Error, again.Job!.State);
    }

    [Fact]
    public async Task ACancelWithNothingRunningAnswersWithoutAJob()
    {
        var response = await Service().HandleAsync(UpscalersRequest.Cancel(true), CancellationToken.None);

        Assert.Equal(UpscalersResponseStatus.Ok, response.Status);
        Assert.Null(response.Job);
    }

    [Fact]
    public async Task ThePickedExeIsValidatedStoredAndUsedByTheInstall()
    {
        var game = AddGame("100", "Plain");
        Write(game, "Tools/Alt.exe", "alt");
        Write(game, "Tools/notes.txt", "text");
        Write(root, "Outside.exe", "outside");
        var service = Service(prepare: PrepareCache);

        Assert.Equal("experimental_required", (await Send(service, UpscalersRequest.SetExe("100", "Tools/Alt.exe", false))).ErrorCode);
        foreach (var bad in new[] { "Tools/missing.exe", "Tools/notes.txt", "../../../../Outside.exe", Path.Combine(root, "Outside.exe"), "Tools" })
        {
            Assert.Equal("invalid_exe", (await Send(service, UpscalersRequest.SetExe("100", bad, true))).ErrorCode);
        }

        Assert.Equal("not_installed", (await Send(service, UpscalersRequest.SetExe("999", "Tools/Alt.exe", true))).ErrorCode);
        Assert.Null(new UpscalerStateStore(StatePath).Exe("100"));
        var picked = await Send(service, UpscalersRequest.SetExe("100", @"Tools\Alt.exe", true));
        Assert.True(picked.Game is not null, $"{picked.Status}: {picked.ErrorCode}");
        Assert.Equal("Tools/Alt.exe", picked.Game!.Exe);
        Assert.Equal("Tools/Alt.exe", new UpscalerStateStore(StatePath).Exe("100"));
        Assert.Contains("\"exe\": \"Tools/Alt.exe\"", File.ReadAllText(StatePath));

        await Send(service, UpscalersRequest.Install("100", "fsr-3.1", "performance", null, true));
        await RunDeferredAsync();

        Assert.Equal(UpscalerJobStates.Done, service.Job!.State);
        Assert.True(File.Exists(Path.Combine(game, "Tools", "dxgi.dll")));
        Assert.False(File.Exists(Path.Combine(Target(game), "dxgi.dll")));
        Assert.Equal("Tools/Alt.exe", (await Send(service, UpscalersRequest.Game("100"))).Game!.Install!.Exe);

        await Send(service, UpscalersRequest.Uninstall("100", true));
        await RunDeferredAsync();
        var cleared = await Send(service, UpscalersRequest.SetExe("100", null, true));
        Assert.Equal("Binaries/Win64/Game.exe", cleared.Game!.Exe);
        Assert.Null(new UpscalerStateStore(StatePath).Exe("100"));
    }

    [Fact]
    public async Task ChangingExeAfterInstallMovesTheProxyAndResetsVerification()
    {
        var game = AddGame("100", "Plain");
        Write(game, "Other/Alt.exe", "alt");
        var oldTarget = Target(game);
        var newTarget = Path.Combine(game, "Other");
        var service = Service(prepare: PrepareCache);
        await Send(service, UpscalersRequest.Install("100", "fsr-3.1", "performance", null, true));
        await RunDeferredAsync();
        Assert.True(File.Exists(Path.Combine(oldTarget, "dxgi.dll")));

        var changed = await Send(service, UpscalersRequest.SetExe("100", "Other/Alt.exe", true));
        Assert.Equal(UpscalerJobStates.Running, changed.Job?.State);
        await RunDeferredAsync();

        Assert.Equal(UpscalerJobStates.Done, service.Job?.State);
        Assert.False(File.Exists(Path.Combine(oldTarget, "dxgi.dll")));
        Assert.False(File.Exists(Path.Combine(oldTarget, ".pdc-upscaler", "manifest.json")));
        Assert.True(File.Exists(Path.Combine(newTarget, "dxgi.dll")));
        Assert.True(File.Exists(Path.Combine(newTarget, ".pdc-upscaler", "manifest.json")));
        var detail = (await Send(service, UpscalersRequest.Game("100"))).Game!;
        Assert.Equal("Other/Alt.exe", detail.Install?.Exe);
        Assert.Equal("not_run", detail.Install?.Verdict);
    }

    [Fact]
    public async Task RepairMovesDarktideFromTheShaderBuilderToTheRecipeExecutable()
    {
        const string appId = "1361210";
        const string helper = "shader_cache/darktide_shader_cache_builder.exe";
        var game = AddGame(appId, "Darktide");
        Write(game, helper, "helper");
        Write(game, "binaries/Darktide.exe", "game");
        var oldProxy = Path.Combine(game, "shader_cache", "dxgi.dll");
        var newProxy = Path.Combine(game, "binaries", "dxgi.dll");
        var service = Service(seed: store => store.SetExe(appId, helper), prepare: PrepareCache);
        await Send(service, UpscalersRequest.Install(appId, "fsr-3.1", "performance", null, true));
        await RunDeferredAsync();
        Assert.True(File.Exists(oldProxy));

        service = Service(seed: store => store.SetExe(appId, null));
        var detail = (await Send(service, UpscalersRequest.Game(appId))).Game!;
        Assert.Equal("binaries/Darktide.exe", detail.Exe);
        Assert.Equal("broken", detail.Install!.Verdict);
        await Send(service, UpscalersRequest.Install(appId, "fsr-3.1", "performance", null, true));
        await RunDeferredAsync();

        Assert.Equal(UpscalerJobStates.Done, service.Job?.State);
        Assert.False(File.Exists(oldProxy));
        Assert.True(File.Exists(newProxy));
        Assert.Equal("not_run", (await Send(service, UpscalersRequest.Game(appId))).Game!.Install!.Verdict);
    }

    [Fact]
    public async Task ChangingExeKeepsTheWorkingSelectionWhileDownloadingAndAfterCancellation()
    {
        var game = AddGame("100", "Plain");
        Write(game, "Other/Alt.exe", "alt");
        var started = new TaskCompletionSource();
        var service = Service(prepare: PrepareCache, network: new HangingNetwork(started));
        await Send(service, UpscalersRequest.Install("100", "fsr-3.1", "performance", null, true));
        await RunDeferredAsync();
        Directory.Delete(Path.Combine(root, "cache"), recursive: true);

        var changed = await Send(service, UpscalersRequest.SetExe("100", "Other/Alt.exe", true));
        Assert.Equal(UpscalerJobStates.Running, changed.Job?.State);
        var finished = RunDeferredAsync();
        await started.Task.WaitAsync(TimeSpan.FromSeconds(10));
        var selectionDuringDownload = new UpscalerStateStore(StatePath).Exe("100");
        await Send(service, UpscalersRequest.Cancel(true));
        await finished.WaitAsync(TimeSpan.FromSeconds(10));

        Assert.Null(selectionDuringDownload);
        Assert.Null(new UpscalerStateStore(StatePath).Exe("100"));
        Assert.True(File.Exists(Path.Combine(Target(game), "dxgi.dll")));
    }

    [Fact]
    public async Task ChangingExePreservesTheWorkingInstallWhenTheDestinationCannotBeWritten()
    {
        var game = AddGame("100", "Plain");
        Write(game, "Other/Alt.exe", "alt");
        Write(game, "Other/.pdc-upscaler", "existing file");
        var service = Service(prepare: PrepareCache);
        await Send(service, UpscalersRequest.Install("100", "fsr-3.1", "performance", null, true));
        await RunDeferredAsync();
        var before = Snapshot(game);

        var move = await Send(service, UpscalersRequest.SetExe("100", "Other/Alt.exe", true));
        Assert.Equal(UpscalerJobStates.Running, move.Job?.State);
        await RunDeferredAsync();

        Assert.Equal(UpscalerJobStates.Error, service.Job?.State);
        Assert.Equal(before, Snapshot(game));
        var state = new UpscalerStateStore(StatePath);
        Assert.Null(state.Exe("100"));
        Assert.Equal(Path.GetFullPath(Target(game)), Path.GetFullPath(state.Install("100")!.Install.Target!));
    }

    [Fact]
    public async Task ChoosingAnExeForAGameWideDllInstallKeepsThePatchedLibraries()
    {
        var game = AddGame("100", "Plain");
        Write(game, "Other/Alt.exe", "alt");
        var service = Service(prepare: PrepareDllCache);
        await Send(service, UpscalersRequest.Install("100", "fsr-4.1.2-dll", null, null, true));
        await RunDeferredAsync();
        var before = File.GetLastWriteTimeUtc(Path.Combine(game, ".pdc-upscaler", "manifest.json"));

        var selected = await Send(service, UpscalersRequest.SetExe("100", "Other/Alt.exe", true));

        Assert.Equal("Other/Alt.exe", selected.Game?.Install?.Exe);
        Assert.Equal(before, File.GetLastWriteTimeUtc(Path.Combine(game, ".pdc-upscaler", "manifest.json")));
        Assert.Equal(Path.GetFullPath(game), Path.GetFullPath(new UpscalerStateStore(StatePath).Install("100")!.Install.Target!));
    }

    [Fact]
    public async Task ChoosingTheSameExeRetriesCleanupAfterTheOldProxyWasLocked()
    {
        if (!OperatingSystem.IsWindows())
        {
            return;
        }

        var game = AddGame("100", "Plain");
        Write(game, "Other/Alt.exe", "alt");
        var service = Service(prepare: PrepareCache);
        await Send(service, UpscalersRequest.Install("100", "fsr-3.1", "performance", null, true));
        await RunDeferredAsync();
        var oldProxy = Path.Combine(Target(game), "dxgi.dll");
        using (File.Open(oldProxy, FileMode.Open, FileAccess.Read, FileShare.None))
        {
            await Send(service, UpscalersRequest.SetExe("100", "Other/Alt.exe", true));
            await RunDeferredAsync();
            Assert.Equal(UpscalerJobStates.Error, service.Job?.State);
            Assert.Equal(Path.GetFullPath(Target(game)), Path.GetFullPath(new UpscalerStateStore(StatePath).Install("100")!.Install.PreviousTarget!));
        }

        var retry = await Send(Service(), UpscalersRequest.SetExe("100", "Other/Alt.exe", true));
        Assert.Equal("Other/Alt.exe", retry.Game?.Install?.Exe);
        Assert.Null(new UpscalerStateStore(StatePath).Install("100")?.Install.PreviousTarget);
        Assert.False(File.Exists(oldProxy));
        Assert.True(File.Exists(Path.Combine(game, "Other", "dxgi.dll")));
    }

    [Fact]
    public async Task ChangingExePreservesADestinationClaimedByAnotherGame()
    {
        var game = AddGame("100", "Plain");
        Write(game, "Other/Alt.exe", "alt");
        var destination = Path.Combine(game, "Other");
        var service = Service(prepare: PrepareCache);
        await Send(service, UpscalersRequest.Install("100", "fsr-3.1", "performance", null, true));
        await RunDeferredAsync();
        WriteManifest(destination);
        var other = Service(seed: state => state.SetInstall("200", Install("fsr-3.1", destination), 1));
        var before = Snapshot(game);

        await Send(other, UpscalersRequest.SetExe("100", "Other/Alt.exe", true));
        await RunDeferredAsync();

        Assert.Equal("foreign", other.Job?.Error);
        Assert.Equal(before, Snapshot(game));
        Assert.Equal(Path.GetFullPath(Target(game)), Path.GetFullPath(new UpscalerStateStore(StatePath).Install("100")!.Install.Target!));
    }

    [Fact]
    public async Task ChangingExeRefusesForeignTargetBeforeRemovingTheWorkingProxy()
    {
        var game = AddGame("100", "Plain");
        Write(game, "Other/Alt.exe", "alt");
        Write(game, "Other/OptiScaler.log", "another tool");
        var service = Service(prepare: PrepareCache);
        await Send(service, UpscalersRequest.Install("100", "fsr-3.1", "performance", null, true));
        await RunDeferredAsync();

        var changed = await Send(service, UpscalersRequest.SetExe("100", "Other/Alt.exe", true));

        Assert.Equal("foreign", changed.ErrorCode);
        Assert.True(File.Exists(Path.Combine(Target(game), "dxgi.dll")));
        Assert.Null(new UpscalerStateStore(StatePath).Exe("100"));
    }

    [Fact]
    public async Task ChangingExeInTheSameFolderKeepsTheProxyAndResetsItsVerdict()
    {
        var game = AddGame("100", "Plain");
        var now = DateTimeOffset.UtcNow.AddMinutes(-2).ToUnixTimeSeconds();
        var service = Service(prepare: PrepareCache, clock: () => now);
        await Send(service, UpscalersRequest.Install("100", "fsr-3.1", "performance", null, true));
        await RunDeferredAsync();
        Write(Target(game), "Alt.exe", "alt");
        var logPath = Path.Combine(Target(game), "OptiScaler.log");
        File.WriteAllText(logPath,
            "[13:19:00.245658] [W] OptiScaler v0.9.4-final (7534ad0) loaded\n" +
            "[13:21:05.132848] [I] NVSDK_NGX_D3D12_CreateFeature Creating new fsr31 upscaler\n");
        File.SetLastWriteTimeUtc(logPath, DateTimeOffset.FromUnixTimeSeconds(now + 10).UtcDateTime);
        Assert.Equal("active", (await Send(service, UpscalersRequest.Verify("100"))).Verify!.Result);
        now += 30;

        var changed = await Send(service, UpscalersRequest.SetExe("100", "Binaries/Win64/Alt.exe", true));

        Assert.Equal(UpscalersResponseStatus.Ok, changed.Status);
        Assert.True(File.Exists(Path.Combine(Target(game), "dxgi.dll")));
        var stored = new UpscalerStateStore(StatePath);
        Assert.Equal("Binaries/Win64/Alt.exe", stored.Install("100")!.Install.Exe);
        Assert.NotNull(stored.Install("100")!.Install.VerificationSince);
        Assert.Equal("pending", stored.History("100").Last().Result);
        Assert.Equal("not_run", (await Send(service, UpscalersRequest.Verify("100"))).Verify!.Result);
    }

    [Fact]
    public async Task KillerInstinctKeepsManualBuildsButRecommendsNoReplacement()
    {
        var game = AddGame("577940", "Killer Instinct");
        Directory.Delete(Target(game), recursive: true);
        Write(game, "KILLERINSTINCTX64_R.EXE", "ffxFsr2ContextCreate ffxFsr2GetInterfaceDX11");
        var service = Service(prepare: PrepareCache);
        var before = (await Send(service, UpscalersRequest.Game("577940"))).Game!;
        Assert.Equal("KILLERINSTINCTX64_R.EXE", before.Exe);
        Assert.Contains(before.Inputs, input => input.Kind == "fsr2");
        Assert.Equal("", before.Preferred);
        Assert.Null(before.Recipe);
        Assert.Contains(before.Builds, build => build.Id == "fsr-3.1");
        var compatibility = (await Send(service, UpscalersRequest.Compat(new[] { "577940" }))).Compat!;
        Assert.Equal("", Assert.Single(compatibility.Games).Preferred);

        await Send(service, UpscalersRequest.Install("577940", "fsr-3.1", null, null, true));
        await RunDeferredAsync();
        Assert.True(File.Exists(Path.Combine(game, "dxgi.dll")));
    }

    [Fact]
    public async Task AnExeReachedThroughALinkIsRefused()
    {
        var game = AddGame("100", "Plain");
        var outside = Path.Combine(root, "elsewhere");
        Write(outside, "Linked.exe", "outside");
        var junction = Path.Combine(game, "Link");
        using var made = System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo("cmd.exe", $"/c mklink /J \"{junction}\" \"{outside}\"")
        {
            CreateNoWindow = true,
            UseShellExecute = false,
        })!;
        made.WaitForExit();
        if (made.ExitCode != 0)
        {
            return;
        }

        var response = await Send(Service(), UpscalersRequest.SetExe("100", "Link/Linked.exe", true));

        Assert.Equal("invalid_exe", response.ErrorCode);
        Directory.Delete(junction);
    }

    [Fact]
    public async Task VerifyAnswersTheLogVerdictAndSettlesTheNewestHistoryEntry()
    {
        var game = AddGame("100", "Plain");
        await InstallThroughService("100");
        var service = Service();

        var quiet = (await Send(service, UpscalersRequest.Verify("100"))).Verify!;
        Assert.Equal(("not_run", true), (quiet.Result, quiet.Verifiable));
        Assert.Equal("pending", new UpscalerStateStore(StatePath).History("100").Single().Result);

        File.WriteAllText(Path.Combine(Target(game), "OptiScaler.log"),
            "[13:19:00.245658] [W] OptiScaler v0.9.4-final (7534ad0) loaded\n" +
            "[13:21:05.132848] [I] NVSDK_NGX_D3D12_CreateFeature Creating new fsr31 upscaler\n");
        var active = (await Send(service, UpscalersRequest.Verify("100"))).Verify!;
        Assert.Equal("active", active.Result);
        Assert.False(string.IsNullOrEmpty(active.Observed));
        Assert.Equal("active", new UpscalerStateStore(StatePath).History("100").Single().Result);

        File.Delete(Path.Combine(Target(game), ".pdc-upscaler", "manifest.json"));
        var broken = (await Send(service, UpscalersRequest.Verify("100"))).Verify!;
        Assert.Equal("broken", broken.Result);
        Assert.Equal("broken", new UpscalerStateStore(StatePath).History("100").Single().Result);
        Assert.Equal("not_patched", (await Send(service, UpscalersRequest.Verify("999"))).ErrorCode);
    }

    [Fact]
    public async Task AGameFolderThatMovedStillComesOutOnRemoval()
    {
        var game = AddGame("100", "Plain");
        var before = Snapshot(game);
        await InstallThroughService("100");
        var oldTarget = Path.Combine(root, "oldlibrary", "steamapps", "common", "Plain", "Binaries", "Win64");
        Edit("100", install => install.Target = oldTarget);
        var service = Service();

        await Send(service, UpscalersRequest.Uninstall("100", true));
        await RunDeferredAsync();

        Assert.Equal((UpscalerJobStates.Done, null), (service.Job!.State, service.Job.Error));
        Assert.Equal(before, Snapshot(game));
        Assert.Null(new UpscalerStateStore(StatePath).Install("100"));
    }

    [Fact]
    public async Task AFailedInstallLeavesAnErrorJobAndAJournalEntry()
    {
        AddGame("100", "Plain");
        var service = Service();

        await service.HandleAsync(UpscalersRequest.Install("100", "fsr-3.1", null, null, true), CancellationToken.None);
        await RunDeferredAsync();

        var job = service.Job!;
        Assert.Equal(UpscalerJobStates.Error, job.State);
        Assert.False(string.IsNullOrEmpty(job.Error));
        var actions = new UpscalerStateStore(StatePath).Actions("100");
        Assert.Equal(new[] { "started", "error" }, actions.Select(action => action.State));
        Assert.Equal(job.Error, actions[1].Error);
        Assert.Null(new UpscalerStateStore(StatePath).Install("100"));
    }

    [Fact]
    public async Task ThePipeAnswersAnOverviewAndRefusesAnInvalidLine()
    {
        AddGame("100", "Plain");
        var pipeName = "pu-" + Guid.NewGuid().ToString("N")[..12];
        var server = new UpscalersPipeServer(pipeName, Service(), name => new NamedPipeServerStream(
            name, PipeDirection.InOut, 1, PipeTransmissionMode.Byte, PipeOptions.Asynchronous));
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(10));

        var good = await ExchangeAsync(server, pipeName, UpscalersWireCodec.SerializeRequest(UpscalersRequest.Overview()), timeout.Token);
        var bad = await ExchangeAsync(server, pipeName, "{\"operation\":2,\"appid\":\"1\"}", timeout.Token);

        Assert.Equal("100", good.Overview!.Games.Single().AppId);
        Assert.Equal((UpscalersResponseStatus.Rejected, "invalid_upscalers_request"), (bad.Status, bad.ErrorCode));
    }

    [Fact]
    public async Task ASlowRequestDoesNotBlockOtherConnections()
    {
        var pipeName = "pc-" + Guid.NewGuid().ToString("N")[..12];
        var release = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        var controller = new GatedController(release.Task);
        var server = new UpscalersPipeServer(pipeName, controller, name => new NamedPipeServerStream(
            name, PipeDirection.InOut, 4, PipeTransmissionMode.Byte, PipeOptions.Asynchronous));
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(10));
        var serving = server.RunUntilCancelledAsync(timeout.Token);

        var slow = SendAsync(pipeName, UpscalersWireCodec.SerializeRequest(UpscalersRequest.Overview()), timeout.Token);
        await controller.OverviewStarted.Task.WaitAsync(timeout.Token);
        var fast = await SendAsync(pipeName, UpscalersWireCodec.SerializeRequest(UpscalersRequest.Job()), timeout.Token);

        Assert.Equal(UpscalersResponseStatus.Ok, fast.Status);
        Assert.False(slow.IsCompleted);
        release.SetResult();
        Assert.Equal(UpscalersResponseStatus.Ok, (await slow).Status);
        timeout.Cancel();
        await serving;
    }

    private static async Task<UpscalersResponse> SendAsync(string name, string payload, CancellationToken token)
    {
        await using var client = new NamedPipeClientStream(".", name, PipeDirection.InOut, PipeOptions.Asynchronous);
        await client.ConnectAsync(token);
        using var reader = new StreamReader(client, new UTF8Encoding(false), false, 256, leaveOpen: true);
        await using var writer = new StreamWriter(client, new UTF8Encoding(false), 256, leaveOpen: true) { AutoFlush = true };
        await writer.WriteLineAsync(payload);
        var line = await reader.ReadLineAsync(token);
        return UpscalersWireCodec.DeserializeResponse(line!);
    }

    private sealed class GatedController : IUpscalersController
    {
        private readonly Task gate;

        public GatedController(Task gate) => this.gate = gate;

        public TaskCompletionSource OverviewStarted { get; } = new(TaskCreationOptions.RunContinuationsAsynchronously);

        public async Task<UpscalersResponse> HandleAsync(UpscalersRequest request, CancellationToken cancellationToken)
        {
            if (request.Operation == UpscalersOperation.Overview)
            {
                OverviewStarted.TrySetResult();
                await gate.WaitAsync(cancellationToken);
            }

            return new UpscalersResponse { Status = UpscalersResponseStatus.Ok };
        }
    }

    private static async Task<UpscalersResponse> ExchangeAsync(UpscalersPipeServer server, string name, string payload, CancellationToken token)
    {
        var serving = server.RunOnceAsync(token);
        await using var client = new NamedPipeClientStream(".", name, PipeDirection.InOut, PipeOptions.Asynchronous);
        await client.ConnectAsync(token);
        using var reader = new StreamReader(client, new UTF8Encoding(false), false, 256, leaveOpen: true);
        await using var writer = new StreamWriter(client, new UTF8Encoding(false), 256, leaveOpen: true) { AutoFlush = true };
        await writer.WriteLineAsync(payload);
        var line = await reader.ReadLineAsync(token);
        await serving;
        return UpscalersWireCodec.DeserializeResponse(line!);
    }

    private UpscalerService Service(Action<UpscalerStateStore>? seed = null, Action? prepare = null, GpuFamilyResult? gpu = null, Func<byte[], int, ScaledCover?>? scaleCover = null,
        ISteamLaunchOptions? launchOptions = null, HelixSr? helix = null, bool noHelix = false, HttpMessageHandler? network = null,
        UpscalerData? data = null, IUserArchive? archive = null, LatestReleases? latest = null, Action<Uri>? openPage = null, IFilePicker? picker = null,
        Func<double>? clock = null, Func<IReadOnlyList<SteamApp>>? xbox = null)
    {
        var store = new UpscalerStateStore(StatePath);
        seed?.Invoke(store);
        prepare?.Invoke();
        return new UpscalerService(
            data ?? Data,
            store,
            new AssetCache(Path.Combine(root, "cache"), "tar", network ?? new NoNetwork(), _ => long.MaxValue, new[] { TimeSpan.Zero }),
            PhysicalFileSystem.Instance,
            new SteamGames(PhysicalFileSystem.Instance, () => new[] { library }, xbox),
            () => running.ToList(),
            () => gpu ?? new GpuFamilyResult("rdna35", "name"),
            () => "rog_ally_x",
            clock ?? (() => 1000),
            (_, _) => { },
            job =>
            {
                deferred.Add(job);
                return Task.CompletedTask;
            },
            scaleCover,
            launchOptions,
            helix: noHelix ? null : helix ?? NewHelix(new FakeHelixBridge()),
            userArchive: archive ?? new UserArchive(null, null),
            downloadFolders: () => new[] { Downloads, Desktop },
            profile: Path.Combine(root, "profile"),
            latest: latest,
            openPage: openPage,
            filePicker: picker);
    }

    private async Task RunDeferredAsync()
    {
        var jobs = deferred.ToList();
        deferred.Clear();
        foreach (var job in jobs)
        {
            await job();
        }
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task CleanWindowsInstallCanSelectHelixSrFrameGeneration(bool missingDll)
    {
        var game = AddGame("100", "With DLSS Frame Generation");
        Write(Target(game), "nvngx_dlssg.dll", "game frame generation");
        var service = Service(prepare: () =>
        {
            PrepareCache(Data.Catalog.Archives["optiscaler_beta"]);
            var helix = Data.Catalog.Asset(Data.Catalog.Archives["helixsr"])!;
            var zipPath = Path.Combine(root, "cache", helix.Sha256, helix.FileName);
            Directory.CreateDirectory(Path.GetDirectoryName(zipPath)!);
            using var zip = ZipFile.Open(zipPath, ZipArchiveMode.Create);
            var source = Path.GetFileNameWithoutExtension(zipPath) + "/helixsr-scaler/OptiScaler/custom/HelixSR-FG/dlssg/";
            using (var writer = new StreamWriter(zip.CreateEntry(source + "nvngx_dlssg.dll").Open()))
            {
                writer.Write("helix fg");
            }
            using (var writer = new StreamWriter(zip.CreateEntry(source + "helixsr.ini").Open()))
            {
                writer.Write("[DlssFrameGeneration]\nMaxGeneratedFrames = 5\n");
            }
        });
        var detail = (await service.HandleAsync(UpscalersRequest.Game("100"), CancellationToken.None)).Game!;
        Assert.Equal(new[] { "anr", "helixsr-fg" }, detail.FgAddonRoutes);
        var request = detail.InstallRequest("fsr-4.1.1", "quality", null, true, false, "helixsr-fg");
        Assert.Equal("fsr-4.1.2-beta", request.Build);
        Assert.True(request.FrameGen);

        await service.HandleAsync(request, CancellationToken.None);
        await RunDeferredAsync();

        Assert.Equal(UpscalerJobStates.Done, service.Job?.State);
        var installed = new UpscalerStateStore(StatePath).Install("100")!.Install;
        Assert.Equal("helixsr-fg", installed.Options.FrameGenRoute);
        Assert.Equal("helixsr-fg", installed.InstalledFgProvider);
        Assert.Equal("helix fg", File.ReadAllText(Path.Combine(installed.Target, "OptiScaler/custom/HelixSR-FG/dlssg/nvngx_dlssg.dll")));

        var provider = Path.Combine(installed.Target, "OptiScaler/custom/HelixSR-FG/dlssg");
        if (missingDll)
        {
            File.Delete(Path.Combine(provider, "nvngx_dlssg.dll"));
        }
        else
        {
            Write(provider, "helixsr.ini", "[DlssFrameGeneration]\nMaxGeneratedFrames = 5\n");
        }
        var damaged = await Send(service, UpscalersRequest.Game("100"));
        Assert.Equal(UpscalerGameStates.Missing, damaged.Game!.Install!.Status);
        var configure = await Send(service, UpscalersRequest.Configure("100", "balanced", null, true, "helixsr-fg", null, true));
        Assert.Equal((UpscalersResponseStatus.Rejected, "helixsr_fg_reinstall"), (configure.Status, configure.ErrorCode));
    }

    private void PrepareCache() => PrepareCache(Data.Catalog.Archives["optiscaler"]);

    private void PrepareCache(string archiveId)
    {
        var archive = Data.Catalog.Asset(archiveId)!;
        var release = Path.Combine(root, "cache", archive.Sha256, "unpacked");
        Write(release, ".complete", archive.Sha256);
        Write(release, "OptiScaler.dll", "optiscaler");
        Write(release, "OptiScaler.ini", "[Upscalers]\r\nDx12Upscaler=auto\r\n\r\n[Log]\r\nLogLevel=0\r\n");
        Write(release, "setup_windows.bat", "bat");
        Write(release, "fakenvapi.dll", "fakenvapi");
        Write(release, "D3D12_Optiscaler/D3D12Core.dll", "agility");
        var int8 = Data.Catalog.Asset("amdxcffx64-4.1.1")!;
        Write(Path.Combine(root, "cache"), int8.Sha256 + "/" + int8.FileName, "int8");
    }

    private string AddGame(string appId, string name, long flags = 4)
    {
        var folder = Path.Combine(library, "steamapps", "common", name);
        Write(folder, "Binaries/Win64/Game.exe", "exe");
        Write(folder, "Binaries/Win64/amd_fidelityfx_dx12.dll", "game fsr 3.1");
        File.WriteAllText(
            Path.Combine(library, "steamapps", $"appmanifest_{appId}.acf"),
            $"\"AppState\"\n{{\n\t\"appid\"\t\t\"{appId}\"\n\t\"name\"\t\t\"{name}\"\n\t\"installdir\"\t\t\"{name}\"\n\t\"StateFlags\"\t\t\"{flags}\"\n\t\"buildid\"\t\t\"1\"\n}}\n");
        return folder;
    }

    private static string Target(string game) => Path.Combine(game, "Binaries", "Win64");

    private static InstalledUpscaler Install(string build, string target) => new() { Build = build, Proxy = "dxgi.dll", Target = target };

    private static void WriteManifest(string target)
    {
        Write(target, ".pdc-upscaler/manifest.json", "{\"files\": {}, \"backups\": [], \"dirs\": [], \"configuration\": {}, \"owned\": []}");
    }
}
