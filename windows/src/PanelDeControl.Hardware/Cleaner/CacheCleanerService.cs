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
    private readonly object gate = new();

    private sealed record Cache(CacheItem Item, IReadOnlyList<string> Folders);

    public CleanerResponse Handle(CleanerRequest request, CancellationToken cancellationToken)
    {
        lock (gate)
        {
            return request.Command switch
            {
                CleanerCommand.Scan => Describe(CleanerStatus.Ready, cancellationToken),
                CleanerCommand.Clean => Clean(request.Ids ?? [], cancellationToken),
                _ => CleanerResponse.Failed(CleanerStatus.Rejected, "cleaner_request_invalid"),
            };
        }
    }

    private CleanerResponse Clean(string[] ids, CancellationToken cancellationToken)
    {
        var chosen = Find().Where(cache => ids.Contains(cache.Item.Id)).ToArray();
        if (chosen.Length == 0)
        {
            return CleanerResponse.Failed(CleanerStatus.Rejected, "cleaner_nothing_chosen");
        }

        long removed = 0;
        var kept = 0;
        foreach (var cache in chosen)
        {
            // Without its shaders a running game stutters, and a game can start while the others are being cleaned.
            if (gameRunning())
            {
                var stopped = Describe(CleanerStatus.Rejected, cancellationToken);
                stopped.ErrorCode = "cleaner_game_running";
                stopped.RemovedBytes = removed;
                stopped.KeptFiles = kept;
                return stopped;
            }

            foreach (var file in cache.Folders.SelectMany(Files))
            {
                cancellationToken.ThrowIfCancellationRequested();
                try
                {
                    var length = file.Length;
                    file.Delete();
                    removed += length;
                }
                catch (FileNotFoundException)
                {
                }
                catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
                {
                    kept++;
                }
            }
        }

        var response = Describe(CleanerStatus.Cleaned, cancellationToken);
        response.RemovedBytes = removed;
        response.KeptFiles = kept;
        return response;
    }

    private CleanerResponse Describe(CleanerStatus status, CancellationToken cancellationToken)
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
            GameRunning = gameRunning(),
            Items = items.OrderByDescending(item => item.Bytes).ToArray(),
        };
    }

    private IEnumerable<Cache> Find()
    {
        yield return Fixed("driver.nvidia", CacheKind.Driver, "NVIDIA",
            Path.Combine(localAppData, "NVIDIA", "DXCache"),
            Path.Combine(localAppData, "NVIDIA", "GLCache"),
            Path.Combine(localLowAppData, "NVIDIA", "PerDriverVersion", "DXCache"),
            Path.Combine(localLowAppData, "NVIDIA", "PerDriverVersion", "GLCache"));
        yield return Fixed("driver.amd", CacheKind.Driver, "AMD",
            Path.Combine(localAppData, "AMD", "DxCache"),
            Path.Combine(localAppData, "AMD", "DxcCache"),
            Path.Combine(localAppData, "AMD", "Dx9Cache"),
            Path.Combine(localAppData, "AMD", "OglCache"),
            Path.Combine(localAppData, "AMD", "VkCache"),
            Path.Combine(localLowAppData, "AMD", "DxCache"),
            Path.Combine(localLowAppData, "AMD", "DxcCache"));
        yield return Fixed("driver.intel", CacheKind.Driver, "Intel",
            Path.Combine(localAppData, "Intel", "ShaderCache"),
            Path.Combine(localLowAppData, "Intel", "ShaderCache"));
        yield return Fixed("directx", CacheKind.DirectX, string.Empty, Path.Combine(localAppData, "D3DSCache"));

        var games = new Dictionary<string, List<string>>();
        foreach (var library in steamLibraries())
        {
            var root = new DirectoryInfo(Path.Combine(library, "steamapps", "shadercache"));
            foreach (var folder in Folders(root).Where(folder => folder.Name.All(char.IsAsciiDigit)))
            {
                (games.TryGetValue(folder.Name, out var known) ? known : games[folder.Name] = []).Add(folder.FullName);
            }
        }

        var unknown = new List<string>();
        foreach (var (appId, folders) in games)
        {
            if (findGame(appId) is not { } app)
            {
                unknown.AddRange(folders);
            }
            else if (app.UpdateState != SteamUpdateState.Running)
            {
                yield return Fixed("steam." + appId, CacheKind.Steam, app.Name, folders.ToArray());
            }
        }

        // Games that were removed, or added by hand and no longer listed: without a name they only make sense together.
        yield return Fixed("steam.unknown", CacheKind.Steam, string.Empty, unknown.ToArray());
    }

    private static Cache Fixed(string id, CacheKind kind, string name, params string[] folders) =>
        new(new CacheItem { Id = id, Kind = kind, Name = name }, folders);

    private static IEnumerable<FileInfo> Files(string folder)
    {
        var pending = new Stack<DirectoryInfo>();
        var root = new DirectoryInfo(folder);
        if (IsPlain(root))
        {
            pending.Push(root);
        }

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

    private static DirectoryInfo[] Folders(DirectoryInfo root)
    {
        try
        {
            return IsPlain(root) ? root.GetDirectories().Where(IsPlain).ToArray() : [];
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
            return [];
        }
    }

    private static bool IsPlain(DirectoryInfo folder) => folder.Exists && (folder.Attributes & FileAttributes.ReparsePoint) == 0;
}
