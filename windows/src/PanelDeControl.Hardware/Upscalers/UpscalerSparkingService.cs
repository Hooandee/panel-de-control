using System.IO.Compression;
using System.Security.Cryptography;
using System.Text.Json;
using PanelDeControl.Core.Steam;
using PanelDeControl.Core.Upscalers;

namespace PanelDeControl.Hardware.Upscalers;

public sealed partial class UpscalerService
{
    private const string SparkingId = "1790600";
    private const string SparkingFlag = "-dx12";
    private readonly SemaphoreSlim sparkingLock = new(1, 1);
    private const string SparkingIni = "Upscaler/Upscaler.ini";
    private static readonly Lazy<JsonElement> SparkingRecipe = new(() =>
    {
        using var stream = typeof(UpscalerService).Assembly.GetManifestResourceStream("PanelDeControl.Hardware.Upscalers.eclipse.json")!;
        using var document = JsonDocument.Parse(stream);
        return document.RootElement.GetProperty(SparkingId).Clone();
    });

    private static string SparkingTarget(SteamApp app) =>
        Path.GetDirectoryName(Path.Combine(app.Root, SparkingRecipe.Value.GetProperty("anchor").GetString()!.Replace('/', Path.DirectorySeparatorChar)))!;

    private static GameManifest? SparkingManifest(SteamApp app) =>
        app.AppId == SparkingId && GameFiles.ReadManifest(SparkingTarget(app)) is { Engine: "dll" } manifest
            && manifest.Owned.Contains(SparkingIni) ? manifest : null;

    private bool SparkingFilesMatch(string target, GameManifest manifest, bool removing = false)
    {
        try
        {
            foreach (var member in SparkingRecipe.Value.GetProperty("files").EnumerateArray())
            {
                var name = member.GetString()!;
                var path = Path.Combine(target, name);
                var digest = manifest.Files.FirstOrDefault(pair => pair.Key == name).Value;
                if (HasLink(target, name))
                {
                    return false;
                }
                if (digest is null || !File.Exists(path))
                {
                    if (removing) continue;
                    return false;
                }
                if (GameFiles.Sha256(path) != digest)
                {
                    return false;
                }
            }
            return removing || File.Exists(Path.Combine(target, SparkingIni)) && !HasLink(target, SparkingIni);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            return false;
        }
    }

    // Standalone mods have no InstalledUpscaler. Migrate once: after confirmation,
    // reopening the game must not override a graphics API the player chose later.
    private async Task SyncSparkingLaunchAsync(UpscalerGameDetail? game)
    {
        var receipt = store.SparkingLaunch;
        var active = game?.Mod is { Applied: true } && UpscalerModNeed.Sparking(game)
            && steam.Find(SparkingId) is { } app && SparkingManifest(app) is not null;
        if (active && receipt is "owned" or "existing") return;
        if (!active && (game?.Mod is not null || receipt is null)) return;

        if (game is not null) game.LaunchPending = true;
        try
        {
            if (!active && receipt == "existing")
            {
                store.SparkingLaunch = null;
                if (game is not null) game.LaunchPending = null;
                return;
            }
            if (!active && receipt != "removing") store.SparkingLaunch = "removing";
            if (launchOptions is null) return;
            var id = long.Parse(SparkingId, System.Globalization.CultureInfo.InvariantCulture);
            var read = await launchOptions.ReadAsync(id, CancellationToken.None).ConfigureAwait(false);
            if (!read.Succeeded || read.Value is not { } current
                || LaunchOptionsComposer.ToggleFlag(current, SparkingFlag, active) is not { } next)
            {
                log("upscalers.launch", $"appid={SparkingId} result=pending step=read");
                return;
            }
            if (next != current)
            {
                if (active && receipt != "pending")
                {
                    // An unconfirmed write can still have reached Steam.
                    store.SparkingLaunch = "pending";
                }
                var write = await launchOptions.WriteAsync(id, next, false, CancellationToken.None).ConfigureAwait(false);
                if (write.Outcome != SteamLaunchOptionsOutcome.Written)
                {
                    log("upscalers.launch", $"appid={SparkingId} result=pending step=write reason={write.Reason}");
                    return;
                }
            }
            store.SparkingLaunch = !active ? null : next == current && receipt is null ? "existing" : "owned";
            if (game is not null) game.LaunchPending = null;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or OperationCanceledException)
        {
            log("upscalers.launch", error.GetType().Name);
        }
    }

