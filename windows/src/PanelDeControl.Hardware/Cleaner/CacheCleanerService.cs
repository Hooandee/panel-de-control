using System.Diagnostics;
using PanelDeControl.Core.Cleaner;
using PanelDeControl.Core.Steam;

namespace PanelDeControl.Hardware.Cleaner;

/// <summary>
/// Finds and empties the shader caches games fill. They are always rebuilt, so nothing the person made is ever touched:
/// only files below these fixed folders are removed, links are not followed and the folders themselves stay.
/// </summary>
public sealed class CacheCleanerService(
    string localAppData,
    string localLowAppData,
    Func<IReadOnlyList<string>> steamLibraries,
    Func<string, SteamApp?> findGame,
    Func<bool> gameRunning)
{
    /// <summary>The widget waits two minutes for an answer, and nothing may be removed after it stops waiting.</summary>
    private static readonly TimeSpan CleaningLimit = TimeSpan.FromSeconds(90);
    private static readonly TimeSpan GameCheckInterval = TimeSpan.FromSeconds(1);

    private const string UnknownPrefix = "steam.unknown:";

    private readonly object gate = new();

    private sealed record Cache(CacheItem Item, IReadOnlyList<string> Folders);

    public CleanerResponse Handle(CleanerRequest request, CancellationToken cancellationToken)
    {
        var clock = Stopwatch.StartNew();
        lock (gate)
        {
            return request.Command switch
            {
                CleanerCommand.Scan => Describe(CleanerStatus.Ready, cancellationToken),
                CleanerCommand.Clean => Clean(request.Ids ?? [], clock, cancellationToken),
                _ => CleanerResponse.Failed(CleanerStatus.Rejected, "cleaner_request_invalid"),
            };
        }
    }

    private CleanerResponse Clean(string[] ids, Stopwatch clock, CancellationToken cancellationToken)
    {
        var chosen = Find().Where(cache => ids.Contains(cache.Item.Id)).ToArray();
        if (chosen.Length == 0)
        {
            // Also when the games behind a choice are no longer the ones that were shown.
            return Describe(CleanerStatus.Rejected, cancellationToken, "cleaner_list_changed");
        }

        long removed = 0;
        var kept = 0;
        string? stopped = null;
        var nextGameCheck = TimeSpan.Zero;
        foreach (var file in chosen.SelectMany(cache => cache.Folders).SelectMany(Files))
        {
            cancellationToken.ThrowIfCancellationRequested();
            if (clock.Elapsed >= CleaningLimit)
            {
                stopped = "cleaner_unfinished";
                break;
            }

            // Without its shaders a running game stutters, and one can start at any moment.
            if (clock.Elapsed >= nextGameCheck)
            {
                if (gameRunning())
                {
                    stopped = "cleaner_game_running";
                    break;
                }

                nextGameCheck = clock.Elapsed + GameCheckInterval;
            }

            if (CacheFiles.Delete(file.FullName) is { } length)
            {
                removed += length;
            }
            else if (File.Exists(file.FullName))
            {
                kept++;
            }
        }

        var response = Describe(stopped == "cleaner_game_running" ? CleanerStatus.Rejected : CleanerStatus.Cleaned, cancellationToken, stopped);
        response.RemovedBytes = removed;
        response.KeptFiles = kept;
        return response;
    }

    private CleanerResponse Describe(CleanerStatus status, CancellationToken cancellationToken, string? errorCode = null)
    {
        var items = new List<CacheItem>();
        foreach (var cache in Find())
        {
            foreach (var file in cache.Folders.SelectMany(Files))
            {
                cancellationToken.ThrowIfCancellationRequested();
                try
                {
                    cache.Item.Bytes += file.Length;
                }
                catch (IOException)
                {
                }
            }

            if (cache.Item.Bytes > 0)
            {
                items.Add(cache.Item);
            }
        }

        return new CleanerResponse
        {
            Status = status,
            ErrorCode = errorCode,
            GameRunning = gameRunning(),
            Items = items.OrderByDescending(item => item.Bytes).ToArray(),
        };
    }

    private IEnumerable<Cache> Find()
    {
        yield return Fixed("driver.nvidia", CacheKind.Driver, "NVIDIA",
            CacheFiles.Folder(localAppData, "NVIDIA", "DXCache"),
            CacheFiles.Folder(localAppData, "NVIDIA", "GLCache"),
            CacheFiles.Folder(localLowAppData, "NVIDIA", "PerDriverVersion", "DXCache"),
            CacheFiles.Folder(localLowAppData, "NVIDIA", "PerDriverVersion", "GLCache"));
        yield return Fixed("driver.amd", CacheKind.Driver, "AMD",
            CacheFiles.Folder(localAppData, "AMD", "DxCache"),
            CacheFiles.Folder(localAppData, "AMD", "DxcCache"),
            CacheFiles.Folder(localAppData, "AMD", "Dx9Cache"),
            CacheFiles.Folder(localAppData, "AMD", "OglCache"),
            CacheFiles.Folder(localAppData, "AMD", "VkCache"),
            CacheFiles.Folder(localLowAppData, "AMD", "DxCache"),
            CacheFiles.Folder(localLowAppData, "AMD", "DxcCache"));
        yield return Fixed("driver.intel", CacheKind.Driver, "Intel",
            CacheFiles.Folder(localAppData, "Intel", "ShaderCache"),
            CacheFiles.Folder(localLowAppData, "Intel", "ShaderCache"));
        yield return Fixed("directx", CacheKind.DirectX, string.Empty, CacheFiles.Folder(localAppData, "D3DSCache"));

        var games = new SortedDictionary<string, List<string>>(StringComparer.Ordinal);
        foreach (var library in steamLibraries())
        {
            foreach (var appId in SteamCaches(library))
            {
                if (CacheFiles.Folder(library, "steamapps", "shadercache", appId) is { } folder)
                {
                    (games.TryGetValue(appId, out var known) ? known : games[appId] = []).Add(folder);
                }
            }
        }

        var unknown = new SortedDictionary<string, List<string>>(StringComparer.Ordinal);
        foreach (var (appId, folders) in games)
        {
            if (findGame(appId) is not { } app)
            {
                unknown.Add(appId, folders);
            }
            else if (app.UpdateState != SteamUpdateState.Running)
            {
                yield return Fixed("steam." + appId, CacheKind.Steam, app.Name, folders.ToArray());
            }
        }

        // Games that were removed, or added by hand and no longer listed: without a name they only make sense together.
        // The id carries them all, so a choice made on one list never cleans a game that joined afterwards.
        yield return Fixed(UnknownPrefix + string.Join(',', unknown.Keys), CacheKind.Steam, string.Empty, unknown.Values.SelectMany(folders => folders).ToArray());
    }

    private static Cache Fixed(string id, CacheKind kind, string name, params string?[] folders) =>
        new(new CacheItem { Id = id, Kind = kind, Name = name }, folders.OfType<string>().ToArray());

    private static string[] SteamCaches(string library)
    {
        try
        {
            return CacheFiles.Folder(library, "steamapps", "shadercache") is { } root
                ? new DirectoryInfo(root).GetDirectories().Select(folder => folder.Name).Where(name => name.All(char.IsAsciiDigit)).ToArray()
                : [];
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
            return [];
        }
    }

    private static IEnumerable<FileInfo> Files(string folder)
    {
        var pending = new Stack<DirectoryInfo>([new DirectoryInfo(folder)]);
        while (pending.TryPop(out var current))
        {
            FileSystemInfo[] entries;
            try
            {
                entries = current.GetFileSystemInfos();
            }
            catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
            {
                continue;
            }

            foreach (var entry in entries.Where(entry => (entry.Attributes & FileAttributes.ReparsePoint) == 0))
            {
                if (entry is DirectoryInfo inner)
                {
                    pending.Push(inner);
                }
                else
                {
                    yield return (FileInfo)entry;
                }
            }
        }
    }
}
