using System.IO.Compression;
using PanelDeControl.Core.Upscalers;
using Xunit;
using PanelDeControl.TestSupport;
using static PanelDeControl.TestSupport.TestTree;

namespace PanelDeControl.Core.Tests.Upscalers;

public sealed class OptiScalerInstallerTests : IDisposable
{
    private static readonly BuildCatalog Catalog = BuildCatalog.Parse(File.ReadAllBytes(Path.Combine(AppContext.BaseDirectory, "Data", "Upscalers", "catalog.json")));
    private const string StableSha = "77e3ed76bed04e1fb32bacb5a72799ff172f3da22ed5231c0cf3e84fe6761662";
    private const string SignedSha = "575cb4df866116093df75af607e37fd70e10f5163e0f23fd5c804142e80ef0ad";
    private static readonly string NewerSha = new('a', 64);
    private readonly string _root = Path.Combine(Path.GetTempPath(), "pdc-installer-" + Guid.NewGuid().ToString("N"));
    private readonly string _game;
    private readonly AssetCache _cache;

    public OptiScalerInstallerTests()
    {
        _game = Path.Combine(_root, "Game");
        Write(_game, "Binaries/Win64/Game.exe", "exe");
        Write(_game, "Binaries/Win64/amd_fidelityfx_dx12.dll", "game fsr 3.1");
        var release = Unpacked(Catalog.Asset(Catalog.Archives["optiscaler"])!);
        Write(release, "OptiScaler.dll", "optiscaler");
        Write(release, "OptiScaler.ini", "[Upscalers]\r\nDx12Upscaler=auto\r\n\r\n[Log]\r\nLogLevel=0\r\n");
        Write(release, "setup_windows.bat", "bat");
        Write(release, "fakenvapi.dll", "fakenvapi");
        Write(release, "D3D12_Optiscaler/D3D12Core.dll", "agility");
        Write(_root, "cache/" + Catalog.Asset("amdxcffx64-4.1.1")!.Sha256 + "/" + Catalog.Asset("amdxcffx64-4.1.1")!.FileName, "int8");
        _cache = new AssetCache(Path.Combine(_root, "cache"), "/usr/bin/tar", new NoNetwork(), _ => long.MaxValue, new[] { TimeSpan.Zero });
    }

    [Theory]
    [InlineData(null)]
    [InlineData("recommended")]
    [InlineData("nightly")]
    [InlineData("stable")]
    public async Task SwitchAfterStableXeFg(string? release)
    {
        var installer = new OptiScalerInstaller(Catalog, _cache, "intel");
        var nightly = SeedNightly();
        GameAnalysis InputsWithXeFg()
        {
            var analysis = Analysis();
            return new GameAnalysis(analysis.Candidates, analysis.Exe, analysis.Apis, false, analysis.Target,
                new[] { new KeyValuePair<string, IReadOnlyList<string>>("xefg", new[] { "libxess_fg.dll" }) },
                analysis.DllTargets, null, false, false, null);
        }

        var stable = new OptiScalerInstallRequest { Build = "xess", Choice = new UpscalerChoice { OptiScalerRelease = "stable" } };
        var first = await installer.InstallAsync(InputsWithXeFg, null, stable, null, _ => false, null, CancellationToken.None);
        var request = new OptiScalerInstallRequest
        {
            Build = "xess",
            Choice = new UpscalerChoice { FrameGen = true, FrameGenRoute = "game", OptiScalerRelease = release },
        };
        Task<InstalledUpscaler> Install() =>
            installer.InstallAsync(InputsWithXeFg, null, request, first, _ => false, null, CancellationToken.None);

        if (release == "stable")
        {
            var error = await Assert.ThrowsAsync<UpscalerException>(Install);
            Assert.Equal("optiscaler_release_unsupported", error.Code);
            return;
        }

        var next = await Install();
        Assert.Equal((nightly.Id, release ?? "recommended"), (next.Archive, next.Options.OptiScalerRelease));
    }

    [Fact]
    public async Task SwitchAfterStableUsesRecommended()
    {
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35");
        var nightly = SeedNightly();
        var stable = new OptiScalerInstallRequest { Build = "fsr-3.1", Choice = new UpscalerChoice { OptiScalerRelease = "stable" } };
        var first = await installer.InstallAsync(Analysis, null, stable, null, _ => false, null, CancellationToken.None);

        var upgraded = new OptiScalerInstallRequest { Build = "fsr-4.1.2-beta" };
        var second = await installer.InstallAsync(Analysis, null, upgraded, first, _ => false, null, CancellationToken.None);

        Assert.Equal(("fsr-4.1.2-beta", nightly.Id, "recommended"), (second.Build, second.Archive, second.Options.OptiScalerRelease));
    }

