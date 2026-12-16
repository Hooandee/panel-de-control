using System.IO.Compression;
using System.Security.Cryptography;
using System.Text.Json;
using PanelDeControl.Core.Steam;
using PanelDeControl.Core.Upscalers;

namespace PanelDeControl.Hardware.Upscalers;

public sealed partial class UpscalerService
{
    private const string SparkingId = "1790600";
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
            if (archive is null)
            {
                var manifest = SparkingManifest(app) ?? throw new UpscalerException("not_patched");
                foreach (var member in recipe.GetProperty("files").EnumerateArray())
                {
                    var name = member.GetString()!;
                    var path = Path.Combine(target, name);
                    var digest = manifest.Files.FirstOrDefault(pair => pair.Key == name).Value;
                    if (UserFiles.IsLink(path) || digest is not null && File.Exists(path) && GameFiles.Sha256(path) != digest)
                    {
                        throw new UpscalerException("dll_conflict");
                    }
                }
                if (!manifest.Incomplete && File.Exists(ini))
                {
                    Directory.CreateDirectory(StateFolder);
                    File.Copy(ini, saved, true);
                }
                var logFile = Path.Combine(target, "Upscaler", "Upscaler.log");
                if (File.Exists(logFile))
                {
                    File.Delete(logFile);
                }
                try
                {
                    if (GameFiles.Remove(target).Count != 0)
                    {
                        throw new UpscalerException("dll_conflict");
                    }
                }
                finally
                {
                    lock (scanLock)
                    {
                        scans.Remove(SparkingId);
                    }
                }
            }
            else
            {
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
                    var sources = new List<KeyValuePair<string, string>>();
                    foreach (var member in recipe.GetProperty("files").EnumerateArray())
                    {
                        var name = member.GetString()!;
                        var path = Path.Combine(staging.FullName, Path.GetFileName(name));
                        zip.GetEntry(name)!.ExtractToFile(path);
                        sources.Add(new(name, path));
                    }
                    var settings = Path.Combine(staging.FullName, "Upscaler.ini");
                    if (File.Exists(saved))
                    {
                        File.Copy(saved, settings);
                    }
                    else
                    {
                        File.WriteAllText(settings, "[Upscaler]\r\nEnableUpscaler=1\r\nUpscaler=1\r\nFsrVersion=4\r\nFsr4ForceInt8=1\r\nEnableFrameGen=0\r\nFrameGenBackend=1\r\n");
                    }
                    sources.Insert(0, new(SparkingIni, settings));
                    var current = steam.Find(SparkingId) ?? throw new UpscalerException("not_installed");
                    GameGuards.EnsureCanInstall(current, runningImages());
                    if (current.Root != app.Root || current.BuildId != app.BuildId || HasLink(app.Root, anchor)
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
                    lock (scanLock)
                    {
                        scans.Remove(SparkingId);
                    }
                }
            }
        }
        return Ok(game: Game(SparkingId));
    }
}
