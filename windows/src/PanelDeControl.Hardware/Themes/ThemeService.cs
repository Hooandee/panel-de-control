using System.Net.Http;
using System.Text.Json;

namespace PanelDeControl.Hardware.Themes;

public interface IThemeCatalogSource
{
    Task<byte[]> CatalogAsync(CancellationToken cancellationToken);

    Task<byte[]> EarlyCatalogAsync(CancellationToken cancellationToken);

    /// <summary>The signed list with every release of each product.</summary>
    Task<byte[]> ReleasesAsync(CancellationToken cancellationToken);

    Task<byte[]> ArtifactAsync(ThemeRelease release, CancellationToken cancellationToken);
}

public sealed class OfficialThemeCatalogSource : IThemeCatalogSource, IDisposable
{
    private readonly HttpClient http = new() { Timeout = TimeSpan.FromSeconds(30) };

    public async Task<byte[]> CatalogAsync(CancellationToken cancellationToken) =>
        await ReadBoundedAsync(ThemeCatalog.CatalogUrl, ThemeCatalog.MaximumMetadataBytes, cancellationToken).ConfigureAwait(false);

    public async Task<byte[]> EarlyCatalogAsync(CancellationToken cancellationToken) =>
        await ReadBoundedAsync(ThemeCatalog.EarlyCatalogUrl, ThemeCatalog.MaximumMetadataBytes, cancellationToken).ConfigureAwait(false);

    public async Task<byte[]> ReleasesAsync(CancellationToken cancellationToken) =>
        await ReadBoundedAsync(ThemeCatalog.ReleasesUrl, ReleaseList.MaximumSignedBytes, cancellationToken).ConfigureAwait(false);

    public async Task<byte[]> ArtifactAsync(ThemeRelease release, CancellationToken cancellationToken) =>
        await ReadBoundedAsync(ThemeCatalog.ArtifactUrl(release.CatalogId, release.Version), release.Artifact.Size, cancellationToken).ConfigureAwait(false);

    public void Dispose() => http.Dispose();

    private async Task<byte[]> ReadBoundedAsync(Uri url, long maximum, CancellationToken cancellationToken)
    {
        using var response = await http.GetAsync(url, HttpCompletionOption.ResponseHeadersRead, cancellationToken).ConfigureAwait(false);
        response.EnsureSuccessStatusCode();
        if (response.RequestMessage?.RequestUri?.Host != url.Host)
        {
            throw new HttpRequestException("Theme channel redirected away from the official host");
        }

        await using var stream = await response.Content.ReadAsStreamAsync(cancellationToken).ConfigureAwait(false);
        using var buffer = new MemoryStream();
        var chunk = new byte[81920];
        int read;
        while ((read = await stream.ReadAsync(chunk, cancellationToken).ConfigureAwait(false)) > 0)
        {
            if (buffer.Length + read > maximum)
            {
                throw new InvalidDataException("Theme channel response is larger than allowed");
            }

            buffer.Write(chunk, 0, read);
        }

        return buffer.ToArray();
    }
}

public sealed record ThemeCatalogState(IReadOnlyList<ThemeRelease> Releases, string? ErrorCode, DateTimeOffset? CheckedAt)
{
    public IReadOnlyList<ThemeEarlyRelease> Early { get; init; } = Array.Empty<ThemeEarlyRelease>();
}

/// <summary>
/// Theme operations behind the widget: catalog, install, activation and options. Every change is
/// persisted first and then confirmed by the engine's readback.
/// </summary>
public sealed class ThemeService
{
    private static readonly TimeSpan CatalogFreshness = TimeSpan.FromMinutes(30);
    private static readonly TimeSpan ReviewEvery = TimeSpan.FromMinutes(5);
    private static readonly TimeSpan CatalogRetry = TimeSpan.FromMinutes(1);