    [Theory]
    [InlineData("0.9.4", true)]
    [InlineData("0.9.6", false)]
    [InlineData("0.9.6", true)]
    public async Task GeneralInstallUsesVerifiedLatestWith095AsFallback(string knownVersion, bool available)
    {
        CacheStableArchive(StableSha, "stable fallback archive");
        var remembered = knownVersion == "0.9.4" ? SignedSha : NewerSha;
        if (remembered == NewerSha && available)
        {
            CacheStableArchive(NewerSha, "latest verified archive");
        }

        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35", latest: RememberStableRelease(knownVersion, remembered));
        var install = await installer.InstallAsync(Analysis, null, new OptiScalerInstallRequest { Build = "fsr-4.1.1", Choice = new UpscalerChoice { OptiScalerRelease = "stable" } },
            null, _ => false, null, CancellationToken.None);

        Assert.Equal("optiscaler-0.9.5", install.Archive);
        var usedLatest = remembered == NewerSha && available;
        Assert.Contains(new KeyValuePair<string, string>(install.Archive, usedLatest ? NewerSha : StableSha), install.Components);
        Assert.Equal(usedLatest ? "latest verified archive" : "stable fallback archive", File.ReadAllText(Path.Combine(install.Target, "dxgi.dll")));
        Assert.False(File.Exists(Path.Combine(install.Target, "amdxcffx64.dll")));
        Assert.DoesNotContain(install.Components, component => component.Key == "amdxcffx64-4.1.1");
        Assert.Equal("1", IniText.Read(File.ReadAllText(Path.Combine(install.Target, "OptiScaler.ini")), "FSR.Fsr4ForceEnableInt8"));
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task ExplicitNightlyInstallsItsArchiveAndRecordsTheChoice(bool newerAvailable)
    {
        var nightly = Catalog.Asset(Catalog.Archives["optiscaler_beta"])!;
        const string filename = "OptiScaler_v10.0.0-pre1_20261205_1234abcd.7z";
        const string tag = "nightly-20261205";
        var known = new Dictionary<string, object>
        {
            [nightly.Id] = new { release = new
            {
                tag, filename, sha256 = NewerSha, size = 1,
                url = $"https://github.com/optiscaler/OptiScaler-nightly/releases/download/{tag}/{filename}",
            } },
        };
        Write(_root, "latest-releases.json", System.Text.Json.JsonSerializer.Serialize(known));
        var latest = new LatestReleases(Catalog.Tracks, Path.Combine(_root, "latest-releases.json"), new NoNetwork());
        var digest = newerAvailable ? NewerSha : nightly.Sha256;
        var folder = Path.Combine(_root, "cache", digest, "unpacked");
        Write(folder, ".complete", digest);
        Write(folder, "OptiScaler.dll", "nightly archive");
        Write(folder, "OptiScaler.ini", "[FSR]\nUpscalerIndex=auto\n");
        Write(folder, "OptiScaler/fakenvapi.dll", "nightly component");
        var choice = new UpscalerChoice { OptiScalerRelease = "nightly" };
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35", latest: latest);
        var install = await installer.InstallAsync(Analysis, null, new OptiScalerInstallRequest { Build = "fsr-3.1", Choice = choice },
            null, _ => false, null, CancellationToken.None);

        Assert.Equal(nightly.Id, install.Archive);
        Assert.Contains(new KeyValuePair<string, string>(nightly.Id, digest), install.Components);
        Assert.Equal("nightly archive", File.ReadAllText(Path.Combine(install.Target, "dxgi.dll")));
        Assert.Equal("nightly component", File.ReadAllText(Path.Combine(install.Target, "OptiScaler", "fakenvapi.dll")));
        var ini = File.ReadAllText(Path.Combine(install.Target, "OptiScaler.ini"));
        Assert.Equal("ffx", IniText.Read(ini, "Upscalers.Dx12Upscaler"));
        Assert.Equal("1", IniText.Read(ini, "FSR.UpscalerIndex"));
        Assert.Null(IniText.Read(ini, "FSR.Fsr4Update"));
        Assert.Equal("nightly", install.Options.OptiScalerRelease);

        PanelInstallRecord.Write(install.Target, new StoredUpscaler(install, 0));
        var receipt = PanelInstallRecord.Read(install.Target)!.Install;
        Assert.Equal("nightly", receipt.Options.OptiScalerRelease);
        var reinstall = await installer.InstallAsync(Analysis, null, new OptiScalerInstallRequest { Build = "fsr-3.1" },
            receipt, _ => false, null, CancellationToken.None);
        Assert.Equal(nightly.Id, reinstall.Archive);
        Assert.Equal("nightly", reinstall.Options.OptiScalerRelease);
    }

    [Fact]
    public async Task SignedOnlyInstallKeeps094EvenWithAVerifiedNewerArchive()
    {
        CacheStableArchive(SignedSha, "signed compatibility archive");
        CacheStableArchive(NewerSha, "latest verified archive");
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35", latest: RememberStableRelease("0.9.6", NewerSha));
        var request = new OptiScalerInstallRequest
        {
            Build = "fsr-4.1.1", ConfirmAntiCheat = true, Choice = new UpscalerChoice { OptiScalerRelease = "nightly" },
        };
        var install = await installer.InstallAsync(() => Analyzed(antiCheat: true, antiCheatKind: "signed_only"),
            null, request, null, _ => false, null, CancellationToken.None);

        Assert.Equal("optiscaler-0.9.4", install.Archive);
        Assert.Equal("nightly", install.Options.OptiScalerRelease);
        Assert.Contains(new KeyValuePair<string, string>(install.Archive, SignedSha), install.Components);
        Assert.Equal("signed compatibility archive", File.ReadAllText(Path.Combine(install.Target, "dxgi.dll")));
        Assert.Equal("int8", File.ReadAllText(Path.Combine(install.Target, "amdxcffx64.dll")));
        Assert.Contains(install.Components, component => component.Key == "amdxcffx64-4.1.1");
        Assert.Equal("true", IniText.Read(File.ReadAllText(Path.Combine(install.Target, "OptiScaler.ini")), "FSR.Fsr4ForceEnableInt8"));
    }

    [Theory]
    [InlineData("fsr-4.1.2-beta", null, "rdna35")]
    [InlineData("fsr-4.1.2-beta", "anr", "rdna35")]
    [InlineData("fsr-3.1", "helixsr-fg", "rdna35")]
    [InlineData("xess", "game", "intel")]
    public async Task RequiredNightlyRejectsStableBeforeChangingTheGame(string build, string? route, string gpu)
    {
        var installer = new OptiScalerInstaller(Catalog, _cache, gpu);
        var first = await installer.InstallAsync(Analysis, null, new OptiScalerInstallRequest { Build = "fsr-3.1" },
            null, _ => false, null, CancellationToken.None);
        var before = Snapshot(_game);

        GameAnalysis InputsWithXeFg()
        {
            var analysis = Analysis();
            return new GameAnalysis(analysis.Candidates, analysis.Exe, analysis.Apis, false, analysis.Target,
                analysis.Inputs.Append(new KeyValuePair<string, IReadOnlyList<string>>("xefg", new[] { "libxess_fg.dll" })).ToList(),
                analysis.DllTargets, null, false, false, null);
        }

        var error = await Assert.ThrowsAsync<UpscalerException>(() => installer.InstallAsync(InputsWithXeFg, null,
            new OptiScalerInstallRequest
            {
                Build = build,
                Choice = new UpscalerChoice { OptiScalerRelease = "stable", FrameGen = route is not null, FrameGenRoute = route },
            }, first, _ => false, null, CancellationToken.None));

        Assert.Equal("optiscaler_release_unsupported", error.Code);
        Assert.Equal(before, Snapshot(_game));
    }

    [Theory]
    [InlineData(false, "optiscaler-0.9.5")]
    [InlineData(true, "optiscaler-0.9.4")]
    public async Task Fsr315KeepsItsProviderIndexForTheInstalledArchive(bool signedOnly, string archive)
    {
        CacheStableArchive(SignedSha, "signed compatibility archive");
        CacheStableArchive(StableSha, "stable fallback archive");
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35");
        var request = new OptiScalerInstallRequest { Build = "fsr-3.1", ConfirmAntiCheat = signedOnly };
        var install = await installer.InstallAsync(() => Analyzed(antiCheat: signedOnly, antiCheatKind: signedOnly ? "signed_only" : null),
            null, request, null, _ => false, null, CancellationToken.None);

        Assert.Equal(archive, install.Archive);
        var ini = File.ReadAllText(Path.Combine(install.Target, "OptiScaler.ini"));
        Assert.Equal("0", IniText.Read(ini, "FSR.UpscalerIndex"));
        Assert.Equal("false", IniText.Read(ini, "FSR.Fsr4Update"));
        Assert.Equal("fsr31", IniText.Read(ini, "Upscalers.Dx12Upscaler"));
    }

    private UpscalerAsset SeedNightly()
    {
        var nightly = Catalog.Asset(Catalog.Archives["optiscaler_beta"])!;
        var cache = Unpacked(nightly);
        Write(cache, "OptiScaler.dll", "nightly archive");
        Write(cache, "OptiScaler.ini", "[FSR]\nUpscalerIndex=auto\n");
        Write(cache, "OptiScaler/helper.dll", "nightly helper");
        return nightly;
    }

    private void CacheStableArchive(string sha, string injector)
    {
        var folder = Path.Combine(_root, "cache", sha, "unpacked");
        Write(folder, ".complete", sha);
        Write(folder, "OptiScaler.dll", injector);
        Write(folder, "OptiScaler.ini", "[FSR]\nFsr4ForceEnableInt8=auto\n");
    }

    private LatestReleases RememberStableRelease(string version, string sha)
    {
        var filename = $"Optiscaler_{version}-final.7z";
        var cache = new Dictionary<string, object>
        {
            ["optiscaler-0.9.4"] = new { release = new
            {
                tag = "v" + version, filename, sha256 = sha, size = 1,
                url = $"https://github.com/optiscaler/OptiScaler/releases/download/v{version}/{filename}",
            } },
        };
        Write(_root, "latest-releases.json", System.Text.Json.JsonSerializer.Serialize(cache));
        return new LatestReleases(Catalog.Tracks, Path.Combine(_root, "latest-releases.json"), new NoNetwork());
    }

    [Theory]
    [InlineData(null, null, "winmm.dll")]
    [InlineData("WINMM.DLL", null, "version.dll")]
    [InlineData("dbghelp.dll", "dbghelp.dll", "winmm.dll")]
    public async Task PreservesExternalGraphicsProxiesOnInstallAndReinstall(string? occupied, string? requested, string proxy)
    {
        var target = Analysis().Target!;
        Write(target, "dxgi.dll", "external dxgi");
        Write(target, "D3D11.DLL", "external d3d11");
        if (occupied is not null)
        {
            Write(target, occupied, "external alternative");
        }
        var before = Snapshot(_game);
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35");
        var request = new OptiScalerInstallRequest { Build = "fsr-3.1", Proxy = requested };

        var first = await installer.InstallAsync(Analysis, null, request, null, _ => false, null, CancellationToken.None);
        Assert.Equal(proxy, first.Proxy);
        var second = await installer.InstallAsync(Analysis, null, request, first, _ => false, null, CancellationToken.None);
        Assert.Equal(proxy, second.Proxy);
        Assert.Equal("optiscaler", File.ReadAllText(Path.Combine(target, proxy)));
        Assert.Equal("external dxgi", File.ReadAllText(Path.Combine(target, "dxgi.dll")));
        Assert.Equal("external d3d11", File.ReadAllText(Path.Combine(target, "D3D11.DLL")));

        Assert.Empty(OptiScalerInstaller.Uninstall(second));
        Assert.Equal(before, Snapshot(_game));
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task RefusesExternalProxyConflictsBeforeRemovingPreviousInstall(bool packageCollision)
    {
        var target = Analysis().Target!;
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35");
        var request = new OptiScalerInstallRequest { Build = "fsr-3.1" };
        var first = await installer.InstallAsync(Analysis, null, request, null, _ => false, null, CancellationToken.None);
        Write(target, "d3d11.dll", "external d3d11");
        if (packageCollision)
        {
            Write(Unpacked(Catalog.Asset(Catalog.Archives["optiscaler"])!), "d3d11.dll", "package d3d11");
        }
        else
        {
            Write(target, "winmm.dll", "external winmm");
            Write(target, "version.dll", "external version");
        }
        var before = Snapshot(_game);

        var error = await Assert.ThrowsAsync<UpscalerException>(() => installer.InstallAsync(
            Analysis, null, request, first, _ => false, null, CancellationToken.None));

        Assert.Equal("dll_conflict", error.Code);
        Assert.Equal(before, Snapshot(_game));
    }

    [Fact]
    public async Task AReplacedModProxySurvivesReinstall()
    {
        var target = Analysis().Target!;
        var release = Unpacked(Catalog.Asset(Catalog.Archives["optiscaler"])!);
        GameFiles.Apply(target, new[] { new KeyValuePair<string, string>("dxgi.dll", Path.Combine(release, "OptiScaler.dll")) },
            "[Log]", owned: new[] { "dxgi.dll" });
        var first = new InstalledUpscaler { Build = "fsr-3.1", Target = target, Proxy = "dxgi.dll" };
        Write(target, "dxgi.dll", "external dxgi");
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35");

        var install = await installer.InstallAsync(Analysis, null, new OptiScalerInstallRequest { Build = "fsr-3.1" },
            first, _ => false, null, CancellationToken.None);

        Assert.Equal("winmm.dll", install.Proxy);
        Assert.Empty(OptiScalerInstaller.Uninstall(install));
        Assert.Equal("external dxgi", File.ReadAllText(Path.Combine(target, "dxgi.dll")));
    }

    [Fact]
    public async Task InstallsTheReleaseAndRemovesItExactly()
    {
        var before = Snapshot(_game);
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35");

        var install = await installer.InstallAsync(Analysis, null, new OptiScalerInstallRequest
        {
            Build = "fsr-3.1",
            Choice = new UpscalerChoice { Quality = "performance", Sharpness = "soft" },
        }, null, _ => false, null, CancellationToken.None);

        var exeFolder = Path.Combine(_game, "Binaries", "Win64");
        Assert.Equal("optiscaler", File.ReadAllText(Path.Combine(exeFolder, "dxgi.dll")));
        Assert.Equal("agility", File.ReadAllText(Path.Combine(exeFolder, "D3D12_Optiscaler", "D3D12Core.dll")));
        Assert.False(File.Exists(Path.Combine(exeFolder, "setup_windows.bat")));
        var ini = File.ReadAllText(Path.Combine(exeFolder, "OptiScaler.ini"));
        Assert.Equal("fsr31", IniText.Read(ini, "Upscalers.Dx12Upscaler"));
        Assert.Equal("2.00", IniText.Read(ini, "QualityOverrides.QualityRatioPerformance"));
        Assert.Equal("0.30", IniText.Read(ini, "Sharpness.Sharpness"));
        Assert.Contains("\r\n", ini);
        Assert.Equal("dxgi.dll", install.Proxy);
        Assert.Equal(exeFolder, install.Target);
        Assert.Contains("FrameGen.Enabled", install.Managed);

        Assert.Empty(OptiScalerInstaller.Uninstall(install));
        Assert.Equal(before, Snapshot(_game));
    }

    [Fact]
    public async Task ANewVersionReplacesTheOldOneAndStillRestoresTheGame()
    {
        Write(_game, "Binaries/Win64/dxgi.dll", "game's own dxgi");
        var before = Snapshot(_game);
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35");
        var first = await installer.InstallAsync(Analysis, null, new OptiScalerInstallRequest { Build = "fsr-3.1" }, null, _ => false, null, CancellationToken.None);

        var second = await installer.InstallAsync(Analysis, null, new OptiScalerInstallRequest { Build = "fsr-4.1.1", Proxy = "version.dll" },
            first, _ => false, null, CancellationToken.None);

        var exeFolder = Path.Combine(_game, "Binaries", "Win64");
        Assert.Equal("game's own dxgi", File.ReadAllText(Path.Combine(exeFolder, "dxgi.dll")));
        Assert.Equal("winmm.dll", first.Proxy);
        Assert.False(File.Exists(Path.Combine(exeFolder, "winmm.dll")));
        Assert.Equal("optiscaler", File.ReadAllText(Path.Combine(exeFolder, "version.dll")));
        Assert.False(File.Exists(Path.Combine(exeFolder, "amdxcffx64.dll")));
        OptiScalerInstaller.Uninstall(second);
        Assert.Equal(before, Snapshot(_game));
    }

    [Fact]
    public async Task AFailedDownloadLeavesTheGameAndThePreviousInstallAlone()
    {
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35");
        var first = await installer.InstallAsync(Analysis, null, new OptiScalerInstallRequest { Build = "fsr-3.1" }, null, _ => false, null, CancellationToken.None);
        var installed = Snapshot(_game);

        var error = await Assert.ThrowsAsync<AssetException>(() => installer.InstallAsync(Analysis, null,
            new OptiScalerInstallRequest { Build = "fsr-4.0.2c" }, first, path => path == first.Target, null, CancellationToken.None));

        Assert.Equal("download_failed", error.Code);
        Assert.Equal(installed, Snapshot(_game));
    }

    [Fact]
    public async Task AFileThatWillNotComeOutStopsTheReinstallAndKeepsTheGamesOriginal()
    {
        var target = Analysis().Target!;
        Write(target, "dxgi.dll", "game's own dxgi");
        var before = Snapshot(_game);
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35");
        var release = Unpacked(Catalog.Asset(Catalog.Archives["optiscaler"])!);
        GameFiles.Apply(target, new[] { new KeyValuePair<string, string>("dxgi.dll", Path.Combine(release, "OptiScaler.dll")) }, "[Log]");
        var first = new InstalledUpscaler { Build = "fsr-3.1", Target = target, Proxy = "dxgi.dll" };
        var removed = 0;

        UpscalerException error;
        using (new FileStream(Path.Combine(first.Target, "dxgi.dll"), FileMode.Open, FileAccess.Read, FileShare.None))
        {
            error = await Assert.ThrowsAsync<UpscalerException>(() => installer.InstallAsync(Analysis, null,
                new OptiScalerInstallRequest { Build = "fsr-4.1.1", Proxy = "winmm.dll" }, first, path => path == first.Target, null, CancellationToken.None,
                previousRemoved: _ => removed++));
        }

        Assert.Equal("running", error.Code);
        Assert.Equal(0, removed);
        Assert.Equal("game's own dxgi", File.ReadAllText(Path.Combine(first.Target, GameManifest.Folder, "backup", "dxgi.dll")));
        OptiScalerInstaller.Uninstall(first);
        Assert.Equal(before, Snapshot(_game));
    }

    [Fact]
    public async Task AModThatBringsItsOwnOptiScalerIniIsRefusedBeforeThePreviousInstallComesOut()
    {
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35");
        var first = await installer.InstallAsync(Analysis, null, new OptiScalerInstallRequest { Build = "fsr-3.1" }, null, _ => false, null, CancellationToken.None);
        var installed = Snapshot(_game);
        Write(_root, "mod/OptiScaler.ini", "[mod]");
        var mod = new UserModInstall
        {
            GameRoot = _game,
            Target = "Binaries/Win64",
            Sources = new[] { new KeyValuePair<string, string>(GameFiles.IniName, Path.Combine(_root, "mod", "OptiScaler.ini")) },
        };

        var error = await Assert.ThrowsAsync<UpscalerException>(() => installer.InstallAsync(Analysis, null,
            new OptiScalerInstallRequest { Build = "fsr-3.1" }, first, path => path == first.Target, null, CancellationToken.None, mod: mod));

        Assert.Equal("mod_conflict", error.Code);
        Assert.Equal(installed, Snapshot(_game));
    }

    [Fact]
    public async Task ThePreviousInstallIsReportedGoneBeforeALaterFailure()
    {
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35");
        var first = await installer.InstallAsync(Analysis, null, new OptiScalerInstallRequest { Build = "fsr-3.1" }, null, _ => false, null, CancellationToken.None);
        var calls = 0;
        var removed = 0;
        GameAnalysis ForeignOnceEmptied()
        {
            var analysis = Analyzed();
            return ++calls == 1 ? analysis : new GameAnalysis(analysis.Candidates, analysis.Exe, analysis.Apis, false, analysis.Target,
                analysis.Inputs, analysis.DllTargets, null, false, true, null);
        }

        var error = await Assert.ThrowsAsync<UpscalerException>(() => installer.InstallAsync(ForeignOnceEmptied, null,
            new OptiScalerInstallRequest { Build = "fsr-3.1" }, first, path => path == first.Target, null, CancellationToken.None, previousRemoved: _ => removed++));

        Assert.Equal("foreign", error.Code);
        Assert.Equal(1, removed);
        Assert.Null(GameFiles.ReadManifest(first.Target));
    }

    [Theory]
    [InlineData("fsr-4.1.2-dll", "engine_unsupported")]
    [InlineData("nope", "unknown_build")]
    public async Task OnlyOptiScalerBuildsInstallHere(string build, string code)
    {
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35");
        var error = await Assert.ThrowsAsync<UpscalerException>(() => installer.InstallAsync(Analysis, null,
            new OptiScalerInstallRequest { Build = build }, null, _ => false, null, CancellationToken.None));
        Assert.Equal(code, error.Code);
    }

    [Fact]
    public async Task AnUnknownProxyIsRefused()
    {
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35");
        var error = await Assert.ThrowsAsync<UpscalerException>(() => installer.InstallAsync(Analysis, null,
            new OptiScalerInstallRequest { Build = "fsr-3.1", Proxy = "kernel32.dll" }, null, _ => false, null, CancellationToken.None));
        Assert.Equal("invalid_proxy", error.Code);
    }

    [Fact]
    public async Task AntiCheatNeedsConfirmation()
    {
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35");
        var error = await Assert.ThrowsAsync<UpscalerException>(() => installer.InstallAsync(() => Analyzed(antiCheat: true), null,
            new OptiScalerInstallRequest { Build = "fsr-3.1" }, null, _ => false, null, CancellationToken.None));
        Assert.Equal("anti_cheat", error.Code);
    }

    [Fact]
    public async Task AConfirmedAntiCheatInstallIsRecordedAndAPlainOneIsNot()
    {
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35");
        var confirmed = await installer.InstallAsync(() => Analyzed(antiCheat: true), null,
            new OptiScalerInstallRequest { Build = "fsr-3.1", ConfirmAntiCheat = true }, null, _ => false, null, CancellationToken.None);
        Assert.True(confirmed.AntiCheatAccepted);
        GameFiles.Remove(confirmed.Target);

        var plain = await installer.InstallAsync(() => Analyzed(), null,
            new OptiScalerInstallRequest { Build = "fsr-3.1", ConfirmAntiCheat = true }, null, _ => false, null, CancellationToken.None);
        Assert.False(plain.AntiCheatAccepted);
    }

    [Fact]
    public async Task AnrFrameGenGoesInBesideOptiScalerTenAndComesOutWithIt()
    {
        var before = Snapshot(_game);
        var nightly = Unpacked(Catalog.Asset("optiscaler-10-nightly")!);
        Write(nightly, "OptiScaler.dll", "optiscaler 10");
        Write(nightly, "OptiScaler.ini", "[Upscalers]\r\nDx12Upscaler=auto\r\n");
        Write(nightly, "OptiScaler/fakenvapi.dll", "fakenvapi");
        var addOn = Unpacked(Catalog.Asset(Catalog.AnrFrameGen)!);
        Write(addOn, Catalog.AnrProvider + "/dlssg/nvngx_dlssg.dll", "anr fg");
        Write(addOn, Catalog.AnrProvider + "/models/fg.bin", "model");
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35");

        var install = await installer.InstallAsync(Dlss, null, new OptiScalerInstallRequest
        {
            Build = "fsr-4.1.2-beta",
            Choice = new UpscalerChoice { FrameGen = true, FrameGenRoute = "anr" },
        }, null, _ => false, null, CancellationToken.None);

        var custom = Path.Combine(_game, "Binaries", "Win64", "OptiScaler", "custom", Catalog.AnrProvider);
        Assert.True(install.Anr);
        Assert.Equal("anr fg", File.ReadAllText(Path.Combine(custom, "dlssg", "nvngx_dlssg.dll")));
        Assert.Equal("model", File.ReadAllText(Path.Combine(custom, "models", "fg.bin")));
        OptiScalerInstaller.Uninstall(install);
        Assert.Equal(before, Snapshot(_game));
    }

    [Theory]
    [InlineData(false, false)]
    [InlineData(false, true)]
    [InlineData(true, false)]
    public async Task HelixSrFrameGenInstallsOnlyItsAddonAndRemovesItExactly(bool foreignFile, bool deepRockGalactic)
    {
        var nightly = Unpacked(Catalog.Asset(Catalog.Archives["optiscaler_beta"])!);
        Write(nightly, "OptiScaler.dll", "optiscaler 10");
        Write(nightly, "OptiScaler.ini", "[Upscalers]\nDx12Upscaler=auto\n[FrameGen]\nDisableHudless=false\n");
        const string relative = "OptiScaler/custom/HelixSR-FG/dlssg";
        var custom = Path.Combine(_game, "Binaries", "Win64", relative);
        if (foreignFile)
        {
            Write(custom, "helixsr.ini", "externally managed");
        }
        var before = Snapshot(_game);
        var addOn = Catalog.Asset(Catalog.Archives["helixsr"])!;
        var zipPath = _cache.FilePath(addOn);
        Directory.CreateDirectory(Path.GetDirectoryName(zipPath)!);
        using (var zip = ZipFile.Open(zipPath, ZipArchiveMode.Create))
        {
            var package = Path.GetFileNameWithoutExtension(zipPath) + "/helixsr-scaler/";
            void Add(string name, string content)
            {
                using var writer = new StreamWriter(zip.CreateEntry(package + name).Open());
                writer.Write(content);
            }
            Add(relative + "/nvngx_dlssg.dll", "helix fg");
            Add(relative + "/helixsr.ini", "[DlssFrameGeneration]\nMaxGeneratedFrames = 5\n");
            Add("OptiScaler.dll", "other engine");
        }
        var installer = new OptiScalerInstaller(Catalog, _cache, "rdna35");

        var recipes = Path.Combine(AppContext.BaseDirectory, "Data", "GameRecipes");
        var files = Directory.EnumerateFiles(recipes, "*.json", SearchOption.AllDirectories)
            .Where(file => Path.GetFileName(file) != "schema.json")
            .ToDictionary(file => Path.GetRelativePath(recipes, file).Replace('\\', '/'), File.ReadAllBytes);
        var recipe = deepRockGalactic ? new RecipeResolver(RecipeCatalog.Load(files))
            .Resolve("548430", "optiscaler", "windows", "x86_64", null, new InMemoryFileSystem(windows: true), _game) : null;

        Task<InstalledUpscaler> Install() => installer.InstallAsync(Dlss, recipe, new OptiScalerInstallRequest
        {
            Build = "fsr-4.1.2-beta",
            Choice = new UpscalerChoice { FrameGen = true, FrameGenRoute = "helixsr-fg" },
        }, null, _ => false, null, CancellationToken.None);

        if (foreignFile)
        {
            var error = await Assert.ThrowsAsync<UpscalerException>(Install);
            Assert.Equal("helixsr_fg_conflict", error.Code);
            Assert.Equal(before, Snapshot(_game));
            return;
        }

        var install = await Install();
        Assert.False(Directory.Exists(_cache.Unpacked(addOn)));
        Assert.Equal("helix fg", File.ReadAllText(Path.Combine(custom, "nvngx_dlssg.dll")));
        Assert.Equal("1", IniText.Read(File.ReadAllText(Path.Combine(custom, "helixsr.ini")), "DlssFrameGeneration.MaxGeneratedFrames"));
        Assert.Equal("optiscaler 10", File.ReadAllText(Path.Combine(install.Target, "dxgi.dll")));
        var ini = File.ReadAllText(Path.Combine(install.Target, "OptiScaler.ini"));
        Assert.Equal("nvngxfg", IniText.Read(ini, "FrameGen.FGInput"));
        Assert.Equal("HelixSR-FG", IniText.Read(ini, "FrameGen.FGNvngxReplacement"));
        Assert.Equal(deepRockGalactic ? "true" : "auto", IniText.Read(ini, UpscalerSettings.DisableHudless));
        if (deepRockGalactic)
        {
            var state = new UpscalerStateStore(Path.Combine(_root, "state.json"));
            state.SetInstall("548430", install, 1);
            var prior = state.Install("548430")!.Install.HelixHudlessBefore;
            Assert.Equal("false", prior);
            var off = UpscalerSettings.HelixColorOverrides(UpscalerSettings.FrameGenOff(install), false, "true", prior, out var receipt);
            Assert.Equal("false", IniText.Read(IniText.Apply(ini, off), UpscalerSettings.DisableHudless));
            Assert.Null(receipt);
        }
        Assert.Equal("helixsr-fg", install.InstalledFgProvider);
        Assert.False(install.Anr);
        Assert.Empty(OptiScalerInstaller.Uninstall(install));
        Assert.Equal(before, Snapshot(_game));
    }

    [Fact]
    public async Task AnrNeedsAGpuItIsBuiltFor()
    {
        var error = await Assert.ThrowsAsync<UpscalerException>(() => new OptiScalerInstaller(Catalog, _cache, "nvidia").InstallAsync(Dlss, null,
            new OptiScalerInstallRequest { Build = "fsr-4.1.2-beta", Choice = new UpscalerChoice { FrameGen = true, FrameGenRoute = "anr" } },
            null, _ => false, null, CancellationToken.None));
        Assert.Equal("anr_build", error.Code);
    }

    private GameAnalysis Dlss() => new(
        Array.Empty<ExeCandidate>(), "Binaries/Win64/Game.exe", new[] { "d3d12", "dxgi" }, false, Path.Combine(_game, "Binaries", "Win64"),
        new[] { new KeyValuePair<string, IReadOnlyList<string>>("dlss", new[] { "Binaries/Win64/nvngx_dlss.dll" }),
                new KeyValuePair<string, IReadOnlyList<string>>("dlssg", new[] { "Binaries/Win64/nvngx_dlssg.dll" }) },
        Array.Empty<string>(), null, false, false, null);

    public void Dispose()
    {
        if (Directory.Exists(_root))
        {
            Directory.Delete(_root, true);
        }
    }

    private GameAnalysis Analysis() => Analyzed();

    private GameAnalysis Analyzed(bool antiCheat = false, string? antiCheatKind = null) => new(
        Array.Empty<ExeCandidate>(), "Binaries/Win64/Game.exe", new[] { "d3d12", "dxgi" }, false, Path.Combine(_game, "Binaries", "Win64"),
        new[] { new KeyValuePair<string, IReadOnlyList<string>>("fsr31", new[] { "Binaries/Win64/amd_fidelityfx_dx12.dll" }) },
        Array.Empty<string>(), null, antiCheat, false, null, antiCheatKind);

    private string Unpacked(UpscalerAsset asset)
    {
        var folder = Path.Combine(_root, "cache", asset.Sha256, "unpacked");
        Write(folder, ".complete", asset.Sha256);
        return folder;
    }
}