    private UpscalersResponse ChangeSparking(string? archive)
    {
        lock (settingsLock)
        {
            EnsureNoJob(null);
            var app = steam.Find(SparkingId) ?? throw new UpscalerException("not_installed");
            GameGuards.EnsureCanInstall(app, runningImages());
            var recipe = SparkingRecipe.Value;
            var anchor = recipe.GetProperty("anchor").GetString()!;
            var target = SparkingTarget(app);
            if (app.IsShortcut || app.IsXbox || app.IsProtected || HasLink(app.Root, anchor)
                || !File.Exists(Path.Combine(app.Root, anchor)) || UserFiles.IsLink(Path.Combine(target, "Upscaler")))
            {
                throw new UpscalerException("unsafe_folder");
            }

            var saved = Path.Combine(StateFolder, "dbsz-settings.ini");
            var ini = Path.Combine(target, SparkingIni);
            if (UserFiles.IsLink(ini) || UserFiles.IsLink(saved))
            {
                throw new UpscalerException("unsafe_folder");
            }
            try
            {
                if (archive is null)
                {
                    RemoveSparking(app, target, ini, saved);
                }
                else
                {
                    InstallSparking(app, target, archive, saved);
                }
            }
            finally
            {
                ForgetScan(SparkingId);
            }
        }
        return Ok(game: Game(SparkingId));
    }

    private void RemoveSparking(SteamApp app, string target, string ini, string saved)
    {
        var manifest = SparkingManifest(app) ?? throw new UpscalerException("not_patched");
        if (!SparkingFilesMatch(target, manifest, removing: true))
        {
            throw new UpscalerException("dll_conflict");
        }
        if (!manifest.Incomplete && File.Exists(ini))
        {
            Directory.CreateDirectory(StateFolder);
            File.Copy(ini, saved, true);
        }
        var log = Path.Combine(target, "Upscaler", "Upscaler.log");
        if (File.Exists(log))
        {
            File.Delete(log);
        }
        if (GameFiles.Remove(target).Count != 0)
        {
            throw new UpscalerException("dll_conflict");
        }
    }

    private void InstallSparking(SteamApp app, string target, string archive, string saved)
    {
        var recipe = SparkingRecipe.Value;
        if (app.BuildId != recipe.GetProperty("build").ToString())
        {
            throw new UpscalerException("mod_layout");
        }
        using var input = File.OpenRead(archive);
        if (!Convert.ToHexString(SHA256.HashData(input)).Equals(recipe.GetProperty("sha256").GetString(), StringComparison.OrdinalIgnoreCase))
        {
            throw new UpscalerException("mod_layout");
        }
        input.Position = 0;
        using var zip = new ZipArchive(input);
        var staging = Directory.CreateTempSubdirectory("pdc-dbsz-");
        try
        {
            var settings = Path.Combine(staging.FullName, "Upscaler.ini");
            if (File.Exists(saved))
            {
                File.Copy(saved, settings);
            }
            else
            {
                File.WriteAllText(settings, "[Upscaler]\r\nEnableUpscaler=1\r\nUpscaler=1\r\nFsrVersion=4\r\nFsr4ForceInt8=1\r\nEnableFrameGen=0\r\nFrameGenBackend=1\r\n");
            }
            var sources = new List<KeyValuePair<string, string>> { new(SparkingIni, settings) };
            foreach (var member in recipe.GetProperty("files").EnumerateArray())
            {
                var name = member.GetString()!;
                var path = Path.Combine(staging.FullName, Path.GetFileName(name));
                zip.GetEntry(name)!.ExtractToFile(path);
                sources.Add(new(name, path));
            }
            var current = steam.Find(SparkingId) ?? throw new UpscalerException("not_installed");
            GameGuards.EnsureCanInstall(current, runningImages());
            if (current.Root != app.Root || current.BuildId != app.BuildId || HasLink(app.Root, recipe.GetProperty("anchor").GetString()!)
                || store.Install(SparkingId) is not null || userMods.Status(SparkingId) is not null
                || Directory.EnumerateFileSystemEntries(target).Select(Path.GetFileName).Any(name =>
                    name is not null && (ForeignUpscalerIdentity.ProxyNames.Contains(name, StringComparer.OrdinalIgnoreCase)
                        || name.ToLowerInvariant() is "upscaler" or "optiscaler.ini" or "dinput8.dll" or GameManifest.Folder)))
            {
                throw new UpscalerException("dll_conflict");
            }
            GameFiles.Apply(target, sources, null, owned: new[] { SparkingIni });
        }
        finally
        {
            staging.Delete(true);
        }
    }
}