    private readonly string libraryRoot;
    private readonly ThemeSettingsStore settings;
    private readonly ThemePackageInstaller installer;
    private readonly IThemeCatalogSource channel;
    private readonly ISteamInstallation steam;
    private readonly SemaphoreSlim operations = new(1, 1);
    private readonly string earlyImportRoot;
    private ThemeCatalogState catalog = new(Array.Empty<ThemeRelease>(), null, null);
    private int catalogRefreshing;

    /// <param name="earlyImportRoot">The only folder an early archive is read from: the package's
    /// temporary folder, where the widget copies the zip chosen in its file picker.</param>
    public ThemeService(
        string libraryRoot,
        IThemeCatalogSource channel,
        ISteamInstallation steam,
        string earlyImportRoot,
        ThemeChannelService? channels = null)
    {
        Channels = channels;
        this.earlyImportRoot = Path.GetFullPath(earlyImportRoot);
        this.libraryRoot = libraryRoot;
        this.channel = channel;
        this.steam = steam;
        settings = new ThemeSettingsStore(libraryRoot);
        installer = new ThemePackageInstaller(libraryRoot);
        ThemePackageInstaller.RecoverInterruptedInstalls(libraryRoot);
    }

    public ThemeCatalogState Catalog => catalog;

    /// <summary>Stable and Early. Null where only the stable catalog exists.</summary>
    public ThemeChannelService? Channels { get; }

    public ThemeLibrarySnapshot Library() => ThemeLibrary.Scan(libraryRoot);

    public IReadOnlyList<ThemeSetting> Settings() => settings.Read();

    public async Task<ThemeCatalogState> RefreshCatalogAsync(bool force, CancellationToken cancellationToken)
    {
        if (Channels is not null)
        {
            await Channels.RefreshAsync(force, cancellationToken).ConfigureAwait(false);
            Channels.KeepChannels(InstalledVersion);
            TurnOffHeld();
        }

        var freshness = catalog.ErrorCode is null ? CatalogFreshness : CatalogRetry;
        if (!force && catalog.CheckedAt is { } checkedAt && DateTimeOffset.UtcNow - checkedAt < freshness)
        {
            return catalog;
        }

        if (!force && Interlocked.CompareExchange(ref catalogRefreshing, 1, 0) != 0)
        {
            return catalog;
        }

        try
        {
            return await FetchCatalogAsync(cancellationToken).ConfigureAwait(false);
        }
        finally
        {
            if (!force)
            {
                Interlocked.Exchange(ref catalogRefreshing, 0);
            }
        }
    }

    private async Task<ThemeCatalogState> FetchCatalogAsync(CancellationToken cancellationToken)
    {
        try
        {
            var releases = ThemeCatalog.Parse(await channel.CatalogAsync(cancellationToken).ConfigureAwait(false));
            catalog = new ThemeCatalogState(releases, null, DateTimeOffset.UtcNow) { Early = await FetchEarlyAsync(cancellationToken).ConfigureAwait(false) };
        }
        catch (Exception exception) when (exception is HttpRequestException or TaskCanceledException or FormatException or InvalidDataException)
        {
            cancellationToken.ThrowIfCancellationRequested();
            CompanionLog.Write("themes.catalog", exception);
            catalog = catalog with
            {
                ErrorCode = exception is FormatException ? "catalog_invalid" : "catalog_unavailable",
                CheckedAt = DateTimeOffset.UtcNow,
            };
        }

        return catalog;
    }

    // The early list is separate from the strict catalog; losing it never hides published themes.
    private async Task<IReadOnlyList<ThemeEarlyRelease>> FetchEarlyAsync(CancellationToken cancellationToken, bool strict = false)
    {
        try
        {
            return ThemeCatalog.ParseEarly(await channel.EarlyCatalogAsync(cancellationToken).ConfigureAwait(false));
        }
        catch (Exception exception) when (!strict && exception is HttpRequestException or TaskCanceledException or FormatException or InvalidDataException)
        {
            cancellationToken.ThrowIfCancellationRequested();
            CompanionLog.Write("themes.early_catalog", exception);
            return catalog.Early;
        }
    }

    /// <summary>
    /// Installs a zip chosen by the user, as Decky does: it is accepted only when its exact size and
    /// SHA-256 are published in a freshly read <c>early.json</c> for that theme.
    /// </summary>
    public async Task InstallEarlyFileAsync(string catalogId, string archivePath, CancellationToken cancellationToken)
    {
        var path = Path.GetFullPath(archivePath);
        if (!path.StartsWith(earlyImportRoot + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
        {
            throw new ThemeInstallException("early_archive_outside_import", "The archive is not in the import folder");
        }

        await operations.WaitAsync(cancellationToken).ConfigureAwait(false);
        try
        {
            var info = new FileInfo(path);
            if (!info.Exists || info.Length > ThemeCatalog.MaximumArtifactBytes)
            {
                throw new ThemeInstallException("early_archive_unreadable", "The chosen archive cannot be read");
            }

            var bytes = await File.ReadAllBytesAsync(path, cancellationToken).ConfigureAwait(false);
            var sha = Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(bytes)).ToLowerInvariant();
            catalog = catalog with { Early = await FetchEarlyAsync(cancellationToken, strict: true).ConfigureAwait(false) };
            var release = catalog.Early.FirstOrDefault(candidate => candidate.CatalogId == catalogId)
                ?? throw new ThemeInstallException("unknown_theme", "Theme has no published early");
            var artifact = release.Artifacts.FirstOrDefault(candidate => candidate.Size == bytes.LongLength && candidate.Sha256 == sha)
                ?? throw new ThemeInstallException("early_archive_unpublished", "The chosen archive is not a published early");
            if (Channels is not null && !Channels.Accepts(catalogId, artifact.Size, artifact.Sha256))
            {
                throw new ThemeInstallException("early_archive_unpublished", "The chosen archive is not in the signed list");
            }

            var installed = installer.Install(release.AsRelease(artifact), bytes);
            MirrorAssets(installed);
            RememberInstalled(installed.Name);
            CompanionLog.Write("themes.install_early", $"{catalogId} {artifact.Version}");
        }
        finally
        {
            operations.Release();
            TryDeleteImport(path);
        }
    }

    private static void TryDeleteImport(string path)
    {
        try
        {
            File.Delete(path);
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
        }
    }

    public async Task InstallAsync(string catalogId, string version, CancellationToken cancellationToken)
    {
        await operations.WaitAsync(cancellationToken).ConfigureAwait(false);
        try
        {
            var (release, archive) = Channels?.Lists(catalogId) == true
                ? await DownloadOfferedAsync(Channels, catalogId, version, cancellationToken).ConfigureAwait(false)
                : await DownloadPublishedAsync(catalogId, version, cancellationToken).ConfigureAwait(false);
            var installed = installer.Install(release, archive);
            MirrorAssets(installed);
            RememberInstalled(installed.Name);
            CompanionLog.Write("themes.install", $"{catalogId} {version}");
        }
        finally
        {
            operations.Release();
        }
    }

    private void RememberInstalled(string name)
    {
        try
        {
            settings.Update(themes => themes.Any(theme => theme.Name == name)
                ? themes
                : themes.Append(new ThemeSetting(name, false, new Dictionary<string, string>())).ToArray());
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
            // The theme is already in place, and one without settings reads as turned off.
            CompanionLog.Write("themes.install_settings", exception.GetType().Name);
        }
    }

    private async Task<(ThemeRelease Release, byte[] Archive)> DownloadOfferedAsync(
        ThemeChannelService channels,
        string catalogId,
        string version,
        CancellationToken cancellationToken)
    {
        var (release, early) = await channels.OfferedAsync(catalogId, version, InstalledVersion, cancellationToken).ConfigureAwait(false);
        return (release, await channels.DownloadAsync(release, early, cancellationToken).ConfigureAwait(false));
    }

    private async Task<(ThemeRelease Release, byte[] Archive)> DownloadPublishedAsync(string catalogId, string version, CancellationToken cancellationToken)
    {
        var current = await RefreshCatalogAsync(force: true, cancellationToken).ConfigureAwait(false);
        var release = current.Releases.FirstOrDefault(candidate => candidate.CatalogId == catalogId)
            ?? throw new ThemeInstallException("unknown_theme", "Theme is not in the official catalog");
        if (release.Version != version || Channels?.Lists(catalogId) == true)
        {
            throw new ThemeInstallException("publication_changed", "Published version changed");
        }

        return (release, await channel.ArtifactAsync(release, cancellationToken).ConfigureAwait(false));
    }

    private string? InstalledVersion(string name) =>
        Library().Themes.FirstOrDefault(theme => theme.Name == name)?.Manifest.Version;

    /// <summary>Panel may run for days without anybody opening it: what may stay on is looked at anyway.</summary>
    public async Task RunReviewAsync(CancellationToken cancellationToken)
    {
        while (true)
        {
            TurnOffHeld();
            await RefreshCatalogAsync(force: false, cancellationToken).ConfigureAwait(false);
            if (Channels is not null)
            {
                await Channels.ReviewAsync(InstalledVersion, cancellationToken).ConfigureAwait(false);
            }

            TurnOffHeld();
            await Task.Delay(ReviewEvery, cancellationToken).ConfigureAwait(false);
        }
    }

    public async Task UnlinkAsync(CancellationToken cancellationToken)
    {
        await (Channels?.UnlinkAsync(InstalledVersion, cancellationToken) ?? Task.CompletedTask).ConfigureAwait(false);
        TurnOffHeld();
    }

    /// <summary>An early build whose owner no longer has it stays installed, but not on.</summary>
    public void TurnOffHeld()
    {
        foreach (var theme in Library().Themes)
        {
            if (Held(theme) is { } reason && settings.Read().Any(setting => setting.Name == theme.Name && setting.Enabled))
            {
                SetEnabled(theme.Name, false);
                CompanionLog.Write("themes.held", $"{theme.Name} {reason}");
            }
        }
    }

    private string? Held(InstalledTheme theme) => theme.Marker?.CatalogIdentity is { } id
        && Channels?.Theme(id) is { } product && product.CssLoaderName == theme.Name
            ? Channels.Describe(product, theme.Manifest.Version).Hold
            : null;

    public void SetEnabled(string name, bool enabled)
    {
        var library = Library();
        var theme = library.Themes.FirstOrDefault(candidate => candidate.Name == name)
            ?? throw new ThemeInstallException("not_installed", "Theme is not installed");
        if (enabled && Held(theme) is { } reason)
        {
            throw new ThemeInstallException(reason, "This early build may not be turned on");
        }

        string? GroupOf(string themeName) =>
            catalog.Releases.FirstOrDefault(release => release.CssLoaderName == themeName)?.ExclusiveGroup
            ?? Channels?.Themes.FirstOrDefault(product => product.CssLoaderName == themeName)?.ExclusiveGroup;

        var group = GroupOf(name);
        var exclusive = group is null
            ? new HashSet<string>()
            : library.Themes.Select(candidate => candidate.Name)
                .Where(candidate => candidate != name && GroupOf(candidate) == group)
                .ToHashSet(StringComparer.Ordinal);

        bool IsKeyboard(InstalledTheme candidate) => ThemeKinds.IsKeyboard(candidate, GroupOf(candidate.Name));

        // One keyboard theme at a time; a keyboard theme never turns a Home theme off, nor the other way round.
        // Two Home runtimes rebuild the same Big Picture surfaces and fight over them. The catalog groups only
        // published themes, so an early theme such as Duo would otherwise run next to another runtime.
        if (IsKeyboard(theme))
        {
            exclusive.UnionWith(library.Themes
                .Where(candidate => candidate.Name != name && IsKeyboard(candidate))
                .Select(candidate => candidate.Name));
        }
        else if (theme.Marker?.Extension is not null)
        {
            exclusive.UnionWith(library.Themes
                .Where(candidate => candidate.Name != name && candidate.Marker?.Extension is not null && !IsKeyboard(candidate))
                .Select(candidate => candidate.Name));
        }
        settings.Update(themes =>
        {
            var next = themes
                .Select(setting => enabled && exclusive.Contains(setting.Name) ? setting with { Enabled = false } : setting)
                .ToList();
            var index = next.FindIndex(setting => setting.Name == name);
            if (index < 0)
            {
                next.Add(new ThemeSetting(name, enabled, new Dictionary<string, string>()));
            }
            else
            {
                next[index] = next[index] with { Enabled = enabled };
            }

            return next;
        });
        if (enabled)
        {
            MirrorAssets(theme);
        }

        CompanionLog.Write("themes.enabled", $"{name} {enabled}");
    }

    /// <summary>
    /// Removes an installed theme: its settings first, so the engine drops its sheets and runtime on the
    /// next read even if a file is still busy, then its folder and the copy Steam serves its assets from.
    /// </summary>
    public void Uninstall(string name)
    {
        var theme = Library().Themes.FirstOrDefault(candidate => candidate.Name == name)
            ?? throw new ThemeInstallException("not_installed", "Theme is not installed");
        settings.Update(themes => themes.Where(setting => setting.Name != name).ToArray());
        Directory.Delete(theme.Directory, recursive: true);
        if (ThemesCustomRoot is { } root && !IsForeignLink(root))
        {
            var mirror = Path.Combine(root, theme.Name);
            try
            {
                if (Directory.Exists(mirror))
                {
                    Directory.Delete(mirror, recursive: true);
                }
            }
            catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
            {
                CompanionLog.Write("themes.uninstall_assets", exception);
            }
        }

        CompanionLog.Write("themes.uninstall", name);
    }

    public void SetPatch(string name, string patch, string value)
    {
        var theme = Library().Themes.FirstOrDefault(candidate => candidate.Name == name)
            ?? throw new ThemeInstallException("not_installed", "Theme is not installed");
        var declared = theme.Manifest.Patches.FirstOrDefault(candidate => candidate.Name == patch)
            ?? throw new ThemeInstallException("unknown_option", "Option does not exist");
        if (declared.Options.All(option => option.Value != value))
        {
            throw new ThemeInstallException("unknown_option", "Option value does not exist");
        }

        settings.Update(themes =>
        {
            var next = themes.ToList();
            var index = next.FindIndex(setting => setting.Name == name);
            var current = index < 0 ? new ThemeSetting(name, false, new Dictionary<string, string>()) : next[index];
            var patches = new Dictionary<string, string>(current.Patches) { [patch] = value };
            var updated = current with { Patches = patches };
            if (index < 0)
            {
                next.Add(updated);
            }
            else
            {
                next[index] = updated;
            }

            return next;
        });
        CompanionLog.Write("themes.option", $"{name} / {patch} = {value}");
    }

    public void EnableSteamDebugging()
    {
        steam.EnableDebugging();
        CompanionLog.Write("themes.debugging", "enabled");
    }

    public async Task RestartSteamAsync(CancellationToken cancellationToken)
    {
        if (!steam.DebuggingEnabled)
        {
            EnableSteamDebugging();
        }

        CompanionLog.Write("themes.restart_steam", "requested");
        await steam.RestartInBigPictureAsync(cancellationToken).ConfigureAwait(false);
    }

    public ThemeEngineInputs EngineInputs()
    {
        var library = Library();
        var stored = settings.Read();
        var enabled = stored
            .Where(setting => setting.Enabled)
            .Select(setting => (setting, theme: library.Themes.FirstOrDefault(theme => theme.Name == setting.Name)))
            .Where(pair => pair.theme is not null)
            .Select(pair => new ThemeSelection(pair.theme!, pair.setting.Patches))
            .ToArray();
        foreach (var selection in enabled)
        {
            MirrorAssetsIfStale(selection.Theme);
        }

        // The shared runtime lists receipts once per installed name/version, like Linux, so every
        // installed extension is offered; enabling a theme later then needs no new listing.
        var extensions = library.Themes
            .Where(theme => theme.Marker?.Extension is not null)
            .Select(theme => (Theme: theme, source: ThemeLibrary.ReadExtension(theme)))
            .Where(pair => pair.source is not null)
            .Select(pair => new ThemeHostExtension(
                pair.Theme.Marker!.CatalogIdentity,
                pair.Theme.Name,
                pair.Theme.Manifest.Version,
                pair.Theme.Marker.Extension!.AbiVersion,
                pair.Theme.Marker.Extension.Sha256,
                pair.source!))
            .ToArray();
        return new ThemeEngineInputs(enabled, extensions, HostSnapshotJson(library, stored));
    }

    /// <summary>The <c>CssLoaderSnapshot</c> the shared theme runtime expects.</summary>
    public static string HostSnapshotJson(ThemeLibrarySnapshot library, IReadOnlyList<ThemeSetting> stored)
    {
        var themes = library.Themes.Select(theme =>
        {
            var setting = stored.FirstOrDefault(candidate => candidate.Name == theme.Name);
            return new
            {
                id = theme.Name,
                name = theme.Name,
                displayName = theme.Manifest.DisplayName,
                version = theme.Manifest.Version,
                author = theme.Manifest.Author,
                enabled = setting?.Enabled ?? false,
                patches = theme.Manifest.Patches.Select(patch => new
                {
                    name = patch.Name,
                    defaultValue = patch.DefaultValue,
                    value = patch.Resolve(setting?.Patches.GetValueOrDefault(patch.Name)).Value,
                    options = patch.Options.Select(option => option.Value).ToArray(),
                    type = patch.Type.ToString().ToLowerInvariant(),
                    rawType = patch.Type.ToString().ToLowerInvariant(),
                }).ToArray(),
            };
        });
        return JsonSerializer.Serialize(new { status = "ready", themes });
    }

    private string? ThemesCustomRoot =>
        steam.SteamPath is { } path ? Path.Combine(path, "steamui", "themes_custom") : null;

    // Steam serves /themes_custom/<theme>/... from steamui; CSS Loader links its theme folder
    // there on Linux. A copy keeps the URLs working without a link or elevation.
    private void MirrorAssets(InstalledTheme theme)
    {
        if (ThemesCustomRoot is not { } root || IsForeignLink(root))
        {
            return;
        }

        try
        {
            var target = Path.Combine(root, theme.Name);
            var staging = Path.Combine(root, $".pdc-{Guid.NewGuid():N}");
            CopyTree(theme.Directory, staging);
            if (Directory.Exists(target))
            {
                Directory.Delete(target, recursive: true);
            }

            Directory.Move(staging, target);
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
            CompanionLog.Write("themes.mirror_assets", exception);
        }
    }

    private void MirrorAssetsIfStale(InstalledTheme theme)
    {
        if (ThemesCustomRoot is not { } root || IsForeignLink(root))
        {
            return;
        }

        var manifest = Path.Combine(root, theme.Name, ThemeLibrary.ManifestFileName);
        try
        {
            if (!File.Exists(manifest) || ThemeManifest.Parse(File.ReadAllText(manifest)).Version != theme.Manifest.Version)
            {
                MirrorAssets(theme);
            }
        }
        catch (ThemeManifestException)
        {
            MirrorAssets(theme);
        }
    }

    // CSS Loader Desktop links steamui\themes_custom to its own theme folder; writing through that
    // link would replace the copy it manages.
    private static bool IsForeignLink(string root)
    {
        var directory = new DirectoryInfo(root);
        return directory.Exists && (directory.LinkTarget is not null || directory.Attributes.HasFlag(FileAttributes.ReparsePoint));
    }

    private static void CopyTree(string source, string destination)
    {
        foreach (var directory in Directory.EnumerateDirectories(source, "*", SearchOption.AllDirectories))
        {
            Directory.CreateDirectory(Path.Combine(destination, Path.GetRelativePath(source, directory)));
        }

        Directory.CreateDirectory(destination);
        foreach (var file in Directory.EnumerateFiles(source, "*", SearchOption.AllDirectories))
        {
            File.Copy(file, Path.Combine(destination, Path.GetRelativePath(source, file)), overwrite: true);
        }
    }
}
